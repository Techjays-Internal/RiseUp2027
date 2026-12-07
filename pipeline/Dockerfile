# Training image. Built on the GPU host by pipeline/train.sh; the tag is the hash of this file and
# requirements-train.txt, so a changed dependency always means a rebuilt image.
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 HF_HOME=/root/.cache/huggingface
COPY requirements-train.txt /tmp/requirements-train.txt
RUN pip install -r /tmp/requirements-train.txt
WORKDIR /work
