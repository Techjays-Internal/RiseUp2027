# System map: hirefinch-app

What an on-call engineer would know about the service before investigating.

- Django web app (Gunicorn) on Google Cloud Run, service `hirefinch-app`.
- The same container also runs a **Celery worker** and **Celery beat**, started
  in the background by the container entrypoint before Gunicorn. Their logs are
  streamed into the service logs: worker task lines look like
  `[... INFO/ForkPoolWorker-1] Task <name>[<id>] succeeded in ...`, beat lines
  like `[... INFO/MainProcess] Scheduler: Sending due task ...`.
- Redis (Memorystore) is the Celery broker. PostgreSQL (Cloud SQL) is the database.
- Background work on Celery: resume scoring, candidate invite and reminder
  emails (`process_pending_emails`, every minute), public-apply jobs (every
  10 minutes), and interview report generation on the fallback path.
- Interview reports: at the end of each round the browser calls
  `/interviews/api/save-assessment/`. If that fails, it calls
  `/interviews/api/fallback-process-transcript-and-assess/`, which marks the
  round complete and queues a Celery task that builds the assessment.
- Each log line shows the Cloud Run revision that wrote it, e.g. `[00031]`.
- Deploys: merging to the `production` branch builds and deploys a new
  revision (Cloud Build, about 10 minutes).
