#!/usr/bin/env python3
"""Generate an example step-by-step guide flow with one action button.

Example code, provided as is (see DISCLAIMER.md). Adapt it to your own views and backend.

    python3 build_guide_flow.py > guide-flow.json.tpl

The ${...} placeholders are filled by Terraform templatefile() or by your deploy script:
the adapter Lambda ARN and the two view ARNs.

Loop: load (Lambda op=context) -> main view -> button branch -> confirm view
-> action Lambda -> save the result message as guideNotice -> load again, so the main
view always shows fresh data and the outcome of the last action.
"""
import json

LAMBDA = "${guide_lambda_arn}"
VIEW = {"main": "${main_view_arn}", "confirm": "${confirm_view_arn}"}
X = "$.External."
SHOW_ERRORS = ("NoMatchingCondition", "NoMatchingError", "TimeLimitExceeded")

actions = []


def add(identifier, type_, parameters, transitions):
    actions.append({"Identifier": identifier, "Type": type_, "Parameters": parameters, "Transitions": transitions})


def invoke(identifier, attributes, next_action, error_action):
    add(identifier, "InvokeLambdaFunction", {
        "LambdaFunctionARN": LAMBDA,
        "InvocationTimeLimitSeconds": "8",
        "LambdaInvocationAttributes": attributes,
        "ResponseValidation": {"ResponseType": "STRING_MAP"},
    }, {"NextAction": next_action, "Errors": [{"NextAction": error_action, "ErrorType": "NoMatchingError"}]})


def set_attributes(identifier, attributes, next_action):
    add(identifier, "UpdateContactAttributes", {"Attributes": attributes, "TargetContact": "Current"},
        {"NextAction": next_action, "Errors": [{"NextAction": next_action, "ErrorType": "NoMatchingError"}]})


def show(identifier, view, view_data, branches, default, on_error="end"):
    add(identifier, "ShowView", {
        "ViewResource": {"Id": f"{VIEW[view]}:$LATEST"},
        "InvocationTimeLimitSeconds": "3600",
        "ViewData": view_data,
    }, {
        "NextAction": default,
        "Conditions": [{"NextAction": target, "Condition": {"Operator": "Equals", "Operands": [name]}}
                       for name, target in branches],
        "Errors": [{"NextAction": default if error == "NoMatchingCondition" else on_error, "ErrorType": error}
                   for error in SHOW_ERRORS],
    })


add("logging", "UpdateFlowLoggingBehavior", {"FlowLoggingBehavior": "Enabled"}, {"NextAction": "init"})
set_attributes("init", {"guideNotice": "-"}, "load")
invoke("load", {"op": "context", "notice": "$.Attributes.guideNotice"}, "clear-notice", "clear-notice")
set_attributes("clear-notice", {"guideNotice": "-"}, "main")

show("main", "main", {
    "Notice": {"Content": X + "notice"},
    "CustomerBar": {"Attributes": [{"Value": X + k} for k in ("customerName", "channel", "cardStatus")]},
}, [("FreezeCard", "set-freeze"), ("Refresh", "load")], default="load")

set_attributes("set-freeze", {
    "guideAction": "freeze_card",
    "guideTitle": "Freeze card",
    "guideText": "New card payments stop immediately. Confirm with the customer before you continue.",
}, "confirm")

show("confirm", "confirm", {
    "ConfirmTitle": {"Content": "$.Attributes.guideTitle"},
    "ConfirmText": {"Content": "$.Attributes.guideText"},
}, [("Confirm", "do-action"), ("Cancel", "load")], default="load", on_error="load")

invoke("do-action", {
    "op": "action",
    "action": "$.Attributes.guideAction",
    "reason": "$.Views.ViewResultData.reason",
}, "save-notice", "save-error")

set_attributes("save-notice", {"guideNotice": X + "message"}, "load")
set_attributes("save-error", {"guideNotice": "The service did not answer. Try again."}, "load")
add("end", "DisconnectParticipant", {}, {})

positions = {a["Identifier"]: {"position": {"x": 160 + 260 * (i % 6), "y": 60 + 220 * (i // 6)}}
             for i, a in enumerate(actions)}
print(json.dumps({
    "Version": "2019-10-30",
    "StartAction": "logging",
    "Metadata": {"entryPointPosition": {"x": 40, "y": 40}, "ActionMetadata": positions},
    "Actions": actions,
}, ensure_ascii=False, indent=2))
