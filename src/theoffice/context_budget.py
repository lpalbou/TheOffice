"""Bounded prompts and lossless, indexed continuation at model turn boundaries."""
import copy
import json
import re
from pathlib import Path
import threading

from theoffice.model_context import OUTPUT_RESERVE, default_input


def _earlier_edit(text):
    """Keep the original receipt, changed line ranges and all following notices.
    Fall back to the original for failures, unfamiliar formats and small edits.
    """
    if not isinstance(text, str) or (len(text) <= 4096 and ' more]' not in text) or not text.startswith('Edited '):   # a cut echo (engine EDIT_ECHO) is a large edit, however short it reads now
        return text
    lines = text.split('\n')
    if not re.fullmatch(r'Edited .+ \(\+\d+ -\d+\)(?: replacements=\d+/\d+)?', lines[0]):
        return text
    keep, i = [], 1
    while i < len(lines):
        if re.fullmatch(r'@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@', lines[i]):
            keep.append(lines[i])
        elif not re.match(r'^[-+ ] *[0-9]+ +(?:[0-9]+ +)?\|(?: |$)', lines[i]):
            break
        i += 1
    if not keep or i == len(lines) or lines[i]:
        return text
    i += 1
    if i < len(lines) and lines[i] == 'Post-edit excerpt (to avoid an extra read_file):':
        i += 1
        while i < len(lines) and (not lines[i] or re.match(r'^ *(?:[0-9]+:|File: .+ \(lines \d+-\d+\)$)', lines[i])):
            i += 1
    else:
        return text
    notice = ('[Earlier edit. Full diff and excerpt already shown and kept in the run trace. '
              'Use read_file on the current file to check these lines before editing again.]')
    return '\n'.join([lines[0], *keep, notice, *lines[i:]])


def replay_history(history):
    """Show tool results once in full. Only shorten replays of large successful edits.
    Leave the source history, trace, continuation archive and explicit reads untouched.
    """
    messages = copy.deepcopy(history)
    seen_reply = False
    for message in reversed(messages):
        if message.get('role') == 'assistant':
            seen_reply = True
        elif seen_reply and message.get('role') == 'tool' and message.get('name') == 'edit_file':
            message['content'] = _earlier_edit(message.get('content'))
    return messages


def capacity_error(error):
    text = str(error).lower()
    return any(s in text for s in ('request exceeds the context', 'prompt is too long', 'context size has been exceeded',
                                   'exceeds the available context', 'prefill memory guard', 'maximum context length', 'shared context budget'))


class Budgets:
    """Remember conservative ceilings learned from rejections, scoped to server and model."""
    def __init__(self, root):
        self.path = Path(root) / '.inference-budgets.json'
        self.lock = threading.RLock()
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}

    @staticmethod
    def key(cfg):
        return json.dumps([cfg.get('base_url'), cfg.get('model')])

    def apply(self, cfg):
        result = dict(cfg)
        if result.get('input_context_tokens') is None:
            default = default_input(cfg)
            result['input_context_tokens'] = min(default, max(0, result['context_tokens'] - OUTPUT_RESERVE)) if result.get('context_tokens') else default
        with self.lock:
            learned = self.data.get(self.key(cfg))
            if learned:
                result['input_context_tokens'] = min(result['input_context_tokens'], learned['input_tokens'])
                result['budget_adjustment'] = learned['reason']
                if learned.get('context_tokens'):result['context_tokens']=min(result.get('context_tokens') or learned['context_tokens'],learned['context_tokens'])
        return result

    def reject(self, cfg, error, estimate, minimum_input=0):
        if not capacity_error(error): return None
        with self.lock:
            current = self.apply(cfg)['input_context_tokens']
            # A failed request is never retried unchanged. Memory pressure depends on other apps and
            # model residency too; shrinking input helps without disabling the inferencer's safeguards.
            limit = max(4096, int(min(current, estimate) * .5), int(minimum_input))
            if limit >= current or limit >= estimate*.9: return None
            reason = 'Memory pressure' if 'memory guard' in str(error).lower() else 'Provider context limit'
            ceiling=None
            for pattern in (r'context\s*\((\d+)\)',r'>\s*(\d+)\s*maximum context',r'maximum context length is (\d+)',r'available context size\s*\((\d+)'):
                match=re.search(pattern,str(error),re.I)
                if match:ceiling=int(match.group(1));break
            if ceiling:limit=min(limit,max(0,ceiling-int(cfg.get('response_headroom_tokens') or 16384)))
            self.data[self.key(cfg)] = dict(input_tokens=limit, reason=reason,context_tokens=ceiling)
            temp = self.path.with_suffix('.tmp')
            temp.write_text(json.dumps(self.data, indent=2)); temp.replace(self.path)
            return self.apply(cfg)

    def learned(self,cfg):
        with self.lock:return dict(self.data.get(self.key(cfg)) or {})

    def reset(self,cfg):
        with self.lock:
            self.data.pop(self.key(cfg),None)
            temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(self.data,indent=2));temp.replace(self.path)


