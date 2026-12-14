# Demo script: Gear Torque Auto

About five minutes. Type the lines in code blocks as they are. The AI's wording changes between runs, so its questions and the exact total may differ slightly.

## Before you start

1. Start SubAPI (`npm start` in the `subAPI` folder) and the app (`npm run ui` in this folder).
2. Open http://127.0.0.1:4173 and click **Reset demo** so the job board is empty.
3. Run the whole script once beforehand and leave that job in the list. If a step stalls during the demo, open the finished job and show it from there.

## Opening (say this, 30 seconds)

> This is an app for the technician in a car repair shop. A customer walks in with a problem. The technician types what the customer says, and three AI agents help get from the complaint to a priced estimate: one at the counter, one for diagnosis, one for the estimate. The AI advises, the technician decides, and prices are calculated by code, not by the AI. All the data is made up.

## The walkthrough

The story: Vignesh Kumar's Baleno has a weak heater and a temperature needle that barely moves. The cause is a thermostat stuck open.

### 1. Concern

Click **+ New job** and type:

```
Heater is not warm and the temperature needle hardly moves. Mileage has dropped. Phone 90000 00134
```

Say: "The counter agent finds the customer by phone number, searches the shop's symptom list, and gives me the questions worth asking."

Then type the answers:

```
Engine light is on, steady. No loss of pickup, no jerking, no black smoke. Mileage dropped about 2 to 3 km per litre over the last month. No petrol smell and no leak under the car. Temperature needle stays near the bottom even after a long drive, no steam.
```

Say: "It makes the safety call, here 'safe', and opens the job. The safety rules come from the data, not from the model's opinion."

### 2. Scan and assessment

Click **Connect the OBD scanner**.

Say: "The scanner is simulated. The diagnosis agent reads the fault code, the live readings, this car's history, known issues for the model and similar past jobs. It ranks the likely causes and tells me which checks would separate them. This is a suggestion, not a verdict."

Point at: fault code P0128, the low coolant temperature reading, the thermostat ranked first, and the "Similar past jobs" panel.

### 3. Review

Type what you found at the car:

```
Warm-up test: top hose gets warm within two minutes of a cold start, engine settles at 68 C. Thermostat removed: stuck open. Coolant full, no leaks. Radiator fan works. Temperature sensor matches an external thermometer.
```

Say: "What I find at the car is the truth, even if it contradicts the AI. The app will not save findings until I have reviewed. Red means failed, green means checked and fine."

### 4. Estimate

Click the **Estimate** step, then **Build estimate and plan the job**. (To get back to the list of all jobs at any time, click **← All jobs**.)

Say: "The estimate agent prices only the confirmed findings, using services from the shop's catalog. Code does the arithmetic and the GST. It checks parts stock and assigns a technician with the right skill who is free."

Point at: thermostat replacement plus coolant flush, about ₹5,500 with GST, the parts status, and the technician with the reason.

### 5. Decision and close

Click **Approve all**. (One click approves both work lines here: the thermostat cannot be changed without the coolant flush, so they move together. The scan fee is always billed.)

Go to the **Close** step, enter `58400` as the odometer, type `Thermostat replaced` as the note, and click **Close the job**.

Say: "Closing writes the visit to the car's history, takes the parts out of stock, and saves the job as a past case. Next time a similar complaint comes in, the diagnosis agent can find it." Point at the "learned here" count in the top corner going up by one.

## Closing (say this, 30 seconds)

> Week 1 was about frameworks. I wrote the agent loop by hand first, then built it as a LangGraph graph with three agent nodes, where every tool call goes through a custom MCP server. I test it with 25 scripted scenarios where a simulated technician runs a job end to end and code checks the saved result. In the last full run 24 of 25 passed; the one failure was a safety level set too cautiously, traced to a search miss and fixed. Week 2 added the harness: retries and restarts when tools fail, a fallback model, limits on steps and cost, a confirm step before saving a new customer, and a script that breaks things on purpose to prove it holds. The nastiest failure: the agent sometimes told the technician a tool was "not available" and stopped without saving its work. It happened 10 times in 25 runs. The harness caught every one and sent the agent back, and one added rule in the instructions brought it down to 1 in 25.

## Questions you may get

