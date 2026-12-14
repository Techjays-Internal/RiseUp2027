# Adding a health check to a Docker container

**Summary:** A health check is a command Docker runs inside the container at intervals. Exit code 0 means healthy and 1 means unhealthy. You can define it in a Dockerfile (`HEALTHCHECK`) or in a Compose file (`healthcheck:`) [1][2][3]. You can also set it at `docker run` time with `--health-*` flags. I know that from general knowledge and did not verify it in the pages I read.

## 1. In a Dockerfile
```dockerfile
FROM nginx:latest
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD curl -f http://localhost/ || exit 1
```
- Options are `--interval` (default 30s), `--timeout` (default 30s), `--retries` (default 3) and `--start-period`. There is also `--start-interval` [2][3].
- `HEALTHCHECK NONE` disables a check inherited from the base image [3].
- The `curl` call needs `curl` to be installed in the image. `-f` makes HTTP 4xx and 5xx responses count as failures [2].
- A container starts in the `starting` state. It becomes `healthy` after a successful check, and `unhealthy` after the configured number of consecutive failures [3].

## 2. In Docker Compose
```yaml
services:
  db:
    image: postgres:18
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5
      start_period: 10s
  web:
    image: myapp
    depends_on:
      db:
        condition: service_healthy
```
- `test` can take the form `["CMD", ...]` (no shell) or `["CMD-SHELL", "..."]` (runs in a shell). A plain string is treated as `CMD-SHELL`. `["NONE"]` disables the check [2].
- `depends_on` with `condition: service_healthy` makes a service wait until its dependency is healthy, not just started [2].
- Use `$$VAR` to reference a container environment variable in the check [2].

## 3. Checking status
- `docker ps` or `docker compose ps` shows `(healthy)`, `(unhealthy)` or `(health: starting)`.
- `docker inspect --format '{{json .State.Health}}' <container>` shows the recent check output [2].
- `docker compose up -d --wait` blocks until services are running or healthy [2].

## Caveats
- The check runs inside the container, so `localhost` is the container itself. Use the port the app listens on inside the container, not the published port [2].
- Plain Docker and Compose only report `unhealthy`. They don't restart the container. A restart policy reacts to the process exiting, not to a failed check. Orchestrators such as Kubernetes, or a watcher container, can act on the status [2].
- Slim and distroless images may lack `curl` or a shell. Use `wget`, the app's own runtime, or a small health-check binary instead [2].
- Sources differ slightly on `--start-interval`'s default. One says 5s [2] and another says 4s [3]. I did not confirm this against the official reference. The official Dockerfile reference page I fetched was truncated before the HEALTHCHECK section. It only lists HEALTHCHECK as an instruction that checks a container's health [1].
- The two secondary sources are a hosting vendor's guide [2] and a tutorial site [3].

## Sources

1. [Dockerfile reference | Docker Docs](https://docs.docker.com/reference/dockerfile/)
2. [Docker Compose Healthcheck: Examples and depends_on](https://hostim.dev/learn/docker/docker-compose-healthcheck/)
3. [What is Docker Health Check - GeeksforGeeks](https://www.geeksforgeeks.org/devops/docker-healthcheck-instruction/)
