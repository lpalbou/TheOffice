"""A builder must receive the same progress contract in every part of the actual request."""
from types import SimpleNamespace
import unittest

from abstractcore.tools.handler import UniversalToolHandler
import test_codex_items as items
from theoffice.tool_offer import offer_definitions


class BuilderContract(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = items.ItemAcceptance()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.o = fixture.office
        self.base = self.o.base_task()

    def exercise(self,task,limit=50):
        captured = []
        class Capture:
            def generate(self,*args,**kw):
                captured.append((kw["system_prompt"],str(kw["messages"]),
                    next(t for t in kw["tools"] if t.__name__=="report_progress")))
                return SimpleNamespace(content="Continuing the next file.", tool_calls=[],finish_reason="stop",metadata={})
        o = self.o
        o.injected_llm = Capture()
        agent = o.agents[task["owner"]]
        agent["turn_limit"] = limit
        with o.lock:
            task.update(state="ongoing")
            run = o._start(agent, o.item_request(task) if task.get("item") else "TASK: Write the implementation.", "task", task["id"])
        o.pool.shutdown(wait=True)
        self.assertGreaterEqual(len(captured),2,run.get("error"))
        return captured,run

    def assert_contract(self,captured):
        handler = UniversalToolHandler("gpt-4o")
        for system,messages,tool in captured:
            for value in (system,messages):
                self.assertNotRegex(value.replace("\\",""),r"""status\s*=\s*['"]?working\b""")
            field=tool._tool_definition.parameters["status"]
            self.assertNotIn("default",field)
            self.assertEqual(set(field["enum"]),{"ready","blocked"})
            self.assertIn("status",tool._tool_definition.to_dict()["required_args"])
            native, = handler.prepare_tools_for_native([tool])
            schema = native["function"]["parameters"]
            self.assertIn("status",schema["required"])
            self.assertEqual(set(schema["properties"]["status"]["enum"]),{"ready","blocked"})

    def test_base_contract_is_consistent_in_the_system_assignment_and_followup(self):
        captured,_ = self.exercise(self.base)
        self.assert_contract(captured)

    def test_real_three_turn_reminder_also_matches_the_base_tool(self):
        captured,run = self.exercise(self.base,limit=2)
        self.assertTrue(any(e.get("kind")=="turn_limit_reminder" for e in run["trace"]),run.get("steps"))
        self.assert_contract(captured)

    def test_half_way_through_its_sitting_a_base_that_was_never_run_is_told_to_run_it(self):
        seen = []
        class Writing:
            def generate(self,*args,**kw):
                seen.append(str(kw["messages"]))
                return SimpleNamespace(content="",tool_calls=[dict(name="list_files",arguments={},call_id=f"c{len(seen)}")],finish_reason="stop",metadata={})
        o = self.o; o.injected_llm = Writing(); agent = o.agents[self.base["owner"]]; agent["turn_limit"] = 4          # a base gets twice the turn limit: eight turns
        with o.lock:
            self.base.update(state="ongoing"); run = o._start(agent,"TASK: Write the implementation.","task",self.base["id"])
        o.pool.shutdown(wait=True)
        notes=[e for e in run["trace"] if e.get("kind")=="sitting_half"]
        self.assertEqual(len(notes),1,run.get("steps"))
        self.assertIn("HALF OF THIS SITTING IS USED (0 file writes so far, and the product has not been run once from its entry point).",notes[0]["text"])
        self.assertIn("From now on add nothing new. Run the product from its entry point",notes[0]["text"])
        self.assertFalse(any("HALF OF THIS SITTING" in messages for messages in seen[:4]),"not before half")
        self.assertGreaterEqual(sum("HALF OF THIS SITTING" in messages for messages in seen[4:]),3,"and it stays in the conversation for the turns that follow")

    def test_half_way_through_its_sitting_an_item_is_told_to_finish_and_report(self):
        seen = []
        class Writing:
            def generate(self,*args,**kw):
                seen.append(str(kw["messages"]))
                return SimpleNamespace(content="",tool_calls=[dict(name="list_files",arguments={},call_id=f"c{len(seen)}")],finish_reason="stop",metadata={})
        t,_,_ = self.fixture.start(); o = self.o; o.injected_llm = Writing(); agent = o.agents[t["owner"]]; agent["turn_limit"] = 8
        for r in list(o.runs.values()):
            if r.get("task_id")==t["id"]: r["status"]="stopped"
        with o.lock:
            t.update(state="ongoing"); run = o._start(agent,o.item_request(t),"task",t["id"])
        o.pool.shutdown(wait=True)
        notes=[e for e in run["trace"] if e.get("kind")=="sitting_half"]
        self.assertEqual(len(notes),1,run.get("steps"))
        self.assertIn("HALF OF THIS SITTING IS USED (0 file writes so far, and the product has not been run once from its entry point). An item is one sitting",notes[0]["text"])
        self.assertIn("do not write further tests of your own",notes[0]["text"])
        self.assertFalse(any("HALF OF THIS SITTING" in m for m in seen[:4]),"not before half")

    def _runs_out(self, task, selfcheck):
        seen = []
        class Writing:
            def generate(self,*args,**kw):
                seen.append(1)
                return SimpleNamespace(content="",tool_calls=[dict(name="list_files",arguments={},call_id=f"c{len(seen)}")],finish_reason="stop",metadata={})
        o = self.o; o.injected_llm = Writing(); o.run_selfcheck = lambda: selfcheck; agent = o.agents[task["owner"]]; agent["turn_limit"] = 4
        for r in list(o.runs.values()):
            if r.get("task_id")==task["id"]: r["status"]="stopped"
        with o.lock:
            task.update(state="ongoing"); run = o._start(agent,o.item_request(task),"task",task["id"])
        o.pool.shutdown(wait=True); o.pool = __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=4)
        return run

    def test_an_item_that_uses_all_its_turns_is_submitted_by_the_office_when_the_self_check_passes(self):
        # Three of three core item runs on a local model ended at 50 turns with their own checks green and no report made: hours of passing work parked.
        t,_,_ = self.fixture.start()
        self.fixture.write(t["item"]["file"], "queries.paths = () => [1,2]")
        passing = dict(ok=True, units={"query": ["neighbours", "paths"]}, used={}, failed=[], error="", output="", missing=False, note="")
        run = self._runs_out(t, passing)
        self.assertEqual((run["status"], t["state"], t["accepted_by"]), ("completed", "done", "self-check"), run.get("error"))
        self.assertTrue(any(e.get("kind")=="office_submission" and e.get("ok") for e in run["trace"]))
        self.assertTrue(any(f"#{t['id']}: its run used all 4 turns without reporting ready, so the office ran the product's self-check" in e["text"] for e in self.o.events))
        self.assertEqual(run["task_submission"]["status"], "ready")

    def test_an_item_that_uses_all_its_turns_with_a_failing_self_check_is_parked_with_the_failure_named(self):
        t,_,_ = self.fixture.start()
        failing = dict(ok=False, units={"query": ["neighbours", "paths"]}, used={}, failed=[dict(unit="paths", error="paths is not a function")], error="", output="", missing=False, note="")
        run = self._runs_out(t, failing)
        self.assertEqual(run["status"], "failed"); self.assertIn("4-turn budget reached", run["error"])
        self.assertIn("The office ran the product's self-check on what is saved: The product's self-check does not pass", run["error"]); self.assertIn("paths is not a function", run["error"])
        self.assertNotEqual(t["state"], "done"); self.assertTrue(any(e.get("kind")=="office_submission" and not e.get("ok") for e in run["trace"]))

    def test_item_schema_and_ready_rejection_use_only_available_statuses(self):
        t,run,report = self.fixture.start()
        tools = self.o.tools_for(self.o.agents["Linus"],run)
        offered, = offer_definitions([report],["report_progress"],set(tools))
        self.assert_contract([("","",offered)])
        with self.assertRaises(ValueError) as err:
            report("Gaps remain.","Implement export.",status="ready",remaining_gaps=["Export is missing"])
        self.assertNotIn("status=working",str(err.exception))

    def test_invalid_or_missing_status_cannot_submit_an_item(self):
        t,run,report = self.fixture.start()
        for kwargs in ({},{"status":"working"}):
            with self.assertRaisesRegex(ValueError,"status=.ready."):
                report("Progress.","Check the entry.",**kwargs)
            self.assertFalse(run.get("task_submission"))
            self.assertEqual(t["state"],"ongoing")

    def test_item_context_sent_to_builder_also_matches_the_tool(self):
        t,_,_ = self.fixture.start()
        captured,_ = self.exercise(t)
        self.assert_contract(captured)

    def test_ordinary_task_keeps_intermediate_progress(self):
        ordinary=self.o.create_task("Follow-up",owner="Linus",state="todo",acceptance_criteria=["List rows"])
        captured,_=self.exercise(ordinary)
        system,_,tool=captured[0]
        self.assertIn('status="working"',system)
        self.assertEqual(tool._tool_definition.parameters["status"]["default"],"working")
