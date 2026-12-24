"""Per-project inference spending holds; separate from room pauses and context capacity."""
import json
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from theoffice.inference_spend import ProjectTokenBudget, BudgetExhausted, BudgetLedgerError, _usage
from theoffice.pause_control import RunParked

# A bounded model response is required when a project allowance is enabled.
SPEND_OUTPUT_RESERVATION = 16384


def _local_media_bound(media, workspace):
    """Best-effort media reservation using four times source bytes plus framing, not a billing bound."""
    if not isinstance(media, (list, tuple)): raise ValueError('Media must be a list of local files')
    total = 0
    root = Path(workspace).resolve()
    for item in media:
        if not isinstance(item, (str, Path)): raise ValueError('Media cannot be inspected as a local file')
        path = Path(item).resolve()
        if not path.is_relative_to(root) or not path.is_file(): raise ValueError('Media file is inaccessible')
        size = path.stat().st_size
        if path.suffix.lower() == '.pdf':
            # PDF rendering/tiling is provider-dependent; reserve an explicit best-effort allowance.
            total += size * 4 + 4096
        else:
            try:
                with Image.open(path) as img:
                    width, height = img.size
                    if width <= 0 or height <= 0: raise ValueError('Invalid media dimensions')
                    total += size * 4 + 4096
            except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
                raise ValueError('Media file cannot be inspected') from exc
    return total


class MeteredClient:
    def __init__(self, office, client, cfg, run_id):
        self.office, self._delegate, self.cfg, self.run_id = office, client, cfg, run_id
        self.project_id = office.project['id']
        self.budget = ProjectTokenBudget.for_project(office.workspace)

    def __getattr__(self, name): return getattr(self._delegate, name)

    def generate(self, *args, **kwargs):
        office=self.office
        with office.lock:
            if not office.project or office.project['id'] != self.project_id:
                raise RunParked('Project changed before the inference request.')
            if office.spend_held(): raise RunParked('Project inference token allowance is held.')
            configured=office._spending_configured()
            snapshot=office.spending_snapshot() if configured else None
            enabled=bool(snapshot and any(snapshot['limits'].get(k) is not None for k in ('input_tokens','output_tokens')))
            run = office.runs.get(self.run_id) if self.run_id else None
            metadata = {'run_id':self.run_id, 'endpoint_id':self.cfg.get('endpoint_id'),
                        'model':self.cfg.get('model'), 'purpose':run.get('kind') if run else 'checkin',
                        'task_id':run.get('task_id') if run else None}
            current_cfg=(run or {}).get('configuration') or self.cfg
            input_bound = current_cfg.get('input_context_tokens')
            if not enabled: office._unmetered_inflight += 1
            if enabled and (not isinstance(input_bound, int) or isinstance(input_bound, bool) or input_bound <= 0):
                office._hold_spending('input_bound_unavailable')
                raise RunParked('Project inference token allowance cannot reserve an input bound.')
            if enabled:
                estimated=((run or {}).get('context_usage') or {}).get('estimated_input_tokens') or 0
                try: serialized=len(json.dumps([args, kwargs], default=str, ensure_ascii=False).encode('utf-8'))
                except (TypeError, ValueError): serialized=0
                input_bound=max(input_bound, estimated*2+2048, serialized+2048)
                if kwargs.get('media'):
                    try: media_bound=_local_media_bound(kwargs['media'],office.workspace)
                    except (ValueError, OSError) as exc:
                        office._hold_spending('input_bound_unavailable')
                        raise RunParked('Project inference allowance cannot inspect the local media.') from exc
                    input_bound += media_bound
                    window=current_cfg.get('context_tokens')
                    if type(window) is int and window>0: input_bound=max(input_bound,window)
        if not enabled:
            try: return self._delegate.generate(*args, **kwargs)
            finally:
                with office.lock: office._unmetered_inflight -= 1
        requested_output=kwargs.get('max_output_tokens')
        output_bound=min(SPEND_OUTPUT_RESERVATION,requested_output) if type(requested_output) is int and requested_output>0 else SPEND_OUTPUT_RESERVATION
        try:
            ticket=self.budget.reserve(input_tokens=input_bound,output_tokens=output_bound,metadata=metadata)
        except BudgetExhausted:
            office._hold_spending('budget_exhausted')
            raise RunParked('Project inference token allowance is exhausted.')
        except (BudgetLedgerError, OSError):
            office._hold_spending('ledger_error')
            raise RunParked('Project inference token ledger needs attention.')
        kwargs['max_output_tokens'] = output_bound
        try:
            with ticket:
                response=self._delegate.generate(*args, **kwargs)
                usage=getattr(response,'usage',None)
                with office.lock:
                    ticket.settle(usage)
                    actual_in, actual_out, _, _ = _usage(usage)
                    if (actual_in is not None and actual_in > input_bound) or (actual_out is not None and actual_out > output_bound):
                        office._hold_spending('provider_exceeded_reservation')
        except Exception as exc:
            # Unknown provider usage is charged conservatively by the ticket.
            office._hold_spending('unknown_usage')
            raise RunParked('Project inference usage is unknown; continuation saved.') from exc
        try: snapshot=self.budget.snapshot()
        except (OSError, BudgetLedgerError) as exc:
            office._hold_spending('ledger_error')
            raise RunParked('Project inference token ledger needs attention.') from exc
        if snapshot.get('hold_reason'):
            office._hold_spending(snapshot['hold_reason'])
        return response


