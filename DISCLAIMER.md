# Disclaimer

Read this before you use anything in this repository.

## What this is

This repository is a set of **examples and field notes**. It shows patterns that worked for its
authors when building Amazon Connect Customer contact flows and agentic CX designer applications
for demonstrations and proofs of concept. It is shared to help you learn and get started faster.

## What this is not

- **Not an AWS product or service.** It is not part of Amazon Connect Customer, it is not covered
  by AWS Support, and it carries no service level agreement.
- **Not official documentation.** The [Amazon Connect Customer documentation](https://docs.aws.amazon.com/connect/)
  is the only authoritative source. Where these notes and the documentation disagree, the
  documentation wins.
- **Not production-ready code.** The scripts and samples were written for demos. They have not
  been through a security review, a load test or an operational readiness review for your
  environment.
- **Not a commitment.** Several notes describe behavior that is not documented (marked
  `field-tested` in the files). Undocumented behavior can change or stop working at any time
  without notice. Nothing here describes future features or roadmap.

## Your responsibility

By using this content you accept that:

1. **You adapt it to your use case.** Every contact center is different: channels, languages,
   regulations, data, security posture and customer experience goals. Treat each pattern as a
   starting point, and review, change and test it for your own requirements.
2. **You test before production.** Validate every flow, prompt, tool and script in a
   non-production environment first, including failure paths, real voice calls and the channels
   you plan to use.
3. **You own security and compliance.** You are responsible for access control, secrets
   management, data protection (including personal data and payment data), logging, retention,
   and compliance with the laws and industry rules that apply to you. Review AI-generated output
   and guardrails for your own risk tolerance.
4. **You own the costs.** Running the examples creates AWS resources that may be billed to your
   account (for example Amazon Connect Customer usage, AWS Lambda, Amazon DynamoDB, Amazon
   Bedrock AgentCore, Amazon CloudWatch). Delete test resources when you are done.
5. **You check the current documentation.** Service behavior, quotas, model availability, API
   fields and console screens change over time.

## No warranty, no liability

This content is provided "as is", without warranty of any kind, express or implied, including
but not limited to warranties of merchantability, fitness for a particular purpose and
non-infringement. In no event shall the authors, contributors or their employers be liable for
any claim, damages or other liability, whether in an action of contract, tort or otherwise,
arising from, out of or in connection with this content or its use. See [LICENSE](LICENSE).

## Names and data

Company, customer and product names in the examples (for example "Example Bank") are fictitious.
Never put real customer data (names, phone numbers, emails, account or order IDs) in prompts,
seed data or test scripts. Identify each caller from a backend lookup for that call.
