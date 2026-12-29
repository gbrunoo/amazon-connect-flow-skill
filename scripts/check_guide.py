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


def walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def view_facts(view):
    ids = {n["_id"] for n in walk(view) if "_id" in n}
    actions = {n["Action"] for n in walk(view) if isinstance(n.get("Action"), str)}
    bindings = {m.group(1) for s in strings(view) for m in [re.match(r"^\$\.([A-Za-z0-9_]+)\.", s)] if m}
    return ids, actions, bindings


def main():
    p = argparse.ArgumentParser(description="Cross-check a guide flow and its views.")
    p.add_argument("flow")
    p.add_argument("--view", action="append", default=[], help="<reference used in the flow>=<view file>")
    a = p.parse_args()

    flow = json.load(open(a.flow))
    views = {}
    for spec in a.view:
        ref, path = spec.split("=", 1)
        views[ref] = view_facts(json.load(open(path)))

    problems = []
    names = {x["Identifier"] for x in flow["Actions"]}
    if flow.get("StartAction") not in names:
        problems.append(f"StartAction {flow.get('StartAction')!r} does not exist")

    for act in flow["Actions"]:
        ident, tr = act["Identifier"], act.get("Transitions", {})
        targets = [tr.get("NextAction")] + [c["NextAction"] for c in tr.get("Conditions", [])] \
            + [e["NextAction"] for e in tr.get("Errors", [])]
        for t in targets:
            if t and t not in names:
                problems.append(f"{ident}: transition to missing action {t!r}")

        if act["Type"] != "ShowView":
            continue
        ref = act["Parameters"]["ViewResource"]["Id"].rsplit(":", 1)[0]
        if ref not in views:
            problems.append(f"{ident}: view {ref!r} not given with --view, skipped")
            continue
        ids, actions, bindings = views[ref]
        branches = {c["Condition"]["Operands"][0] for c in tr.get("Conditions", [])}
        view_data = act["Parameters"].get("ViewData", {})
        for x in sorted(actions - branches):
            problems.append(f"{ident}: button action {x!r} has no branch")
        for x in sorted(branches - actions):
            problems.append(f"{ident}: branch {x!r} matches no button in the view")
        for x in sorted(set(view_data) - ids):
            problems.append(f"{ident}: ViewData key {x!r} is not a component _id")
        for x in sorted(bindings - set(view_data)):
            problems.append(f"{ident}: binding $.{x}. has no ViewData entry")

    if problems:
        print("FAIL\n  - " + "\n  - ".join(problems))
        sys.exit(1)
    print(f"PASS: {len(flow['Actions'])} actions, {len(views)} views checked")


if __name__ == "__main__":
    main()
