"""The replan advertised to Theo must accept a valid structured replacement."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office


class Replan(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.o = Office(directory.name, llm=object())
        self.addCleanup(self.o.preview_sites.shutdown)
        self.addCleanup(self.o.pool.shutdown, wait=True)
        self.o.new_project("Reports", brief="Export and reopen a report.")
        self.old = self.o.create_task("Original export", owner="Linus", state="backlog")
        self.old["state"] = "cancelled"
        self.unaffected = self.o.create_task("Filter", owner="Mara", state="backlog")
        self.unaffected.update(state="done", accepted_by="team")
        self.new = self.o.create_task("New export", owner="Linus", state="backlog")
        self.new.update(state="done", accepted_by="team")
        self.last = self.o.create_task("Open the exported result", owner="Linus", state="todo",
                                       dependencies=[self.unaffected["id"], self.old["id"]])
        self.run = dict(id="replan", agent="Theo", kind="orchestration", task_id=self.last["id"],
                        task_version=self.last["version"], cancel=False, status="running",
                        consulted_success=["Linus", "Riley"], trace=[])
        with patch.object(self.o, "_start", return_value=self.run):
            self.o.recover_orchestration()
        self.assertEqual(self.last["orchestration_recovery"]["reason"], "dependency")
        self.o.runs[self.run["id"]] = self.run
        self.tool = self.o.tools_for(self.o.agents["Theo"], self.run)["resolve_stall"]

    def test_an_explicit_id_and_a_reason_are_sufficient_without_an_additional_prose_field(self):
        previous = self.last["version"]
        self.tool(action="replan", rationale="The reviewed export replaces the cancelled export.",
                  replacement_ids=[self.new["id"]])
        self.assertEqual(self.last["dependencies"], [self.unaffected["id"], self.new["id"]])
        self.assertEqual(self.last["version"], previous + 1)
        self.assertEqual(self.old["state"], "cancelled")
        self.assertEqual(self.last["orchestration_recovery"]["replaced_dependencies"],
                         {self.old["id"]: self.new["id"]})

    def test_replacement_is_never_guessed_from_a_reason(self):
        before = list(self.last["dependencies"])
        with self.assertRaises(ValueError):
            self.tool(action="replan", rationale=f'Try task #{self.new["id"]}.')
        self.assertEqual(self.last["dependencies"], before)

    def test_a_replacement_cannot_introduce_a_cycle(self):
        self.new.update(dependencies=[self.last["id"]])
        with self.assertRaisesRegex(ValueError, "cycle"):
            self.tool(action="replan", rationale="Try the new export.", replacement_ids=[self.new["id"]])


if __name__ == "__main__":
    unittest.main()
