RiseUp 2027, DevOps — 3-Week Playbook
2 Dec 2026 · Lead: Vinayak Ashwin
Focus areas: open model training · vertical training (for example healthcare) · single-click deployment (Terraform for BOS). Each week you study how mature open-source projects solve an ops problem, then build that capability into BOS. The weeks stack up: the Week 1 BOS environment hosts the Week 2 model, and the Week 3 agent operates both.
Weekly rhythm


The three weeks at a glance


Together, the three weeks should leave the BOS team with an ops kit they can keep using. Week 3 ends with a handover note that says what is ready to adopt and what isn't.
The BOS repo
You get bos-v1.5 as a zip. It is the BOS team's run recipe: the Docker Compose stack, the deploy and ops scripts, the policy pack and the handoff. It is internal TechJays material: use it inside the bootcamp, and don't post it anywhere public.
Read BOOTCAMP.md in the zip first. The repo was written for the team that runs BOS in production, so BOOTCAMP.md says what applies to you and what doesn't.
docker-compose.yml (local) and docker-compose.server.yml (server) are the spec your Terraform has to meet: services, health checks, migrations, volumes, secrets and what is exposed.
docs/DEV-SERVER.md and deploy/aws/ show how BOS is hosted today: one hand-built EC2 host per environment, secrets in Parameter Store, GitHub signing in to AWS without stored keys, snapshots and alarms. None of it is in Terraform yet.
The AWS docs describe the production account for reference only. Work only in your own sandbox account, never in the BOS account or with the bos AWS profile.
The services' source code (SalesOps, the Brain, Memory, Mission Control) lives in four other repos and is not in the zip. Ask the lead how to get images if you want to run BOS in your sandbox.
Project expectations
There is no required folder layout; any tooling, cloud, CI system or structure works. The evaluator reads each repo to find its way around, so the README has to make that easy.
README.md covers what the project does, prerequisites, how to create and tear down an environment, and how to run the checks. From Week 2 it also covers serving and the fine-tuning pipeline, and from Week 3 how to run the agent.
A decision log (for example DECISIONS.md) records dated choices and the reasons for them.
A weekly write-up (for example WRITEUP.md) with five headings: what I tried, what worked, what I'd reuse, what I'd warn others about, what I'll demo.
A learning log (for example LEARNINGS.md): the public repos and files you studied, what you took into BOS, what you changed and why.
Evidence lives in the repo. Plan excerpts, CI and policy output, benchmark results, dashboards and incident transcripts are committed as Markdown, CSV, JSON, logs, PDFs or screenshots. Work that exists only behind a link (a cloud console, a Grafana instance, a Drive folder) can't be checked.
Assume the evaluator has no cloud account and no GPU. It never runs plan or apply and never touches a live system. Anything that needs a cloud account to run must leave its output in the repo, and whatever can run locally should run from a fresh clone.
No secrets or state in git: no credentials, secret values, state files or .terraform/ folders. Keys live in a .env file that is gitignored.
Synthetic or public data, plus the internal BOS repo. No client data, real mail or credentials, in any week.
Ground rules
Any tool or framework is fine (Terraform or OpenTofu, any CI, any serving stack, any agent framework); the choice must be explained in DECISIONS.md.
The AI writes; you own the result. Every plan review, policy result and approval is yours. Rejecting or correcting AI output is part of the work, so write down what you changed and why.
Sandbox accounts only. Nothing is applied to a production account during the bootcamp, and the BOS production account is off limits. Tear down GPUs and environments when you aren't using them, and keep an eye on spend.
Bring blockers to office hours early. Being stuck for half a day is a signal to book a slot.
Evaluation criteria are shared at a high level on purpose. Build for the team that will reuse your asset, not for the grader.
Learn from public repos, build into BOS
Mature open-source projects have already solved many of the ops problems in this bootcamp. Each week, study how one or two of them do it, then build that capability into BOS. The open-source project is not the deliverable: take the pattern, and the code where the licence allows, and make it work for BOS. Record what you studied in your learning log, and keep attribution for anything you copy.