class SpendingControl:
    def _spending_configured(self):
        return bool(self.project and (self.project.get('spending_budget_configured') or (self.workspace / '.inference-spend' / 'ledger.jsonl').exists()))

    def _spending_gate(self):
        if not self.project: raise ValueError('Create or open a project first.')
        return ProjectTokenBudget.for_project(self.workspace)

    def spending_snapshot(self):
        if not self.project or not self._spending_configured():
            return dict(limits={'input_tokens':None,'output_tokens':None}, charged={'input_tokens':0,'output_tokens':0},
                        reserved={'input_tokens':0,'output_tokens':0}, remaining={'input_tokens':None,'output_tokens':None}, hold_reason=None)
        try:
            gate=self._spending_gate()
            if self.project.get('spending_budget_configured') and not gate.ledger.exists():
                raise BudgetLedgerError('Configured project ledger is missing')
            value=gate.snapshot()
        except (OSError, BudgetLedgerError):
            return dict(limits={'input_tokens':None,'output_tokens':None},charged={'input_tokens':0,'output_tokens':0},
                        reserved={'input_tokens':0,'output_tokens':0},remaining={'input_tokens':None,'output_tokens':None},hold_reason='ledger_error')
        value['hold_reason'] = (self.project.get('spend_hold') or {}).get('reason') or value.get('hold_reason')
        return value

    def spend_held(self):
        if not self.project: return False
        if self.project.get('spend_hold'): return True
        return bool(self._spending_configured() and self.spending_snapshot().get('hold_reason'))

    def _hold_spending(self, reason):
        with self.lock:
            if self.project and not self.project.get('spend_hold'):
                self.project['spend_hold']={'reason':reason}
                self._save()

    def set_project_budget(self, input_tokens, output_tokens):
        """Set absolute cumulative limits; None means unlimited; zero holds."""
        with self.lock:
            gate=self._spending_gate()
            if (input_tokens is not None or output_tokens is not None) and self._unmetered_inflight:
                raise ValueError('Wait for unmetered inference requests to finish before enabling an allowance.')
            value=gate.set_limit(input_tokens=input_tokens,output_tokens=output_tokens)
            self.project['spending_budget_configured']=True
            if value.get('hold_reason'):
                self.project['spend_hold']={'reason':value['hold_reason']}
            else:
                self.project.pop('spend_hold',None)
            self._save()
            return self.spending_snapshot()

    def acknowledge_project_budget_usage(self):
        """Acknowledge unknown usage while retaining conservative charges."""
        with self.lock:
            value=self._spending_gate().acknowledge_unknown_usage()
            if value.get('hold_reason'): self.project['spend_hold']={'reason':value['hold_reason']}
            else: self.project.pop('spend_hold',None)
            self._save()
            return self.spending_snapshot()

    def acknowledge_project_budget_overrun(self):
        """Acknowledge an observed reservation overrun without reducing charges."""
        with self.lock:
            value=self._spending_gate().acknowledge_provider_overrun()
            if value.get('hold_reason'): self.project['spend_hold']={'reason':value['hold_reason']}
            else: self.project.pop('spend_hold',None)
            self._save()
            return self.spending_snapshot()

    def _metered_client(self, client, cfg, run_id):
        if not self.project: return client
        return MeteredClient(self,client,cfg,run_id)
