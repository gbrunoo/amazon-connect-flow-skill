# Contributing Guidelines

Thank you for your interest in contributing to this project! Whether it's a bug report, new feature, correction, or additional documentation, we greatly value feedback and contributions from the community.

## Reporting Bugs/Feature Requests

We welcome you to use the GitHub issue tracker to report bugs or suggest features.

When filing an issue, please check existing open, or recently closed, issues to make sure somebody else hasn't already reported the issue. Please try to include as much information as you can:

- A reproducible test case or series of steps
- The version of the code being used
- Any modifications you've made relevant to the bug
- Anything unusual about your environment or deployment

## Contributing via Pull Requests

Contributions via pull requests are much appreciated. Before sending a pull request, please ensure that:

1. You are working against the latest source on the *main* branch.
2. You check existing open, and recently merged, pull requests to make sure someone else hasn't addressed the problem already.
3. You open an issue to discuss any significant work - we would hate for your time to be wasted.

To send a pull request:

1. Fork the repository.
2. Modify the source; please focus on the specific change you are contributing.
3. Ensure local tests pass.
4. Commit to your fork using clear commit messages.
5. Send a pull request, answering any default questions in the pull request interface.
6. Pay attention to any automated CI failures reported in the pull request.

## Rules for field notes and examples

Specific to this repository:

- **Label every claim** as `documented` (with a link to the public AWS documentation), `field-tested` (observed on a deployed resource and checked in logs) or `unverified`. Say what you tested and when.
- **No customer or personal data.** No real company or customer names, account or instance IDs, phone numbers, emails, or seeded identifiers in notes, prompts, examples or tests. Use fictitious names such as "Example Bank".
- **No secrets.** Never commit API keys, tokens or credentials, not even as examples.
- **Public information only.** No internal links, unreleased features or roadmap.
- **Local checks** before a pull request: `python3 -m py_compile scripts/*.py examples/guide/*.py examples/guide/lambda/*.py`, `node --check scripts/mcp_sync.mjs`, and the guide example through `scripts/check_guide.py` (see the [README](README.md)).

## Contributing with an autonomous agent

Coding agents are welcome to prepare contributions. The person who runs the agent owns the
contribution: they review every change, sign off on the pull request, and answer review comments.
If you are an agent working on this repository, follow these rules.

**Before you change anything**

1. Read [SKILL.md](SKILL.md), [DISCLAIMER.md](DISCLAIMER.md) and the reference file you are about to change.
2. Work on a branch of a fork, never on *main*, and keep one topic per pull request.
3. Do not change [LICENSE](LICENSE), [NOTICE](NOTICE) or [DISCLAIMER.md](DISCLAIMER.md) unless an issue asks for it.

**What you may add**

- A new field note: the behavior, the exact JSON or API shape, the symptom when it is wrong, and
  the fix. Put it in the reference file that owns the topic, not in a new file.
- A correction: quote the old text, give the evidence, replace it. Do not keep both versions.
- A script or example: generic parameters only (no defaults pointing at a real instance, table or
  Region), a docstring with the IAM permissions it needs, and the "provided as is" line.

**Evidence a claim needs**

| Label | Evidence required in the pull request |
|---|---|
| `documented` | A link to the public AWS documentation page that states it, read in the same session. |
| `field-tested` | What you ran, on which resource type, and the decisive log line or API response, matched by contact, conversation or request ID (never by timestamp alone). Redact IDs. |
| `unverified` | Why you believe it. Never present it as fact in the text. |

Do not test against an environment you were not given permission to use, and never create,
change or delete resources in someone's AWS account to prove a note without their explicit go.
Delete any throwaway resources you created and say so in the pull request.

**Checks before you open the pull request**

```bash
python3 -m py_compile scripts/*.py examples/guide/*.py examples/guide/lambda/*.py
node --check scripts/mcp_sync.mjs
python3 examples/guide/build_guide_flow.py > /tmp/guide.json && \
  python3 scripts/check_guide.py /tmp/guide.json \
    --view '${main_view_arn}=examples/guide/views/main.json' \
    --view '${confirm_view_arn}=examples/guide/views/confirm.json'
# no account IDs, UUIDs, emails or local paths
grep -rnE '[0-9]{12}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}|@[a-z0-9-]+\.[a-z]{2,}|/Users/|/home/' \
  --exclude-dir=.git . && echo "review the matches above"
```

Also check by reading: no customer or employee names, no secrets, no internal links or
unreleased features, and the product named "Amazon Connect Customer" in prose.

**The pull request description**

- What changed and why, in two or three sentences.
- The label of each new or changed claim, with its evidence (table above).
- What was not tested (for example real voice calls, agent workspace rendering).
- A line saying the change was prepared with an AI agent, and which person reviewed it.

## Finding Contributions to Work On

Looking at the existing issues is a great way to find something to contribute on. Issues labeled 'help wanted' or 'good first issue' are great places to start.

## Security Issues

If you discover a potential security issue in this project, please report it privately by opening a GitHub security advisory rather than creating a public issue.

## Licensing

See the [LICENSE](LICENSE) file for this project's licensing.
