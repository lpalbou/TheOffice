"""Opt-in real AIRelays/gpt-6-luna delivery check, isolated from customer rooms.

Uses only the selected endpoint credential in memory. No real room is opened,
resumed or modified. Writes a bounded, credential-free result to test-results/.
"""
import copy
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from theoffice.engine import Office
from theoffice.endpoint_credentials import load_keys


def main():
    source=Path(__file__).resolve().parents[1]/'projects'
    settings=json.loads((source/'.settings.json').read_text())
    endpoint=next(e for e in settings['endpoints'] if e['name'].lower()=='airelays')
    if 'gpt-6-luna' not in endpoint.get('models',[]): raise RuntimeError('AIRelays does not list gpt-6-luna.')
    credential=load_keys(source).get((endpoint['id'],endpoint['base_url']), '')
    small='--small' in sys.argv
    result_path=Path(__file__).resolve().parents[1]/'test-results'/('live-delivery-small.json' if small else 'live-delivery.json')
    result_path.parent.mkdir(exist_ok=True)
    if result_path.exists():
        previous=result_path.with_name('live-delivery-previous.json')
        previous.write_bytes(result_path.read_bytes())
    with tempfile.TemporaryDirectory(prefix='office-delivery-live-') as root:
        class CheckOffice(Office):
            def client(self,*args,**kwargs):
                client=super().client(*args,**kwargs)
                if small:client.set_timeout(30)  # Bound only this opt-in transport experiment.
                return client
        office=CheckOffice(root)
        office.config['endpoints']=[copy.deepcopy(endpoint)]
        office.config['endpoints'][0]['max_concurrent_requests']=3
        office.endpoint_keys[(endpoint['id'],endpoint['base_url'])]=credential
        office.configure(dict(endpoint_id=endpoint['id'],model='gpt-6-luna',reasoning='off',turn_limit=30))
        brief=('Build a complete small offline browser expense tracker. Add named expenses with positive decimal amounts, '
               'show their total, delete individual expenses, and persist them after reload. Provide clear validation and a polished responsive interface. '
               'No backend or external packages. Publish index.html as the actual solution. '
               'Use a few small parallel workstreams with explicit non-overlapping file ownership: '
               'Ada can implement the actual CSS, Mara can implement and document the small storage contract, '
               'and Linus integrates the working application. These are suggestions; Theo owns the plan and incorporates their expertise. '
               'Supporting tasks are internal. Independent QA should exercise the real page. '
               'The integration task may be scoped final from its creation and must cover all product criteria; it is proposed to me only after component work and full QA pass. Do not ask me to approve internal tasks. '
               'This is a bounded experiment: prefer direct implementation, brief consultation if needed, and at most five implementation tasks. For a reusable asset, submit status=ready once its own contract is usable; record consumer integration checks in next_step rather than blocking on the application that depends on your asset.')
        if small:
            brief=('Deliver a complete polished offline browser counter in index.html: increment, reset, and retain its count after reload. '
                   'Use accessible real buttons and responsive inline CSS. No packages, backend or supporting documents. '
                   'Keep this tiny product to one Linus implementation task with delivery_scope=final, audience=customer, output_paths=[index.html], '
                   'covering all product criteria from Theo’s dashboard. Theo owns the plan and can consult specialists if needed; '
                   'Riley independently tests the real browser workflow automatically. Submit ready when the actual page is published and tested. '
                   'Do not ask the owner to approve internal work.')
        office.new_project('Delivery orchestration live check',brief,defer_kickoff=False)
        deadline=time.monotonic()+(180 if small else 420);printed=0;ready=None
        try:
            while time.monotonic()<deadline:
                office.tick(3)
                with office.lock:
                    ready=next((t for t in office.tasks if t.get('delivery_scope')=='final' and office.review_ready(t)),None)
                    if ready or office.waiting_for_customer(): break
                    if time.monotonic()-printed>15:
                        print(json.dumps(dict(tasks=[(t['id'],t['owner'],t['state'],t.get('delivery_scope')) for t in office.tasks],
                                              running=[(r['agent'],r['kind'],r['steps']) for r in office.runs.values() if r['status'] in ('running','queued')])),flush=True)
                        printed=time.monotonic()
                time.sleep(.15)
            with office.lock:
                result=dict(model='gpt-6-luna',endpoint='AIRelays',final_ready=bool(ready),
                            dashboard=office.delivery_dashboard(),waiting_for_customer=office.waiting_for_customer(),
                            runs=[dict(agent=r['agent'],kind=r['kind'],status=r['status'],steps=r.get('steps'),error=r.get('error','')) for r in office.runs.values()],
                            product_files=[p.relative_to(office.workspace).as_posix() for p in office.workspace.rglob('*') if p.is_file() and not any(x.startswith('.') for x in p.relative_to(office.workspace).parts)],
                            checks=[dict(task_id=t['id'],kind=e['kind'],result=e.get('result')) for t in office.tasks for e in t.get('evidence',[]) if e['kind'] in ('browser','program')])
                result_path.write_text(json.dumps(result,indent=2))
                if ready:
                    destination=result_path.parent/('live-delivery-small-product' if small else 'live-delivery-product')
                    destination.mkdir(exist_ok=True)
                    for path in office.workspace.rglob('*'):
                        relative=path.relative_to(office.workspace)
                        if path.is_file() and not any(x.startswith('.') for x in relative.parts):
                            target=destination/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(path.read_bytes())
                for r in office.runs.values():
                    if r['status'] in ('running','queued'): r['cancel']=True
            print(json.dumps(dict(final_ready=result['final_ready'],runs=len(result['runs']),tasks=len(result['dashboard']['tasks']),result=str(result_path))),flush=True)
        finally:
            office.pool.shutdown(wait=True);office.preview_sites.shutdown()
        assert ready, 'The team did not reach a verified final solution within the bounded check; see live-delivery.json.'


if __name__=='__main__': main()
