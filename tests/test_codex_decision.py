"""Reproduce the two in-flight manager decisions without a model, server, or real room."""
import unittest
import theoffice.engine as engine
import test_delivery_keeper as fixtures


class EffortChoice(unittest.TestCase):
    def setUp(self):
        k = fixtures.Keeper()
        k.setUp()
        self.addCleanup(k.tearDown)
        self.o = o = k.o
        k.done()
        t = o.create_task("Demonstrate the route", owner="Linus", state="backlog", audience="internal",
                          acceptance_criteria=["Complete the route."])
        self.t = t
        t.update(error="Still missing a complete route.", resume_required=True)
        for n, steps in enumerate([3]*17 + [4]*6 + [5]*2 + [6]*2):
            key = f"r{n}"
            o.runs[key] = dict(id=key, agent="Linus", kind="task", status="completed", steps=steps,
                               task_id=t["id"], task_version=n, created=f"2026-12-11T01:{n:02d}:00+00:00",
                               finished=f"2026-12-11T01:{n:02d}:30+00:00", task_submission=dict(status="blocked"))
        o.agents["Theo"]["busy"] = True
        with o.lock:
            self.assertTrue(o._effort_spent({}))
        self.q = o.project["customer_questions"][-1]
        self.starts = []
        def capture(a,prompt,kind,task_id=None,extra=None,defer=False):
            self.starts.append((a["name"],kind,task_id,prompt))
            a["busy"] = True
            return dict(id="stub-"+str(len(self.starts)),kind=kind,status="running",task_id=task_id)
        o._start = capture

    def answer(self, i):
        return self.o.answer_question(self.q["id"], engine.DELIVERY_CHOICES[i])

    def resume(self):
        self.o.manage_delivery_task("Theo", self.t["id"], "resume", "Continue the route comparison.")

    def test_effort_units_are_distinguished_from_attempts(self):
        self.assertIn("27 actual attempts", self.q["question"])
        self.assertIn("full-run equivalents", self.q["question"])
        self.assertEqual((self.q["effort_attempts"],self.q["effort_units"]),(27,12))

    def test_late_manager_cannot_resume_or_announce_progress_during_a_decision(self):
        with self.assertRaises(ValueError): self.resume()
        with self.assertRaises(ValueError):
            self.o.update_delivery_plan("Theo", "Project", ["Complete the route."], "Work will resume")
        with self.assertRaises(ValueError):
            self.o.revise_delivery_task("Theo", self.t["id"], "New route", ["Finish"], [], "Linus", self.t["version"])
        self.assertEqual(self.t["state"], "backlog")
        self.o.tick()
        self.assertEqual(self.starts, [])

    def test_try_again_is_routed_to_manager_and_can_resume_after_receipt(self):
        self.assertFalse(self.answer(0)["delivered"])
        with self.assertRaises(ValueError): self.resume()
        self.o.agents["Theo"]["busy"] = False
        self.assertTrue(self.o._deliver_answers())
        self.resume()
        self.assertIn(self.t,self.o.task_for_me("Linus"))
        self.assertNotIn("effort_hold",self.t)

    def test_drop_survives_reload_and_late_message(self):
        self.assertFalse(self.answer(2)["delivered"])
        self.o.agents["Theo"]["busy"] = False
        self.o._save(force=True)
        self.o.open_project(self.o.project["id"])
        t = self.o.task(self.t["id"])
        self.assertEqual(t["effort_hold"]["decision"],engine.DELIVERY_CHOICES[2])
        self.assertFalse(self.o._resume_task(t,"Theo","Linus",audit=True))
        self.assertNotIn(t,self.o.task_for_me("Linus"))
        self.assertNotEqual(t["state"], "done")

    def test_preexisting_queued_retry_is_set_aside_and_manual_resume_remains_available(self):
        self.q.pop("task_version",None)
        self.t.update(state="todo",version=9)
        self.o.agents["Theo"]["busy"] = False
        self.assertTrue(self.answer(1)["delivered"])
        self.o.tick()
        self.assertEqual(self.t["state"], "backlog")
        self.assertNotIn("task", [x[1] for x in self.starts])
        self.assertIn("Do not resume",self.starts[0][-1])
        self.assertNotIn("deliveries", {k for k,v in self.o.project.items() if v})
        with self.assertRaises(ValueError): self.resume()
        self.o.update_task(self.t["id"],dict(state="todo"))
        self.assertIn(self.t,self.o.task_for_me("Linus"))

    def test_other_work_can_proceed_while_manager_reconciles_the_deferred_card(self):
        other = self.o.create_task("Report", owner="Mara", state="todo", acceptance_criteria=["List rows"])
        self.answer(2)
        self.assertIn(other, self.o.task_for_me("Mara"))
        self.assertNotIn(self.t,self.o.task_for_me("Linus"))

    def test_an_old_answer_cannot_cancel_a_new_version_or_change_completed_work(self):
        self.t.update(version=self.t["version"]+1,state="done")
        self.answer(2)
        self.assertEqual(self.t["state"],"done")
        self.assertNotIn("effort_hold", self.t)

    def test_existing_todo_still_needs_a_new_approach_after_retry_choice(self):
        self.q.pop("task_version",None)
        self.t.update(state="todo",version=9)
        self.assertFalse(self.answer(0)["delivered"])
        self.o.tick()
        self.assertNotIn("task", [x[1] for x in self.starts])
        self.o.agents["Theo"]["busy"] = False
        self.assertTrue(self.o._deliver_answers())
        self.assertIn("new approach",self.starts[0][-1])
        self.resume()
        self.assertIn(self.t,self.o.task_for_me("Linus"))

    def test_an_existing_worker_finishing_rechecks_the_threshold_without_a_new_run(self):
        self.o.project["customer_questions"] = []
        self.t.pop("effort_asked")
        keeper = {}
        self.o.runs["r26"]["status"] = "running"
        self.assertFalse(self.o._effort_spent(keeper))
        self.o.runs["r26"]["status"] = "completed"
        self.assertTrue(self.o._effort_spent(keeper))
        self.assertEqual(len(self.o.project["customer_questions"]), 1)

    def test_typed_stop_is_not_an_authorization_to_restart(self):
        self.q.pop("task_version",None)
        self.t.update(state="todo",version=9)
        self.o.agents["Theo"]["busy"] = False
        answer = "Please stop this task. Keep the existing work and tell me what is usable."
        self.assertTrue(self.o.answer_question(self.q["id"],answer)["delivered"])
        self.o.tick()
        self.assertIn(answer,self.starts[0][-1])
        self.assertNotIn("task", [call[1] for call in self.starts])
        self.assertEqual(self.t["state"],"backlog")
        self.assertFalse(self.o._resume_task(self.t,"Theo","Linus",audit=True))
        self.assertNotIn("effort_hold",self.t)
        with self.assertRaises(ValueError): self.resume()
        self.assertIn("Paused by you",self.o.customer_status(self.t)["label"])

    def test_explicit_action_wins_over_a_comment_repeating_a_button_label(self):
        self.o.agents["Theo"]["busy"]=False
        self.o.answer_question(self.q["id"],engine.DELIVERY_CHOICES[0],action="hold")
        self.assertEqual(self.q["action"],"hold")
        with self.assertRaises(ValueError): self.resume()
        self.o.update_task(self.t["id"],dict(state="todo"))
        self.assertIn(self.t,self.o.task_for_me("Linus"))

    def test_malformed_actions_do_not_record_an_answer_or_start_the_task(self):
        for value in ("resume",["retry"],42):
            with self.assertRaises(ValueError): self.o.answer_question(self.q["id"],"OK",action=value)
        self.assertNotIn("answer",self.q)
        self.assertTrue(self.o.held())
        self.assertEqual(self.starts,[])

    def test_hold_applies_to_an_unfinished_review(self):
        self.t.update(state="review",review=dict(status="blocked"))
        self.o.answer_question(self.q["id"],"",action="hold")
        self.assertTrue(self.t.get("customer_parked"))
        self.assertEqual(self.t["state"],"backlog")

    def test_unrelated_question_cannot_request_an_assignment_action(self):
        q=dict(id="free",question="Outline or full text?",choices=["Outline","Full text"])
        self.o.project["customer_questions"]=[q]
        with self.assertRaises(ValueError): self.o.answer_question(q["id"],"Outline",action="retry")
        self.assertNotIn("answer",q)
        self.o.answer_question(q["id"],"Outline")
        self.assertEqual(q["answer"],"Outline")

    def test_free_text_waits_for_a_busy_manager_and_blocks_a_stale_direct_message(self):
        self.t.update(state="todo")
        reply = "Arrêtez les essais et montrez le dernier résultat."
        self.assertFalse(self.o.answer_question(self.q["id"],reply)["delivered"])
        with self.assertRaises(ValueError): self.resume()
        self.o.tick()
        self.assertEqual(self.starts,[])
        self.o.agents["Theo"]["busy"] = False
        self.assertTrue(self.o._deliver_answers())
        self.assertIn(reply,self.starts[0][-1])
        self.assertFalse(self.o._resume_task(self.t,"Theo","Linus",audit=True))
        self.assertNotIn(self.t,self.o.task_for_me("Linus"))

    def test_retry_action_preserves_conditions_and_needs_new_dispatch_after_receipt(self):
        self.t.update(state="todo")
        self.o.agents["Theo"]["busy"] = False
        reply = "Try again with a different approach, only after an offline check."
        self.o.answer_question(self.q["id"],reply,action="retry")
        self.o.tick()
        self.assertEqual(self.t["state"],"backlog")
        self.assertIn(reply,self.starts[0][-1])
        self.assertEqual(self.q["action"],"retry")
        self.assertEqual(self.q["comment"],reply)
        self.resume()
        self.assertIn(self.t,self.o.task_for_me("Linus"))
        self.assertNotIn("effort_dispatch",self.t)
        self.assertNotIn("customer_parked",self.t)

    def test_newer_manual_work_is_not_overwritten_by_the_old_question(self):
        self.t.update(state="todo", version=self.t["version"]+1)
        self.answer(2)
        self.assertEqual(self.t["state"], "todo")
        self.assertNotIn("effort_hold", self.t)
