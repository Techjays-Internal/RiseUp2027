import sys
import types

sys.modules["openai"] = types.ModuleType("openai")
sys.modules["openai"].OpenAI = object
