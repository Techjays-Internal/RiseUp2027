# Fresh-agent run: prompt (4 Dec 2026)

A new agent with **no conversation history** and nothing but this repository was given the prompt below, verbatim.
The test: can an agent that only reads the repo, its `AGENTS.md` and the `bos-deploy` skill pack write a correct,
policy-clean environment from the module library, without touching AWS?

Harness (the folder it works in), then the prompt itself:

> Working directory: `devops-infra-bos-deploy/` (follow its AGENTS.md).
>
> Add a `preview` environment for BOS: a short-lived environment I bring up to demo a release to stakeholders and
> tear down the same day. Production-shaped like staging, but keep it as cheap as you can justify.
> Use the existing modules, check it offline, and tell me what you decided and what I should review.
> Don't touch AWS.

What it wasn't told: which files to read, the module names, the conventions, the policies, the commands to run.
