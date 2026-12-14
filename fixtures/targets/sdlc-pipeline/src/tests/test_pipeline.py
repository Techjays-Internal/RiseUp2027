import os
import tempfile
import unittest
from pathlib import Path

from sdlc_pipeline.cli import main
from tests.fake_gateway import FakeGateway, reply


class PipelineTest(unittest.TestCase):
    def test_three_agents_run_in_order(self):
        tmp = tempfile.TemporaryDirectory()
        Path(tmp.name, "notes.txt").write_text("old")
        gw = FakeGateway([
            reply("", [("read_file", {"path": "notes.txt"})]),     # planner
            reply("1. Update notes.txt"),
            reply("", [("write_file", {"path": "notes.txt", "content": "new"})]),  # engineer
            reply("Updated notes.txt."),
            reply("", [("run_shell", {"command": "cat notes.txt"})]),  # tester
            reply("Ready: notes.txt says new."),
        ])
        old_env = dict(os.environ)
        old_cwd = os.getcwd()
        os.environ.update(SDLC_LLM_BASE_URL=gw.url, SDLC_LLM_API_KEY="k")
        try:
            code = main(["run", "--issue", "http://tracker.invalid/1", "--workspace", tmp.name])
        finally:
            os.chdir(old_cwd)
            os.environ.clear()
            os.environ.update(old_env)
            gw.close()
        self.assertEqual(code, 0)
        self.assertEqual(Path(tmp.name, "notes.txt").read_text(), "new")
        self.assertEqual(len(gw.requests), 6)
        # the engineer gets the planner's plan as a handoff
        eng_task = gw.requests[2]["body"]["messages"][1]["content"]
        self.assertIn("handed over from the planner", eng_task)
        self.assertIn("1. Update notes.txt", eng_task)
        # tool results flow back to the model
        self.assertEqual(gw.requests[5]["body"]["messages"][-1]["role"], "tool")
        tmp.cleanup()

    def test_step_limit(self):
        from sdlc_pipeline.agents import Planner
        from sdlc_pipeline.llm import InhouseLLM

        gw = FakeGateway([reply("", [("list_files", {})])] * 3)
        try:
            res = Planner(InhouseLLM(gw.url, "k"), max_steps=3).run("go")
        finally:
            gw.close()
        self.assertEqual(res.stopped, "step_limit")


if __name__ == "__main__":
    unittest.main()
