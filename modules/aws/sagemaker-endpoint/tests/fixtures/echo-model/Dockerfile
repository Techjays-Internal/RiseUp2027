# Minimal model server implementing the SageMaker hosting contract (serve, :8080, /ping, /invocations).
# Test fixture only: echoes the request body back with a prefix.
FROM python:3.13-alpine
COPY serve /usr/local/bin/serve
RUN chmod 0755 /usr/local/bin/serve && adduser -D -u 10001 model
USER model
EXPOSE 8080
ENTRYPOINT ["serve"]
