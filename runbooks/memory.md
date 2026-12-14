# Memory / OOM kills
Pods killed for using too much memory, memory leaks, long GC pauses.

Signals
- k8s logs "OOMKilled", restarts rising, mem_pct climbing steadily and dropping after each restart (sawtooth), long GC pauses.
- If traffic (rps) is flat while memory grows, it is a leak, not load.

Actions
- Short term: restart the affected pods on a schedule or raise the memory limit to buy time.
- Find the leak: compare memory growth before and after recent deploys; take a heap dump.
- If a recent deploy is the clear trigger, roll it back.
