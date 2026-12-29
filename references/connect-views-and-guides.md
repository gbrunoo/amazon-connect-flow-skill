# Views, workspace pages and step-by-step guides

Documented: [step-by-step guides](https://docs.aws.amazon.com/connect/latest/adminguide/step-by-step-guided-experiences.html),
[Show view block](https://docs.aws.amazon.com/connect/latest/adminguide/show-view-block.html),
[guides in chat](https://docs.aws.amazon.com/connect/latest/adminguide/step-by-step-guides-chat.html),
and the AWS blog [best practices for step-by-step guides](https://aws.amazon.com/blogs/contact-center/best-practices-for-amazon-connect-step-by-step-guides/).

## Views as code

- Create with `aws connect create-view --status PUBLISHED --content '{"Template": "<view JSON as a string>", "Actions": ["Confirm", "Cancel"]}'`.
- **Start from a view that already works.** Copy component shapes from a view exported from your
  instance, or from the examples on the **Flows > Views** tab, as the blog above recommends.
- **Use real booleans** where the console does: `"dismissible": false`, `"HideBorder": true`.
  The strings `"false"` and `"true"` got a view refused (field-tested).
- **Icons:** use icon names you have already seen render on your instance. A view with several
  new icon names was refused with no message, and passed once they were swapped for known ones
  (`lock-private`, `unlocked`, `status-positive`, `status-negative`, `status-in-progress`,
  `settings`, `file-open`, `user-profile`, `contact`, `close`). The exact name that was refused
  was not isolated.
- **Errors are hidden by Cloud Control.** Through `awscc_connect_view` (Terraform AWSCC) or
  CloudFormation, a refused view shows `InternalFailure`. The real error code is in AWS CloudTrail:

  ```bash
  aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=CreateView \
    --max-results 5 --query 'Events[].CloudTrailEvent'
  ```

  It was `InvalidParameterException` with no message, so bisect: remove half of the components,
  try again.
- In CloudFormation, `AWS::Connect::View` takes `Template` as an object, not a JSON string.
  Workspace pages point at an `AWS::Connect::ViewVersion`. The version resource is not recreated
  when the template changes: add a new version resource when you edit the view.

## Workspace pages

- **Tag the view `Purpose = Workspace`** when it is a workspace page. The console sets this when you
  pick "Workspace Page". API and CloudFormation views have no tag and are treated as guide views,
  and some components (Data Table) fail on the page with "Can't complete the request"
  (field-tested). No API field exposes the purpose: the tag is the marker.
- `AWS::Connect::Workspace` supports `Pages` and `Associations` (user or routing profile ARNs).

### Data Table component

```json
{"_id": "DataTable_1", "Type": "DataTable", "Content": [],
 "Props": {
   "DataTable": "<data table ID, not the ARN>",
   "Mode": "ReadAndWrite",
   "Display": "Form",
   "PrimaryValues": [[{"AttributeName": "area", "Value": "General"}]],
   "Attributes": [{"Name": "switch_on", "AttributeId": "<attribute id>"}]}}
```

- `Mode`: `Read`, `Write`, `ReadAndWrite`. `Display`: `Table`, `Form`, `TableAndForm`.
- **Use the table ID.** The ARN passes validation and then fails at runtime. In CloudFormation:
  `!Select [3, !Split ["/", !GetAtt Table.Arn]]`.
- A form save once left a text column empty. Put `Validation.MinLength: 1` on text columns that
  the flow plays to customers.
- A button on a workspace page does not run anything: there is no flow behind a page. View
  buttons only become branches of the flow that runs the Show view block. View integrations can
  call a flow module to read or poll data.

## Step-by-step guides on agent transfer

1. In the inbound flow, before the transfer, set `UpdateContactEventHooks` with
   `{"EventHooks": {"DefaultAgentUI": "<guide flow ARN>"}}`.
2. The guide flow (type `CONTACT_FLOW`) shows views with `ShowView`:

   ```json
   {"Identifier": "main", "Type": "ShowView",
    "Parameters": {"ViewResource": {"Id": "<view ARN>:$LATEST"},
                   "InvocationTimeLimitSeconds": "3600",
                   "ViewData": {"Notice": {"Content": "$.External.notice"}}},
    "Transitions": {"NextAction": "load",
      "Conditions": [{"NextAction": "confirm", "Condition": {"Operator": "Equals", "Operands": ["FreezeCard"]}}],
      "Errors": [{"NextAction": "load", "ErrorType": "NoMatchingCondition"},
                 {"NextAction": "end", "ErrorType": "NoMatchingError"},
                 {"NextAction": "end", "ErrorType": "TimeLimitExceeded"}]}}
   ```

3. End every exit with a Disconnect, including the timeout.

### The guide is its own contact

When a guide runs, Amazon Connect Customer creates a separate chat contact for it (documented on
the step-by-step guides page). In practice (field-tested):

- Its segment attribute `connect:WorkloadType` is `connect:Guide`, and its `RelatedContactId` is
  the customer's call or chat.
- In a Lambda called by the guide, `Details.ContactData.ContactId` is the **guide contact**, and
  its channel is CHAT even during a phone call. Resolve the customer contact first: read the
  related contact ID from the event, and fall back to `connect:DescribeContact` on the guide
  contact (IAM: `connect:DescribeContact` on `<instance ARN>/contact/*`).
- Symptom if you miss it: the guide says "Channel: Chat" on a voice call, and channel-based rules
  (such as "escalate chat to voice") are applied to the wrong channel.

## Guides with buttons backed by a Lambda

Pattern for rebuilding the buttons of a custom agent app (freeze a card, approve an order, send
and verify a code, escalate) as a native guide. Field-tested on chat and voice.

```
inbound flow --DefaultAgentUI--> guide flow
guide flow: load (Lambda op=context) -> main view -> button branch
  -> confirm view or choice view -> Lambda op=action -> save notice -> back to load
adapter Lambda -> the backend your custom app already uses
```

- **Reuse the backend, add a thin adapter.** The adapter turns the backend's JSON into the flat
  string map a flow can read, and turns flow parameters into backend calls. The custom app and
  the guide then give the same results.
- **One main view plus small views**: confirm (title, text, optional reason, Confirm or Cancel),
  a choice list, a code entry.
- **Loop, do not chain.** After each action, save the result message in a contact attribute and go
  back to `load`. The main view reloads fresh data and shows the outcome in its Alert. Save the
  message before the next Lambda call, because `$.External` is overwritten.
- **Every button `Action` must be declared** in the view's `Actions` list **and** have a branch in
  the Show view block. Check it offline with [../scripts/check_guide.py](../scripts/check_guide.py).
- **ViewData is keyed by component `_id`.** List and key-value bindings use indexed paths, for
  example `$.CardDetails.Items[0].Value`. Give unused list slots `Id: "none"` so the List still renders.
- **View outputs** (field-tested): a TextArea with `Name: "reason"` arrives as
  `$.Views.ViewResultData.reason`; a List selection as `$.Views.ViewResultData.Id`.
- **HTML tables:** `TemplateStringComponent` renders an HTML string passed in ViewData
  (`{"TemplateString": "$.External.tableHtml"}`). Escape every data value in the Lambda.
- **Lambda rules for guides:** `STRING_MAP`, every value a string, timeout 8 seconds, never raise.
  Refuse unknown actions before any backend call. Use a default reason when the typed one is
  empty or too short.
- **Error and timeout branches** of Show view go back to `load` or end the guide.
- **Limits:** a view does not refresh by itself; it updates when the agent clicks (or after a
  polling integration through a flow module). Hide or disable buttons by state is not done here:
  the backend refuses with a message instead.

Example files: [../examples/guide/](../examples/guide/).

### Build order

1. List the buttons of the existing app and the backend operations they call.
2. Write the adapter (`op=context|action|...`) with offline tests and a fake backend.
3. Write the views by copying shapes from a working view; run the cross-check.
4. Generate the guide flow from a script.
5. Deploy (Terraform or API), then point the inbound flow's `DefaultAgentUI` at the guide, with a
   backup of the inbound flow.
6. Invoke the adapter once with a dummy contact ID: expect 200 and a "no customer linked" notice.
7. A person tests in the agent workspace on **chat and voice** with a numbered script, while you
   read the Lambda logs.
