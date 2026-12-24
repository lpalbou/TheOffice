"""Shared delivery dashboard and its small, explicit coordination operations.

Theo maintains the product plan. Task/QA state is projected from the actual board,
never copied into a second status document. Conversations propose work; tools commit it.
"""
import copy
import json

import theoffice.content_plan as content_plan
import theoffice.programs as programs
import theoffice.quality_path as quality_path

from theoffice.task_graph import build_graph, recovery_exhausted, recovery_plan


def prerequisites(tasks, dependencies):
    by_id={t['id']:t for t in tasks};found=set()
    def visit(tid):
        tid=int(tid)
        if tid in found:return
        found.add(tid)
        if tid not in by_id: raise ValueError(f'No task #{tid} in this project: check the numbers with project_info.')
        for parent in by_id[tid].get('dependencies',[]):visit(parent)
    for tid in dependencies:visit(tid)
    return found


def _execution_identity(program):
    """Only executable contract changes count, not display instructions."""
    program=program or {}
    return programs.identity({k:program.get(k) for k in ('command','build_command','timeout_seconds','environment')})


def _short(value, limit=240):
    """Keep the board readable; source task fields and run records remain whole."""
    text = str(value or '').strip()
    return text if len(text) <= limit else text[:limit - 1] + '…'



def effective_review_mode(project, task):
    """Runnable/integration work and architecture/design contracts require QA. A content item is accepted by the
    product's self-check, not by a review run (content_plan.py)."""
    if task.get('item'): return 'handoff'
    if task.get('review_mode','independent') != 'handoff': return 'independent'
    if task.get('audience') != 'internal' or task.get('delivery_scope','task') != 'task' or task.get('created_by') != 'Theo': return 'independent'
    if task.get('architecture_document') or task.get('design_contract'): return 'independent'
    if task.get('deliverable_type') == 'application' and (task.get('program') or task.get('preview') or
            (project.get('delivery_plan') or {}).get('integration_task_id') == task.get('id')):
        return 'independent'
    return 'handoff'

def dashboard(project, tasks):
    project = project or {}
    plan = project.get('delivery_plan') or {}
    rows = []
    for t in tasks:
        progress = t.get('progress') or {}
        review = t.get('review') or {}
        report = t.get('last_report') or {}
        rows.append(dict(id=t['id'], title=t['title'], owner=t['owner'], state=t['state'],
                         dependencies=list(t.get('dependencies') or []),
                         output_paths=list(t.get('output_paths') or []),
                         delivery_scope=t.get('delivery_scope', 'task'), review_mode=t.get('review_mode','independent'),
                         effective_review_mode=effective_review_mode(project,t),
                         summary=_short(progress.get('summary') or report.get('text')), next_step=_short(progress.get('next_step')),
                         remaining_gaps=[_short(gap) for gap in (progress.get('remaining_gaps') or [])[:5]],
                         verification_pending=[_short(check) for check in (progress.get('verification_pending') or [])[:5]] if progress.get('task_version') == t.get('version') else [], checkpoint=bool(t.get('submission_hold')),
                         blocker=_short(progress.get('blocker') or t.get('team_hold') or t.get('error')),
                         records=dict(task_id=t['id'], latest_report_run_id=report.get('run_id')),
                         qa=review.get('verdict') or review.get('status', ''),
                         superseded_by=t.get('superseded_by')))
    return dict(owner='Theo', record_access='project_info(task_id=N) reads the brief; field=full reads the complete task and field=runs indexes its runs. project_info(run_id=ID) indexes trace records; include_trace=true reads the complete run.', objective=plan.get('objective') or project.get('brief') or project.get('title', ''),
                acceptance_criteria=list(plan.get('acceptance_criteria') or []),
                next_milestone=plan.get('next_milestone', ''), integration_task_id=plan.get('integration_task_id'),
                revision=plan.get('revision', 0), updated_at=plan.get('updated_at'),
                decisions=copy.deepcopy((plan.get('decisions') or [])[-5:]), tasks=rows,
                pending_actions=copy.deepcopy([a for a in project.get('coordination_actions', []) if a['status']=='pending']))


