# Restart a stuck worker

1. Check the queue depth with latest_metric worker.queue_depth.
2. If it is above 10000, run rollback_service worker.