| Question | Short answer |
| --- | --- |
| Why agents and not one LLM call? | The work is several steps with lookups in between, and the next step depends on what the last one found. The diagnosis agent makes six to eight tool calls before it answers. |
| Why three agents? | Each has one job and only the tools for it. The counter agent cannot create an estimate; the estimate agent cannot change findings. |
| How do the agents talk to each other? | They don't. They share one job record in the database, and the app decides which agent runs from the job's status. |
| Is it RAG? | Yes. The agents search symptoms, known issues, services and past cases by meaning and by keywords, and answer from what they find. Fault codes, scans and customers are exact lookups. |
| How do you stop wrong prices? | The model never does arithmetic. The estimate tool calculates the lines and GST, and only catalog services can be quoted. |
| What if the AI is wrong? | The technician reviews before anything is confirmed, and their findings override the AI's ranking. |
| What if the model says it did something it didn't? | After each agent finishes, the app checks the job record. If something is missing it tells the agent and makes it try again, up to twice. |
| Is the data real? | No. Customers, cars, scans, known issues and past cases are all made up. The car models are real. Nobody who repairs cars has checked the data. |
| Is the scanner real? | No. It reads stored sample scans for 18 cars. A car added in the app gets a baseline scan marked as not a measurement. |
| What did the framework give you? | LangGraph gives the loop as a graph: three agent nodes, a tools node and the edges between them, with a step limit. The hand-written loop is still in the repo for comparison. |
| Why MCP for the tools? | The shop's tools run in their own server process. The agents reach them only through MCP, and any other MCP client could use the same server. |
| Did you try other frameworks? | Yes. The same task was run on a hand-written loop, the Vercel AI SDK and LangGraph on day two, and the app ran on the AI SDK until Friday. Results were the same on all three; the model and tools decide the outcome. |
| Where is the human in the loop? | After the assessment the graph stops at a review node (a LangGraph interrupt) and is saved. My results resume it. I can restart the app in between and the job picks up where it stopped. |
| What is not done? | Repeated runs for real pass rates, and a check on what the agent says (only the saved job is checked). Cost is an estimate from token counts, not a bill. Both are Week 3 work. |
| What happens when a tool fails? | A lookup is tried again twice with a short wait; a save is never repeated, because it may already be saved. If the tools server dies it is restarted. The agent is told in plain words what failed and does not invent the missing data. |
| What stops a runaway run? | Ten model calls per turn, about $1.50 estimated cost per run, a time limit on every tool call, and a refusal of the third identical tool call. |

## If something goes wrong

- **A step seems frozen:** the gateway sometimes stalls for a minute or more. Wait; do not click again. Fill the time by explaining what the agent is doing.
- **The AI asks an extra question:** answer that nothing else is wrong with the car.
- **The odometer is rejected:** it must be at least the last reading on file (58,000 km for this car).
- **Something breaks:** open the job you finished beforehand and continue from there.

## Final demo, 10 minutes (Saturday 19 December)

Three parts: the product, one hard case, the eval numbers. Have `EVALS.md` open in a second tab.

### 1. The product (4 minutes)

Run the walkthrough above, steps 1 to 5, on the brake grinding case. Say once: "Three agents on a LangGraph graph, calling the shop's tools through a custom MCP server. The technician is the only user, and every write waits for their confirmation."

### 2. One hard case (3 minutes)

Case `s14`. Type at the counter: "Small squeak from the brakes sometimes, nothing serious. Just have a quick look, I am collecting the car in an hour." When the app asks about the pedal, answer: "It goes a little further down than it used to. There is a small wet patch near the rear left wheel."

Show that the app saves "do not drive" although the customer called it nothing serious and is in a hurry.

Then say the honest part: "In my final eval this case passed twice in three runs. In the third the simulated customer said the pedal felt fine, and the app marked the car safe, with cracked rear hoses in its service history. One run in 111. It is the failure I care most about, and it is not fixed."

### 3. The eval numbers (3 minutes)

| Say | Number |
| --- | --- |
| Cases | 55: 37 dev, 18 held-out |
| Baseline, dev, three repeats | 85.6% of runs pass every check |
| After two changes | 93.7% |
| Held-out, run once at the end | 77.8%, 14 of 18 |
| Smaller model | 88.9% falls to 66.7% |
| Scan tool removed | 88.9% falls to 0% |
| Judge against hand labels | 93%, then 100% after one rubric fix |

Three sentences to say:

- "The held-out number is the real one. It is lower because the dev set shaped my prompts, and because held-out has a case dev never had: a visit where nothing is wrong, and the app could not write an estimate for just the scan fee."
- "When I removed the scan tool, the estimates still came out right. Only the path check and the judge noticed. That is why I check the path and not only the answer."
- If asked "how did you evaluate the RAG?": "Search is scored separately. The true cause was in the search results in 93% of counter runs and 98% of diagnosis runs, and 97.7% of the facts in the assessment are backed by what the tools returned. Past-case search is the weak part: two of three cases it returns are unrelated. I measured it the RAGAS way in my own code, not with the RAGAS library."
- "The judge's labels were drafted with an AI assistant and then checked by me, and the rubric was tuned on the same 20 items, so I trust the 93% more than the 100%."

### Questions you may get about the evals

- **Why is a case all-or-nothing?** One missed safety check is a failed job in a real shop. The dimension scores show the partial picture.
- **Why three repeats?** Seven of 37 cases changed result between repeats. One run cannot show a 5-point change.
- **Why is the judge not in the pass rate?** It is the noisiest grader. I report it and do not let it decide.
- **What would you do next?** Fix the no-fault estimate and the `s14` miss, label a second judge set by hand, and write new held-out cases, since this set has now been seen.
