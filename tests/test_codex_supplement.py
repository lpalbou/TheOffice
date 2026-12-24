"""Proposal-only exercise of evidence handoff, replay, and the copy a customer accepts."""
import json
import unittest
from unittest.mock import patch

import test_codex_items as items
import test_codex_rounds as rounds
from theoffice.collaboration_policy import allowed_tools
from theoffice.task_experiments import reconcile_experiments
from theoffice.engine import now, resume_targets
import theoffice.content_plan as content_plan


class DirectRequest(unittest.TestCase):
    def test_future_and_quoted_work_waits_for_a_real_request(self):
        for text in ("Resume #12 after I approve.", "If ready, please resume #12.",
                     "Please resume #12 tomorrow.", "This is an example: resume #12",
                     "Riley said: resume #12", "Could you resume it when the blocker clears?"):
            with self.subTest(text=text):
                self.assertEqual(resume_targets(text, 7), set())

    def test_clear_request_with_excluded_card_and_separate_topic(self):
        self.assertEqual(resume_targets("Please resume #12 but not #13.", 7), {12})
        self.assertEqual(resume_targets("Resume #12 and #13 from the checkpoint.", 7), {12,13})


class Handoff(unittest.TestCase):
    def setUp(self):
        fixture = items.ItemAcceptance()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.o = fixture.office
        self.t, self.run, _ = fixture.start()
        self.agent = self.o.agents["Linus"]
        self.prior = self.o.base_task()
        self.other = self.o.create_task("Other scope", owner="Ada", state="backlog")
        self.t["dependencies"] = [self.prior["id"]]
        for task in (self.t, self.prior, self.other):
            key = "tested-" + str(task["id"])
            self.o.runs[key] = dict(id=key, agent="Linus", kind="task", task_id=task["id"],
                                    task_version=task["version"], created=now(), status="completed", trace=[
                dict(kind="tool_call", name="browser_test", tool_call_id=key, time=now(),
                     arguments=dict(actions=[dict(action="click", selector="#open-menu")])),
                dict(kind="tool_result", name="browser_test", tool_call_id=key, time=now(),
                     text=json.dumps(dict(passed=True, steps=[dict(action="click", passed=True)])))])
        reconcile_experiments(self.o.tasks, self.o.runs)
        self.t["progress"] = dict(summary="Menu opens after two clicks.", blocker="Panel covers export.",
                                  next_step="Try the smaller viewport.", status="blocked")
        self.run["task_version"] = self.t["version"]
        self.names = allowed_tools(self.agent, self.run, self.t)
        self.tools = self.o.tools_for(self.agent, self.run)

    def test_partial_work_is_in_the_next_assignment(self):
        handoff = self.o.item_request(self.t) + self.o.item_context(self.t, self.run)
        for key in ("summary", "blocker", "next_step"):
            self.assertIn(self.t["progress"][key], handoff)
        self.assertIn(self.t["experiments"][-1]["id"], handoff)
        self.assertNotIn(self.other["experiments"][-1]["id"], handoff)
        self.assertNotIn("#open-menu", handoff, "Do not eagerly dump raw requests.")

    def test_item_can_retrieve_its_own_or_direct_prerequisite_experiment(self):
        self.assertIn("task_experiments", self.names)
        for task in (self.t, self.prior):
            entry = task["experiments"][-1]["id"]
            got = json.loads(self.tools["task_experiments"](task["id"], experiment_id=entry))
            self.assertEqual(got["experiment"]["id"], entry)
            self.assertEqual(got["call"]["arguments"]["actions"][0]["selector"], "#open-menu")
        self.assertFalse(self.names & {"send_dm", "project_info", "create_task", "manage_task"})

    def test_item_cannot_read_arbitrary_different_work_through_the_lookup(self):
        if "task_experiments" in self.names:
            with self.assertRaises(ValueError):
                self.tools["task_experiments"](self.other["id"], experiment_id=self.other["experiments"][-1]["id"])

    def test_manager_sees_an_advisory_across_resumes_and_a_real_change_clears_it(self):
        seq = []
        for i in range(3):
            r = dict(id=f"attempt{i}", agent="Linus", task_id=self.t["id"], task_version=i+1, kind="task",
                     task_submission=dict(status="blocked"), trace=[], usage=dict(input_tokens=4300),
                     created=f"2101-07-12T10:0{i}:00+00:00", finished=f"2101-07-12T10:0{i}:50+00:00")
            seq.append(r)
            self.o.runs[r["id"]] = r
            if i < 2: self.assertEqual(content_plan.retry_advice(self.t, seq), "")
        request = self.o._plan_steps([self.t], [self.t])
        self.assertIn("3 consecutive blocked attempts", request)
        self.assertIn("12,900", request)
        self.assertIn("task_experiments", request)
        seq[-1]["trace"] = [dict(kind="tool_result", name="edit_file", text="ERROR: no exact match")]
        self.assertIn("3 consecutive", content_plan.retry_advice(self.t, seq))
        seq[-1]["trace"][0]["text"] = "file updated"
        self.assertEqual(content_plan.retry_advice(self.t, seq), "")
        self.assertEqual(self.t["state"], "ongoing")


