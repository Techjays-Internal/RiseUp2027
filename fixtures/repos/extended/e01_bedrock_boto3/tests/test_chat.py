from bedrock_agent import tools
from bedrock_agent.chat import BedrockChat


class FakeBedrock:
    def __init__(self):
        self.replies = [
            {"output": {"message": {"role": "assistant", "content": [
                {"toolUse": {"toolUseId": "t1", "name": "upload_report", "input": {"key": "a.txt", "body": "ok"}}}]}}},
            {"output": {"message": {"role": "assistant", "content": [{"text": "uploaded"}]}}},
        ]
        self.calls = []

    def converse(self, **kw):
        self.calls.append(kw)
        return self.replies.pop(0)


class FakeS3:
    def __init__(self):
        self.puts = []

    def put_object(self, **kw):
        self.puts.append(kw)


def test_tool_round_trip(monkeypatch):
    s3 = FakeS3()
    monkeypatch.setenv("REPORT_BUCKET", "b")
    monkeypatch.setattr(tools.boto3, "client", lambda name, **kw: s3)
    bedrock = FakeBedrock()
    assert BedrockChat(bedrock).run("report") == "uploaded"
    assert s3.puts[0]["Bucket"] == "b" and s3.puts[0]["Key"] == "a.txt"
    assert s3.puts[0]["Body"] == b"ok"
    last = bedrock.calls[1]["messages"][2]["content"][0]["toolResult"]  # list is shared
    assert last["content"][0]["json"] == {"uri": "s3://b/a.txt"}
