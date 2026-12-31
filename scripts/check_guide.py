#!/usr/bin/env python3
"""Offline cross-check of a step-by-step guide flow against its views.

Example code, provided as is (see DISCLAIMER.md). Nothing is sent to AWS.

    python3 scripts/check_guide.py flow.json \\
        --view '${main_view_arn}=views/main.json' \\
        --view '${confirm_view_arn}=views/confirm.json'

Each --view maps the view reference used in the flow's ShowView blocks (an ARN or a
template placeholder) to the view template file. Checks:

1. Every transition points to an action that exists.
2. Every button Action in a view has a Condition branch in each ShowView that shows it.
3. Every ShowView branch matches a button Action of its view (no dead branches).
4. Every ViewData key is the _id of a component in the view.
5. Every "$.<Name>." binding in the view has a ViewData entry for <Name> in each ShowView.

Exits 1 when a check fails.
"""
import argparse
import json
import re
import sys

BINDING = re.compile(r"^\$\.([A-Za-z0-9_]+)\.")


def walk(node):
    """Yield every dict in a nested JSON structure."""
    if isinstance(node, dict):
        yield node
        for child in node.values():
            yield from walk(child)
    elif isinstance(node, list):
        for child in node:
            yield from walk(child)


def strings(node):
    """Yield every string value in a nested JSON structure."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for child in node.values():
            yield from strings(child)
    elif isinstance(node, list):
        for child in node:
            yield from strings(child)


def view_facts(view):
    """Return (component ids, button actions, binding roots) of a view template."""
    component_ids = {component["_id"] for component in walk(view) if "_id" in component}
    button_actions = {component["Action"] for component in walk(view) if isinstance(component.get("Action"), str)}
    binding_roots = set()
    for text in strings(view):
        match = BINDING.match(text)
        if match:
            binding_roots.add(match.group(1))
    return component_ids, button_actions, binding_roots


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def transition_targets(transitions):
    targets = [transitions.get("NextAction")]
    targets += [condition["NextAction"] for condition in transitions.get("Conditions", [])]
    targets += [error["NextAction"] for error in transitions.get("Errors", [])]
    return [target for target in targets if target]


def main():
    parser = argparse.ArgumentParser(description="Cross-check a guide flow and its views.")
    parser.add_argument("flow")
    parser.add_argument("--view", action="append", default=[], help="<reference used in the flow>=<view file>")
    args = parser.parse_args()

    flow = load_json(args.flow)
    views = {}
    for view_spec in args.view:
        view_ref, view_path = view_spec.split("=", 1)
        views[view_ref] = view_facts(load_json(view_path))

    problems = []
    action_names = {action["Identifier"] for action in flow["Actions"]}
    if flow.get("StartAction") not in action_names:
        problems.append(f"StartAction {flow.get('StartAction')!r} does not exist")

    for action in flow["Actions"]:
        identifier = action["Identifier"]
        transitions = action.get("Transitions", {})
        for target in transition_targets(transitions):
            if target not in action_names:
                problems.append(f"{identifier}: transition to missing action {target!r}")

        if action["Type"] != "ShowView":
            continue
        view_ref = action["Parameters"]["ViewResource"]["Id"].rsplit(":", 1)[0]
        if view_ref not in views:
            problems.append(f"{identifier}: view {view_ref!r} not given with --view, skipped")
            continue
        component_ids, button_actions, binding_roots = views[view_ref]
        branches = {condition["Condition"]["Operands"][0] for condition in transitions.get("Conditions", [])}
        view_data = action["Parameters"].get("ViewData", {})
        for button in sorted(button_actions - branches):
            problems.append(f"{identifier}: button action {button!r} has no branch")
        for branch in sorted(branches - button_actions):
            problems.append(f"{identifier}: branch {branch!r} matches no button in the view")
        for key in sorted(set(view_data) - component_ids):
            problems.append(f"{identifier}: ViewData key {key!r} is not a component _id")
        for root in sorted(binding_roots - set(view_data)):
            problems.append(f"{identifier}: binding $.{root}. has no ViewData entry")

    if problems:
        print("FAIL\n  - " + "\n  - ".join(problems))
        sys.exit(1)
    print(f"PASS: {len(flow['Actions'])} actions, {len(views)} views checked")


if __name__ == "__main__":
    main()
