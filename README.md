# Amazon Connect Customer flows: an agent skill

An agent skill for coding assistants (Kiro, Claude Code, or any agent that reads `SKILL.md`
files). It teaches the agent how to build, wire, test and debug **Amazon Connect Customer contact
flows** and **agentic CX designer applications** as code, with the field notes that are missing
from the console-oriented documentation.

> **Examples only, no warranty, no support.** This is not an AWS product and not official
> documentation. Adapt every pattern to your own use case, review it for security and
> compliance, and test it in a non-production environment first. You are responsible for what
> you deploy and for its costs. Read [DISCLAIMER.md](DISCLAIMER.md) before use.

## What it covers

| Area | File |
|---|---|
| Contact flow JSON, validation, Lambda, Compare, data tables, voice and language blocks | [references/connect-flow-json.md](references/connect-flow-json.md) |
| Flow modules with typed inputs, outputs and branches | [references/connect-flow-modules.md](references/connect-flow-modules.md) |
| Views, workspace pages, step-by-step guides with buttons backed by a Lambda | [references/connect-views-and-guides.md](references/connect-views-and-guides.md) |
| Agentic CX designer flows: API, nodes, generative journeys, exits, languages, knowledge bases, guardrails, deploy | [references/acxd-flows.md](references/acxd-flows.md) |
| Backend tools for a CX designer bot (MCP and HTTP data requests) | [references/acxd-tools.md](references/acxd-tools.md) |
| Prompt rules for voice and chat bots | [references/acxd-prompts.md](references/acxd-prompts.md) |
| Agentic CX block, context variables, branches | [references/connect-acxd-wiring.md](references/connect-acxd-wiring.md) |
| Headless tests, logs, debugging | [references/testing-and-debugging.md](references/testing-and-debugging.md) |

Scripts:

- [scripts/connect_chat_test.py](scripts/connect_chat_test.py): headless chat test of a contact flow
  with reply, attribute and queue checks (Python, run with `uv run`).
- [scripts/mcp_sync.mjs](scripts/mcp_sync.mjs): syncs an MCP server's tool list into the shape a
  CX designer MCP data request expects (Node.js 18 or later).
- [scripts/check_guide.py](scripts/check_guide.py): offline cross-check of a guide flow against its
  views (buttons, branches, ViewData).

Example: [examples/guide/](examples/guide/), a one-button step-by-step guide (views, flow
generator, adapter Lambda).

## How claims are labelled

- **documented**: in the public AWS documentation, linked.
- **field-tested**: observed on deployed resources and checked in logs, not in the public
  documentation. It may change without notice.
- **unverified**: seen once or inferred.

The notes were last reviewed on 2026-12-29. The CX designer SDK and API change quickly: re-check
field-tested behavior after any upgrade.

## Install

Copy or clone the folder into your agent's skills directory, keeping the folder name:

```bash
# Kiro
git clone <this repository> ~/.kiro/skills/amazon-connect-flows
# Claude Code
git clone <this repository> ~/.claude/skills/amazon-connect-flows
```

Then ask your agent, for example: "Build a contact flow that looks up the caller with a Lambda
and hands the call to my CX designer application", or "My CX designer bot calls its MCP tool with
empty arguments, find out why."

## Prerequisites

- An Amazon Connect Customer instance you are allowed to change, and AWS credentials with the
  permissions each script lists.
- For CX designer work: a workspace, an API token created in the CX designer console, and the
  [agentic CX designer SDK](https://github.com/amazon-connect/agentic-cx-designer-sdk) or plain
  HTTPS calls.
- Python 3.10 or later with [uv](https://docs.astral.sh/uv/), and Node.js 18 or later.

## Safety defaults built into the skill

The skill tells the agent to ask before any write to a live environment, back up every resource
before changing it, generate JSON from scripts instead of hand-editing, keep secrets out of files
and chat, and never put customer data in prompts or examples.

## Known limitations

- **Undocumented behavior can change.** Notes labelled `field-tested` or `unverified` (for example
  the `dataRequest.toolName` field for MCP tools, the SDK schema patch, the Live Sync node not
  running data requests) are not in the AWS documentation and can stop working without notice.
  See [references/acxd-tools.md](references/acxd-tools.md) and [references/acxd-flows.md](references/acxd-flows.md).
- **Versions.** The CX designer notes were tested with `amazon-connect-acxd-sdk` 0.1 to 0.5 between
  October and December 2026. Newer SDK versions may model fields differently; re-check before relying on them.
- **What cannot be tested headlessly.** Real voice calls (speech recognition, pronunciation,
  barge-in, DTMF), agent workspace rendering of views and guides, and console-only settings need a
  person. See [references/testing-and-debugging.md](references/testing-and-debugging.md#what-a-person-must-test).
- **Scripts are test helpers, not production tools.** `connect_chat_test.py` starts real chat
  contacts in the instance you point it at; `@code` turns assume codes are stored in DynamoDB keyed
  by customer ID. `check_guide.py` checks structure only, not whether Connect accepts a view.
- **The example guide is minimal.** One button, an in-memory fake backend, no authorization, no
  infrastructure as code, no tests against a real instance.
- **Not covered.** Lex bot design, Connect AI agent (self-service) prompt authoring, pricing,
  quotas and Region availability: check the AWS documentation.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
