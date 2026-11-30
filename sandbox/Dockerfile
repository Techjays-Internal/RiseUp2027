# Throwaway Python sandbox for the chat assistant (analysis + matplotlib charts) and the Data Cleaner.
# Each analysis runs in a fresh container started by the backend with:
#   --network none --read-only --tmpfs /tmp --user 10001 --cap-drop ALL
#   --security-opt no-new-privileges --memory 512m --cpus 1 --pids-limit 64
# The dataset arrives on stdin; the result goes to stdout. Nothing persists.
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/opt/mplconfig \
    OPENBLAS_NUM_THREADS=1

RUN pip install "pandas==3.1.2" "numpy==2.5.5" "matplotlib==3.11.2" \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin sandbox \
    && mkdir -p /opt/mplconfig \
    && python -c "import matplotlib.pyplot as plt; plt.figure(); plt.plot([0, 1]); plt.savefig('/tmp/warm.png')" \
    && rm -f /tmp/warm.png \
    && chmod -R a+rX /opt/mplconfig
# ^ builds matplotlib's font cache at image build time: at runtime the filesystem is read-only.

COPY runner.py /opt/sandbox/runner.py

USER 10001
WORKDIR /tmp
ENTRYPOINT ["python", "-I", "/opt/sandbox/runner.py"]