def board_signature(project, tasks):
    """Meaningful outcomes wake the manager once; an idle specialist alone does not."""
    return json.dumps([[(t['id'], t.get('version'), t['state'], (t.get('last_report') or {}).get('run_id'),
                         t.get('error'), t.get('team_hold'), (t.get('verification_recovery') or {}).get('status'), t.get('recovery_epoch',0),
                         {k:(t.get('review') or {}).get(k) for k in ('status','verdict','run_id','version')}) for t in tasks],
                       [(a['id'], a['status']) for a in project.get('coordination_actions', [])],
                       {k:(project.get('architecture') or {}).get(k) for k in ('version','agreed_by','changed_at')}], sort_keys=True)


def acknowledge_board_changes(observed, before, after):
    """Acknowledge only a manager's own atomic edits, preserving unseen outcomes.

    Another worker can finish while Theo is thinking. Replacing the whole observed
    board with the current board would lose that result; keeping the pre-edit board
    instead makes Theo's own edits wake another audit. Rebase matching records only.
    """
    if not observed:
        return observed
    seen, old, new = (json.loads(value) for value in (observed, before, after))
    for index in (0, 1):
        saved = {row[0]: row for row in seen[index]}
        prior = {row[0]: row for row in old[index]}
        current = {row[0]: row for row in new[index]}
        for key in prior.keys() | current.keys():
            if prior.get(key) != current.get(key) and saved.get(key) == prior.get(key):
                if key in current:
                    saved[key] = current[key]
                else:
                    saved.pop(key, None)
        seen[index] = list(saved.values())
    if old[2] != new[2] and seen[2] == old[2]:
        seen[2] = new[2]
    return json.dumps(seen, sort_keys=True)


DASHBOARD_SAVED = ('Saved. The dashboard and the board are in your context and in project_info(project_field="dashboard"); '
                   'they are not repeated here.')
DASHBOARD_UNCHANGED = ('Nothing changed: the dashboard already says exactly this, so nothing was saved and no revision was added. '
                       'Do not send it again. Act on the board (create_task, revise_task, manage_task) or end the review.')


def delivery_changes(previous, current, tasks, project):
    """Project only changed board outcomes; routine task dispatch is not a decision."""
    try:
        old=json.loads(previous) if previous else [[],[],{}]
        new=json.loads(current)
        old_tasks={row[0]:row for row in old[0]}
        old_actions={row[0]:row for row in old[1]}
    except (ValueError,TypeError,IndexError):
        old=[[],[],{}];old_tasks={};old_actions={};new=json.loads(current)
    by_id={t['id']:t for t in tasks}
    events=[]
    for row in new[0]:
        before=old_tasks.get(row[0]);t=by_id.get(row[0])
        if not t or row==before: continue
        state=t['state']; review=t.get('review') or {}
        # Queued QA already has an owner and dispatch rule. Its result, rather
        # than its admission, is the managerial decision input.
        if needs_delivery_decision(t):
            # Reviews of this task since its last pass: a task that keeps failing QA is a plan to change, not to repeat.
            failed=0
            for past in reversed(t.get('review_history') or []):
                if past.get('verdict')=='pass': break
                if past.get('verdict') in ('changes_requested','blocked'): failed+=1
            events.append(dict(task_id=t['id'],title=_short(t.get('title'),120),owner=t.get('owner'),state=state,
                               summary=_short((t.get('progress') or {}).get('summary') or (t.get('last_report') or {}).get('text')),
                               blocker=_short((t.get('progress') or {}).get('blocker') or t.get('team_hold') or t.get('error')),
                               qa=review.get('verdict') or review.get('status',''),
                               # What QA left open on a passed increment (unverified items, follow-ups outside its criteria): Theo schedules them.
                               **({'reviews_without_a_pass':failed,'advice':'Split it into smaller tasks, narrow its criteria to what this increment must prove, or have the owner and Riley agree the check first; do not resume it unchanged.'} if failed>=3 else {}),
                               **({'qa_open_items':[_short(g,200) for g in (review.get('coverage_gaps') or [])[:4]]} if review.get('verdict')=='pass' and review.get('coverage_gaps') else {})))
    action_ids={a['id'] for a in project.get('coordination_actions',[]) if a.get('status')=='pending'}
    actions=[row[0] for row in new[1] if row[0] in action_ids and old_actions.get(row[0])!=row]
    architecture_changed=old[2]!=new[2] and bool(new[2].get('version') or new[2].get('changed_at'))
    return dict(tasks=events[:12],additional_tasks=max(0,len(events)-12),pending_action_ids=actions[:12],
                additional_actions=max(0,len(actions)-12),architecture_changed=architecture_changed)


