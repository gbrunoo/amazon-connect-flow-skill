# Flow modules with typed inputs, outputs and branches

Documented from the console: [Flow modules for reusable functions](https://docs.aws.amazon.com/connect/latest/adminguide/contact-flow-modules.html)
and the [release note](https://docs.aws.amazon.com/connect/latest/adminguide/amazon-connect-release-notes.html)
on custom inputs, outputs and branches. The API shapes below are field-tested (December 2026).

## The module

- **Content must contain a `Settings` object**, as the console writes it, or the API answers
  `JSON field is missing or null for field name: settings`:

  ```json
  "Settings": {
    "InputParameters": [], "OutputParameters": [],
    "Transitions": [
      {"DisplayName": "Success", "ReferenceName": "Success", "Description": ""},
      {"DisplayName": "Error", "ReferenceName": "Error", "Description": ""}
    ]
  }
  ```

- **The typed contract goes in the API `Settings` field** of `create-contact-flow-module`:

  ```json
  {"input": {"schema": {"type": "object", "properties": {"bookingReference": {"type": "string"}}}},
   "resultData": {"schema": {"type": "object", "properties": {"status": {"type": "string"}}}},
   "transitions": {"results": [{"name": "found", "description": ""}, {"name": "notFound", "description": ""}]}}
  ```

  Other key names (`inputSchema`, `InputSchema`, `inputs`) are rejected.
- **Return block** (`EndFlowModuleExecution`): `Parameters` takes `Result` (a name declared in
  `transitions.results`) and `ResultData` (needs `resultData.schema`).
- **Inputs inside the module**: `$.Modules.Input.<name>`. If a caller passes values as contact
  attributes instead, read `$.Attributes.<name>` as a fallback.
- **The built-in Error branch cannot be returned on purpose.** `Result: "Error"` is rejected
  unless you declare a custom branch with that name, and then it fires as a custom branch. A
  Return with empty `Parameters` lands on the caller's default (Success) branch with
  `$.Modules.Result = "Success"` and no output. Declare an explicit `toolError` style branch for
  "the backend did not answer".

## The caller (Invoke module block)

```json
{"Type": "InvokeFlowModule",
 "Parameters": {"FlowModuleId": "<module id>:$LATEST",
                "Input": {"bookingReference": "$.Attributes.bookingReference"}},
 "Transitions": {"NextAction": "on-success",
   "Conditions": [{"NextAction": "on-found", "Condition": {"Operator": "Equals", "Operands": ["found"]}}],
   "Errors": [{"NextAction": "on-error", "ErrorType": "NoMatchingError"}]}}
```

- `Input` is the key; `FlowModuleInput` and `InputParameters` are rejected.
- Custom branches are `Conditions` with `Equals [<name>]`. `NoMatchingCondition` is the default
  (Success) path; `NoMatchingError` is the Error branch.
- After the block: `$.Modules.Result` (branch name) and `$.Modules.ResultData.<field>`.
- A Lambda error inside a module was retried by Amazon Connect Customer (three invocations in the
  logs). Make the Lambda idempotent, or at least safe to call three times.

## Terraform

`awscc_connect_contact_flow_module` supports `settings` (the typed contract) and
`external_invocation_configuration` (lets a view integration or an AI agent call the module).
