FROM python:3.12-slim
WORKDIR /app
COPY services/agent/ /app/
RUN pip install --no-cache-dir anthropic
ENV BOT_MODEL=claude-sonnet-4-5
CMD ["python", "bot.py"]
