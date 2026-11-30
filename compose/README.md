# Sandbox Compose overlay

`docker-compose.sandbox.yml` is written to `/opt/salesops-v15/local/` on every host Terraform builds. It puts the
Gmail reader and the worker back behind their profiles and empties the send allowlist.

Why it exists: `docker-compose.server.yml` resets `salesops-reader`'s profiles (`!reset []`), so the reader runs on
any server, and its `V15_SEND_ALLOWLIST` names real TechJays staff. BOOTCAMP.md forbids both in the bootcamp.

**Known gap (not fixed here, because it is BOS application code):** `deploy/aws/env-from-ssm.py` writes
`COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml` itself (line 270), so the deploy script will not pick up this
overlay on its own. Two ways to close it:

1. Proposed change to BOS: let `env-from-ssm.py` append `../local/docker-compose.sandbox.yml` to `COMPOSE_FILE` when
   that file exists. This is a three-line change that would need the BOS team's review.
2. Until then: after a deploy on a sandbox host, run
   `COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml:../local/docker-compose.sandbox.yml docker compose up -d`
   from `/opt/salesops-v15/bos-v1.5`.

Either way, the reader has nothing to read in a sandbox: the Google OAuth parameters stay `unset`.
