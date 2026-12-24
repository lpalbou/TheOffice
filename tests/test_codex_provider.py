"""Replay a rejected reasoning level with no network, retries or wall-clock races."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office


UNAVAILABLE = ("OpenAI-compatible server API error (403): This reasoning level isn't available for "
               "the selected model in your workspace. Choose an available reasoning level or another model.")


class ProviderIncidents(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.o = Office(directory.name, llm=self)
        self.addCleanup(self.o.preview_sites.shutdown)
        self.addCleanup(self.o.pool.shutdown, wait=True)
        self.o.new_project("Notebook", brief="Build a working offline note organizer.")
        for agent in self.o.agents.values():
            agent["reasoning"] = "none"
        self.calls = []
        self.pending = []
        # Queue real dispatches in order. Even a previously queued call starts after
        # the rejection is known, so a duplicate cannot be an in-flight request.
        pool = patch.object(self.o.pool, "submit", side_effect=self.enqueue)
        pool.start()
        self.addCleanup(pool.stop)

    def enqueue(self, function, *args, **kwargs):
        self.pending.append((function, args, kwargs))

    def generate(self, *args, **kwargs):
        effort = self.current_run["configuration"]["reasoning"]
        self.calls.append((self.current_run["agent"], effort))
        if effort == "none":
            raise RuntimeError(UNAVAILABLE)
        return SimpleNamespace(content="Received", tool_calls=[], finish_reason="stop", metadata={})

    def advance(self, ticks=1):
        for _ in range(ticks):
            self.o.tick()
            while self.pending:
                self.assertLess(len(self.calls), 20, "Unbounded redispatch")
                function, args, kwargs = self.pending.pop(0)
                self.current_run = args[1]
                function(*args, **kwargs)

    def new(self, title, owner):
        return self.o.create_task(title, owner=owner, state="todo", audience="internal",
                                  acceptance_criteria=["Open the " + title])

    def test_one_rejection_prevents_new_calls_by_builders_recovery_and_audit(self):
        self.new("notes", "Linus")
        self.advance()
        self.assertEqual(self.calls, [("Linus", "none")])
        self.new("editor", "Mara")
        self.advance(4)
        self.assertEqual(self.calls, [("Linus", "none")])
        self.assertFalse(any(agent.get("busy") for agent in self.o.agents.values()))

    def test_previously_queued_work_rechecks_the_setting_before_calling(self):
        self.new("notes", "Linus")
        self.new("preview", "Ada")
        self.advance()
        self.assertEqual(len(self.calls), 1)

    def test_rejection_does_not_consume_a_task_repair_or_discard_saved_work(self):
        task = self.new("notes", "Linus")
        version = task["version"]
        self.o.path("notes.txt").write_text("Saved changes")
        self.advance(4)
        self.assertEqual(self.o.path("notes.txt").read_text(), "Saved changes")
        self.assertEqual(task["version"], version)
        self.assertEqual((task.get("orchestration_recovery") or {}).get("attempts", 0), 0)
        self.assertFalse(any(r["kind"] == "orchestration" for r in self.o.runs.values()))

    def test_another_supported_setting_is_still_available(self):
        self.new("notes", "Linus")
        self.advance()
        self.o.agents["Mara"]["reasoning"] = "low"
        self.new("editor", "Mara")
        self.advance()
        self.assertIn(("Mara", "low"), self.calls)

    def test_two_rejected_settings_cannot_reenable_each_other_on_each_tick(self):
        self.o.agents["Ada"]["reasoning"] = "low"
        self.new("notes", "Linus")
        self.new("view", "Ada")

        def reject(*args, **kwargs):
            self.calls.append((self.current_run["agent"], self.current_run["configuration"]["reasoning"]))
            raise RuntimeError(UNAVAILABLE)

        with patch.object(self, "generate", side_effect=reject):
            self.advance(5)
        self.assertCountEqual([effort for _, effort in self.calls], ["low", "none"])
        self.assertTrue(self.o.agent_held("Linus"))
        self.assertTrue(self.o.agent_held("Ada"))

    def test_correcting_one_owner_resumes_the_same_assignment(self):
        self.new("notes", "Linus")
        self.advance()
        self.o.agents["Linus"]["reasoning"] = "low"
        self.advance()
        self.assertIn(("Linus", "low"), self.calls)
        self.assertTrue(self.o.agent_held("Mara"))
        self.assertFalse(self.o.agent_held("Linus"))


if __name__ == "__main__":
    unittest.main()
