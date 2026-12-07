FROM python:3.12-slim
RUN useradd --uid 10001 --create-home gateway
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY gateway.py routes.yaml ./
USER gateway
EXPOSE 8088
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8088/health', timeout=2)"
CMD ["python", "gateway.py"]
