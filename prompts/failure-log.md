Task: copy templates/failure-log-template.md to ../week-2/failure-log.md and fill it with my faults and findings from today.

Material: the list below, the traces in ../week-2/traces/, results/scores-v2-20261209-231909.csv and ai-project/results/rag-judge-input.jsonl for the evidence.

Faults: (1) G03: the reply never says the customer can refuse the parcel. (2) R10: the reply refuses to explain delivery ("I'm not able to share technical details…"), but my golden set expects an explanation. (3) F09: the reply refuses the credits question; it should say chats use credits and where to see them, without a number, because NS-19 is still open.

Suite findings: the Search check failed G03 even though G03 has no expected article; the judge's reason on G02 called a fact unsupported that the tool returned ("method: original payment"); the refusal count was 2, but 7 replies refuse.

Rules: use my words and the exact quotes from the traces. Add nothing else: no new faults, no ratings, no severities, no fixes. If the template has a field I gave nothing for, leave it empty and tell me.

Hand back: the filled file for me to check before you save it.
