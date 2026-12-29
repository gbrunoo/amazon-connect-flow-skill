# Testing and debugging

Goal: a machine tests everything it can, and a person only tests what needs a phone or a browser.

## Headless chat tests

[../scripts/connect_chat_test.py](../scripts/connect_chat_test.py) starts a chat into a flow,
sends customer turns, prints the replies, and checks the result. It exits 1 on failure, so a
small shell file of these calls is a regression suite.

```bash
uv run scripts/connect_chat_test.py --instance <instance-id> --flow <flow-id> \
  --say "Hello" --say "I want to freeze my card" \
  --expect-reply "card" --expect-attr escalationQueue=cards --expect-queue Cards
```

- A chat flow starts only after the customer WebSocket subscribes to `aws/chat`. The customer
  connection must not pass `ConnectParticipant`.
- CX designer replies over chat can contain zero-width characters between words. Strip them
  before matching (the script does).
- Voice-only blocks (DTMF input, Store customer input) take the error branch on chat.
- Voice bots can be tested on chat first: same prompt, same tools. Then test by phone.
- For 2FA flows, `--say @code:<customerId> --code-table <table>` reads the code the backend just
  stored, if your backend keeps codes in DynamoDB keyed by customer ID. Adapt it to your backend.
- Restore test data after a run (statuses changed, rows created), or seed through the backend's
  own reset operation. A hand-made row that does not match the seed makes every lookup dead-end.

## Connect "Test and simulation"

Simulated voice calls into a flow, visible in the console. Field-tested API shapes:

- Entry point: either `FlowId` or phone numbers ("Must specify either FlowId or phone numbers").
- Utterance: `Instruction {Type: 'Utterance', Properties: {Value: '...', LanguageCode: 'fr-FR'}}`.
- Initial attributes: `--initialization-data '{"Attributes": {"key": "value"}}'` (a flat map is ignored).
- `start-test-case-execution` needs `--client-token`.
- With a CX designer bot, assertions on the bot's spoken replies did not match, and the Agentic CX
  block could not be targeted by `FlowActionStarted`. Keep these tests to Connect-side checks
  (lookup, attributes, hand-off) and test the conversation on chat.

## CX designer logs

- Transcript: `ListConversationsCommand({applicationId, startTimestamp, endTimestamp})`, then
  `GetConversationCommand`.
- Tool trace: `QueryLogsCommand` with `searchFilter: {conversationId}` (see
  [acxd-tools.md](acxd-tools.md#proving-that-a-tool-ran)). Studio playground sessions do not appear
  there: test through Connect.
- Useful events: `AgentStarted`, `AgenticToolStart` / `AgenticToolEnd`, `DataRequestsRequested`,
  `DataRequestsReturned`, `DataRequestResolutionFailed`, `Error` (`NoMessages`, `AgentFailure`,
  `Agent timed out`).
- CX designer flow logic tests (saved tests that run at build time) are created in the console;
  no API-key path was found for them.

## Connect side

- Flow logs: CloudWatch Logs group `/aws/connect/<instance alias>`, filter on the contact ID. Lines
  arrive about a minute after the event. The Agentic CX block line shows the exact context
  variables sent.
- `describe-contact`, `get-contact-attributes`, `search-contacts` (guide contacts appear as
  separate chat contacts).
- Lambda: invoke it directly with a realistic Connect event; keep unit tests with a fake AWS client
  next to the handler.

## Debugging order for "the bot did not do X"

1. Read the transcript for the conversation.
2. Read the tool trace: was the tool called, with which arguments, did a request leave?
3. Read the backend log for the same conversation or request ID.
4. Replay the tool call yourself (curl to the gateway or bridge) to separate "the bot sent the
   wrong input" from "the backend is broken".
5. Read the Connect flow log for the context variables and the branch taken.
6. Re-read what the person sees (console canvas, agent workspace) before claiming a fix.

## What a person must test

Give them a numbered script with the exact phrases and the expected result per step.

- Real voice calls: speech recognition of codes and names, voice pronunciation, barge-in, DTMF.
- Agent workspace rendering: views, guides, buttons, CCP.
- Anything behind a console session (console-only settings, saved CX designer tests).