def needs_delivery_decision(task):
    """Ordinary implementation and queued/running QA proceed without managerial polling."""
    if task['state'] in ('done','cancelled'): return True
    if task.get('error') or task.get('team_hold') or task.get('resume_required'): return True
    if (task.get('orchestration_recovery') or {}).get('status')=='failed': return True
    return task['state']=='review' and (task.get('review') or {}).get('status') in ('complete','failed','blocked','changes_requested')


class DeliveryProcess:
    def delivery_dashboard(self):
        result = dashboard(self.project, self.tasks)
        result['graph'] = build_graph(self.tasks, result['integration_task_id'], self.dependency_ready, self._dependencies_ready)
        return result

    def validate_output_paths(self, paths, dependencies, task_id=None):
        outputs=[self.path(path).relative_to(self.workspace).as_posix()
                 for path in self._task_strings(paths,'Output paths',paths=True)]
        ordered=prerequisites(self.tasks,dependencies)
        for other in self.tasks:
            if other['state'] in ('done','cancelled') or other['id']==task_id or other['id'] in ordered:continue
            # A waiting downstream task may reserve the same output for its later,
            # explicitly ordered extension; it does not own the current work yet.
            if task_id is not None and other['state'] in ('backlog','todo') and task_id in prerequisites(self.tasks,other.get('dependencies',[])):continue
            if any(a==b or a.startswith(b+'/') or b.startswith(a+'/') for a in outputs for b in other.get('output_paths',[])):
                raise ValueError(f'Output ownership overlaps #{other["id"]} ({other["owner"]}); serialize or revise that workstream.')
        return outputs

    def check_output_ownership(self, author, task, path):
        """Declared file ownership keeps parallel writers from invalidating one another."""
        def contains(root, candidate):
            root,candidate=str(root).lower(),str(candidate).lower()   # one file under two spellings is one file on this machine
            return candidate==root or candidate.startswith(root+'/')
        if task and task.get('item'):
            # An item run may create files and edit any file except the new file another open item is building (content_plan.py).
            for other in self.tasks:
                if other['id']!=task['id'] and other.get('item') and not other['item'].get('core') and other['state'] not in ('done','cancelled') and contains(other['item']['file'],path):
                    import theoffice.content_plan as content_plan
                    raise ValueError(content_plan.OTHER_ITEM.format(path=path,id=other['id'],owner=other['owner']))
            return
        if task and task.get('output_paths') and not any(contains(root,path) for root in task['output_paths']):
            raise ValueError(f'{path} is outside this task’s output_paths. Ask Theo to revise ownership or hand the change to its owner.')
        for other in self.tasks:
            if other['state'] in ('done','cancelled') or task and other['id']==task['id']:continue
            if task and task['id'] in prerequisites(self.tasks,other.get('dependencies',[])) and other['state']!='ongoing':continue
            if any(contains(root,path) for root in other.get('output_paths',[])):
                raise ValueError(f'{path} belongs to #{other["id"]} ({other["owner"]}). Coordinate the change; do not overwrite a parallel workstream.')

    def revise_delivery_task(self, author, task_id, context, acceptance_criteria, dependencies, owner, expected_version, output_paths=None):
        if author!='Theo': raise ValueError('Theo maintains task briefs; specialists report progress and consult about changes.')
        with self.lock:
            task=self.task(task_id)
            if self.pending_effort_choice(task_id): raise ValueError('Wait for the customer decision on this task before changing its assignment.')
            if task['version']!=expected_version: raise ValueError('Task changed; read its current version before revising.')
            criteria=self._task_strings(acceptance_criteria,'Acceptance criteria')
            if not str(context).strip() or not criteria: raise ValueError('A task needs a concrete brief and observable acceptance criteria.')
            if task['state'] in ('ongoing','done','cancelled'): raise ValueError('Postpone running work before revising; preserve accepted or cancelled work.')
            if task.get('base') and self.content_planned(): context,criteria=content_plan.base_contract(context,criteria)   # a revised base keeps its contract
            # Do not let a change of purpose silently remove the last assignment for a promised outcome.
            promised=set((self.project.get('delivery_plan') or {}).get('acceptance_criteria') or [])
            uncovered=[c for c in task.get('acceptance_criteria') or [] if c in promised and c not in criteria
                       and not any(other['id']!=task_id and other['state']!='cancelled'
                                   and c in (other.get('acceptance_criteria') or []) for other in self.tasks)]
            if uncovered:
                raise ValueError('Keep these product criteria on this task or assign them to a successor before revising it: '
                                 +' | '.join(uncovered))
            with self.task_transaction():
                result=self._update_task(task_id,dict(context=context,acceptance_criteria=criteria,dependencies=dependencies,owner=owner,
                                        output_paths=output_paths if output_paths else task.get('output_paths',[])),actor=author)
                self.event(author,f'Revised #{task_id} towards product delivery.','plan',task_id=task_id)
                return result

    def update_delivery_plan(self, author, objective, acceptance_criteria, next_milestone,
                             integration_task_id=0, decision='', action_ids=None, expected_revision=-1, with_customer=False, roadmap=None):
        from datetime import datetime, timezone
        if author!='Theo': raise ValueError('Theo maintains the delivery plan; report progress on your assigned task.')
        with self.lock:
            if self.pending_effort_choice(): raise ValueError('The customer is deciding how to continue. Keep the current plan until the answer arrives.')
            old=self.project.get('delivery_plan') or {}
            if expected_revision>=0 and expected_revision!=old.get('revision',0):
                raise ValueError('The dashboard changed; read project_info(project_field="dashboard") and retry.')
            if not str(objective).strip() or not str(next_milestone).strip():
                raise ValueError('Record the product objective and the next usable milestone.')
            criteria=self._task_strings(acceptance_criteria,'Product acceptance criteria')
            if not criteria: raise ValueError('Record observable acceptance criteria for the fully functioning product.')
            before=list(old.get('acceptance_criteria') or [])
            if len(criteria)<len(before) and self.content_planned() and not with_customer:
                raise ValueError(content_plan.CRITERIA_KEPT.format(before=len(before),after=len(criteria)))
            if len(criteria)<len(before) and not str(decision).strip():
                # update_dashboard resends the whole list each time: five criteria once became two, and the smaller product was offered as complete.
                raise ValueError(f'The product criteria would go from {len(before)} to {len(criteria)}. The customer\'s request does not shrink silently: resend all of them, '
                                 'or say in decision which criteria are dropped or merged and why.')
            if integration_task_id:
                task=self.task(integration_task_id)
                if task.get('deliverable_type')!='application' or task['state']=='cancelled':
                    raise ValueError('The integration task must be an active or completed application task.')
                task['was_integration']=True   # named as the product's integration: its QA pass is a build of the product (freeze_checkpoint)
            actions={a['id']:a for a in self.project.get('coordination_actions',[])}
            if any(i not in actions for i in (action_ids or [])): raise ValueError('Unknown coordination action.')
            if action_ids and not str(decision).strip(): raise ValueError('Explain how the proposed actions were incorporated or declined.')
            rows=quality_path.roadmap_rows(roadmap) if roadmap is not None else None   # the quality path's board: milestones, exits, items
            stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
            decisions=list(old.get('decisions') or [])
            note=str(decision).strip()
            # Saving the dashboard as it already is changes nothing, and it was done: one review saved the same text three
            # times in two minutes, each time adding the same decision and a revision. Nothing is recorded for that.
            if (old and str(objective).strip()==old.get('objective') and criteria==before and str(next_milestone).strip()==old.get('next_milestone')
                    and (integration_task_id or None)==old.get('integration_task_id') and not action_ids and (rows is None or rows==old.get('roadmap')) and (not note or note==(decisions[-1].get('text') if decisions else None))):
                return dict(status='unchanged',revision=old.get('revision',0),note=DASHBOARD_UNCHANGED)
            if note: decisions.append(dict(text=note,time=stamp,owner=author))
            plan=dict(objective=str(objective).strip(),acceptance_criteria=criteria,next_milestone=str(next_milestone).strip(),
                      integration_task_id=integration_task_id or None,revision=old.get('revision',0)+1,roadmap=rows if rows is not None else list(old.get('roadmap') or []),
                      updated_at=stamp,decisions=decisions,first_criteria=list(criteria if with_customer and len(criteria)<len(before) else old.get('first_criteria') or before or criteria))   # what was first promised: the final review is shown it
            self.project['delivery_plan']=plan
            self.sync_final_criteria(before)
            for i in action_ids or []: actions[i].update(status='resolved',decision=str(decision).strip(),resolved_at=stamp)
            self.event(author,'Updated the delivery dashboard: '+plan['next_milestone'],'plan')
            self._save()
            # The answer is what changed, not the board. It used to be the whole dashboard with a readiness entry per task:
            # 7k characters in a new room, 100k after seventy tasks, kept in the conversation after each of 119 updates.
            changed=[k for k in ('objective','acceptance_criteria','next_milestone','integration_task_id') if plan.get(k)!=old.get(k)]+(['roadmap'] if rows is not None and rows!=(old.get('roadmap') or []) else [])
            return dict(status='saved',revision=plan['revision'],changed=changed+(['decision'] if note else [])+(['actions'] if action_ids else []),
                        next_milestone=plan['next_milestone'],integration_task_id=plan['integration_task_id'],acceptance_criteria=len(criteria),decisions=len(decisions),note=DASHBOARD_SAVED)

    def record_progress(self, author, run, summary, next_step, blocker='', status='working', remaining_gaps=None, verification_pending=None):
        from datetime import datetime, timezone
        with self.lock:
            tid=run.get('task_id')
            if run.get('kind')!='task' or not tid: raise ValueError('Report progress from an assigned task run.')
            task=self.task(tid)
            if task['owner']!=author: raise ValueError('Only the assigned owner reports task progress.')
            if run.get('task_version',task['version'])!=task['version']: raise ValueError('Task changed; read its current brief before reporting readiness.')
            gaps=self._task_strings(remaining_gaps or [],'Remaining gaps')
            pending=self._task_strings(verification_pending,'Verification pending')
            if status=='ready' and gaps: raise ValueError('Known acceptance gaps remain in this task. Keep implementing with status=working, or report a missing input with status=blocked. Use a consultation for advisory feedback, not full QA.')
            if status=='ready' and pending and effective_review_mode(self.project,task)=='handoff':
                raise ValueError('Pending verification requires independent QA; handoff review does not run QA.')
            environment=task.get('environment_status') or {}
            if status=='ready' and task.get('deliverable_type','application')=='application' and task.get('program') and environment.get('status')=='blocked':
                raise ValueError('The published program has an unresolved environment startup failure. Repair its declared environment and rerun run_program, or report status=blocked for Theo; publishing alone is not runnable evidence.')
            if status not in ('working','ready','blocked'): raise ValueError('Choose working, ready or blocked.')
            if blocker and status=='working': status='blocked'
            if status=='ready' and blocker: raise ValueError('Put later integration checks in next_step; ready work has no blocking input.')
            if status=='blocked' and not str(blocker).strip(): raise ValueError('Name the concrete missing input or capability.')
            if not str(summary).strip() or not str(next_step).strip(): raise ValueError('Describe the result and the next step towards product delivery.')
            if status=='blocked': self.count_blocked_submission(task,run)
            elif (task.get('blocked_reports') or {}).get('last_run')==run.get('id') and run.get('id'):
                task['blocked_reports']['count']=max(0,task['blocked_reports']['count']-1)
                task['blocked_reports']['last_run']=None
            task['progress']=dict(summary=str(summary).strip(),next_step=str(next_step).strip(),blocker=str(blocker).strip(),
                                  agent=author,status=status,remaining_gaps=gaps,verification_pending=pending,effective_review_mode=effective_review_mode(self.project,task),task_version=task['version'],time=datetime.now(timezone.utc).isoformat(timespec='seconds'))
            run.pop('task_submission',None)
            if status in ('ready','blocked'):
                run['task_submission']=dict(summary=str(summary).strip(),status=status,task_version=task['version'])
                if status=='ready':
                    # An item shares the product's files with teammates who edit them at the same time: its submission is not bound to their content.
                    run['task_submission'].update(**({} if task.get('item') else dict(source_files=self.review_sources(task))),program=copy.deepcopy(task.get('program')),preview=task.get('preview'),effective_review_mode=effective_review_mode(self.project,task))
            self._save()
            return dict(task_id=tid,state=task['state'],progress=task['progress'])

    def submission_ready(self, task, run):
        """One handoff gate for normal completion and a technical stop."""
        submission=run.get('task_submission') or {}
        if submission.get('status')!='ready': return False
        if submission.get('task_version',task['version'])!=task['version']: return False
        if 'source_files' in submission and submission['source_files']!=self.review_sources(task,read=submission['source_files']): return False
        if 'program' in submission and submission['program']!=task.get('program'): return False
        if 'preview' in submission and submission['preview']!=task.get('preview'): return False
        if task.get('program') and task.get('deliverable_type','application')=='application' and (task.get('environment_status') or {}).get('status')=='blocked': return False
        return not recovery_exhausted(task)

    def finish_verification_repair(self, task):
        """Close a bounded repair; only observed intervention opens another QA epoch."""
        recovery=task.get('verification_recovery') or {}
        if recovery.get('status')!='repair': return True
        before=recovery.get('source_files') or {}
        changed=self.review_sources(task,read=before)!=before
        changed = changed or _execution_identity(task.get('program')) != recovery.get('execution_identity')
        if not changed and recovery.get('failed_stage')=='preflight':
            for evidence in (task.get('evidence') or [])[recovery.get('evidence_offset',0):]:
                if evidence.get('kind')!='program': continue
                try: result=json.loads(evidence.get('result') or '{}')
                except (ValueError,TypeError): continue
                preflight=result.get('preflight') or {}
                if (result.get('program_identity')==recovery.get('program_identity') and not result.get('infrastructure_cached')
                    and preflight and preflight.get('exit_code')==0 and not preflight.get('error') and not preflight.get('timed_out')):
                    changed=True; break
        if changed:
            task.setdefault('verification_recovery_history',[]).append(copy.deepcopy(recovery))
            task['recovery_epoch']=task.get('recovery_epoch',0)+1
            task['verification_recovery']=dict(status='replanned',owner='Theo',epoch=task['recovery_epoch'],attempts=0)
            return True
        recovery['status']='exhausted'
        task.update(state='backlog',resume_required=True,team_hold='Verification recovery exhausted; the bounded owner repair produced no observable source, program or environment intervention.',error='Verification recovery remains exhausted.')
        self.event(task['owner'],f'#{task["id"]}: '+task['team_hold'],'stuck',task_id=task['id'])
        self._save()
        return False

    def interrupt_verification_repair(self, task, run_id, reason):
        """Reconcile a terminal repair run; parked continuations remain untouched."""
        from datetime import datetime, timezone
        recovery=task.get('verification_recovery') or {}
        if recovery.get('status')!='repair' or not run_id or recovery.get('repair_run_id')!=run_id:
            return False
        if self.finish_verification_repair(task):
            task.update(state='backlog',resume_required=True,error='Repair stopped after an observable intervention: '+str(reason),modified=datetime.now(timezone.utc).isoformat(timespec='seconds'))
            self.event(task['owner'],f'#{task["id"]}: repair stopped after an intervention; Theo must schedule the next step.','stuck',task_id=task['id'])
            self._save()
        return True

    def manage_delivery_task(self, author, task_id, action, reason, expected_version=-1, replacement_task_id=0, step=''):
        if author!='Theo': raise ValueError('Theo owns task reconciliation; report blockers or consult the responsible teammate.')
        if action not in ('resume','postpone','cancel','supersede','narrow'): raise ValueError('Choose resume, postpone, cancel, supersede or narrow.')
        if not str(reason).strip(): raise ValueError('Explain the delivery decision.')
        with self.lock:
            task=self.task(task_id)
            if self.pending_effort_choice(task_id): raise ValueError('The customer is deciding how to continue this task. End this review and wait for their answer.')
            if self.customer_stopped(task) and action in ('resume','narrow'):
                raise ValueError('This assignment is paused by the customer. Preserve its files and reconcile the remaining scope.')
            if expected_version>=0 and expected_version!=task['version']: raise ValueError('Task changed; read the current task before retrying.')
            if task['state']=='done': raise ValueError('Preserve accepted work; assign a follow-up for a new change.')
            if action in ('cancel','supersede') and task.get('delivery_scope')=='final' and ((self.project.get('content_plan') or {}).get('candidate') or {}).get('delivered'):
                raise ValueError(content_plan.DELIVERED_FINAL_KEPT)   # a manager cancelled the delivered final as "premature" and reopened the work
            if action=='resume' and self.blocked_twice(task):
                raise ValueError(content_plan.BLOCKED_TWICE.format(id=task['id'],n=task['blocked_reports']['count'],cancel='' if task.get('base') else ', or cancel it'))
            if action=='narrow':
                # One reviewable step now, the rest in a successor task (engine.narrow_task): for work that keeps stopping before QA.
                self.narrow_task(task,step,reason); self._save()
                return task
            if action=='resume' and task['state']=='ongoing' and any(
                    run.get('kind')=='task' and run.get('task_id')==task['id'] and
                    run.get('agent')==task['owner'] and run.get('task_version')==task['version'] and
                    not run.get('cancel') and run.get('status') in ('running','queued','parked') and
                    (run.get('status')!='parked' or bool(run.get('continuation'))) for run in self.runs.values()):
                # The current owner already has this exact assignment, including a
                # continuation parked by pause/spending. Do not cancel or requeue it.
                return task
            if action=='supersede':
                if replacement_task_id==task_id: raise ValueError('A task cannot replace itself.')
                replacement=self.task(replacement_task_id)
                if replacement['state']=='cancelled': raise ValueError('A cancelled task cannot replace work.')
                # Rewire consumers atomically. The existing task updater validates cycles
                # and refuses edits to running briefs; the transaction rolls back all changes.
            with self.task_transaction():
                if action=='resume' and recovery_exhausted(task):
                    previous=task['verification_recovery']
                    plan=recovery_plan(task)
                    if previous.get('repair_used'):
                        previous['status']='repair'
                        if not self.finish_verification_repair(task):
                            raise ValueError('Recovery attempts exhausted and the bounded repair run was already used. A relevant source, program or environment intervention is required.')
                    elif not plan['context'] or not plan['acceptance_criteria'] or plan == previous.get('plan',plan):
                        raise ValueError('Recovery attempts exhausted. Revise the task with a concrete owner repair before its one bounded repair run.')
                    # Preserve the failed attempt's bindings; old records without them start
                    # measuring at the repair handoff, rather than accepting a wording edit.
                    if not previous.get('repair_used'):
                        previous.setdefault('source_files',self.review_sources(task))
                        previous.setdefault('program_identity',programs.identity(task.get('program') or {}))
                        previous.setdefault('execution_identity',_execution_identity(task.get('program')))
                        previous.setdefault('failed_stage',(task.get('environment_status') or {}).get('stage'))
                        previous.update(status='repair',repair_used=True,repair_plan=plan,
                                        evidence_offset=len(task.get('evidence') or []),decision=str(reason).strip())
                    if task['state']=='todo':
                        self.invalidate_task_authority(task,'Manager authorized a bounded owner repair')
                if action=='supersede':
                    for consumer in list(self.tasks):
                        if task_id in consumer.get('dependencies',[]) and consumer['state'] not in ('done','cancelled'):
                            deps=list(dict.fromkeys(replacement_task_id if d==task_id else d for d in consumer['dependencies']))
                            self._update_task(consumer['id'],dict(dependencies=deps),actor=author)
                state={'resume':'todo','postpone':'backlog','cancel':'cancelled','supersede':'cancelled'}[action]
                result=self._update_task(task_id,dict(state=state,cancellation_reason=str(reason)),actor=author)
                if action in ('resume','postpone'):
                    task.pop('resume_required',None)
                    if task.get('progress'): task['progress']['blocker']=''
                if action=='supersede': task['superseded_by']=replacement_task_id
                self.event(author,f'{action.capitalize()} #{task_id}: {reason}','plan',task_id=task_id)
                self._save()
                return result
