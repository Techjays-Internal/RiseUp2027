# Written, not recorded live

Server mode only: the mail reader is off in local mode. Written from `read_reader` / `reader_result` in BOS's `deploy/aws/salesops-v15-alerts.py` on a real healthy staging recording: the reader container was stopped (SIGTERM, exit 137) and two reps' last-read times went stale.
