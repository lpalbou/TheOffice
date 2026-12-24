"""Customer holds must survive recovery and dispatch. A room pause still resumes normally."""
import time
from unittest.mock import patch

import pytest

from theoffice.engine import Office
from test_pause_boundaries import Model, room, start, until


@pytest.fixture
def design(tmp_path):
    office = Office(tmp_path, llm=object())
    try:
        office.new_project("Guide", brief="Make a guide to this room.")
        task = office.create_task("Themes", owner="Ada", state="todo", deliverable_type="design")
        office.update_task(task["id"], {"state": "backlog"})
        assert task.get("customer_parked")
        yield office, task
    finally:
        office.pool.shutdown(wait=True)
        office.preview_sites.shutdown()


def test_expired_first_plan_timer_does_not_restart_the_customer_hold(design):
    o, t = design
    rec = dict(stopped_since={str(t["id"]): time.time()-125})
    assert not o._resume_first_plan(rec, t)
    assert t["state"] == "backlog"
    assert not o.task_for_me("Ada")


def test_manager_cannot_resume_a_user_parked_task(design):
    o, t = design
    with pytest.raises(ValueError):
        o.manage_delivery_task("Theo", t["id"], "resume", "Check the design.", t["version"])
    assert t["state"] == "backlog"
    assert t.get("customer_parked")


def test_old_message_cannot_resume_customer_parked_task(design):
    o, t = design
    t["resume_required"] = True
    o._resume_from_dm(dict(id="old",sender="Theo",task_id=t["id"],text=f"Please resume #{t['id']} now."),o.agents["Ada"])
    assert t["state"] == "backlog"
    assert t.get("customer_parked")


def test_legacy_todo_with_a_stop_marker_is_not_a_job(design):
    o, t = design
    t["state"] = "todo"
    assert not o.task_for_me("Ada")


def test_user_can_resume_the_assignment(design):
    o, t = design
    o.update_task(t["id"], {"state": "todo"})
    assert not t.get("customer_parked")
    assert t in o.task_for_me("Ada")


def test_a_technical_stop_still_allows_the_first_plan_retry(design):
    o, t = design
    t.pop("customer_parked")
    rec = dict(stopped_since={str(t["id"]): time.time()-125})
    assert o._resume_first_plan(rec,t)
    assert t in o.task_for_me("Ada")


def test_old_rescue_and_restart_decisions_cannot_bypass_the_hold(design):
    o, t = design
    o._rescue_resume(t,"Previous attempt failed.")
    assert t["state"]=="backlog" and t.get("customer_parked")
    o._resume_after_restart(t,dict(reason="task",previous={"status":"interrupted"}))
    assert t["state"]=="backlog" and t.get("customer_parked")
    assert not o._move_board([dict(id=t["id"])],None)
    with pytest.raises(ValueError):
        o._start(o.agents["Ada"],"Proceed","task",t["id"])
    assert o.customer_status(t)["label"]=="Paused by you"


def test_manual_stop_is_not_inferred_from_an_edit_to_a_technical_backlog_entry(design):
    o, _ = design
    t=o.create_task("Outline",owner="Ada",state="backlog",deliverable_type="design")
    o.update_task(t["id"],dict(title="Outline in two formats"))
    assert not t.get("customer_parked")
    o.manage_delivery_task("Theo",t["id"],"resume","The inputs arrived.")
    assert t in o.task_for_me("Ada")


def test_reopen_preserves_held_assignments_even_with_a_restart_error(design):
    o, t=design
    t.update(resume_required=True,error="Interrupted by restart")
    o._save(force=True)
    o.open_project(o.project["id"])
    t=o.task(t["id"])
    assert t["state"]=="backlog" and t.get("customer_parked")
    assert not o.task_for_me("Ada")
    o.update_task(t["id"],dict(state="todo"))
    assert t in o.task_for_me("Ada")


def test_stop_on_an_old_worker_cannot_park_the_current_version(design):
    o, t=design
    o.update_task(t["id"],dict(state="todo"))
    o.runs["old"]=dict(id="old",status="parked",task_id=t["id"],kind="task",
                      task_version=t["version"]-1,agent="Ada",continuation=dict(history=[]))
    o.stop("old")
    assert not t.get("customer_parked")
    assert t["state"]=="todo"


def test_explicit_release_of_legacy_todo_works_even_without_a_state_change(design):
    o,t=design
    t["state"]="todo"
    assert not o.task_for_me("Ada")
    o.update_task(t["id"],dict(state="todo"))
    assert t in o.task_for_me("Ada")


def test_stopping_a_parked_worker_does_not_dispatch_its_saved_continuation(room):
    o, model = room
    t, r = start(o)
    assert model.entered.wait(2)
    o.pause_project()
    model.release.set()
    until(lambda:r["status"]=="parked" and not o.agents["Linus"]["busy"])
    o.stop(r["id"])
    with patch.object(o.pool,"submit") as submit:
        o.resume_project()
        o.resume_parked_runs()
        assert submit.call_count == 0
    assert t["state"]=="backlog" and t.get("customer_parked")
    assert r["status"]=="stopped"
    assert len(model.calls)==1
    assert o.path("saved.txt").read_text()=="written once"


def test_reopening_does_not_dispatch_a_customer_stopped_worker(room):
    o, model = room
    t, r = start(o)
    assert model.entered.wait(2)
    o.pause_project()
    model.release.set()
    until(lambda:r["status"]=="parked" and not o.agents["Linus"]["busy"])
    o.stop(r["id"])
    o._save(force=True)
    model2 = Model()
    model2.release.set()
    other = Office(o.root,llm=model2)
    try:
        other.open_project(o.project["id"])
        with patch.object(other.pool,"submit") as submit:
            other.resume_project()
            other.resume_parked_runs()
            assert submit.call_count == 0
        assert other.task(t["id"])["state"]=="backlog"
        assert not other.task_for_me("Linus")
        assert other.runs[r["id"]]["status"]=="stopped"
        assert other.path("saved.txt").read_text()=="written once"
    finally:
        other.pool.shutdown(wait=True)
        other.preview_sites.shutdown()
