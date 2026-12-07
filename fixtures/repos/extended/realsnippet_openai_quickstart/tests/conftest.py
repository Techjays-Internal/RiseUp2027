import sys
import types


class FakeOpenAI:
    def __init__(self, api_key=None):
        self.api_key = api_key
        self.responses = types.SimpleNamespace(create=None)
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=None))


sys.modules["openai"] = types.ModuleType("openai")
sys.modules["openai"].OpenAI = FakeOpenAI
