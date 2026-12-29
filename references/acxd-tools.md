# Backend tools for a CX designer bot

A generative journey calls backends through **data requests**: HTTP webhooks or MCP servers
(documented in principle on the [Generative Journey node](https://docs.aws.amazon.com/connect/latest/adminguide/acxd-generative-journey.html)
page). The details below are field-tested on deployed builds reached through Amazon Connect
Customer chat contacts and phone calls, November and December 2026.

## Authentication the CX designer can do

The CX designer sends the HTTP headers you configure on the data request environment. It
**cannot obtain a token issued by Amazon Connect Customer**, so an MCP gateway whose authorizer
trusts the Connect instance (the kind Connect AI agents use) is not reachable from it.

Pattern that works: an Amazon Bedrock AgentCore gateway with no inbound authorizer **plus a
request interceptor Lambda** that checks a shared key in the `x-api-key` header and rejects
everything else. Set the key as a **sensitive** header in both the `production` and
`development` environments of the data request. Rotate it like any secret.

Other options (unverified here, test before relying on them): an OAuth-capable data request, or
a bearer token kept in a workspace secret and refreshed on a schedule.

If your organization blocks public Lambda resource policies, do not expose tools with a Lambda
Function URL using `NONE` auth: the permission can be removed by an automated control and the
tool fails with 403. An API Gateway HTTP API in front of the Lambda (payload format 2.0 gives the
same event as a Function URL) with the key checked in the handler avoids it.

## MCP data requests

**The fix that makes MCP tools work on deployed builds:** each journey tool entry names **one**
MCP tool with `dataRequest.toolName` (field-tested, not in the SDK types):

```json
{"type": "dataRequest",
 "prompt": "When to use this tool, and its arguments.",
 "dataRequest": {"dataRequestId": "bankingMcp", "toolName": "find-customer___find_customer",
                 "headers": {}, "payload": {}},
 "scopeTags": []}
```

- One entry per MCP tool, all pointing at the same MCP data request. `toolName` is the exact
  name from the server's `tools/list` (AgentCore format `<target-name>___<tool>`).
- Without `toolName`, the model sees one tool named after the data request, calls it with `{}`,
  and the logs show `DataRequestResolutionFailed: data request could not be prepared` or the
  server answers `Unknown tool`. It works in the Studio playground, which is misleading.
- The documented-looking field `dataRequest.name` is silently dropped by the service.
- **The SDK drops `toolName`** unless you extend its schema at load time. With the SDK
  0.1 to 0.5 this worked (re-check on newer versions):

  ```js
  const schemas = require('amazon-connect-acxd-sdk/dist-cjs/schemas/schemas_0.js');
  const ndr = schemas.NodeDataRequest$;           // [kind, ns, name, traits, members, types]
  if (!ndr[4].includes('toolName')) { ndr[4].push('toolName'); ndr[5].push(0); }
  ```

  Or write the flow with raw REST (`PATCH /sdk/flows/{flowId}`), then read it back.
- **The data request needs its tool list synced** (`webhook.mcp.tools[]`, each
  `{name, enabled, requestSchema, responseSchema}`). The console has a sync button; the SDK has
  no sync call. [../scripts/mcp_sync.mjs](../scripts/mcp_sync.mjs) calls `tools/list` and writes
  the list to a file (the key is never written). Re-sync after any schema change, then rebuild and
  redeploy.
- MCP data request shape:

  ```js
  {dataRequestId: 'bankingMcp', type: 'object',
   requestSchema: {type: 'object', properties: {}}, responseSchema: {type: 'object', properties: {}},
   webhook: {implementation: 'mcp', sendContext: true, mcp: {
     method: 'POST',
     environments: {
       production:  {url: '<gateway url>/mcp', headers: [{key: 'x-api-key', value: '<key>', sensitive: true}]},
       development: {url: '<gateway url>/mcp', headers: [{key: 'x-api-key', value: '<key>', sensitive: true}]}},
     tools: [/* synced list */]}}}
  ```

## HTTP data requests (when there is no MCP server)

- One HTTP data request per tool, all on one bridge endpoint that checks the key and calls the
  backend. `type: 'object'`, `requestSchema` = the real arguments only, `description` = when to use it.
- Arguments arrive at the top level of the JSON body, plus an `nlx_context` key (session
  context). Strip `nlx_context` before calling the backend; accept arguments nested under
  `payload` too.
- **Never let the model fill a constant** (for example `operation: send_code`). It omits it. Inject
  constants in the bridge per tool and remove them from the schema.
- Unwrap API Gateway style answers (`{statusCode, body: "<json>"}`) so the model gets plain JSON.

## Backend design rules

- **Return business outcomes as HTTP 200** with `success: false` and a code (`NOT_FOUND`,
  `NAME_REQUIRED`, `CONFIRMATION_REQUIRED`). With a 4xx the agent sometimes ended the turn with no
  content (`Agent finished execution but returned no content`) and the call went to the error
  path. Keep 5xx for real failures.
- **Check identity on every write operation**, not only on the lookup. The model once called the
  confirm tool directly with a reference and no surname. The backend must refuse.
- **Never trust the model to say a write happened.** A bot that could not reach its tool said
  "submitted" and invented a reference. The prompt says to confirm only on a success result, and
  the reference is only the returned ID.
- **Normalize identifiers in the backend.** Spoken IDs ("bank zero zero one") and digits-only
  forms are rebuilt into the canonical ID (`BANK-001`) by the tool, not by the prompt.
- **Return speakable text** for anything the bot reads aloud. A masked email such as
  `j***@example.com` was read as "j asterisk asterisk asterisk". Return a sentence instead
  ("the email address starting with the letter J, at example.com") and keep the masked form for
  screens.

## State belongs in the backend

Anything that must stay true for the whole call lives in the backend, not in the model:

- **Pin the identified customer server-side** for the session, so later tools cannot act on
  another customer.
- **Session key:** use `nlx_context.conversationId` when present, but real phone calls may send
  only the caller's phone (`nlx_context.callerPhone`); fall back to it.
- **Verification codes:**
  - Rebuild the code from what the caller said (number words in each language, or digits) and
    check that it has the expected length **before** it counts as an attempt. In tests the model
    turned "three five zero five five eight" into a seven-digit string three times out of five,
    which used up the attempts.
  - Tell the model to pass the caller's words as heard, and to call verify once per turn.
  - **Block resends for about 90 seconds.** Each new code invalidated the previous one. When a
    turn timed out, the bot resent a code while the caller was reading the previous one, so the
    right code was refused. A send inside the cooldown sends nothing and tells the bot to ask for
    the code already sent.

## Latency

- Most of a tool turn is model reasoning, not the tool. In one measurement: 69 % model rounds,
  31 % tool round trips (median 0.9 s, slowest 4.5 s).
- **Each chained tool call adds a model round.** Lookup then send-code in one turn took 8 to 15 s
  and once hit the 15-second turn limit (`Agent timed out`). Combine calls that always go together
  into one tool.
- **Shorten the path.** Gateway, interceptor, then the backend Lambda invoked directly. Each extra
  hop (another webhook, another API Gateway) is a possible cold start.
- Do not retry a non-idempotent call (send code, create case) automatically: a retry sends a
  second code or creates a second case.

## Proving that a tool ran

Use the CX designer logs for that conversation (the Connect contact ID is the conversation ID):

```js
QueryLogsCommand({timeFilter: {relative: {span: String(60 * 60 * 1000)}},
                  searchFilter: {conversationId: '<contact id>'}, sortOrder: 'ASC'})
```

- Healthy: `AgentStarted` with `mcpToolCount` equal to the number of tool entries,
  `AgenticToolStart` with real arguments in `toolInput`, `DataRequestsRequested`,
  `DataRequestsReturned isTimeout false`.
- Broken: `toolInput: "{}"`, `DataRequestResolutionFailed`, or `AgenticToolStart` with no
  `DataRequestsRequested` after it (the request never left the CX designer).
- Match backend logs by conversation or request ID, never by time alone. Another test running at
  the same time once made a broken bot look healthy.
- Log the tool name and the argument **names** in the backend, never values.