The list is a starting point. Another repo the lead agrees to is fine, as long as you can say what BOS gains from it.
Week 1: Context-aware infrastructure delivery (present Sat 5 Dec)
By Friday, two BOS environments come up and tear down from one entry point each, built from the same modules: a dev environment like today's dev server, and a staging environment shaped like production. If you started on Irona earlier this week, that work still counts as your second environment. An AI agent reads the repo and our Terraform modules to write the infrastructure; you own the plan review, the policy checks and the apply approval. The module design, service layout and policies draw on how mature open-source projects do it. Reusable asset: a Terraform module library plus an agent skill pack.
Monday: frame the problem and set up
Read BOOTCAMP.md, the bos-v1.5 README and section 4 of docs/HANDOFF.md (the architecture)
Map the stack from the two Compose files: services, ports, health checks, migrations, volumes, secrets
Write the README intro: what BOS needs (network, compute, data, secrets), where dev and staging differ (size, secrets, who can sign in), the sandbox account and region, and what "single-click" means
Pick one or two public repos from the list to study this week, and note in your learning log what you want to learn from each
Read how BOS is hosted today (docs/DEV-SERVER.md, deploy/aws/) and list what your Terraform must keep
Set up remote state with locking in the sandbox, and decide how secrets reach Terraform
Install bootcamp-submit and run bootcamp-submit check; fix anything red today
Confirm your agent and sandbox credentials work, with nothing sensitive in the repo
Tuesday: build the module library
Read how Langfuse or Dify package a multi-service app (service split, migrations, secrets, health checks) and note what BOS should copy
Split BOS's infrastructure into small, composable modules (for example network, service, database)
Compare your module interfaces with terraform-aws-modules: typed, described variables, useful outputs, safe defaults (private, encrypted, protected from accidental deletion)
Hard-code no account IDs, regions, ARNs or secrets; pass them in or look them up
Add a short usage note or example per module, and record in DECISIONS.md why you split them this way
Wednesday: write the agent skill pack
Write instructions that point the agent at the modules, the BOS environment and your conventions (naming, tags, backend, secrets)
Spell out what the agent must never do, for example run apply, touch state, or edit modules to make its change fit
Generate the staging environment from the pack with a short prompt; commit the prompt and the result
Check whether the same modules fit both dev and staging. Where they don't, decide whether the module or the environment should change, and log the decision
Thursday: plan review and policy gates
Format and validate every root, locally and in CI
Wire a policy tool (checkov, tfsec, conftest or OPA) into the pipeline as a gate, starting from its built-in checks, and commit its output
Encode at least one of our own rules as a policy, and keep evidence of it catching a bad change
Read every plan before approving it: destroys, replacements, open security groups, public data stores, missing tags
Commit plan excerpts with notes on what the AI got wrong and what you rejected or corrected
Friday: single-click and ship
One entry point (a make target, script or pipeline) for each BOS environment: plan, human approval, then apply exactly what was approved
A matching teardown that goes through the same approval
Document the credentials the pipeline uses and why they are scoped the way they are
Check from a fresh clone that the README works and the checks run without cloud credentials
Update your learning log: what you took from public repos into BOS
Write the week's WRITEUP.md and log the main choices in DECISIONS.md
Commit everything and run bootcamp-submit by 6 PM IST
Week 2: LLMOps, running open models on our own infrastructure (present Sat 12 Dec)
By Friday, an open model runs behind a gateway on the BOS environment from Week 1, a fine-tuned version exists for a public healthcare or finance dataset, and you can say with numbers when self-hosting beats a hosted model for BOS. Reusable asset: a model-serving blueprint with a fine-tuning pipeline and a cost and latency dashboard.
Monday: choose the model, the data and the measure
Show-and-tell: 5 minutes on what you built and one thing the AI got wrong
Review your Week 1 feedback and note the top 3 issues
Pick an open model that fits your GPU budget and a public vertical dataset; record its source and licence
Define the task, with a BOS use in mind where you can, and how you'll measure quality. Set aside a held-out split now, before any training
Pick the hosted model you'll compare against, and the repos you'll study this week
Tuesday: serve behind a gateway
Study how vLLM's production stack and LiteLLM proxy handle serving, routing, keys and rate limits
Define serving (vLLM, TGI, Ollama or similar) as code on the BOS environment, reusing your modules
Put a gateway in front with authentication, rate limiting and health checks
Emit per-request metrics: latency, tokens, errors
Work out how the Brain could call your model. It speaks the Gemini API today (see GOOGLE_GEMINI_BASE_URL and the fake model in docker-compose.yml), so decide between a gateway that speaks that format and a change in the Brain, and log the choice
Document in README.md how to bring serving up and down, how BOS would call it, and how much capacity you planned for
Wednesday: fine-tune
Script the pipeline end to end: download, preprocessing, training config, training, evaluation
Check the data for duplicates, quality problems and overlap between training and held-out sets
Explain your hyperparameter choices in DECISIONS.md and keep the training logs and metrics
Version the model artifact and serve it behind the same gateway
Thursday: measure
Run the base, fine-tuned and hosted models on the same held-out set
Measure latency (p50 and p95) under a stated load, and cost per request with the method written down
Commit the raw results and the script that turns them into your tables
Define the cost and latency dashboard as code, fed by the gateway's metrics, with an alert on latency or spend
Friday: recommend and ship
Write the recommendation for BOS: when to self-host and when to use the hosted model, argued from your numbers
Be honest about the limits of the test (dataset size, load, cold starts) and what would change the answer
Tear down GPU capacity and record what the week cost
Update your learning log, write the week's WRITEUP.md and log the main choices in DECISIONS.md
Commit everything and run bootcamp-submit by 6 PM IST
Week 3: AgenticOps, AI-assisted operations (present Sat 19 Dec)
By Friday, an agent triages alerts on BOS, including the model serving from Week 2. It reads logs, metrics and recent deploys, proposes a root cause and a fix, and can act only through approved runbooks behind a human approval gate. You can show how often it gets the root cause right, and the BOS team knows what they can adopt. Reusable asset: an incident-triage agent plus runbook and guardrail templates.
Monday: build an incident library
Show-and-tell: 5 minutes on your serving stack and the most surprising number you found
Review your Week 2 feedback and note the top 3 issues
Create incident scenarios on BOS with known root causes. Start from what BOS already alerts on (mail not read, Brain events stuck, disk filling, a certificate about to expire) and add your own, such as a bad deploy or a GPU out of memory
Record the logs, metrics and deploy history for each so they can be replayed offline
Include incidents that are hard to call, not only clean ones
Read how HolmesGPT or K8sGPT gathers evidence and limits its actions, and note what you'd copy
Tuesday: build the triage loop
Give the agent read-only tools for BOS's logs, metrics and recent deploys
Have it return root-cause hypotheses that point at specific evidence, with a confidence and what would confirm or rule each one out
Add an offline or dry-run mode that replays recorded incidents, and document it in README.md
Keep a step-by-step trace of every run
Wednesday: runbooks and the approval gate
Turn the fixes into runbooks the agent can call: allow-listed, parameterised actions
Give each runbook preconditions, a dry run and a rollback
Enforce the approval gate in code, not in the prompt
Show with tests what happens when the agent tries something it isn't allowed to
Log every proposal, approval and action
Thursday: guardrails and evaluation
Limit the blast radius: which environments and resources the agent can touch, rate limits, timeouts
Package the runbooks and guardrails as templates someone could reuse for another service
Run the agent across the incident library and report how often it finds the right root cause
Study the failures, change one thing at a time, and keep a before/after table
Friday: ship, hand over and present
Run the full incident library once more and commit the triage reports
Write a handover note for the BOS team: how to run each piece, what is ready to adopt, what isn't, and what it would take to close the gap
Prepare a 10-minute final demo: one BOS incident end to end, the approval gate in action, your numbers, and how the three weeks fit together
Update your learning log, write the week's WRITEUP.md and log the main choices in DECISIONS.md
Commit everything and run bootcamp-submit by 6 PM IST
Evaluation criteria


Every judgement is tied to something in your repo: a file, a committed output or a check run from a fresh clone. Depth beats volume: a few careful, evidenced pieces of work count for more than many shallow ones. A lead's review of your repo, write-up and decision log carries equal weight.