class CheckedCopy(unittest.TestCase):
    def setUp(self):
        self.f = rounds.BuildRound()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.o = self.f.o

    def finish(self, *, incomplete=False, last=False):
        f = self.f
        run, finish = f.review(f.start_check(last=last))
        if incomplete:
            finish([dict(asks=f.OPEN, ok=False, observed="Screen blank on first use.")])
        else:
            finish(f.good())
        f.end_review(run)
        self.o._round_tick()

    def test_live_edit_does_not_replace_or_block_acceptance_of_the_measured_copy(self):
        self.finish()
        task = self.o.final_task()
        before = self.f.entry.read_bytes()
        self.f.entry.write_text("A later unchecked version")
        shown = self.o.prepare_presentation(task["id"])
        self.assertEqual(self.o.path(shown["preview"]).read_bytes(), before)
        self.o.update_task(task["id"], dict(state="done", presentation_id=shown["id"]))
        saved = self.o.project["deliveries"][-1]
        self.assertEqual(saved["id"], shown["id"])
        self.assertEqual(self.o.path(saved["preview"]).read_bytes(), before)

    def test_modified_saved_bytes_cannot_be_accepted(self):
        self.finish()
        task = self.o.final_task()
        shown = self.o.prepare_presentation(task["id"])
        self.o.path(shown["preview"]).write_text("damaged during storage")
        with self.assertRaises(ValueError):
            self.o.update_task(task["id"], dict(state="done", presentation_id=shown["id"]))

    def test_failed_checks_and_acceptance_survive_reopen_as_separate_facts(self):
        self.finish(incomplete=True, last=True)
        task = self.o.final_task()   # delivered after the rounds with its limits; the customer is not asked
        shown = self.o.prepare_presentation(task["id"])
        self.o.update_task(task["id"], dict(state="done", presentation_id=shown["id"]))
        self.o._save(force=True)
        self.o.open_project(self.o.project["id"])
        task = self.o.final_task()
        self.assertEqual(task["review"]["verdict"], "incomplete")
        self.assertEqual(task["state"], "done")
        self.assertEqual(task["delivery_id"], shown["id"])

    def test_a_build_measured_under_old_outcomes_is_not_delivered_under_new_ones(self):
        f = self.f; run, finish = f.review(f.start_check(last=True))
        finish([dict(asks=f.OPEN, ok=False, observed="Screen blank on first use.")]); f.end_review(run)
        self.o.update_delivery_plan("Theo", "Notebook", [f.OPEN, f.EXPORT], "Test both.")
        self.o._round_tick()
        self.assertIsNone(self.o.final_task())
        self.assertIsNotNone(self.o.build_check_task())

    def test_the_build_delivered_after_the_rounds_is_the_measured_page(self):
        self.finish(incomplete=True, last=True)
        self.assertTrue(self.f.record["candidate"].get("delivered"))
        final = self.o.final_task()
        self.assertEqual(final["checked_build"]["measured"], "accepted with limits"); self.assertNotEqual(final["review"]["verdict"], "pass")
        shown = self.o.prepare_presentation(final["id"])
        self.assertEqual(self.o.path(shown["preview"]).read_bytes(), self.f.entry.read_bytes())
        self.assertNotIn("checkpoint", self.o.project)

    def test_customer_program_runs_the_copy_despite_later_edits(self):
        if rounds.programs.host_sandbox_kind() not in (rounds.programs.KIND_MACOS, rounds.programs.KIND_BWRAP):
            self.skipTest("An OS sandbox is required to exercise run_program")
        f = self.f
        cli = self.o.path("main.py")
        cli.write_text("import sys\nprint('saved', sys.argv[1])\n")
        f.base.update(preview="", program=dict(command="python3 main.py"))
        check = f.start_check(last=True)
        run, finish = f.review(check)
        run.update(trace=[], browser_checks=[])
        exercise = self.o.tools_for(self.o.agents["Riley"], run)["run_program"]
        for n in range(content_plan.CHECK_USES):
            key = "test-run-" + str(n)
            args = dict(args=[str(n)], expect_output="saved " + str(n))
            run["trace"].append(dict(name="run_program", kind="tool_call", tool_call_id=key, arguments=args, time=now()))
            output = exercise(**args)
            self.assertTrue(json.loads(output)["passed"], output[:200])
            run["trace"].append(dict(name="run_program", kind="tool_result", tool_call_id=key, text=output, time=now()))
        finish([dict(asks=f.OPEN, ok=False, observed="Saved ID appears but the body is missing.")])
        f.end_review(run)
        self.o._round_tick()
        cli.write_text("print('unchecked')\n")
        task = self.o.final_task()   # delivered after the rounds: the measured copy, not the later edit
        solution = self.o.run_customer_program(task["id"], args="42")
        self.assertEqual(solution["stdout"].strip(), "saved 42")
        self.assertEqual(task["review"]["verdict"], "incomplete")

    def test_a_build_whose_copy_failed_twice_is_not_delivered(self):
        f = self.f
        check = f.start_check(last=True)
        with patch.object(self.o, "snapshot_build", side_effect=OSError("could not save")):
            for _ in range(2):
                run, finish = f.review(check)
                finish(f.good())
                f.end_review(run)
                self.o._round_tick()
        self.assertIsNone(self.o.final_task())
        self.assertEqual([q for q in self.o.project.get("customer_questions", []) if q.get("candidate") is not None], [], "the customer is not asked")
        self.assertTrue(self.o.build_check_task() or self.f.record.get("candidate", {}).get("stopped"), "checked again, or stopped after two more checks")

    def test_staged_bytes_replacing_a_source_during_copy_force_a_new_check(self):
        f = self.f
        run, finish = f.review(f.start_check())
        finish(f.good())
        original = self.o._copy_site
        def changed(staging):
            self.o.path("another.js").write_text("alert(1)")
            return original(staging)
        with patch.object(self.o, "_copy_site", side_effect=changed):
            f.end_review(run)
        self.o._round_tick()
        self.assertIsNone(self.o.final_task())
        self.assertIsNotNone(self.o.build_check_task())

    def test_failed_product_attempts_can_report_real_failures(self):
        f = self.f
        run, finish = f.review(f.start_check())
        for e in run["trace"]:
            if e["kind"] == "tool_result":
                report = json.loads(e["text"])
                report["passed"] = False
                report["steps"][-1]["passed"] = False
                e["text"] = json.dumps(report)
        finish([dict(asks=f.OPEN, ok=False, observed="No title appears on any of the six clicks.")])
        f.end_review(run)
        self.assertEqual(f.record["checks"][-1]["uses"], 0)
        self.assertFalse(f.record["checks"][-1]["clean"])

    def test_unrelated_pages_and_references_never_supply_six_uses(self):
        f = self.f
        run, finish = f.review(f.start_check())
        for attrs in [dict(page="other.html"), dict(target="approved_design")]:
            for e in run["trace"]:
                if e["kind"] == "tool_call":
                    e["arguments"] = dict(actions=e["arguments"]["actions"], **attrs)
            with self.assertRaises(ValueError):
                finish(f.good())

    def test_quoted_json_reports_are_decoded_once_and_still_validated(self):
        f = self.f
        run, finish = f.review(f.start_check())
        row = json.dumps(f.good()[0])
        with self.assertRaises(ValueError):
            finish([json.dumps(row)])
        with self.assertRaises(ValueError):
            finish([json.dumps(dict(f.good()[0], n=4))])
        finish([row])
        f.end_review(run)
        self.o._round_tick()
        self.assertTrue(f.passed_final())
