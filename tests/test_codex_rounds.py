"""Independent checks for round coverage, the measured build, and the final the customer sees."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.content_plan as content_plan
import theoffice.programs as programs
from theoffice.engine import Office, now
from theoffice.tool_offer import offer_definitions


EXPERT = [dict(test=f"Expert test {i}: a saved note opens with the text it was saved with", status="works", observed=f"Note {i} showed its saved title and body after reopening.") for i in (1, 2, 3)]


class BuildRound(unittest.TestCase):
    OPEN = "Open a saved note"
    EXPORT = "Export the open note as JSON"
    OBSERVATION = "Opening note 1 displayed its saved title and body."

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.o = Office(directory.name, llm=object())
        self.addCleanup(self.o.preview_sites.shutdown)
        self.addCleanup(self.o.pool.shutdown, wait=True)
        self.o.new_project("Notes", brief=self.OPEN)
        self.o.update_delivery_plan("Theo", "Notebook", [self.OPEN], "Open the saved note")
        self.o.project["content_plan"] = dict(rounds=0, inventory=dict(units={"query": ["titles"]}))
        self.plan = dict(id="plan", kind="audit", cancel=False)
        self.entry = self.o.path("index.html")
        self.entry.write_text("<h1>Notebook</h1>" + "".join(
            f'<button id="open{i}" onclick="document.title=\'Note {i}\'">Open {i}</button>' for i in range(1, 21)))
        self.base = self.o.create_team_task(self.plan, "Theo", "Notebook", "Linus",
                                            acceptance_criteria=[self.OPEN], independence_reason="the base")
        self.base.update(state="done", preview="index.html")
        self.o.project["delivery_plan"]["integration_task_id"] = self.base["id"]
        self.seq = 0

    @property
    def record(self):
        return self.o.project["content_plan"]

    def start_check(self, last=False):
        if last:
            self.record["rounds"] = content_plan.MAX_ROUNDS - 1
            self.record["checks"] = [
                dict(round=i, brief=[], items=[], defects=[], thin=[], clean=False)
                for i in range(1, content_plan.MAX_ROUNDS)]
        self.o.plan_items("Theo", self.plan, [])
        self.o._round_tick()
        check = self.o.build_check_task()
        self.assertIsNotNone(check)
        return check

    def review(self, check, failed=False, repeat=False):
        self.seq += 1
        check["review"] = dict(status="running")
        run = dict(agent="Riley", id=f"review-{self.seq}", kind="review", task_id=check["id"],
                   task_version=check["version"], source_files=self.o.review_sources(check), read_paths=[],
                   trace=[], browser_checks=[], cancel=False, status="running", created=now())
        self.o.runs[run["id"]] = run
        for i in range(1, content_plan.CHECK_USES + 1):
            number = 1 if repeat else i
            steps = [dict(action="click", selector=f"#open{number}"),
                     dict(action="assert", expression="document.title", expected=f"Note {number}")]
            key = f"op-{i}"
            run["trace"].append(dict(kind="tool_call", name="browser_test", tool_call_id=key, time=now(),
                                     arguments=dict(actions=steps)))
            if failed:
                output = "ERROR: browser did not open"
            else:
                report = dict(passed=True, origin="site", target="implementation", errors=[],
                              steps=[dict(s, passed=True, actual=s.get("expected")) for s in steps])
                run["browser_checks"].append(report)
                output = json.dumps(report)
            run["trace"].append(dict(kind="tool_result", name="browser_test", tool_call_id=key,
                                     time=now(), text=output))
        tools = self.o.tools_for(self.o.agents["Riley"], run)
        report = tools["finish_check"]   # every check also reports expert tests (content_plan.EXPERT_TESTS): a default keeps each case about its own subject
        finish = lambda brief, items=[], defects=[], thin=[], expert=EXPERT: report(brief, items, defects, thin, expert)
        finish._tool_definition = report._tool_definition
        return run, finish

    def good(self):
        return [dict(asks=self.OPEN, ok=True, observed=self.OBSERVATION)]

    def end_review(self, run):
        self.o._complete(self.o.agents["Riley"], run, "Round has ended.")
        run["status"] = "completed"

    def passed_final(self):
        final = self.o.final_task()
        return bool(final and self.o.review_ready(final) and not self.o.final_delivery_blockers(final))

    def test_complete_use_of_the_unchanged_build_still_reaches_the_customer(self):
        check = self.start_check()
        run, finish = self.review(check)
        finish(self.good())
        self.end_review(run)
        self.o._round_tick()
        self.assertTrue(self.passed_final())

    def test_planner_is_offered_objects_consistent_with_the_plan_validator(self):
        tools = self.o.tools_for(self.o.agents["Theo"], self.plan)
        place, = offer_definitions([tools["plan_items"]], ["plan_items"], set(tools))
        rows = place._tool_definition.parameters["items"]
        self.assertEqual(rows.get("type"), "array")
        self.assertEqual(rows["items"].get("type"), "object",
                         "The advertised item shape caused whole plans of quoted JSON to be refused")

    def test_checker_is_offered_objects_for_all_four_report_arrays(self):
        run, finish = self.review(self.start_check())
        tools = self.o.tools_for(self.o.agents["Riley"], run)
        check, = offer_definitions([finish], ["finish_check"], set(tools))
        for name in ("brief", "items", "defects", "thin"):
            with self.subTest(field=name):
                rows = check._tool_definition.parameters[name]
                self.assertEqual(rows.get("type"), "array")
                self.assertEqual(rows["items"].get("type"), "object",
                                 "The validator requires objects, but the offered schema requests strings")

    def test_reminder_after_a_prose_check_names_the_tool_this_reviewer_can_call(self):
        requests = []

        class Capture:
            def generate(self, *args, **kwargs):
                requests.append((str(kwargs["messages"][-1]), {t.__name__ for t in kwargs["tools"]}))
                return SimpleNamespace(content="Still verifying the last requirement.", tool_calls=[],
                                       finish_reason="stop", metadata={})

        task = self.start_check()
        self.o.injected_llm = Capture()
        with self.o.lock:
            task["review"]["status"] = "running"
            run = self.o._start(self.o.agents["Riley"], self.o.check_request(task), "review", task["id"])
        self.o.pool.shutdown(wait=True)
        self.assertGreaterEqual(len(requests), 2, run.get("error"))
        prompt, tools = requests[1]
        self.assertIn("finish_check", tools)
        self.assertIn("finish_check", prompt)
        self.assertNotIn("Call finish_review", prompt)

    def test_failed_calls_are_not_uses_of_the_product(self):
        check = self.start_check()
        run, finish = self.review(check, failed=True)
        try:
            finish(self.good())
        except ValueError:
            return
        self.end_review(run)
        self.o._round_tick()
        self.assertFalse(self.passed_final())

    def test_omitting_a_dashboard_outcome_cannot_give_it_a_pass(self):
        self.o.update_delivery_plan("Theo", "Notebook", [self.OPEN, self.EXPORT], "Test both outcomes")
        check = self.start_check()
        run, finish = self.review(check)
        try:
            finish(self.good())
        except ValueError:
            return
        self.end_review(run)
        self.o._round_tick()
        self.assertFalse(self.passed_final())

    def test_missing_observations_on_the_last_round_cannot_be_a_qa_pass(self):
        check = self.start_check(last=True)
        for _ in range(2):
            run, _ = self.review(check, failed=True)
            self.end_review(run)
        self.o._round_tick()
        self.assertFalse(self.passed_final())
        self.assertNotEqual((check.get("review") or {}).get("verdict"), "pass")

    def test_a_known_broken_required_journey_may_be_shown_but_cannot_be_a_pass(self):
        check = self.start_check(last=True)
        run, finish = self.review(check)
        finish([dict(asks=self.OPEN, ok=False, observed="Saved note is blank after clicking Open.")],
               defects=[dict(title="Lost draft", severity="high", where="Open", steps="Click Open")])
        self.end_review(run)
        self.o._round_tick()
        final = self.o.final_task()   # delivered after the rounds, with its limits; never a pass
        self.assertEqual((final["checked_build"]["measured"], final["review"]["verdict"]), ("accepted with limits", "incomplete"))
        self.assertIn("Lost draft", str(final["review"].get("limits")))

    def test_a_lower_severity_observation_is_not_erased_by_a_clean_verdict(self):
        check = self.start_check()
        run, finish = self.review(check)
        finish(self.good(), defects=[dict(title="Clipped timestamps", severity="medium",
                                         where="History", steps="Open the notebook")])
        self.end_review(run)
        self.o._round_tick()
        if self.passed_final():
            final = self.o.final_task()
            self.assertIn("Clipped timestamps", str(final["review"].get("limits")) + final["context"])

    def test_the_final_cannot_swap_in_files_edited_after_a_clean_check(self):
        check = self.start_check()
        run, finish = self.review(check)
        measured = self.entry.read_text()
        finish(self.good())
        self.end_review(run)
        self.entry.write_text("<h1>Broken edit</h1>")
        self.o._round_tick()
        if self.passed_final():
            final = self.o.final_task()
            preview = (final.get("presentation") or {}).get("preview") or final["preview"]
            self.assertEqual(self.o.path(preview).read_text(), measured)

    def test_two_plan_calls_must_not_drop_the_first_group_from_review(self):
        first = dict(title="Find matching titles", file="title_search.js", owner="Ada", kind="query",
                     build="Find all matching titles, skipping archived notes. Check that two saved titles appear.")
        other = dict(first, title="Find dates", file="dates.js", owner="Mara")
        self.o.plan_items("Theo", self.plan, [first])
        accepted = self.o.open_items()
        self.assertEqual(len(accepted), 1)
        first_id = accepted[0]["id"]
        try:
            self.o.plan_items("Theo", self.plan, [other])
        except ValueError:
            pass
        planned = {item["id"] for item in self.o.open_items()}
        for item in self.o.open_items():
            item["state"] = "done"
        self.o._round_tick()
        check = self.o.build_check_task()
        self.assertIn(first_id, check["build_check"]["items"])
        self.assertEqual(set(check["build_check"]["items"]), planned)

    def finish_if_allowed(self, run, finish, brief):
        try:
            finish(brief)
        except ValueError:
            return
        self.end_review(run)
        self.o._round_tick()
        self.assertFalse(self.passed_final())

    def test_six_identical_uses_are_a_single_measurement(self):
        run, finish = self.review(self.start_check(), repeat=True)
        self.finish_if_allowed(run, finish, self.good())

    def test_failed_browser_assertions_cannot_prove_a_clean_product(self):
        run, finish = self.review(self.start_check())
        results = iter(run["browser_checks"])
        for event in run["trace"]:
            if event["kind"] == "tool_result":
                report = next(results)
                report.update(passed=False)
                report["steps"][-1].update(passed=False, actual="Blank")
                event["text"] = json.dumps(report)
        self.finish_if_allowed(run, finish, self.good())

    def test_trivial_diagnostics_without_opening_the_product_do_not_earn_a_pass(self):
        if programs.host_sandbox_kind() not in (programs.KIND_MACOS, programs.KIND_BWRAP):
            self.skipTest("An OS sandbox is required to exercise run_check")
        run, finish = self.review(self.start_check())
        tools = self.o.tools_for(self.o.agents["Riley"], run)
        if "run_check" not in tools:
            return
        run.update(trace=[], browser_checks=[])
        for n in range(content_plan.CHECK_USES):
            args = dict(command=f"python3 -c 'print({n})'")
            key = f"op-{n}"
            run["trace"].append(dict(kind="tool_call", name="run_check", tool_call_id=key,
                                     arguments=args, time=now()))
            result = tools["run_check"](**args)
            self.assertTrue(json.loads(result)["passed"])
            run["trace"].append(dict(kind="tool_result", name="run_check", tool_call_id=key,
                                     text=result, time=now()))
        self.finish_if_allowed(run, finish, self.good())

    def test_same_criterion_twice_cannot_cover_a_different_one_by_renumbering(self):
        self.o.update_delivery_plan("Theo", "Notebook", [self.OPEN, self.EXPORT], "Test both outcomes")
        run, finish = self.review(self.start_check())
        first = self.good()[0]
        self.finish_if_allowed(run, finish, [dict(first, n=1), dict(first, n=2)])

    def test_change_between_last_measurement_and_close_cannot_get_the_pass(self):
        run, finish = self.review(self.start_check())
        measured = self.entry.read_text()
        finish(self.good())
        self.entry.write_text("<p>Broken</p>")
        self.end_review(run)
        self.o._round_tick()
        if self.passed_final():
            final = self.o.final_task()
            opened = (final.get("presentation") or {}).get("preview") or final["preview"]
            self.assertEqual(self.o.path(opened).read_text(), measured)

    def test_a_failed_snapshot_cannot_fall_back_to_a_later_unchecked_edit(self):
        run, finish = self.review(self.start_check())
        measured = self.entry.read_text()
        finish(self.good())
        with patch.object(self.o, "snapshot_build", side_effect=OSError("test interrupted copy")):
            self.end_review(run)
        self.entry.write_text("<p>Unverified edit</p>")
        self.o._round_tick()
        if self.passed_final():
            final = self.o.final_task()
            opened = (final.get("presentation") or {}).get("preview") or final["preview"]
            self.assertEqual(self.o.path(opened).read_text(), measured)

    def test_new_requirement_after_review_cannot_inherit_the_pass(self):
        run, finish = self.review(self.start_check())
        finish(self.good())
        self.end_review(run)
        self.o.update_delivery_plan("Theo", "Notebook", [self.OPEN, self.EXPORT], "Test both outcomes")
        self.o._round_tick()
        self.assertFalse(self.passed_final())

    def test_a_broken_build_delivered_after_the_rounds_keeps_its_verdict_apart_from_qa(self):
        run, finish = self.review(self.start_check(last=True))
        finish([dict(asks=self.OPEN, ok=False, observed="Saved note stays blank after clicking Open.")])
        self.end_review(run)
        self.o._round_tick()
        self.assertEqual([q for q in self.o.project.get("customer_questions", []) if q.get("candidate") is not None], [], "the customer is not asked")
        final = self.o.final_task()
        self.assertIsNotNone(final, "delivered as it stands")
        self.assertNotEqual((final.get("review") or {}).get("verdict"), "pass"); self.assertIn("delivered as it stands", final["context"])


if __name__ == "__main__":
    unittest.main()
