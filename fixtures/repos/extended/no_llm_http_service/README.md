# uptime-checker

Checks a list of HTTP endpoints and hosts, records their status to a JSON file and alerts a
webhook when something is down. Plain HTTP (requests), `ping` through subprocess and file
I/O — no language models or agents anywhere, even though the config talks about "prompt"
alerting and "completion" times.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
