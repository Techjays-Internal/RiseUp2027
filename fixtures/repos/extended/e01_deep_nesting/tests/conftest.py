import sys
import types

openai = types.ModuleType("openai")
openai.OpenAI = object
sys.modules["openai"] = openai
