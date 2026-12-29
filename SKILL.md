---
name: amazon-connect-flows
description: "Build, wire, test and debug Amazon Connect Customer contact flows and agentic CX designer (ACXD) applications through their APIs: flow language JSON, flow modules with typed inputs and outputs, data tables, views and step-by-step guides with buttons backed by a Lambda, CX designer flows with generative journeys, MCP and HTTP tools, knowledge bases, guardrails, multilingual voice, the Agentic CX flow block, and headless chat tests. Use when generating or changing a contact flow or a CX designer flow as code, connecting a CX designer bot to backend tools, building an agent guide with buttons, or debugging a bot that does not call its tools, plays 'unforeseen technical issues', or routes to the wrong branch."
license: Apache-2.0
metadata:
  version: 1.0.0
  last_reviewed: 2026-12-29
  status: "Examples and field notes, not an AWS product. Read DISCLAIMER.md."
---

# Amazon Connect Customer flows and agentic CX designer flows

Field notes for building Amazon Connect Customer contact flows and agentic CX designer
applications **as code**, so they can be generated, reviewed, versioned and tested. Each rule
here cost at least one failed build, call or test to learn.

> **Disclaimer.** These are examples, provided as is, without warranty or support. They are
> not official AWS documentation and not production-ready code. Adapt every pattern to your own
> use case, security and compliance requirements, and test in a non-production environment
> first. You are responsible for what you deploy. Full text: [DISCLAIMER.md](DISCLAIMER.md).

## How to read the notes

Every behavior is labelled:

- **documented**: in the public AWS documentation, with a link.
- **field-tested**: observed working on a deployed resource and checked by evidence (logs read
  by contact or conversation ID), but not in the public documentation. It can change without
  notice. Re-check it when an SDK or API version changes.
- **unverified**: seen once or inferred. Prove it before relying on it.

When a note conflicts with the [documentation](https://docs.aws.amazon.com/connect/), follow the
documentation and tell the user about the conflict.

## Rules before any write

1. **Ask before writing to a live environment.** State what will be created or changed (names,
   counts, which flows) and wait for the user's go. Read-only calls (describe, list, get) are fine.
2. **Back up before you change.** Save the current content of any flow, view, application or
   data request you are about to modify, next to the generator, with a timestamp.
3. **Generate, do not hand-edit.** Write flows and views from a generator script, and keep the
   script in version control. Rebuilding beats patching.
4. **Prefix throwaway resources** (for example `zz-test-`) and delete them when done.
5. **No secrets in files, prompts or chat.** API keys live in an environment variable, AWS
   Secrets Manager, or a local file the owner writes. Log argument names, never values.
6. **No customer data in prompts or examples.** No real IDs, names, phones, emails or seeded
   references. Describe formats only; the backend identifies the caller for each call.
7. **Do not touch a working flow to test a new idea.** Copy it.

## Pick the reference for the task

| Task | Read |
|---|---|
| Write or change a contact flow as JSON; Lambda, Compare, data table, voice and language blocks; validation errors | [references/connect-flow-json.md](references/connect-flow-json.md) |
| Flow modules with typed inputs, outputs and custom branches | [references/connect-flow-modules.md](references/connect-flow-modules.md) |
| Views, the Data Table component, step-by-step guides, guides with buttons backed by a Lambda | [references/connect-views-and-guides.md](references/connect-views-and-guides.md) |
| CX designer API, flow JSON, nodes, generative journeys, exits, languages, knowledge bases, guardrails, build and deploy | [references/acxd-flows.md](references/acxd-flows.md) |
| Backend tools for a CX designer bot: MCP data requests, HTTP data requests, backend design | [references/acxd-tools.md](references/acxd-tools.md) |
| Prompts for CX designer voice and chat bots | [references/acxd-prompts.md](references/acxd-prompts.md) |
| Connect flow to CX designer: the Agentic CX block, context variables, branches, voices | [references/connect-acxd-wiring.md](references/connect-acxd-wiring.md) |
| Testing without a browser, logs, debugging recipes | [references/testing-and-debugging.md](references/testing-and-debugging.md) |

## Default workflow

1. **Read what exists.** List flows, modules, views, data tables, CX designer applications, data
   requests and knowledge bases before designing. Reuse a working piece over writing a new one.
2. **Find the shape.** When a block or component JSON is not documented, export one built in the
   console, or create the smallest throwaway resource through the API with a validating call
   (see [connect-flow-json.md](references/connect-flow-json.md#validate-for-real)), and iterate
   on the error.
3. **Generate.** Write the generator, render the JSON, run the offline cross-checks
   ([scripts/check_guide.py](scripts/check_guide.py) for guides).
4. **Deploy with a backup**, then read the resource back and compare with what you sent. A
   service can accept a request and silently drop fields.
5. **Test headless** with [scripts/connect_chat_test.py](scripts/connect_chat_test.py) and the
   logs (matched by contact or conversation ID, never by timestamp alone).
6. **Hand the rest to a person** with a numbered script: real voice calls, speech recognition,
   agent workspace rendering, anything behind a console session.
7. **Report** what is live (names, IDs), what was tested and how, what was not, and the
   throwaway resources left behind.

## Failure patterns to check first

| Symptom | Likely cause | Reference |
|---|---|---|
| CX designer bot says "unforeseen technical issues" on transfer or goodbye | Escalate or end node with no message, or an `end` node instead of `terminate` | [acxd-flows.md](references/acxd-flows.md#ending-and-escalating) |
| Tool called with `{}`, "data request could not be prepared" | MCP tool entry without `dataRequest.toolName` | [acxd-tools.md](references/acxd-tools.md#mcp-data-requests) |
| Bot reads `<message>` or asterisks aloud | Tags or symbols in the prompt or in tool output | [acxd-prompts.md](references/acxd-prompts.md) |
| Context variable never reaches the bot | Variable placed outside `AgentConfiguration` | [connect-acxd-wiring.md](references/connect-acxd-wiring.md) |
| Finished conversations go to a queue | Normal end leaves the Agentic CX block on the default branch | [connect-acxd-wiring.md](references/connect-acxd-wiring.md#branches) |
| Flow accepted but fails at runtime | Created with status `SAVED`, which skips validation | [connect-flow-json.md](references/connect-flow-json.md#validate-for-real) |
| Guide shows "Chat" on a voice call | The guide runs as its own chat contact | [connect-views-and-guides.md](references/connect-views-and-guides.md#the-guide-is-its-own-contact) |
| View create fails with no message | Error hidden by Cloud Control; real code in AWS CloudTrail | [connect-views-and-guides.md](references/connect-views-and-guides.md#views-as-code) |
| 2FA code refused although the caller read it right | Model reformatted the spoken code, or a resend cancelled the code being read | [acxd-tools.md](references/acxd-tools.md#state-belongs-in-the-backend) |
| Headless chat test never gets a reply | Customer WebSocket not subscribed to `aws/chat` | [testing-and-debugging.md](references/testing-and-debugging.md) |
