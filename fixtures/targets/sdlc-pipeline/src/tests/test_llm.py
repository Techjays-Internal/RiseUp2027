import unittest

from sdlc_pipeline.llm import InhouseLLM, LLMError
from tests.fake_gateway import FakeGateway, reply


class InhouseLLMTest(unittest.TestCase):
    def test_parses_text_tool_calls_and_usage(self):
        gw = FakeGateway([reply("hi", [("read_file", {"path": "a.py"})], tokens=(12, 3))])
        try:
            llm = InhouseLLM(gw.url, "k", "gpt-test")
            out = llm.complete([{"role": "user", "content": "x"}], tools=[{"type": "function"}])
        finally:
            gw.close()
        self.assertEqual(out.text, "hi")
        self.assertEqual(out.tool_calls[0].name, "read_file")
        self.assertEqual(out.tool_calls[0].arguments, {"path": "a.py"})
        self.assertEqual(out.usage.total, 15)
        self.assertEqual(gw.requests[0]["path"], "/v1/chat/completions")
        self.assertEqual(gw.requests[0]["auth"], "Bearer k")
        self.assertIn("tools", gw.requests[0]["body"])

    def test_client_error_is_raised_without_retry(self):
        gw = FakeGateway([], status=401)
        try:
            with self.assertRaises(LLMError):
                InhouseLLM(gw.url, "k", retries=2).complete([{"role": "user", "content": "x"}])
        finally:
            gw.close()
        self.assertEqual(len(gw.requests), 1)

    def test_missing_base_url(self):
        with self.assertRaises(LLMError):
            InhouseLLM(base_url="", api_key="k")

    def test_as_message_round_trips_tool_calls(self):
        gw = FakeGateway([reply("", [("run_tests", {"path": "tests"})])])
        try:
            out = InhouseLLM(gw.url, "k").complete([{"role": "user", "content": "x"}])
        finally:
            gw.close()
        msg = out.as_message()
        self.assertEqual(msg["tool_calls"][0]["function"]["name"], "run_tests")


if __name__ == "__main__":
    unittest.main()
