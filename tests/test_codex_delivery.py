"""Reproduce lost assignments, stale product approvals and unsolicited work in isolated rooms."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office, now


class Room(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.o = Office(directory.name, llm=object())
        self.addCleanup(self.o.preview_sites.shutdown)
        self.addCleanup(self.o.pool.shutdown, wait=True)
        self.o.new_project("Notebook", brief="Open notes, save and recover a draft.")

    def task(self, title, criteria, **options):
        return self.o.create_task(title, owner="Linus", state="backlog",
                                  acceptance_criteria=criteria, **options)


class Planning(Room):
    def test_reassigning_the_only_owner_leaves_the_old_outcome_assigned_or_explicitly_open(self):
        original = "Restore the last unsaved draft after a reload"
        replacement = "List saved notes in date order"
        task = self.task("Recover the last draft", [original], audience="internal")
        self.o.update_delivery_plan("Theo", "Notebook", [original, replacement], "Finish recovery")
        self.task("Attach a photograph", ["Save a photo"], audience="internal", dependencies=[task["id"]])
        try:
            self.o.revise_delivery_task("Theo", task["id"], "Implement the sorted list instead.",
                                        [replacement], [], "Linus", task["version"])
        except ValueError:
            self.assertIn(original, self.o.task(task["id"])["acceptance_criteria"])
            return
        # The original dashboard already contained the claim. Its presence there alone
        # could not prevent the observed loss of the restart assignment.
        open_tasks = [t for t in self.o.tasks if t["state"] not in ("done", "cancelled")]
        assigned = any(original in t["acceptance_criteria"] for t in open_tasks)
        dashboard = self.o.delivery_dashboard()
        pending = {key: value for key, value in dashboard.items()
                   if any(part in key for part in ("pending", "unassigned", "displaced", "unfulfilled", "remainder"))}
        self.assertTrue(assigned or original in json.dumps(pending),
                        "A displaced outcome needs a successor or a visible unresolved obligation")
        if original not in task["acceptance_criteria"]:
            self.assertNotEqual(task["title"], "Recover the last draft")

    def test_clarifying_the_method_keeps_the_assignment(self):
        original = "Restore the last unsaved draft after a reload"
        task = self.task("Recover the last draft", [original], audience="internal")
        self.o.revise_delivery_task("Theo", task["id"], "Use the local cache to restore after reload.",
                                    [original], [], "Linus", task["version"])
        self.assertEqual([t["id"] for t in self.o.tasks if original in t["acceptance_criteria"]], [task["id"]])


class Messages(Room):
    def stopped(self, title):
        task = self.task(title, ["Show the saved note"], audience="internal")
        task.update(resume_required=True, error="Interrupted")
        return task

    def message(self, text, topic=None):
        with self.o.lock:
            self.o._resume_from_dm(dict(id="question", sender="Theo", text=text,
                                        task_id=topic["id"] if topic else None), self.o.agents["Linus"])

    def test_status_question_about_a_stopped_task_does_not_resume_it(self):
        task = self.stopped("Sync notes")
        version = task["version"]
        self.message("Is the last saved result still available?", task)
        self.assertEqual((task["state"], task["version"], task.get("dm_resumes", [])),
                         ("backlog", version, []))

    def test_explicit_hold_on_the_topic_is_respected(self):
        task = self.stopped("Sync notes")
        self.message(f"Do not resume #{task['id']}. Please report your last result.", task)
        self.assertEqual(task["state"], "backlog")
        self.assertTrue(task.get("resume_required"))

    def test_restart_as_a_product_noun_does_not_schedule_a_task(self):
        task = self.stopped("Sync notes")
        self.message(f"Which browser restart caused the failure in #{task['id']}?")
        self.assertEqual(task["state"], "backlog")

    def test_explicit_target_wins_over_the_discussion_topic(self):
        first = self.stopped("Sync notes")
        other = self.stopped("Preview pictures")
        self.message(f"Please resume #{first['id']}. Leave this other task on hold.", other)
        self.assertEqual((first["state"], other["state"]), ("todo", "backlog"))

    def test_a_clear_request_about_the_current_task_still_works(self):
        task = self.stopped("Sync notes")
        self.message("Please resume this task from its checkpoint.", task)
        self.assertEqual(task["state"], "todo")
        self.assertEqual(len(task["dm_resumes"]), 1)


class Builds(Room):
    START = "The notebook opens"
    EXPORT = "The notebook exports JSON"
    OBSERVED = "1: Clicking Open showed the notebook and the list of saved notes."

    def setUp(self):
        super().setUp()
        (self.o.workspace / "index.html").write_text('<button id="open">Open</button>')

    def review(self, criteria):
        self.o.update_delivery_plan("Theo", "Notebook", criteria, "Show the working build")
        task = self.task("Final notebook", criteria, delivery_scope="final", audience="customer")
        task.update(state="review", preview="index.html", review=dict(status="running"),
                    evidence=[dict(kind="file", path="index.html")])
        observed = dict(passed=True, errors=[], target="implementation",
                        steps=[dict(action="click", selector="#open", passed=True),
                               dict(action="assert", expression="notebookOpened", expected=True, passed=True)])
        run = dict(id="qa", agent="Riley", kind="review", task_id=task["id"], task_version=task["version"],
                   created=now(), status="running", cancel=False, trace=[], source_files=self.o.review_sources(task),
                   read_paths=[], browser_checks=[observed])
        self.o.runs[run["id"]] = run
        finish = self.o.tools_for(self.o.agents["Riley"], run)["finish_review"]
        return task, run, finish

    def complete(self, run):
        self.o._complete(self.o.agents["Riley"], run, "Review complete.")
        run["status"] = "completed"

    def test_extending_the_brief_after_a_pass_requires_the_new_outcome(self):
        task, run, finish = self.review([self.START])
        finish("pass", "Opening succeeded.", verified=[self.OBSERVED])
        self.complete(run)
        self.assertTrue(self.o.review_ready(task))
        self.assertFalse(self.o.final_delivery_blockers(task))
        self.o.update_delivery_plan("Theo", "Notebook", [self.START, self.EXPORT], "Test exporting")
        self.assertIn(self.EXPORT, task["acceptance_criteria"])
        self.assertTrue(not self.o.review_ready(task) or self.o.final_delivery_blockers(task),
                        "The old pass cannot authorize an additional unobserved requirement")

    def test_a_changed_file_actually_read_by_the_reviewer_invalidates_its_credit(self):
        extra = self.o.workspace / "plugins" / "open.py"
        extra.parent.mkdir()
        extra.write_text("available = True")
        task, run, finish = self.review([self.START, self.EXPORT])
        self.o._bind_read(run, "plugins/open.py")
        self.assertIn("plugins/open.py", run["source_files"])
        finish("blocked", "Opening was verified. Export remains untested.", verified=[self.OBSERVED])
        self.complete(run)
        self.assertIn(1, self.o.final_verified(task))
        extra.write_text("available = False")
        self.assertNotIn(1, self.o.final_verified(task))

    def test_changing_only_the_published_command_changes_the_build_identity(self):
        task, _, _ = self.review([self.START])
        script = self.o.workspace / "app.py"
        script.write_text("print('Ready')")
        task.update(preview="", program=dict(command="python app.py --demo"))
        first = self.o.final_build(task)
        task["program"]["command"] = "python app.py --real"
        self.assertNotEqual(self.o.final_build(task), first)

    def test_an_explicitly_wrong_number_cannot_be_positional_evidence(self):
        task, run, finish = self.review([self.START, self.EXPORT])
        try:
            finish("pass", "Complete.", verified=["3: Clicking Open showed the list of notes.",
                                                  "4: Clicking Export saved a JSON file with all notes."])
        except ValueError:
            return
        self.assertNotEqual(run.get("verdict", {}).get("verdict"), "pass")

    def test_the_checkpoint_must_not_freeze_a_later_unreviewed_edit(self):
        task, run, _ = self.review([self.START])
        task.update(delivery_scope="task", audience="internal", state="done", accepted_by="team",
                    review=dict(status="complete", verdict="pass", source_files=run["source_files"]))
        self.o.project["delivery_plan"]["integration_task_id"] = task["id"]
        old = (self.o.workspace / "index.html").read_text()
        (self.o.workspace / "index.html").write_text("Broken after review")
        snapshot = self.o.freeze_checkpoint(task, run)
        if snapshot:
            self.assertEqual((self.o.workspace / snapshot["preview"]).read_text(), old)
        else:
            self.assertFalse(self.o.project.get("checkpoint"))


if __name__ == "__main__":
    unittest.main()
