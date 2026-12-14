#!/usr/bin/env bash
# Runs ON a host: one line saying which containers are not running and healthy (one-off jobs excluded).
bad=$(docker ps -a --format '{{.Names}} {{.Status}}' | grep -v -E 'migrate' | grep -v -E 'Up .*\(healthy\)|Up [0-9]+ (seconds|minutes|hours)$|Up About' || true)
echo "${bad:-all containers up and healthy}" | tr '\n' ';'
