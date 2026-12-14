"""Run the fine-tuning pipeline as a SageMaker training job (spot, ml.g6.xlarge, 1-hour cap).

Uploads the code and data to the Week 2 bucket, starts the job, waits, then saves the job's scores
and billing facts (billable seconds, spot savings) to results/sagemaker-<model>.json.

  python launch_sagemaker.py --model qwen2.5-1.5b
"""
from __future__ import annotations

import argparse
import io
import json
import os
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path

import boto3

from common import DATA, RESULTS
from train import MODELS

HERE = Path(__file__).parent
DEFAULT_PROFILE = "default"            # the bootcamp sandbox account; never the parent account's profiles
IMAGE = "763104351884.dkr.ecr.{region}.amazonaws.com/pytorch-training:2.8.0-gpu-py312-cu129-ubuntu22.04-sagemaker"


def aws_profile(env: dict | None = None) -> str:
    """AWS profile to use: AWS_PROFILE or `default`. `infra-pilot` (parent account) and anything in
    INFRA_PILOT_DENY_PROFILES (comma-separated) are refused, as in scripts/eval-swap.sh."""
    env = os.environ if env is None else env
    prof = env.get("AWS_PROFILE") or DEFAULT_PROFILE
    denied = {"infra-pilot", *(p.strip() for p in env.get("INFRA_PILOT_DENY_PROFILES", "").replace(",", " ").split())}
    if prof in denied:
        raise SystemExit(f"AWS_PROFILE={prof} is refused: use {DEFAULT_PROFILE}")
    return prof


def check_account(account: str, env: dict | None = None) -> None:
    """Refuse to run unless EXPECTED_AWS_ACCOUNT is set and matches the caller's account."""
    env = os.environ if env is None else env
    expected = (env.get("EXPECTED_AWS_ACCOUNT") or "").strip()
    if not expected:
        raise SystemExit("set EXPECTED_AWS_ACCOUNT to the sandbox account id: the account check is mandatory")
    if account != expected:
        raise SystemExit(f"unexpected AWS account {account} (expected {expected}): refusing")


def hyperparameters(model: str, bucket: str, job: str, region: str) -> dict:
    m = MODELS[model]
    hp = {"model": m["hf"], "revision": m["revision"], "iters": "1200", "batch-size": "4", "learning-rate": "0.0001",
          "num-layers": "8", "seed": "7",
          "sagemaker_program": "train_peft.py", "sagemaker_submit_directory": f"s3://{bucket}/code/{job}/sourcedir.tar.gz",
          "sagemaker_region": region}
    if m["thinking_off_prefix"]:
        hp["thinking-off-prefix"] = m["thinking_off_prefix"].replace("\n", "\\n")
    return hp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(MODELS), required=True)
    ap.add_argument("--instance", default="ml.g6.xlarge")
    ap.add_argument("--on-demand", action="store_true", help="use on-demand instead of spot capacity")
    ap.add_argument("--region", default="us-east-1")
    a = ap.parse_args()

    session = boto3.Session(profile_name=aws_profile(), region_name=a.region)
    account = session.client("sts").get_caller_identity()["Account"]
    check_account(account)
    bucket = f"infra-pilot-week2-{account}"
    role = f"arn:aws:iam::{account}:role/infra-pilot-week2-sagemaker-training"
    s3, sm = session.client("s3"), session.client("sagemaker")

    job = f"ip-week2-{a.model.replace('.', '-')}-{datetime.now(UTC):%m%d-%H%M%S}"
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in ("train_peft.py", "requirements.txt"):
            tar.add(HERE / "sagemaker" / f, arcname=f)
    s3.put_object(Bucket=bucket, Key=f"code/{job}/sourcedir.tar.gz", Body=buf.getvalue())
    for split in ("train", "test"):
        s3.upload_file(str(DATA / f"{split}.jsonl"), bucket, f"data/{split}.jsonl")

    hp = hyperparameters(a.model, bucket, job, a.region)
    spot = not a.on_demand
    sm.create_training_job(
        TrainingJobName=job, RoleArn=role, HyperParameters={k: json.dumps(v) if k.startswith("sagemaker_") else v for k, v in hp.items()},
        AlgorithmSpecification={"TrainingImage": IMAGE.format(region=a.region), "TrainingInputMode": "File"},
        InputDataConfig=[{"ChannelName": "data", "DataSource": {"S3DataSource": {
            "S3DataType": "S3Prefix", "S3Uri": f"s3://{bucket}/data/", "S3DataDistributionType": "FullyReplicated"}}}],
        OutputDataConfig={"S3OutputPath": f"s3://{bucket}/sagemaker-output/"},
        ResourceConfig={"InstanceType": a.instance, "InstanceCount": 1, "VolumeSizeInGB": 30},
        StoppingCondition={"MaxRuntimeInSeconds": 3600, **({"MaxWaitTimeInSeconds": 7200} if spot else {})},
        EnableManagedSpotTraining=spot,
        Environment={"USE_HUB_KERNELS": "0", "HF_HUB_DISABLE_TELEMETRY": "1"},
        CheckpointConfig={"S3Uri": f"s3://{bucket}/checkpoints/{job}/"} if spot else {"S3Uri": f"s3://{bucket}/checkpoints/{job}/"},
        Tags=[{"Key": "Project", "Value": "infra-pilot-week2"}],
    )
    print("started", job, "spot" if spot else "on-demand", flush=True)
    last = None
    while True:
        d = sm.describe_training_job(TrainingJobName=job)
        state = (d["TrainingJobStatus"], d.get("SecondaryStatus"))
        if state != last:
            print(time.strftime("%I:%M %p"), *state, flush=True)
            last = state
        if d["TrainingJobStatus"] in ("Completed", "Failed", "Stopped"):
            break
        time.sleep(30)

    out = {"job": job, "status": d["TrainingJobStatus"], "failure": d.get("FailureReason"), "instance": a.instance,
           "spot": spot, "training_seconds": d.get("TrainingTimeInSeconds"), "billable_seconds": d.get("BillableTimeInSeconds"),
           "image": IMAGE.format(region=a.region)}
    if d["TrainingJobStatus"] == "Completed":
        art = d["ModelArtifacts"]["S3ModelArtifacts"].replace(f"s3://{bucket}/", "")
        body = s3.get_object(Bucket=bucket, Key=art)["Body"].read()
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            out["summary"] = json.loads(tar.extractfile("summary.json").read())
    (RESULTS / f"sagemaker-{a.model}.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out, default=str))


if __name__ == "__main__":
    main()
