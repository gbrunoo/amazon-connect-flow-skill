# Contact flows as JSON

Contact flows are written in the Amazon Connect Customer flow language
(**documented**: [Flow language actions](https://docs.aws.amazon.com/connect/latest/devguide/flow-language-actions.html),
[flow control actions](https://docs.aws.amazon.com/connect/latest/devguide/flow-control-actions.html),
[contact actions](https://docs.aws.amazon.com/connect/latest/devguide/contact-actions.html)).
The documentation describes most blocks from the console side; this file holds the JSON shapes
and the behaviors that were only learned by trying.

## Skeleton

```json
{
  "Version": "2019-10-30",
  "StartAction": "logging",
  "Metadata": {
    "entryPointPosition": {"x": 40, "y": 40},
    "ActionMetadata": {"logging": {"position": {"x": 160, "y": 60}}}
  },
  "Actions": [
    {"Identifier": "logging", "Type": "UpdateFlowLoggingBehavior",
     "Parameters": {"FlowLoggingBehavior": "Enabled"},
     "Transitions": {"NextAction": "next-step"}}
  ]
}
```

- `Identifier` can be any unique string. Readable identifiers (`load`, `confirm`) make
  generated flows easier to debug in the logs.
- Give every action a `position` in `Metadata.ActionMetadata`. Without it the console stacks
  blocks on top of each other. A simple grid (`x = 160 + 260 * (i % 6)`, `y = 60 + 220 * (i // 6)`)
  is enough.
- Start every flow with `UpdateFlowLoggingBehavior` enabled while you build. Flow logs go to the
  instance's CloudWatch log group (`/aws/connect/<instance alias>`) about a minute after the
  contact.
- Every action that can fail needs an `Errors` entry with `ErrorType: NoMatchingError`.

## Validate for real

- **`create-contact-flow --status SAVED` does not validate the content** (field-tested). A
  saved flow can be accepted and then fail when a contact reaches it. Validate with
  `--status PUBLISHED`, or with `update-contact-flow-content` on an existing flow.
- **The CLI error message is often empty.** Run the same call with `--debug` and read the
  response body for the real reason.
- **Validation is not runtime.** Some values are never checked: the agentic voice name in Set
  voice, a view referenced by ARN where an ID is expected. Always follow with a runtime test.
- **Console-ready metadata.** Some blocks open with errors in the flow designer when their
  `Metadata` is hand-written, even though they run. For a block you have never generated,
  build it once in the console, export the flow, and copy both the `Parameters` and the
  `ActionMetadata` shape (field-tested for the Connect assistant block and the Get customer
  input block with a bot).

## Safe update pattern

```bash
aws connect describe-contact-flow --instance-id "$INSTANCE" --contact-flow-id "$FLOW" \
  --query ContactFlow.Content --output text > "flows/backup-$(date +%Y%m%d-%H%M)-$FLOW.json"
python3 build_my_flow.py > /tmp/new-flow.json
aws connect update-contact-flow-content --instance-id "$INSTANCE" --contact-flow-id "$FLOW" \
  --content file:///tmp/new-flow.json
aws connect describe-contact-flow --instance-id "$INSTANCE" --contact-flow-id "$FLOW"   # read back
```

When you only need to change one parameter in a live flow (for example the guide a flow
opens), load the JSON, assert you found exactly one matching action, change it, write it back.
Refuse to write if you found zero or more than one.

## Blocks and their JSON

### Invoke Lambda function

```json
{"Identifier": "load", "Type": "InvokeLambdaFunction",
 "Parameters": {
   "LambdaFunctionARN": "<lambda ARN>",
   "InvocationTimeLimitSeconds": "8",
   "LambdaInvocationAttributes": {"op": "context", "customerId": "$.Attributes.customerId"},
   "ResponseValidation": {"ResponseType": "STRING_MAP"}},
 "Transitions": {"NextAction": "next", "Errors": [{"NextAction": "fallback", "ErrorType": "NoMatchingError"}]}}
```

- The Lambda must be associated with the instance (`aws_connect_lambda_function_association`
  in Terraform, or `associate-lambda-function`).
- With `STRING_MAP`, return a **flat map of strings** (no nested objects, no numbers or
  booleans). Results are read as `$.External.<key>`.
- `$.External` is replaced by the next Lambda call. Copy anything you need later into a
  contact attribute first.
- Design the Lambda so it never raises for a business outcome. Return `ok=false` and a readable
  `message`, so the flow keeps a single happy path and the error branch means a real failure.
- The dialled number is in `Details.ContactData.SystemEndpoint.Address`, the caller's number in
  `Details.ContactData.CustomerEndpoint.Address` (documented in the
  [Lambda input event](https://docs.aws.amazon.com/connect/latest/adminguide/connect-lambda-functions.html)).

### Set contact attributes

```json
{"Identifier": "save", "Type": "UpdateContactAttributes",
 "Parameters": {"Attributes": {"notice": "$.External.message"}, "TargetContact": "Current"},
 "Transitions": {"NextAction": "next", "Errors": [{"NextAction": "next", "ErrorType": "NoMatchingError"}]}}
```

### Compare

```json
{"Identifier": "route", "Type": "Compare",
 "Parameters": {"ComparisonValue": "$.Attributes.language"},
 "Transitions": {"NextAction": "default",
   "Conditions": [{"NextAction": "italian", "Condition": {"Operator": "Equals", "Operands": ["it"]}}],
   "Errors": [{"NextAction": "default", "ErrorType": "NoMatchingCondition"}]}}
```

- `Operands: [""]` is rejected ("Invalid branch"), and a `TextContains " "` on an empty value
  still matched (field-tested). The flow cannot reliably detect an empty text: guarantee a
  value at the source (a `-` placeholder, or `MinLength: 1` on a data table column).

### Set voice and language

```json
{"Type": "UpdateContactTextToSpeechVoice",
 "Parameters": {"TextToSpeechVoice": "<voice>", "TextToSpeechEngine": "connect:agentic"}}
{"Type": "UpdateContactData", "Parameters": {"LanguageCode": "it-IT"}}
```

- `connect:agentic` selects an agentic voice for a CX designer bot. Other values seen:
  `Generative`, `Neural`.
- The voice name is not validated: a misspelled name publishes. Pick it from the Set voice
  dropdown once and copy the exact name.
- Set the language in the same flow as the voice, and set the
  [conversational analytics](https://docs.aws.amazon.com/connect/latest/adminguide/analyze-conversations.html)
  language to match on the same branch.
- Order matters: placing an agentic voice before a classic Polly prompt or Get customer input
  block broke that block (field-tested). Use agentic voice only right before the Agentic CX block.

### Data Table, evaluate values

Documented from the console: [Data Table block](https://docs.aws.amazon.com/connect/latest/adminguide/data-table-block.html).
The JSON (field-tested):

```json
{"Identifier": "read", "Type": "EvaluateDataTableValues",
 "Parameters": {
   "DataTableId": "<data table ARN>",
   "Queries": [{
     "QueryName": "Status",
     "PrimaryValues": [{"AttributeName": "area", "Value": "General"}],
     "Attributes": ["switch_on", "message"]}]},
 "Transitions": {"NextAction": "next", "Errors": [{"NextAction": "fallback", "ErrorType": "NoMatchingError"}]}}
```

- Results: `$.DataTables.<QueryName>.<attribute>`. BOOLEAN columns come back as the strings
  `"true"` and `"false"`.
- `QueryName` must be unique in the flow. A later Data Table block clears earlier results.
- Flows read the table on every contact, so a change saved by a business user applies to the
  next contact. Pattern: one-row table plus a workspace page with the Data Table component lets a
  supervisor switch a message or a closure on and off without editing the flow
  (see [connect-views-and-guides.md](connect-views-and-guides.md#data-table-component)).
- CLI (recent AWS CLI v2): `create-data-table`, `create-data-table-attribute`,
  `batch-create-data-table-value`, `batch-update-data-table-value` (needs `"LockVersion": {}`),
  `evaluate-data-table-values`, `list-data-table-values`.
- CloudFormation: `AWS::Connect::DataTable` (needs `Status: PUBLISHED`, `ValueLockLevel`,
  `TimeZone`), `AWS::Connect::DataTableAttribute`, `AWS::Connect::DataTableRecord`. Chain the
  attributes with `DependsOn`: each one bumps the table's lock version.

### Open a step-by-step guide for the agent

```json
{"Type": "UpdateContactEventHooks",
 "Parameters": {"EventHooks": {"DefaultAgentUI": "<guide flow ARN>"}}}
```

Place it before the transfer to queue. The guide flow starts when the contact is offered to an
agent (documented: [step-by-step guides](https://docs.aws.amazon.com/connect/latest/adminguide/step-by-step-guided-experiences.html)).
Details in [connect-views-and-guides.md](connect-views-and-guides.md).

### Transfer to an external number

`TransferParticipantToThirdParty` accepts only `NoMatchingError` in `Errors` (`CallFailed` and
`ConnectionTimeLimitExceeded` were rejected, field-tested). To chain several numbers, go from
one transfer to the next through `NoMatchingError`, then to a queue.

## Connect AI agents in a flow

- A Get customer input block that hands the conversation to a Connect AI agent needs a bot.
  Keep that bot as an empty shell with only the built-in `AMAZON.QInConnectIntent`, and put the
  conversation logic in the AI agent and its prompt (field-tested; see the
  [AI agents documentation](https://docs.aws.amazon.com/connect/latest/adminguide/ai-agent-initial-setup.html)).
- The Connect assistant block must pin the self-service agent version, or the session runs the
  assistant's default agent (field-tested symptom: the bot answered with the wrong AI agent).
- Export a console-built flow to copy the exact block metadata (see "Console-ready metadata").

## Generators

Keep one generator per flow, and template only what changes between environments (ARNs,
IDs). A Python generator printing JSON with `${placeholder}` values works well with Terraform
`templatefile()`. See [../examples/guide/build_guide_flow.py](../examples/guide/build_guide_flow.py).
