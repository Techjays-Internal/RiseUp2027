import sys
import types

boto3 = types.ModuleType("boto3")
boto3.client = lambda name, **kw: None
sys.modules["boto3"] = boto3
