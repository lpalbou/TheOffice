"""Durable parking at model-request boundaries, without occupying worker threads."""
import copy


class RunParked(Exception):
    """The owner paused the room before the next inference request."""


class PauseControl:
    def inference_boundary(self, run):
        if run.get('cancel'): raise InterruptedError('Stopped by user. Completed tool actions remain saved.')
        if self.paused(): raise RunParked('Room paused; continuation saved before the next LLM call.')
        if self.spend_held(): raise RunParked('Project inference token allowance is held; continuation saved.')

    def capacity_stopped(self, run):
        if run.get('cancel'): return True
        if self.paused(): raise RunParked('Room paused while waiting for model capacity.')
        if self.spend_held(): raise RunParked('Project inference token allowance is held while waiting for capacity.')
        return False

    def has_parked_task(self, task):
        return any(r.get('task_id')==task['id'] and r.get('task_version')==task['version'] and r['status']=='parked'
                   for r in self.runs.values())

    def park_run(self, agent, run, history, next_step, watch):
        from datetime import datetime, timezone
        stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
        state=copy.deepcopy(vars(watch)) if watch else None
        if state is not None: state['calls']=list(state['calls'])
        budget_hold = self.spend_held() and not self.paused()
        run.update(status='parked',activity='Budget held · state saved' if budget_hold else 'Paused · state saved',parked_at=stamp,
                   continuation=dict(history=copy.deepcopy(history),next_step=next_step,watch=state))
        message = 'Inference budget held before the next LLM call; state saved.' if budget_hold else 'Paused before the next LLM call; state saved.'
        run['trace'].append(dict(kind='spend_hold' if budget_hold else 'paused',time=stamp,text=message))
        self.event(agent['name'],message,'info',run_id=run['id'])
        self._save()

    def resume_parked_runs(self):
        if self.held() or self.closed(): return
        # Consultations answer before their parent continues, when worker capacity permits.
        runs=sorted((r for r in self.runs.values() if r['status']=='parked'),key=lambda r:r['kind']!='consultation')
        if not runs: return
        changed=False
        for run in runs:
            if self._retire_stopped_continuation(run):
                changed=True
                continue
            agent=self.agents[run['agent']]
            if agent['busy']: continue
            if not run.get('continuation'):
                run.update(status='stopped',error='Saved continuation is missing; resume from the task files.')
                changed=True
                continue
            run['status']='queued'
            agent.update(busy=True,state='working',task_id=run.get('task_id'))
            self.run_credentials[run['id']]=self.credential(run['configuration'])
            meeting=run.get('meeting')
            if meeting and meeting not in self.meetings:self.meetings.append(meeting)
            self.pool.submit(self._run,agent,run,run['trace'][0]['text'])
            changed=True
        if changed:self._save()
