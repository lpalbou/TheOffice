"""Exercise item acceptance through the real board and progress tools in temporary rooms."""

import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import theoffice.content_plan as content_plan
from theoffice.engine import Office


class CheckResults(unittest.TestCase):
    def test_program_and_page_agree_when_a_failed_result_contains_a_passing_diagnostic(self):
        result = dict(ok=False, units={"query": ["paths"]}, failed=[dict(unit="paths", error="wrong endpoint")],
                      diagnostic=dict(ok=True, units={"query": ["neighbours"]}))
        page = content_plan.parse_selfcheck(result)
        self.assertFalse(page["ok"])
        for indent in (None, 2):
            with self.subTest(indent=indent):
                command = content_plan.parse_selfcheck("Starting checks\n" + json.dumps(result, indent=indent))
                self.assertEqual(command, page)

    def test_last_complete_result_wins_even_with_progress_output(self):
        good = dict(ok=True, units={"query": ["paths"]})
        text = '{"ok":false,"units":{}}\nRetrying\n' + json.dumps(good)
        self.assertEqual(content_plan.parse_selfcheck(text), content_plan.parse_selfcheck(good))


class LegacyRoom(unittest.TestCase):
    def test_a_reopened_legacy_room_gets_matching_architecture_instructions_and_criteria(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        office = Office(directory.name, llm=object())
        self.addCleanup(office.preview_sites.shutdown)
        self.addCleanup(office.pool.shutdown, wait=True)
        office.new_project("Legacy", brief="Organize notes in folders.")
        office.project.pop("content_plan", None)
        office.create_task("Collect examples", owner="Ada", state="backlog")
        office._save()
        office.open_project(office.project["id"])
        self.assertFalse(office.content_planned())
        architecture = office.create_architecture_task("Theo")
        self.assertNotIn("selfcheck.json", architecture["context"])
        self.assertNotIn("selfcheck.json", " ".join(architecture["acceptance_criteria"]))


class ItemAcceptance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.office = Office(directory.name, llm=object())
        self.addCleanup(self.office.preview_sites.shutdown)
        self.addCleanup(self.office.pool.shutdown, wait=True)
        self.office.new_project("Map", brief="Browse a graph and find neighbours and shortest paths.")
        self.office.project["content_plan"] = dict(rounds=0, inventory=dict(units={"query": ["neighbours"]}))
        self.write("docs/architecture.md", "# Graph queries\nThe only registry is query in query.js.")
        self.write("index.html", '<script src="query.js"></script>')
        self.write("query.js", "const queries = {neighbours: () => []}")
        self.theo = dict(id="plan", kind="audit", cancel=False)
        base = self.office.create_team_task(self.theo, "Theo", "Graph browser", "Linus",
                                            acceptance_criteria=["Show neighbours"], independence_reason="the base")
        base.update(state="done", preview="index.html")
        self.assertTrue(self.office.base_accepted())

    @property
    def plan(self):
        return self.office.project["content_plan"]

    def write(self, name, text):
        path = self.office.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def item(self, title="Paths", **over):
        spec = dict(title=title, owner="Linus", kind="query", file="queries/paths.js",
                    build="Find the shortest path between two nodes. Check that the direct route wins over two hops.")
        spec.update(over)
        return spec

    def start(self, spec=None):
        spec = spec or self.item()
        self.office.plan_items("Theo", self.theo, [spec])
        task = next(t for t in self.office.open_items() if t["title"] == spec["title"])
        task["state"] = "ongoing"
        self.write(spec["file"], "queries.paths = () => [1,2]")
        run = dict(id=f'run-{task["id"]}', kind="task", task_id=task["id"], task_version=task["version"],
                   agent=task["owner"], status="running", cancel=False, trace=[], submission_required=True)
        self.office.runs[run["id"]] = run
        tools = self.office.tools_for(self.office.agents[task["owner"]], run)
        return task, run, tools["report_progress"]

    def checked(self, names, failed=(), note=""):
        return patch.object(self.office, "run_selfcheck",
                            return_value=dict(ok=not failed, units={"query": list(names)},
                                              used={"query": [n for n in names if n not in failed]},
                                              failed=[dict(unit=x, error="wrong result") for x in failed],
                                              output="", missing=False, error="", note=note))

    def test_an_item_receives_customer_constraints_answered_after_the_initial_brief(self):
        requests = []

        class Capture:
            def generate(self, *args, **kwargs):
                requests.append(str(kwargs["messages"]) + kwargs["system_prompt"])
                return SimpleNamespace(content="Received", tool_calls=[], finish_reason="stop", metadata={})

        office = self.office
        answer = "Use only the fictional data. Keep every computation offline."
        office.project["customer_questions"] = [dict(id="q1", question="May we use a cloud source?",
                                                    choices=[], answer=answer)]
        office.update_delivery_plan("Theo", "Map", [answer], "Build the path query")
        self.assertIn(answer, office.architecture_spec([]))
        office.plan_items("Theo", self.theo, [self.item()])
        task = office.open_items()[0]
        office.injected_llm = Capture()
        with office.lock:
            task["state"] = "ongoing"
            run = office._start(office.agents[task["owner"]], office.item_request(task), "task", task["id"])
        office.pool.shutdown(wait=True)
        self.assertTrue(requests, run.get("error"))
        self.assertTrue(answer in requests[0], "The item never received the customer's answer")

    def assert_customer_direction_reaches_the_worker(self, recipient="Theo", echo=True, prefix="", followups=0):
        requests = []

        class Capture:
            def generate(self, *args, **kwargs):
                requests.append(str(kwargs["messages"]) + kwargs["system_prompt"])
                return SimpleNamespace(content="Received", tool_calls=[], finish_reason="stop", metadata={})

        office = self.office
        if echo:
            office.say(office.agents["Theo"], office.project["brief"], "user")
        direction = "Keep this experiment strictly offline and contact nobody outside the room."
        office.say(office.agents[recipient], prefix + direction, "user")
        for i in range(followups):
            office.say(office.agents["Theo"], f"How is the search going at step {i}?", "user")
        office.plan_items("Theo", self.theo, [self.item()])
        task = office.open_items()[0]
        office.injected_llm = Capture()
        with office.lock:
            task["state"] = "ongoing"
            run = office._start(office.agents[task["owner"]], office.item_request(task), "task", task["id"])
        office.pool.shutdown(wait=True)
        self.assertTrue(requests, run.get("error"))
        self.assertTrue(direction in requests[0], "The customer's active instruction is missing from the item request")

    def test_a_short_followup_after_the_brief_reaches_the_worker(self):
        self.assert_customer_direction_reaches_the_worker()

    def test_first_message_after_project_creation_cannot_be_assumed_to_echo_the_brief(self):
        self.assert_customer_direction_reaches_the_worker(echo=False)

    def test_decision_at_the_end_of_an_ordinary_message_reaches_the_worker(self):
        self.assert_customer_direction_reaches_the_worker(prefix="A longer explanation. " * 25)

    def test_seven_status_questions_do_not_revoke_an_earlier_instruction(self):
        self.assert_customer_direction_reaches_the_worker(followups=7)

    def test_builder_keeps_a_restriction_sent_directly_to_that_same_builder(self):
        self.assert_customer_direction_reaches_the_worker(recipient="Linus")

    def test_reminder_to_continue_an_item_does_not_require_a_refused_working_report(self):
        requests = []

        class Capture:
            def generate(self, *args, **kwargs):
                requests.append(str(kwargs["messages"][-1]))
                return SimpleNamespace(content="Still verifying the last requirement.", tool_calls=[],
                                       finish_reason="stop", metadata={})

        office = self.office
        office.plan_items("Theo", self.theo, [self.item()])
        task = office.open_items()[0]
        office.injected_llm = Capture()
        with office.lock:
            task["state"] = "ongoing"
            run = office._start(office.agents[task["owner"]], office.item_request(task), "task", task["id"])
        office.pool.shutdown(wait=True)
        self.assertGreaterEqual(len(requests), 2, run.get("error"))
        self.assertNotIn("report status=working and", requests[1])

    def test_selfcheck_leaves_the_room_lock_available_to_customer_actions(self):
        office = self.office
        available = []

        def lock_free():
            if not office.lock.acquire(blocking=False):
                return False
            office.lock.release()
            return True

        def check():
            with ThreadPoolExecutor(max_workers=1) as visitor:
                available.append(visitor.submit(lock_free).result())
            units = {"query": ["neighbours", "paths"]}
            return dict(ok=True, units=units, used=units, failed=[], output="", missing=False, error="", note="")

        class Builder:
            def generate(self, *args, **kwargs):
                submission = dict(name="report_progress", call_id="p",
                                  arguments=dict(summary="Added paths", next_step="Review", status="ready"))
                return SimpleNamespace(content="Done" if available else "", tool_calls=[] if available else [submission],
                                       finish_reason="stop" if available else "tool_calls", metadata={})

        office.plan_items("Theo", self.theo, [self.item()])
        task = office.open_items()[0]
        self.write(task["item"]["file"], "queries.paths = () => [1,2]")
        office.injected_llm = Builder()
        with patch.object(office, "run_selfcheck", side_effect=check):
            with office.lock:
                task["state"] = "ongoing"
                run = office._start(office.agents[task["owner"]], office.item_request(task), "task", task["id"])
            office.pool.shutdown(wait=True)
        self.assertTrue(available, run.get("error"))
        self.assertTrue(all(available), "Customer interventions would block behind a slow self-check")

    def test_a_missing_prerequisite_cannot_leave_its_assembler_runnable(self):
        assembler = self.item("Menu", kind="core", owner="Ada", file="index.html", after=["Paths"])
        missing = self.item(owner="Unknown")
        try:
            self.office.plan_items("Theo", self.theo, [missing, assembler])
        except ValueError:
            pass
        self.assertFalse(any(t["title"] == "Menu" and t["state"] == "todo" and not t["dependencies"]
                             and not t.get("team_hold") for t in self.office.tasks))

    def test_a_forward_reference_is_resolved_or_refused_instead_of_disappearing(self):
        assembler = self.item("Menu", kind="core", owner="Ada", file="index.html", after=["Paths"])
        try:
            self.office.plan_items("Theo", self.theo, [assembler, self.item()])
        except ValueError:
            pass
        by_title = {t["title"]: t for t in self.office.open_items()}
        menu = by_title.get("Menu")
        if menu and menu["state"] == "todo" and not menu.get("team_hold"):
            self.assertIn("Paths", by_title)
            self.assertIn(by_title["Paths"]["id"], menu["dependencies"])

    def test_a_typo_in_a_registry_name_is_not_dispatched(self):
        try:
            self.office.plan_items("Theo", self.theo, [self.item(kind="qurey")])
        except ValueError:
            pass
        self.assertFalse(any(t["item"]["kind"] == "qurey" and t["state"] == "todo"
                             and not t.get("team_hold") for t in self.office.open_items()))

    def test_explicit_narrow_cannot_move_the_base_contract_off_the_base(self):
        task = self.office.base_task()
        task["state"] = "backlog"
        original = list(task["acceptance_criteria"])
        try:
            self.office.manage_delivery_task("Theo", task["id"], "narrow", "Separate the repair.",
                                             step="Make one click select a node and show the name.")
        except ValueError:
            self.assertEqual(self.office.base_task()["acceptance_criteria"], original)
            return
        step_id = task["id"]
        self.office.task(step_id)["state"] = "done"
        self.assertFalse(self.office.base_accepted(), "The narrow step cannot stand in for the whole base")
        self.assertTrue(set(original).issubset(self.office.base_task()["acceptance_criteria"]))

    def test_two_aliases_of_one_new_file_are_not_two_assignments(self):
        alias = self.item("Cities", owner="Mara", file="queries/./paths.js")
        try:
            self.office.plan_items("Theo", self.theo, [self.item(), alias])
        except ValueError:
            pass
        files = [self.office.path(t["item"]["file"]) for t in self.office.open_items()]
        self.assertEqual(len(files), len(set(files)))

    def test_two_planned_rewrites_of_the_same_core_file_have_an_order(self):
        a = self.item(kind="core", file="query.js")
        b = self.item("Routing", kind="fix", file="query.js", owner="Mara")
        try:
            self.office.plan_items("Theo", self.theo, [a, b])
        except ValueError:
            pass
        runnable = [t for t in self.office.open_items() if t["state"] == "todo"
                    and not t.get("team_hold") and not t["dependencies"]]
        self.assertLessEqual(len(runnable), 1)

    def test_an_unsuccessful_create_cannot_authorize_overwriting_a_peers_file(self):
        _, run, _ = self.start()
        _, peer, _ = self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        me = self.office.tools_for(self.office.agents["Linus"], run)
        other = self.office.tools_for(self.office.agents["Mara"], peer)
        with self.assertRaises(ValueError):
            me["write_file"]("shared.js", "x" * 500001)
        other["write_file"]("shared.js", "const city = 1")
        try:
            me["write_file"]("shared.js", "const path = 1")
        except ValueError:
            pass
        self.assertEqual(self.office.path("shared.js").read_text(), "const city = 1")

    def test_a_successful_create_is_not_permanent_ownership_after_a_peers_edit(self):
        _, run, _ = self.start()
        _, peer, _ = self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        me = self.office.tools_for(self.office.agents["Linus"], run)
        other = self.office.tools_for(self.office.agents["Mara"], peer)
        me["write_file"]("shared.js", "const city = 1")
        try:
            other["read_file"]("shared.js")
            other["edit_file"]("shared.js", "city = 1", "city = 2")
        except ValueError:
            return  # Reserving the helper for this run also prevents a collision.
        try:
            me["write_file"]("shared.js", "const city = 1, path = 3")
        except ValueError:
            pass
        self.assertIn("city = 2", self.office.path("shared.js").read_text())

    def test_a_unique_match_moved_into_another_function_requires_a_fresh_read(self):
        self.write("query.js", "function paths() {return []}")
        _, run, _ = self.start()
        _, peer, _ = self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        me = self.office.tools_for(self.office.agents["Linus"], run)
        other = self.office.tools_for(self.office.agents["Mara"], peer)
        me["read_file"]("query.js")
        other["read_file"]("query.js")
        other["edit_file"]("query.js", "paths()", "cities()")
        try:
            me["edit_file"]("query.js", "return []", "return shortestPath()")
        except ValueError:
            pass
        self.assertEqual(self.office.path("query.js").read_text(), "function cities() {return []}")

    def test_alternate_edit_forms_do_not_rewrite_the_core_in_an_item_run(self):
        _, run, _ = self.start()
        tools = self.office.tools_for(self.office.agents["Linus"], run)
        original = self.office.path("query.js").read_text()
        for kwargs in (dict(start_line=1, end_line=1, replacement="changed"),
                       dict(pattern=".+", use_regex=True, replacement="changed"),
                       dict(pattern="const", replace_all=True, replacement="let"),
                       dict(diff="--- a/query.js\n+++ b/query.js\n@@ -1 +1 @@\n-" + original + "\n+changed\n")):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    tools["edit_file"]("query.js", **kwargs)
                self.assertEqual(self.office.path("query.js").read_text(), original)

    def test_an_unchanged_inventory_does_not_prove_a_new_unit(self):
        task, run, report = self.start()
        with self.checked(["neighbours"]):
            try:
                report("Added a path query", "Review", status="ready")
            except ValueError:
                return
        self.assertFalse(self.office.submission_ready(task, run) and task.get("selfcheck", {}).get("ok"))

    def test_a_failed_peer_does_not_enter_the_accepted_inventory(self):
        task, run, report = self.start()
        self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        with self.checked(["neighbours", "paths", "cities"], failed=["cities"]):
            try:
                report("Implemented paths", "Review", status="ready")
            except ValueError:
                pass
        self.assertNotIn("cities", self.plan["inventory"]["units"].get("query", []))

    def test_a_rejected_progress_report_cannot_publish_new_units(self):
        task, run, report = self.start()
        with self.checked(["neighbours", "paths"]):
            with self.assertRaises(ValueError):
                report("", "Review", status="ready")
        self.assertEqual(self.plan["inventory"]["units"], {"query": ["neighbours"]})
        self.assertFalse(self.office.submission_ready(task, run))

    def test_a_superseded_run_cannot_publish_new_units(self):
        task, run, report = self.start()
        task["version"] += 1
        with self.checked(["neighbours", "paths"]):
            with self.assertRaises(ValueError):
                report("Implemented paths", "Review", status="ready")
        self.assertEqual(self.plan["inventory"]["units"], {"query": ["neighbours"]})

    def test_adding_only_another_builders_unit_does_not_finish_this_one(self):
        task, run, report = self.start()
        self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        with self.checked(["neighbours", "cities"]):
            try:
                report("Added a path query", "Review", status="ready")
            except ValueError:
                return
            self.office._complete(self.office.agents["Linus"], run, "Done")
        self.assertNotEqual(task["state"], "done")

    def test_two_valid_peers_visible_in_one_check_can_both_finish(self):
        paths = self.start()
        cities = self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        with self.checked(["neighbours", "paths", "cities"]):
            for task, run, report in (paths, cities):
                report(f"Added {task['title']}", "Review", status="ready")
                self.office._complete(self.office.agents[task["owner"]], run, "Done")
        self.assertEqual([x[0]["state"] for x in (paths, cities)], ["done", "done"])
        self.assertEqual(set(self.plan["inventory"]["units"]["query"]), {"neighbours", "paths", "cities"})

    def test_a_delayed_check_cannot_remove_a_completed_peers_registration(self):
        _, _, report = self.start()
        task, peer, peer_report = self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))

        def finish_peer_before_returning():
            with self.checked(["neighbours", "cities"]):
                peer_report("Added cities", "Review", status="ready")
                self.office._complete(self.office.agents["Mara"], peer, "Done")
            self.assertEqual(task["state"], "done")
            self.assertIn("cities", self.plan["inventory"]["units"]["query"])
            return dict(ok=True, units={"query": ["neighbours", "paths"]}, used={}, failed=[],
                        output="", missing=False, error="", note="")

        with patch.object(self.office, "run_selfcheck", side_effect=finish_peer_before_returning):
            try:
                report("Added paths", "Review", status="ready")
            except ValueError:
                pass
        self.assertEqual(task["state"], "done")
        self.assertIn("cities", self.plan["inventory"]["units"]["query"])

    def test_an_edit_while_the_check_runs_cannot_acquire_the_old_pass(self):
        task, run, report = self.start()

        def check_earlier_copy():
            self.write(task["item"]["file"], "throw Error('changed during check')")
            return dict(ok=True, units={"query": ["neighbours", "paths"]}, used={}, failed=[],
                        output="", missing=False, error="", note="")

        with patch.object(self.office, "run_selfcheck", side_effect=check_earlier_copy):
            try:
                report("Added paths", "Review", status="ready")
            except ValueError:
                return
        with self.checked(["neighbours", "paths"], failed=["paths"]):
            self.office._complete(self.office.agents["Linus"], run, "Done")
        self.assertNotEqual(task["state"], "done")

    def test_a_same_named_icon_cannot_substitute_for_a_missing_query(self):
        task, run, report = self.start()
        units = {"query": ["neighbours"], "icon": ["paths"]}
        result = dict(ok=True, units=units, used=units, failed=[], output="", missing=False, error="", note="")
        with patch.object(self.office, "run_selfcheck", return_value=result):
            try:
                report("Added paths", "Review", status="ready")
            except ValueError:
                return
            self.office._complete(self.office.agents["Linus"], run, "Done")
        self.assertNotEqual(task["state"], "done")

    def test_a_global_check_failure_is_not_explained_away_by_one_busy_peer(self):
        task, run, report = self.start()
        self.start(self.item("Cities", file="queries/cities.js", owner="Mara"))
        with self.checked(["neighbours", "paths", "cities"], failed=["cities"],
                          note="the page reported errors: ReferenceError: app is not defined"):
            try:
                report("Implemented paths", "Review", status="ready")
            except ValueError:
                return
        self.assertFalse(self.office.submission_ready(task, run) and task.get("selfcheck", {}).get("ok"))

    def test_a_new_item_cannot_replace_the_check_that_accepts_it(self):
        self.write("selfcheck.json", '{"run":"python verify.py"}')
        self.write("verify.py", "raise SystemExit(1)")
        task, run, report = self.start()
        tools = self.office.tools_for(self.office.agents["Linus"], run)
        tools["write_file"]("easier.py", """print('{"ok":true,"units":{"query":["neighbours","paths"]}}')""")
        tools["read_file"]("selfcheck.json")
        try:
            tools["edit_file"]("selfcheck.json", "verify.py", "easier.py")
        except ValueError:
            return
        result = dict(exit_code=0, stdout=json.dumps(dict(ok=True, units={"query": ["neighbours", "paths"]},
                                                        used={"query": ["neighbours", "paths"]})))
        with patch("theoffice.engine.programs.run", return_value=result):
            try:
                report("Implemented paths", "Review", status="ready")
            except ValueError:
                return
            self.office._complete(self.office.agents["Linus"], run, "Done")
        self.assertNotEqual(task["state"], "done")

    def test_a_pass_for_one_item_revision_cannot_finish_another(self):
        task, run, report = self.start()
        with self.checked(["neighbours", "paths"]):
            report("Implemented paths", "Review", status="ready")
        self.write(task["item"]["file"], "throw Error('changed after check')")
        with self.checked(["neighbours", "paths"], failed=["paths"]):
            self.office._complete(self.office.agents["Linus"], run, "Ready")
        self.assertNotEqual(task["state"], "done")

    def test_item_success_is_internal_and_does_not_claim_customer_acceptance(self):
        task, run, report = self.start()
        with self.checked(["neighbours", "paths"]):
            report("Implemented paths", "Review", status="ready")
            self.office._complete(self.office.agents["Linus"], run, "Ready")
        self.assertEqual(task["state"], "done")
        self.assertNotIn("you have accepted", self.office.customer_status(task)["message"].lower())


if __name__ == "__main__":
    unittest.main()
