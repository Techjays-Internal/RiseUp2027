import sys
import types

sys.modules["litellm"] = types.ModuleType("litellm")
sys.modules["litellm"].completion = None
