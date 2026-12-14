import sys
import types

litellm = types.ModuleType("litellm")
litellm.completion = None
sys.modules["litellm"] = litellm