INDEX_SHOWN = 12        # archived records listed in the notice; project_info(run_id=…) lists them all
# How one request's input budget is divided. The office's own context (rules, board, contracts, pinned observations)
# grows to whatever it is allowed, so the live conversation needs a share that grows with the budget: with a fixed
# 12,000 tokens an engineer could not hold the seven files of one integration, read them 391 times for 20 edits, and
# five runs in a row were stopped. Of that share, part is the files the run is working on (kept in view across
# continuations) and half is left free at each continuation.
CONVERSATION_SHARE = .45
FILES_SHARE = .4
WORKING_FILE_CAP = 24000        # characters of one file shown in full; the rest is read by range
CHARACTERS_PER_TOKEN = 2.8      # of the conservative estimate used for budgets, on source text


def conversation_reserve(input_budget, fixed):
    """Estimated tokens kept for the live conversation out of `input_budget`, `fixed` being rules, tool schemas and the request."""
    return max(min(12000, input_budget // 4), int(max(0, input_budget - fixed) * CONVERSATION_SHARE))
FILES_IN_VIEW = ('Files in view. These are the contents on disk now of the files you read or changed in this run, most recent first. '
                 'They replace your earlier reads and already include your own edits: work from them. Read a file again only '
                 'after you change it, or for the part of one marked as cut.')


def select_history(history, prompt, run, fits, files=(), roomy=None):
    """Replace accumulated input with references, the files the run is working on and whole recent turns. Saved bytes
    stay intact.

    `files` is (path, text) pairs, most recently touched first: what the run would otherwise read again as soon as its
    own reads leave the conversation. They are dropped from the end when they do not fit. `roomy` is a stricter `fits`
    that leaves headroom: recent turns are kept only while it holds, so the conversation is not full again one turn
    later (a run on a 100k budget was continued 21 times in 30 turns). The newest turn stays whenever it fits at all.
    """
    archive = run.setdefault('context_records', [])
    # The head of a conversation that was shortened before is the previous notice, files and request (synthetic) and
    # turns the archive already holds. Only what came after is new: archiving all of it again at every continuation
    # made the archive grow with the square of the run's length.
    kept = min(run.get('context_kept', 0), len(history))
    fresh = history[kept:]
    start = len(archive)
    archive.extend(copy.deepcopy(fresh))
    index = [dict(index=start+i, role=m.get('role'), name=m.get('name'), characters=len(json.dumps(m, ensure_ascii=False)))
             for i, m in enumerate(fresh)]
    # The notice names the newest records only. Listing every archived message made the notice itself grow until it
    # filled the room left for the conversation.
    notice = ('Budget continuation. Prior input is saved verbatim in this run, including tool results and customer updates. '
              'Retrieve the exact evidence you need with project_info(run_id="'+run['id']+'", context_index=N, start_char=0); '
              'results are paged and provide next_start_char. Use read_file line ranges for source files. '
              'Do not re-read the whole transcript. Current task and files remain authoritative. '
              'The archive holds records 0 to %d; project_info(run_id="%s") lists them. Most recent: ' % (len(archive)-1, run['id'])
              +json.dumps(index[-INDEX_SHOWN:], ensure_ascii=False))
    def base_with(view):
        shown = [{'role':'user', 'content':FILES_IN_VIEW+'\n\n'+'\n\n'.join('=== %s ===\n%s' % (path, text) for path, text in view)}] if view else []
        return [{'role':'user', 'content':notice}] + shown + [{'role':'user', 'content':prompt}]
    # Tool calls and their results are indivisible; never leave dangling tool_call_id values.
    groups = []
    for message in history[min(run.get('context_base', 1), len(history)):]:
        if message.get('role') == 'tool' and groups: groups[-1].append(copy.deepcopy(message))
        else: groups.append([copy.deepcopy(message)])
    view = list(files)
    while view and not fits(base_with(view)): view.pop()
    # The newest turn matters more than an older file: files give way until it fits.
    if groups and fits(base_with([]) + groups[-1]):
        while view and not fits(base_with(view) + groups[-1]): view.pop()
    base = base_with(view)
    room = roomy or fits
    tail = []
    for group in reversed(groups):
        candidate = base + group + tail
        if not room(candidate):
            if not tail and fits(candidate): tail = group
            break
        tail = group + tail
    selected = base + tail
    if not fits(selected):
        raise ValueError('The task prompt or project instructions exceed the input budget even with indexed history. Work is saved; reduce the task scope or increase its input budget in Connections.')
    run['context_base'] = len(base); run['context_kept'] = len(selected)
    return selected, index
