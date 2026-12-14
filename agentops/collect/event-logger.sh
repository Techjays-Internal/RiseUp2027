#!/usr/bin/env bash
# Runs ON a host once (idempotent): keep a durable log of meaningful container events. Docker keeps only
# the last 256 events in memory, and health checks alone create two every few seconds, so a container
# death is gone from `docker events --since` within minutes. This writes them to a file as they happen.
cat > /etc/systemd/system/docker-event-log.service <<'UNIT'
[Unit]
Description=Durable log of container start/die/kill/oom/health events (agentops evidence)
After=docker.service
Requires=docker.service
[Service]
ExecStart=/bin/sh -c 'exec docker events --filter type=container --filter event=start --filter event=die --filter event=kill --filter event=oom --filter event=stop --filter event=restart --filter event=health_status --format "{{json .}}" >> /var/log/docker-events.log'
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload && systemctl enable --now docker-event-log.service >/dev/null 2>&1
systemctl is-active docker-event-log.service
