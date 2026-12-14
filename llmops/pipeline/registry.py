"""Model registry on S3: immutable, checksummed model versions and a PRODUCTION pointer.

Layout (bucket = $LLMOPS_BUCKET, or infra-pilot-week2-<account> from STS):

    models/<name>/<version>/model.gguf          the Q4_K_M GGUF (multipart upload, sha256 in metadata)
    models/<name>/<version>/model.gguf.sha256   "<sha256>  model.gguf" (same format the image build checks)
    models/<name>/<version>/scores.json         the test-split score summary the release gate used
    models/<name>/<version>/model-card.json     written LAST: a version is complete only when its card exists
    models/<name>/PRODUCTION                    {"version", "sha256", "previous", "promoted_at", "promoted_by"}

Versions are `v<YYYYMMDD>-<first 8 hex of the GGUF sha256>`, so the same bytes always map to the same
suffix and a version can never be overwritten with different bytes.

Commands (push / promote / rollback change S3 and are DRY RUNS unless --execute is given):

    python registry.py push    --tag qwen2.5-1.5b [--execute]
    python registry.py list
    python registry.py pull    [--version vYYYYMMDD-xxxxxxxx | production] --dest DIR
    python registry.py promote --version vYYYYMMDD-xxxxxxxx [--execute]
    python registry.py rollback [--execute]          # PRODUCTION -> its "previous" version
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent
LLMOPS = PIPELINE.parent
RESULTS = LLMOPS / "results"
WORK = LLMOPS / "work"

DEFAULT_NAME = "qwen-finance-ft"
PART_SIZE = 64 * 1024 * 1024          # multipart part size (S3 minimum is 5 MiB except for the last part)
MULTIPART_THRESHOLD = 64 * 1024 * 1024
VERSION_RE = re.compile(r"^v\d{8}-[0-9a-f]{8}$")
FILES = ("model.gguf", "model.gguf.sha256", "scores.json", "model-card.json")   # upload order: card last


class RegistryError(Exception):
    """A registry operation was refused (missing version, checksum mismatch, overwrite attempt)."""


# ---------------------------------------------------------------- helpers

def redact(text: str) -> str:
    """Hide AWS account IDs (12 digits) in anything printed: bucket names embed the account."""
    return re.sub(r"\b\d{12}\b", "<account>", text)


def file_sha256(path: Path, chunk: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def make_version(sha256: str, when: datetime | None = None) -> str:
    when = when or datetime.now(UTC)
    return f"v{when:%Y%m%d}-{sha256[:8]}"


def default_bucket(sts_client=None) -> str:
    if os.environ.get("LLMOPS_BUCKET"):
        return os.environ["LLMOPS_BUCKET"]
    if sts_client is None:
        import boto3
        sts_client = boto3.client("sts")
    return f"infra-pilot-week2-{sts_client.get_caller_identity()['Account']}"


def score_summary(score: dict) -> dict:
    """The fields of a score file worth keeping next to the model (drops per-item answers)."""
    keep = ("name", "split", "shots", "n", "accuracy", "accuracy_ci95", "macro_f1", "invalid_answers",
            "per_class", "confusion", "errors", "latency_ms")
    return {k: score[k] for k in keep if k in score}


# ---------------------------------------------------------------- registry

class Registry:
    def __init__(self, s3, bucket: str, name: str = DEFAULT_NAME, part_size: int = PART_SIZE,
                 multipart_threshold: int = MULTIPART_THRESHOLD):
        self.s3, self.bucket, self.name = s3, bucket, name
        self.part_size, self.multipart_threshold = part_size, multipart_threshold

    # keys
    def prefix(self, version: str = "") -> str:
        return f"models/{self.name}/" + (f"{version}/" if version else "")

    def pointer_key(self) -> str:
        return f"models/{self.name}/PRODUCTION"

    def uri(self, key: str) -> str:
        return redact(f"s3://{self.bucket}/{key}")

    # small objects
    def _get_json(self, key: str) -> dict | None:
        try:
            return json.loads(self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())
        except self.s3.exceptions.NoSuchKey:
            return None

    def _put_bytes(self, key: str, body: bytes, content_type: str, metadata: dict | None = None) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=body, ContentType=content_type,
                           ServerSideEncryption="AES256", Metadata=metadata or {})

    # large object: explicit multipart so every request is visible (and stubbable in tests)
    def _upload_file(self, key: str, path: Path, sha256: str) -> None:
        size = path.stat().st_size
        meta = {"sha256": sha256}
        if size < self.multipart_threshold:
            self._put_bytes(key, path.read_bytes(), "application/octet-stream", meta)
            return
        mpu = self.s3.create_multipart_upload(Bucket=self.bucket, Key=key, ContentType="application/octet-stream",
                                              ServerSideEncryption="AES256", Metadata=meta)
        upload_id, parts = mpu["UploadId"], []
        try:
            with open(path, "rb") as f:
                n = 1
                while chunk := f.read(self.part_size):
                    r = self.s3.upload_part(Bucket=self.bucket, Key=key, UploadId=upload_id, PartNumber=n, Body=chunk)
                    parts.append({"ETag": r["ETag"], "PartNumber": n})
                    print(f"  part {n}/{-(-size // self.part_size)} uploaded", flush=True)
                    n += 1
            self.s3.complete_multipart_upload(Bucket=self.bucket, Key=key, UploadId=upload_id,
                                              MultipartUpload={"Parts": parts})
        except BaseException:
            self.s3.abort_multipart_upload(Bucket=self.bucket, Key=key, UploadId=upload_id)
            raise

    # commands
    def get_card(self, version: str) -> dict | None:
        return self._get_json(self.prefix(version) + "model-card.json")

    def get_production(self) -> dict | None:
        return self._get_json(self.pointer_key())

    def push(self, gguf: Path, card: dict, scores: dict, version: str, sha256: str, execute: bool = False) -> dict:
        """Upload a complete version. Refuses to overwrite an existing version (versions are immutable)."""
        if not VERSION_RE.match(version):
            raise RegistryError(f"bad version {version!r}: expected vYYYYMMDD-<8 hex>")
        if not version.endswith(sha256[:8]):
            raise RegistryError(f"version {version} does not match the file sha256 {sha256[:8]}...")
        existing = self.get_card(version)
        if existing is not None:
            if existing.get("sha256") == sha256:
                print(f"{version} already in the registry with the same sha256: nothing to do")
                return existing
            raise RegistryError(f"{version} already exists with a different sha256: versions are immutable")
        card = {**card, "version": version, "sha256": sha256}
        plan = [(self.prefix(version) + f, f) for f in FILES]
        for key, _ in plan:
            print(("UPLOAD " if execute else "DRY-RUN would upload ") + self.uri(key))
        if not execute:
            return card
        self._upload_file(self.prefix(version) + "model.gguf", gguf, sha256)
        self._put_bytes(self.prefix(version) + "model.gguf.sha256", f"{sha256}  model.gguf\n".encode(), "text/plain")
        self._put_bytes(self.prefix(version) + "scores.json", json.dumps(scores, indent=2).encode(), "application/json")
        self._put_bytes(self.prefix(version) + "model-card.json", json.dumps(card, indent=2).encode(), "application/json")
        return card

    def list(self) -> list[dict]:
        """Complete versions (card present), newest first, with the PRODUCTION marker."""
        prod = (self.get_production() or {}).get("version")
        versions: list[str] = []
        token = None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": self.prefix(), "Delimiter": "/"}
            if token:
                kw["ContinuationToken"] = token
            r = self.s3.list_objects_v2(**kw)
            versions += [p["Prefix"].rstrip("/").rsplit("/", 1)[-1] for p in r.get("CommonPrefixes", [])]
            if not r.get("IsTruncated"):
                break
            token = r["NextContinuationToken"]
        out = []
        for v in sorted((v for v in versions if VERSION_RE.match(v)), reverse=True):
            card = self.get_card(v)
            if card is None:
                continue                      # incomplete push: card is written last
            out.append({"version": v, "production": v == prod, "test_macro_f1": card.get("test_macro_f1"),
                        "tag": card.get("tag"), "sha256": card.get("sha256", "")[:12]})
        return out

    def find_version(self, sha256: str) -> str | None:
        """An existing complete version holding these bytes (same sha256 suffix), so re-pushes are no-ops."""
        for row in self.list():
            if row["version"].endswith(sha256[:8]):
                return row["version"]
        return None

    def resolve(self, version: str) -> str:
        if version in ("", "production", "PRODUCTION"):
            prod = self.get_production()
            if not prod:
                raise RegistryError("no PRODUCTION pointer yet: pass --version")
            return prod["version"]
        return version

    def pull(self, version: str, dest: Path) -> dict:
        """Download a version and verify the GGUF against the stored sha256 (file removed on mismatch)."""
        version = self.resolve(version)
        card = self.get_card(version)
        if card is None:
            raise RegistryError(f"{version} not found (or incomplete) in the registry")
        dest.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            body = self.s3.get_object(Bucket=self.bucket, Key=self.prefix(version) + f)["Body"]
            with open(dest / f, "wb") as out:
                while chunk := body.read(8 * 1024 * 1024):
                    out.write(chunk)
        expected = (dest / "model.gguf.sha256").read_text().split()[0]
        actual = file_sha256(dest / "model.gguf")
        if not (actual == expected == card.get("sha256")):
            (dest / "model.gguf").unlink()
            raise RegistryError(f"sha256 mismatch for {version}: file {actual[:12]}, "
                                f"sidecar {expected[:12]}, card {str(card.get('sha256'))[:12]}")
        print(f"pulled {version} to {dest} (sha256 verified)")
        return card

    def promote(self, version: str, execute: bool = False, reason: str = "promote") -> dict:
        card = self.get_card(version)
        if card is None:
            raise RegistryError(f"{version} not found (or incomplete) in the registry")
        current = self.get_production()
        if current and current.get("version") == version:
            print(f"{version} is already PRODUCTION: nothing to do")
            return current
        pointer = {"version": version, "sha256": card.get("sha256"), "test_macro_f1": card.get("test_macro_f1"),
                   "previous": current.get("version") if current else None,
                   "promoted_at": datetime.now(UTC).isoformat(timespec="seconds"),
                   "promoted_by": os.environ.get("USER") or getpass.getuser(), "reason": reason}
        verb = "WRITE" if execute else "DRY-RUN would write"
        print(f"{verb} {self.uri(self.pointer_key())}: {pointer['previous']} -> {version}")
        if execute:
            self._put_bytes(self.pointer_key(), json.dumps(pointer, indent=2).encode(), "application/json")
        return pointer

    def rollback(self, execute: bool = False) -> dict:
        current = self.get_production()
        if not current or not current.get("previous"):
            raise RegistryError("no previous PRODUCTION version recorded: nothing to roll back to")
        return self.promote(current["previous"], execute=execute, reason=f"rollback from {current['version']}")


# ---------------------------------------------------------------- CLI

def build_push_inputs(tag: str, reg: Registry) -> tuple[Path, dict, dict, str]:
    """Local artefacts for a model tag (GGUF, card, score summary, sha256), after the release gate passes
    against both the card in the stack's image context and the registry PRODUCTION version."""
    gguf = WORK / "gguf" / f"{tag}-q4_k_m.gguf"
    if not gguf.is_file():
        raise RegistryError(f"missing {gguf.relative_to(LLMOPS.parent)} (run run_local_pipeline.sh first)")
    convert = json.loads((RESULTS / f"convert-{tag}.json").read_text())
    recorded = convert["files"][gguf.name]["sha256"]
    sha = file_sha256(gguf)
    if sha != recorded:
        raise RegistryError(f"{gguf.name} sha256 {sha[:12]} != convert record {recorded[:12]}")
    score = json.loads((RESULTS / f"{tag}-ft-q4-test-0shot.json").read_text())
    import publish_model  # the same release gate guards the registry
    policy = publish_model.load_policy()
    card_path = publish_model.DEFAULT_DEST / "model-card.json"
    current = json.loads(card_path.read_text()) if card_path.is_file() else None
    prod = reg.get_production()
    checks = publish_model.evaluate_gate(policy, score, sha, recorded, current,
                                         reg.get_card(prod["version"]) if prod else None, check_registry=True)
    if not publish_model.print_table(checks):
        raise RegistryError("release gate failed: not pushing")
    card = publish_model.build_card(tag, sha, score, policy, checks)
    return gguf, card, score_summary(score), sha


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default=DEFAULT_NAME, help="model name in the registry")
    ap.add_argument("--bucket", default="", help="default: $LLMOPS_BUCKET or infra-pilot-week2-<account>")
    ap.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push")
    p.add_argument("--tag", required=True)
    p.add_argument("--version", default="", help="default v<today>-<sha256[:8]>")
    p.add_argument("--execute", action="store_true", help="really upload (default: dry run)")
    sub.add_parser("list")
    p = sub.add_parser("pull")
    p.add_argument("--version", default="production")
    p.add_argument("--dest", required=True, type=Path)
    p = sub.add_parser("promote")
    p.add_argument("--version", required=True)
    p.add_argument("--execute", action="store_true")
    p = sub.add_parser("rollback")
    p.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
    session = boto3.Session(region_name=a.region)
    bucket = a.bucket or default_bucket(session.client("sts"))
    s3 = session.client("s3", config=Config(retries={"max_attempts": 8, "mode": "adaptive"}))
    reg = Registry(s3, bucket, a.name)
    try:
        if a.cmd == "push":
            gguf, card, scores, sha = build_push_inputs(a.tag, reg)
            version = a.version or reg.find_version(sha) or make_version(sha)
            card = reg.push(gguf, card, scores, version, sha, execute=a.execute)
            print(json.dumps({"version": version, "sha256": sha, "test_macro_f1": card.get("test_macro_f1"),
                              "executed": a.execute}))
        elif a.cmd == "list":
            rows = reg.list()
            print(f"{'VERSION':<20} {'PROD':<5} {'TAG':<16} {'MACRO_F1':<9} SHA256")
            for r in rows:
                print(f"{r['version']:<20} {'*' if r['production'] else '':<5} {str(r['tag']):<16} "
                      f"{str(r['test_macro_f1']):<9} {r['sha256']}")
            if not rows:
                print(f"(no versions under {reg.uri(reg.prefix())})")
        elif a.cmd == "pull":
            reg.pull(a.version, a.dest)
        elif a.cmd == "promote":
            reg.promote(a.version, execute=a.execute)
        elif a.cmd == "rollback":
            reg.rollback(execute=a.execute)
    except RegistryError as e:
        print(f"registry: {e}", file=sys.stderr)
        return 1
    except ClientError as e:              # AWS error: print it with any account ID hidden
        print(f"registry: AWS error: {redact(str(e))}", file=sys.stderr)
        return 1
    if a.cmd in ("push", "promote", "rollback") and not a.execute:
        print("dry run: nothing was changed (add --execute)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
