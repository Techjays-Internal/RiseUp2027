"""Registry tests: every S3 call is stubbed with botocore's Stubber (no network, no credentials)."""
import hashlib
import io
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import registry
from registry import Registry, RegistryError

BUCKET = "infra-pilot-week2-test"
DATA = b"GGUF-fake-model-bytes"          # 21 bytes
SHA = hashlib.sha256(DATA).hexdigest()
VERSION = f"v20261208-{SHA[:8]}"
PFX = f"models/qwen-finance-ft/{VERSION}/"


def client(service="s3"):
    return boto3.client(service, region_name="us-east-1", aws_access_key_id="testing",
                        aws_secret_access_key="testing")


def body(obj) -> dict:
    raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    return {"Body": StreamingBody(io.BytesIO(raw), len(raw))}


def missing(stub, key):
    stub.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404,
                          expected_params={"Bucket": BUCKET, "Key": key})


def found(stub, key, obj):
    stub.add_response("get_object", body(obj), {"Bucket": BUCKET, "Key": key})


@pytest.fixture
def gguf(tmp_path):
    p = tmp_path / "m.gguf"
    p.write_bytes(DATA)
    return p


def test_version_and_redaction():
    assert registry.make_version(SHA, datetime(2026, 12, 8, tzinfo=UTC)) == VERSION
    assert registry.VERSION_RE.match(VERSION)
    assert registry.redact("s3://infra-pilot-week2-123456789012/x") == "s3://infra-pilot-week2-<account>/x"


def test_bucket_from_env_then_sts(monkeypatch):
    monkeypatch.setenv("LLMOPS_BUCKET", "my-bucket")
    assert registry.default_bucket() == "my-bucket"
    monkeypatch.delenv("LLMOPS_BUCKET")
    sts = client("sts")
    with Stubber(sts) as stub:
        stub.add_response("get_caller_identity", {"Account": "111122223333", "Arn": "arn:aws:iam::111122223333:user/x",
                                                  "UserId": "AIDEXAMPLE"})
        assert registry.default_bucket(sts) == "infra-pilot-week2-111122223333"


def test_push_dry_run_only_reads(gguf):
    s3 = client()
    with Stubber(s3) as stub:
        missing(stub, PFX + "model-card.json")
        card = Registry(s3, BUCKET).push(gguf, {"test_macro_f1": 0.85}, {}, VERSION, SHA, execute=False)
        stub.assert_no_pending_responses()
    assert card["version"] == VERSION and card["sha256"] == SHA


def test_push_execute_multipart_and_card_last(gguf):
    s3 = client()
    reg = Registry(s3, BUCKET, part_size=8, multipart_threshold=10)       # 21 bytes -> 3 parts
    key = PFX + "model.gguf"
    with Stubber(s3) as stub:
        missing(stub, PFX + "model-card.json")
        stub.add_response("create_multipart_upload", {"UploadId": "u1"},
                          {"Bucket": BUCKET, "Key": key, "ContentType": "application/octet-stream",
                           "ServerSideEncryption": "AES256", "Metadata": {"sha256": SHA}})
        for n in (1, 2, 3):
            stub.add_response("upload_part", {"ETag": f'"e{n}"'},
                              {"Bucket": BUCKET, "Key": key, "UploadId": "u1", "PartNumber": n, "Body": ANY})
        stub.add_response("complete_multipart_upload", {},
                          {"Bucket": BUCKET, "Key": key, "UploadId": "u1",
                           "MultipartUpload": {"Parts": [{"ETag": f'"e{n}"', "PartNumber": n} for n in (1, 2, 3)]}})
        for f in ("model.gguf.sha256", "scores.json", "model-card.json"):
            stub.add_response("put_object", {}, {"Bucket": BUCKET, "Key": PFX + f, "Body": ANY, "ContentType": ANY,
                                                 "ServerSideEncryption": "AES256", "Metadata": {}})
        reg.push(gguf, {"test_macro_f1": 0.85}, {"macro_f1": 0.85}, VERSION, SHA, execute=True)
        stub.assert_no_pending_responses()


def test_failed_multipart_is_aborted(gguf):
    s3 = client()
    reg = Registry(s3, BUCKET, part_size=8, multipart_threshold=10)
    key = PFX + "model.gguf"
    with Stubber(s3) as stub:
        missing(stub, PFX + "model-card.json")
        stub.add_response("create_multipart_upload", {"UploadId": "u1"})
        stub.add_client_error("upload_part", service_error_code="InternalError", http_status_code=500)
        stub.add_response("abort_multipart_upload", {}, {"Bucket": BUCKET, "Key": key, "UploadId": "u1"})
        with pytest.raises(ClientError):
            reg.push(gguf, {}, {}, VERSION, SHA, execute=True)
        stub.assert_no_pending_responses()


def test_versions_are_immutable(gguf):
    s3 = client()
    with Stubber(s3) as stub:
        found(stub, PFX + "model-card.json", {"sha256": "0" * 64})
        with pytest.raises(RegistryError, match="immutable"):
            Registry(s3, BUCKET).push(gguf, {}, {}, VERSION, SHA, execute=True)
        found(stub, PFX + "model-card.json", {"sha256": SHA})              # same bytes: no-op
        assert Registry(s3, BUCKET).push(gguf, {}, {}, VERSION, SHA, execute=True)["sha256"] == SHA


