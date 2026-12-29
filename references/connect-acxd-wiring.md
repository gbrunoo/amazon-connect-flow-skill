# Wiring a Connect flow to a CX designer application

Documented: [Agentic CX block](https://docs.aws.amazon.com/connect/latest/adminguide/agentic-cx-block.html)
and [how the CX designer works with flows](https://docs.aws.amazon.com/connect/latest/adminguide/acxd.html).
JSON shapes below are field-tested (validated by `CreateContactFlow` and run on chat and voice).

## Typical inbound flow

```
logging -> (optional) Lambda lookup of the caller -> Set voice (agentic) -> Set language
  -> Set analytics language -> Agentic CX block
       Escalation        -> Set attributes (summary, queue) -> Set event hook (guide) -> Set queue -> Transfer
       default / no match -> goodbye or Disconnect
       error             -> fallback message -> queue
```

## The Agentic CX block

```json
{"Identifier": "bot", "Type": "ConnectParticipantWithAgenticCX",
 "Parameters": {
   "AgentConfiguration": {
     "WorkspaceId": "<workspace id>",
     "ApplicationId": "<application id>",
     "Alias": "<deployment alias>",
     "ContextVariables": {
       "callerPhone": "$.CustomerEndpoint.Address",
       "customerId": "$.Attributes.customerId",
       "appLanguage": "it"
     }},
   "SpeechRecognitionConfiguration": {"SpeechRecognitionEngine": "AMAZON_AGENTIC_VOICE"},
   "AudioFillerConfiguration": {"Enabled": false}},
 "Transitions": {"NextAction": "goodbye",
   "Conditions": [{"NextAction": "handoff", "Condition": {"Operator": "Equals", "Operands": ["Escalation"]}}],
   "Errors": [{"NextAction": "goodbye", "ErrorType": "NoMatchingCondition"},
              {"NextAction": "fallback", "ErrorType": "NoMatchingError"},
              {"NextAction": "goodbye", "ErrorType": "InputTimeLimitExceeded"}]}}
```

- **Context variables go inside `AgentConfiguration`.** The flow accepts unknown keys elsewhere
  without an error, and the bot then never receives them.
- Each variable must exist in the CX designer workspace with external modification allowed (the
  default).
- `Alias` is the production deployment alias (see [acxd-flows.md](acxd-flows.md#build-and-deploy)).
- `AudioFillerConfiguration: {Enabled: true}` alone is rejected; it also needs `AudioType` and
  timing fields. Keep `Enabled: false` unless you have the full shape from a console export.
- Load stable data once at call start (a Lambda keyed on the dialled number, for example one
  bot serving several brands or sites), pass it as context variables, and keep tools for the rest.
  This is the simplest answer to "cache the configuration".

## Branches

- `Escalation` is the named condition when the bot reaches an `escalate` node.
- **A normal end** (the bot reached `terminate`) leaves through the default path
  (`NoMatchingCondition`). Route it to a goodbye or a Disconnect, not to a queue. Copying a flow
  that sent the default path to a queue put every finished chat in that queue.
- `NoMatchingError` is a real failure: play a short apology and transfer.

## Reading values back from the bot

- After the block, read `$.AgenticCX.ContextVariables.<name>` in a Set contact attributes block
  (for example a hand-off summary or a routing choice set by the bot).
- Route on a bot value with a Compare block straight to Set working queue. Do not reuse another
  project's routing Lambda: its table pointed at another instance's queues.

## Voice and language

- Before the block: Set voice with an agentic voice (`TextToSpeechEngine: connect:agentic`), then
  Set contact data with the matching `LanguageCode`, then the analytics language. One branch per
  language when several languages share one application.
- Check that the voice gender matches the bot persona, and translate every message block of the
  surrounding flow (goodbye, error, out of hours), not only the bot.
- The flow does not validate the voice name. Copy it from the console dropdown.
- Start in en-US until the flow works end to end, then switch the locale.

## Hand-off to an agent

- Copy the bot's summary into a contact attribute so it shows to the agent, and open a step-by-step
  guide with `UpdateContactEventHooks` `DefaultAgentUI` before the transfer
  (see [connect-views-and-guides.md](connect-views-and-guides.md)).
- The caller number Connect passes is the number the call comes **from**. A softphone or test line
  differs from the mobile you seeded in your demo data.
