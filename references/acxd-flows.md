# Agentic CX designer flows as code

Documented: [Agentic CX designer](https://docs.aws.amazon.com/connect/latest/adminguide/acxd.html),
[Generative Journey node](https://docs.aws.amazon.com/connect/latest/adminguide/acxd-generative-journey.html),
[modalities](https://docs.aws.amazon.com/connect/latest/adminguide/acxd-modalities.html).
Most of the API details below are field-tested between October and December 2026 with the
public SDK [`amazon-connect-acxd-sdk`](https://github.com/amazon-connect/agentic-cx-designer-sdk)
versions 0.1 to 0.5 (0.9 is current at the time of writing). Re-check anything marked
field-tested when you upgrade.

Alternatives for infrastructure as code: the community Terraform provider
[terraform-provider-acxd](https://github.com/amazon-connect/terraform-provider-acxd)
(maintained as is, not covered by AWS Support; review it before use).

## API access

- Endpoint: `https://api.acxd.connect.<region>.amazonaws.com`. Use the Region of the Amazon
  Connect Customer instance; another Region answers `Unauthorized`.
- Headers on every call, no SigV4: `x-api-key: <API token>` and `x-workspace-id: <workspace ID>`.
- The token is created in the CX designer console (Admin, Users, API access). A token can write to
  every workspace it is allowed on. Keep it in an environment variable or AWS Secrets Manager.
- The SDK drops fields it does not model, on write and on read. A read-modify-write through the
  SDK keeps only known fields. When a field matters, compare with a raw REST read.

## Resources and how they fit

```
workspace
 ├─ context variables (workspace-wide, prefix their names per app)
 ├─ data requests (HTTP or MCP), knowledge bases, guardrails, modalities
 └─ application
      ├─ flows (one is the Welcome flow)
      ├─ settings (languages, default flows, guardrails)
      └─ builds -> deployments (production alias used by Connect)
```

Publish order: write data requests and knowledge bases, write flows, attach flows to the
application, build, deploy, read the deployment alias.

## Flow JSON

```json
{
  "flowId": "myFlow",
  "description": "ASCII only, max 200 chars",
  "aiDescription": "ASCII only, max 1000 chars",
  "nodes": {
    "<uuid>": {"nodeId": "<uuid>", "type": "start", "...": "..."},
    "<uuid>": {"nodeId": "<uuid>", "type": "generative_journey", "...": "..."}
  }
}
```

Hard rules (field-tested, each one a 400 error):

- `flowId`: letters only, 3 to 64 characters.
- `description` and `aiDescription`: printable ASCII only. No accents, smart quotes or dashes
  outside ASCII.
- `contextVariables`: an array of `{name, type}`, not a map.
- Data request IDs: camelCase letters and digits (`identifyCustomer`). Underscores are rejected
  with `variableId is not in the expected format`.
- `dataCapture.data[].type`: `local` or `slot`.
- `nodes`: map of UUID to node, each `nodeId` equal to its key.
- Give each node `canvasMetadata.x` and `y`. Nodes created without them are stacked out of view
  in the console canvas, and people cannot find them.
- `generativeJourney.maxSteps`: at most 20.

## Node types

| Type | Use |
|---|---|
| `start` | Entry. Routes on context variables (language, channel) with edge conditions. |
| `basic` | Fixed messages and state changes. A `basic` node without messages says nothing: good as a silent router. |
| `split` | Deterministic branching. |
| `generative_journey` | The agentic, multi-turn node with tools, knowledge bases and exit conditions. |
| `generative_text` | One-shot generation (summary, wrap-up line). |
| `data_request` | Deterministic API call. |
| `user_choice` | Collect a value from a list. |
| `loop` | Bounded retry. |
| `redirect` | Jump to another flow. |
| `escalate` | Hand off to Connect (the Agentic CX block's `Escalation` branch). |
| `terminate` | End the application and return to Connect (console name "Exit application"). |
| `end` | Ends the flow and routes to the application's Fallback flow, **not** back to Connect. |
| `multimodal` | The Live Sync node (drives a web page). Do not convert it to another type. |

Pull a console export before using any type not in this table.

### Generative journey

```json
"metadata": {"generativeJourney": {
  "prompt": "Agent instructions",
  "modelType": "anthropic.claude-haiku-4-5",
  "exitConditions": [
    {"name": "complete", "prompt": "ONLY when the caller explicitly said goodbye."},
    {"name": "escalate", "prompt": "The caller asks for a person, or the request needs a specialist."}
  ],
  "tools": [],
  "dataCapture": {"data": [{"name": "language", "type": "local", "required": false}],
                  "prompt": "Exactly one lowercase code: en, fr, it", "exitEnabled": true},
  "maxSteps": 15,
  "timeout": 120000
}}
```

- `modelType` values seen: `amazon-nova-micro`, `amazon-nova-2-lite`,
  `anthropic.claude-haiku-4-5`, `anthropic.claude-haiku-5-5`, `anthropic.claude-sonnet-5`.
  Check the SDK enum for the current list. Smaller models answer faster; larger ones follow
  long prompts and language rules better.
- `generative_text` nodes also need `modelType`; a missing one made the console refuse to save
  ("modelType is not a supported value").
- `enableZeroTurnMode: true` runs the agent once and leaves the node. Keep it `false` for a
  conversation.
- Fields `promptVersion` and `incomprehensionEdgeEnabled` are dropped by the service; leave them
  out, or your diff never settles.

### Exit conditions and edges

- Each exit condition becomes an out-edge selected with `System.gjConditionIndex eq <N>`
  (0-based). Also wire `node_status eq timeout` and `node_status eq failure`. An unwired edge drops
  the caller in silence.
- **The `conditions` of one edge are combined with OR, not AND**, and the edge name does not select
  the exit (field-tested). `[exit index 1, language eq 'en']` matched every exit.
  Working pattern: journey edges test the exit index only and go to one silent `basic` router
  per exit; each router's edges test the language; the last edge is unconditional.
- Exit conditions get chosen too eagerly. Write them restrictively: "ONLY when the caller
  explicitly said goodbye. Never when the last message contains a question."
- `dataCapture` fields of type `local` are filled from the conversation. Copy them into context
  variables with a `stateModifications` entry
  `{type: 'context', name, modification: 'set', value: {type: 'local', name}}` on the next node,
  so Connect can read them. `schema.enum` is not enforced: say the allowed values in the field
  prompt and the journey prompt.
- The console build validator does not see `dataCapture` as defining a local variable. Declare
  each field on the `start` node (`{type: 'local', name, modification: 'set', value: {type: 'constant', value: ''}}`)
  to remove "Undefined variable reference" warnings.

### Ending and escalating

- **A generative journey does not speak its last turn when it exits.** Any message the caller
  must hear (transfer announcement, goodbye, safety text) goes on the next node.
- **Every `escalate` node needs its own message.** An empty `messages` array makes the platform
  play "Sorry, we are experiencing unforeseen technical issues" (log: `Error NoMessages`). Tell the
  prompt not to announce the transfer itself, or the caller hears it twice.
- **End with a `basic` goodbye node, then `terminate`.** An `end` node routes to the Fallback flow
  and played the technical-issues line on every goodbye.
- An escalation ends the CX designer session: `generative_text` nodes placed after an `escalate`
  node never run. Capture a hand-off summary as a `dataCapture` field and copy it to a context
  variable on the escalate node.
- Set the application's Fallback and Unknown default flows (a two-node flow with a start and an
  escalate with its own message is enough), or the platform answers with generic strings.

## Application settings

- `flows` is an array of objects `[{flowId}]`. Strings create `[{}]` and the build fails with "no flows".
- Welcome flow: raw REST `settings.defaultFlows["ACXD.Welcome"] = {"flowId": "..."}` (an object).
  Through the SDK, the key is `settings.defaultFlows.welcome`; an `ACXD.Welcome` key given to the
  SDK is dropped silently. Same pattern for `ACXD.Fallback` and `ACXD.Unknown`.
- Send only the settings you mean to change. Echoing back read settings wrote internal fields and
  broke the build.
- Languages: `settings.languageCode`, `settings.languageCodes`, and
  `settings.languageSettings: [{languageCode, useLex3pAsr: false}]`. Without `languageSettings` the
  app fell back to en-US.
- Guardrails: attach with `settings.guardrails: [{guardrailId}]`, then read the application back.
  Creating a guardrail does not attach it.
- Before an update, diff the live settings: a guardrail detached in the console would be silently
  re-attached by your code, or the reverse.

## Build and deploy

- Build, poll until `BUILT` (or `FAILED`), then create a production deployment with
  `languageCodes` (without them the call returned InternalServerException).
- Deployments are capped per application: delete old ones first.
- The Connect block needs the deployment **alias**. It is in the raw REST response of
  `GET /sdk/applications/{id}/deployments` (`deploymentAlias`); some SDK versions drop it.
  Repointing an existing deployment to a new build keeps the alias.
- Builds from the SDK and from the console behave the same.

## Knowledge bases

- CSV import with exactly two lowercase headers `question,responses`, both values double-quoted,
  one answer per row. JSON import works but its schema is strict.
- **A knowledge base is not used until it is published.** Until then the bot answers from the
  model's general knowledge. Publish, then rebuild and redeploy the application.
- In a journey: `{type: 'knowledgeBase', knowledgeBaseId: '<id>', scopeTags: [], prompt: 'when to search it, and what to do if nothing is found'}`.
  It can sit in the same tool list as data request tools.

## Languages and voices

- The multilingual agentic voices speak a fixed set of languages; other languages have
  locale-specific voices (check the
  [supported languages](https://docs.aws.amazon.com/connect/latest/adminguide/supported-languages.html) page).
- One application and one Connect flow can serve several languages: the Connect flow sets the
  voice and language per branch, passes the language as a context variable, and the `start`
  node routes to a fixed greeting per language.
- With a single-language voice, the prompt must forbid switching languages as an absolute rule
  ("refuse, and keep answering in X"). A soft rule was ignored.
- A prompt written in one language leaks words into replies in another (decimal separators,
  function words). Spell out per-language formats in the prompt.
- Message bodies: keep `skipTranslation: false`, and `autoTranslate: true` on generative nodes.
  Interim messages on tools are spoken as written, not translated.

## Guardrails

- Use `enforcement.action: 'flag'` on input guardrails, and let the prompt refuse. `modify` on an
  input guardrail replaced the caller's text before the journey saw it; blocked turns went silent
  and later turns drifted.
- Test a rule without a call with `TestGuardrailCommand`. For an LLM-judge guardrail, say in the
  judge prompt what must NOT be flagged (prices, language-switch requests, any language), or it
  flags normal questions.

## Live Sync

- The `multimodal` node is the Live Sync node and carries the page actions. Never convert it to a
  `generative_journey` to fix something else; you lose Live Sync.
- In December 2026 a `multimodal` node logged `AgenticToolStart` but no `DataRequestsRequested`:
  its data request tools did not run, while the same tools on a `generative_journey` did. If you
  need backend tools, keep the Live Sync application for the page and use a separate application
  (or a journey) for tool work. Re-test on your SDK version.
- On the web page, each screen sends scopes and actions together in one `sendContext` call. An
  action that is not advertised, or has no description, never fires.

## Sharp edges

- `DeleteFlow` on a missing flow returned 500, not 404: `GetFlow` first.
- A failed flow write can leave stale state; prefer delete and recreate over partial updates
  when a write fails. A 409 on create can mean an orphaned conversation tree from a failed delete.
- Edit a bot in the console **or** through the API, not both at once. After someone edits in
  the console, re-read before your next API write, and check that edges are still connected.
- `DefaultCarousel` is a predefined modality that resolves at build time though `ListModalities`
  returns nothing. Modalities render in the Touchpoint SDK front end, not in a plain Connect chat
  test window.
