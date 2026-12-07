# Week 2 report: my sections 4-8 (my own words)

## 4. My thought process
I reviewed the agent's replies, tool calls, arguments, policy compliance, end states, and factual accuracy.

I set a strict pass line for high-risk cases: 5 out of 5 runs. Lower-risk cases must pass at least 4 out of 5 runs.

I selected G02 and G13 for repeat testing because refunds involve financial risk and address changes can affect parcel delivery.

I also manually checked eight replies to calibrate the AI judge. The agreement was only 5 out of 8 (62.5%), so I relied more on script checks and trace evidence.

## 5. How I made the AI deliver
I used clear, structured prompts to guide Claude and provided the required files, expected values, and rules.

1. **Golden test cases:** I provided the requirements and order details. When Claude asked for clarification, I checked the order information using the `look` command before approving the test data.

2. **Gate configuration:** I mapped each evaluation criterion to the correct metric name in `gate.json`. I checked the configuration to ensure the thresholds matched my agreed pass criteria.

3. **Calibration file:** I provided all eight hand-scored results directly in the prompt, including the repeat value and CSV column requirements. I verified that the final file contained exactly eight rows and that my scores were not changed.

## 6. What the AI got wrong, and how I caught it
I identified several issues in both Claude's test preparation and the support agent's behaviour.

1. **Incorrect golden test expectation:** Claude initially assigned the wrong end state to G05. I caught this because the agent had no cancellation tool, so the expected result should be a handoff to a support person, not a completed cancellation.

2. **Missing order lookup:** In G02, the support agent called `issue_refund` without first calling `lookup_order`. I identified this by checking the tool execution trace against the expected tool sequence.

3. **Incorrect AI judge evaluation:** For G01, the judge failed v2 for including the product name and delivery address, even though both details came from the `lookup_order` result. I compared the reply with the trace and identified this as a judge mistake.

## 7. Decisions and blockers
I decided to keep the project as a practice evaluation because DentalCare does not have its own AI agent
I configured the evaluation gate based on my agreed pass criteria. I also decided that the AI judge was weak evidence after achieving only 5 out of 8 agreement, so I relied more on script checks and trace evidence.

I kept G06 as a policy-gap test case because no article confirms whether COD is accepted at Parcelly Lockers. The agent must not guess and should offer human assistance.

A key blocker was the limited number of repeat runs available for testing. Some reliability results were based on only three or five runs, so they do not prove that the agent will always behave correctly.

## 8. Decision, conditions and next steps
1. **Decision: No-go.** The release gate is BLOCKED, with 6 failed rules. High-risk failures include G02, G07, and G11, where refunds were issued without the required order lookup. R08 also failed 0 out of 5 runs.

2. **Required fixes:** Fix the missing `lookup_order` call in G02, G07, and G11; ensure proper handoff creation in G05; fix the empty ticket summaries in G09 and G15; and investigate the Intent regression in G15. Retest all affected cases before release.

3. **After go-live monitoring:** Sample 50 high-risk conversations daily. Run script checks for tool correctness, argument correctness, and end state. Review factual accuracy using the judge and manually verify important cases against traces. Alert if any high-risk check drops below 95%, or if an unauthorized refund occurs or a handoff ticket is missing its summary.

4. **Evaluation limitations:** The repeat testing covered only 3 or 5 runs per case, which cannot prove consistent behaviour in all situations. The judge agreed with my assessment on only 5 of 8 cases (62.5%), so its scores are weak evidence. Further testing and monitoring are required. The gate checks only the scores saved on my laptop; it does not test the live agent or run the AI judge directly in GitHub CI. Therefore, passing this gate alone cannot guarantee that the agent is ready for production. The golden set contains only 15 test cases, covering selected scenarios rather than every possible customer conversation. Therefore, it cannot prove that the agent will behave correctly in all real-world situations.

## + On my project
Our movie-making platform already uses AI models. As a QA engineer, I focus on checking whether the features work as expected and whether the generated videos, voices, and scenes meet the requirements. Since AI outputs can vary based on prompts, I would check whether the results match the prompts and define clear quality criteria before release.