def test_push_rejects_version_not_matching_sha(gguf):
    with pytest.raises(RegistryError):
        Registry(client(), BUCKET).push(gguf, {}, {}, "v20261208-deadbeef", SHA)
    with pytest.raises(RegistryError):
        Registry(client(), BUCKET).push(gguf, {}, {}, "latest", SHA)


def test_list_marks_production_and_skips_incomplete():
    s3 = client()
    old, new, broken = "v20261201-aaaaaaaa", "v20261208-bbbbbbbb", "v20261209-cccccccc"
    with Stubber(s3) as stub:
        found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": old})
        stub.add_response("list_objects_v2", {"IsTruncated": False, "CommonPrefixes": [
            {"Prefix": f"models/qwen-finance-ft/{v}/"} for v in (old, new, broken)]},
            {"Bucket": BUCKET, "Prefix": "models/qwen-finance-ft/", "Delimiter": "/"})
        missing(stub, f"models/qwen-finance-ft/{broken}/model-card.json")
        found(stub, f"models/qwen-finance-ft/{new}/model-card.json", {"test_macro_f1": 0.86, "sha256": "b" * 64})
        found(stub, f"models/qwen-finance-ft/{old}/model-card.json", {"test_macro_f1": 0.85, "sha256": "a" * 64})
        rows = Registry(s3, BUCKET).list()
    assert [(r["version"], r["production"]) for r in rows] == [(new, False), (old, True)]


def _stub_pull(stub, model_bytes, sidecar_sha, card_sha):
    found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": VERSION})
    found(stub, PFX + "model-card.json", {"sha256": card_sha})
    found(stub, PFX + "model.gguf", model_bytes)
    found(stub, PFX + "model.gguf.sha256", f"{sidecar_sha}  model.gguf\n".encode())
    found(stub, PFX + "scores.json", {"macro_f1": 0.85})
    found(stub, PFX + "model-card.json", {"sha256": card_sha})


def test_pull_production_verifies_sha(tmp_path):
    s3 = client()
    with Stubber(s3) as stub:
        _stub_pull(stub, DATA, SHA, SHA)
        Registry(s3, BUCKET).pull("production", tmp_path / "out")
    assert (tmp_path / "out" / "model.gguf").read_bytes() == DATA


def test_pull_rejects_tampered_model(tmp_path):
    s3 = client()
    with Stubber(s3) as stub:
        _stub_pull(stub, b"tampered", SHA, SHA)
        with pytest.raises(RegistryError, match="sha256 mismatch"):
            Registry(s3, BUCKET).pull("production", tmp_path / "out")
    assert not (tmp_path / "out" / "model.gguf").exists()


def test_promote_records_previous_and_dry_run_writes_nothing():
    s3 = client()
    with Stubber(s3) as stub:
        found(stub, PFX + "model-card.json", {"sha256": SHA, "test_macro_f1": 0.86})
        found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": "v20261201-aaaaaaaa"})
        p = Registry(s3, BUCKET).promote(VERSION, execute=False)
        stub.assert_no_pending_responses()
    assert p["previous"] == "v20261201-aaaaaaaa" and p["version"] == VERSION

    with Stubber(s3) as stub:
        found(stub, PFX + "model-card.json", {"sha256": SHA})
        missing(stub, "models/qwen-finance-ft/PRODUCTION")
        stub.add_response("put_object", {}, {"Bucket": BUCKET, "Key": "models/qwen-finance-ft/PRODUCTION",
                                             "Body": ANY, "ContentType": "application/json",
                                             "ServerSideEncryption": "AES256", "Metadata": {}})
        assert Registry(s3, BUCKET).promote(VERSION, execute=True)["previous"] is None
        stub.assert_no_pending_responses()


def test_promote_unknown_version_refused():
    s3 = client()
    with Stubber(s3) as stub:
        missing(stub, PFX + "model-card.json")
        with pytest.raises(RegistryError, match="not found"):
            Registry(s3, BUCKET).promote(VERSION)


def test_rollback_promotes_previous():
    s3 = client()
    prev = "v20261201-aaaaaaaa"
    with Stubber(s3) as stub:
        found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": VERSION, "previous": prev})
        found(stub, f"models/qwen-finance-ft/{prev}/model-card.json", {"sha256": "a" * 64})
        found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": VERSION, "previous": prev})
        p = Registry(s3, BUCKET).rollback(execute=False)
    assert p["version"] == prev and p["previous"] == VERSION and p["reason"].startswith("rollback")


def test_rollback_without_previous_refused():
    s3 = client()
    with Stubber(s3) as stub:
        found(stub, "models/qwen-finance-ft/PRODUCTION", {"version": VERSION, "previous": None})
        with pytest.raises(RegistryError, match="nothing to roll back"):
            Registry(s3, BUCKET).rollback()


def test_find_version_reuses_existing_bytes():
    s3 = client()
    with Stubber(s3) as stub:
        missing(stub, "models/qwen-finance-ft/PRODUCTION")
        stub.add_response("list_objects_v2", {"IsTruncated": False,
                                              "CommonPrefixes": [{"Prefix": f"models/qwen-finance-ft/{VERSION}/"}]})
        found(stub, PFX + "model-card.json", {"sha256": SHA})
        assert Registry(s3, BUCKET).find_version(SHA) == VERSION
