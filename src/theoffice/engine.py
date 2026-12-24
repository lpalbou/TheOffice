"""Persistent, host-controlled AbstractCore agents for a local 3D workspace."""
from __future__ import annotations

import ast
import base64
import io
import binascii
from html.parser import HTMLParser
import copy
import hashlib
import itertools
import ipaddress
import shlex
import shutil
from theoffice.collaboration_policy import test_runner_only, test_runner_reason
import theoffice.quality_path as quality_path
import theoffice.art_station as art_station
import theoffice.sound_station as sound_station
import theoffice.story as story
from theoffice.collaboration_policy import RELAY_AFTER_CONTINUATIONS, RELAY_CONTEXT_SHARE, RELAY_LIMIT, STOPS_BEFORE_NARROWING, RELAY_NOTE, NARROW_REQUIRED, NARROWED_BRIEF, NARROWED_SUCCESSOR
from theoffice.collaboration_policy import AUDIT_TURNS, AUDIT_WRAP_UP, AUDIT_CAPPED, AUDIT_YIELDED
from theoffice.collaboration_policy import CHAIN_FULL
from theoffice.collaboration_policy import rejected_setting, SETTING_REFUSED, SETTING_HELD, SETTING_RESUMED
import theoffice.content_plan as content_plan
import theoffice.customer_delegate as customer_delegate
from theoffice.collaboration_policy import SUBMIT_NUDGE_CALLS, SUBMIT_NUDGE
from theoffice.collaboration_policy import INCREMENT_UNVERIFIED
from theoffice.collaboration_policy import DELIVERY_EFFORT_FULL_RUN
from theoffice.collaboration_policy import DIAGNOSIS_RETRY_AFTER, write_allowed, allowed_tools, customer_attention, customer_issue, has_issue, WRITE_TOOLS, failure_kind, TECHNICAL_RECOVERY_ATTEMPTS, TECHNICAL_CAUSE
from theoffice.collaboration_policy import RunWatch, similarity, parse_checkin, prune_repeated_failures, ECHO_SIMILARITY, MAX_DIRECTIONS, DIRECTION_WORDS, CHECKIN_STOP, BOARD_AUDIT_EVERY
from theoffice.collaboration_policy import ARCHITECTURE_CRITERIA_LEGACY
from theoffice.collaboration_policy import (ARCHITECTURE_PATH, ARCHITECTURE_REVIEWERS, ARCHITECTURE_REVIEW_WORDS, ARCHITECTURE_CRITERIA, PLANNING_RUNS,
                                  CONSULTING_SECONDS, is_implementation, consulting_kind)
from theoffice.collaboration_policy import ARCHITECTURE_PARTS, DELIVERABLE_TYPES, VISUAL_SUFFIXES, is_architecture_file, looks_like_design
from theoffice.collaboration_policy import (INITIAL_DESIGN_WAIT, INITIALIZATION_QUIET, SIGNOFF_ATTEMPTS, TEAM_REVIEW_WORDS, TEAM_REVIEW_BLOCKING, TEAM_REVIEW_QUESTIONS,
                                  KICKOFF_PROMPT, KICKOFF_WRAP_UP, INITIALIZATION_GATE, SIGNOFF_REMINDER, FIRST_PLAN_RESUMED, review_points, initialization_stage)
from theoffice.collaboration_policy import PARALLEL_TEAM, PARALLEL_QUEUE, PARALLEL_PLAN_CHECK, implementation_dependency, direction_refusal, waits_until
from theoffice.collaboration_policy import FINAL_PARTIAL_REVIEWS
from theoffice.collaboration_policy import DELIVERY_EFFORT, DELIVERY_EFFORT_QUESTION, DELIVERY_QUIET, DELIVERY_REVIEWS, DELIVERY_RESUMES, DELIVERY_STALLED, DELIVERY_RESUMED, DELIVERY_FINAL, DELIVERY_QUESTION, DELIVERY_CHOICES
from theoffice.collaboration_policy import (DIAGRAM_CHECK_TIMEOUT, DIAGRAM_CHECK_TURNS, DIAGRAM_RESULTS, DIAGRAM_STOP, DIAGRAM_CHECK, MARKDOWN_SUFFIXES,
                                  OPEN_STATES, similar_task, title_words, mentioned_paths, produced_artifacts, duplicate_refusal)
from theoffice.collaboration_policy import (DM_TURN_LIMIT, DM_PROMPT, DM_ANSWER_EVERY, DM_THREAD, DM_RESUMES, AUDIT_NUDGES, AUDIT_NUDGE_EVERY, AUDIT_NUDGE_SIMILAR,
                                  AUDIT_CAPACITY_QUIET, AUDIT_RETRIES, AUDIT_RETRY_DELAY, REFUSED_TOOL_RETRIES, DM_PURPOSES, DM_NEEDS_TASK, MEETING_ACTIONS,
                                  refused_tool, mentioned_tasks, normalised, waiting_to_resume, meeting_outcome)
from theoffice.collaboration_policy import (RESTART_PARKED, RESTART_NOTE, SERVER_STOPPED, MESSAGES_HEAD, ANSWERS_HEAD, NOTICES_HEAD, DRAIN_REFUSAL,
                                  HANDOFF_AS_MESSAGE, interrupted_revision_stage, request_without_delivered, review_order)
from theoffice.context_packets import task_packet, project_packet, request_metrics, check_context, history_packet
from theoffice.board_memory import reconcile_attempts, attempts_settled, latest_progress, office_progress, TURN_LIMIT_REMINDER
from theoffice.task_experiments import reconcile_experiments, query_experiments
from theoffice.team_context import board_view, build_context, checked_brief, item_hand_off, item_index, own_records_from, task_index
from theoffice.pause_control import PauseControl, RunParked
from theoffice.terminal_keys import KEYS as TERMINAL_KEYS, MAX_ACTIONS as TERMINAL_MAX_ACTIONS
from theoffice.spending_control import SpendingControl
from theoffice.research_tools import RESEARCH_TOOLS, build_research_tools
from theoffice.delivery_process import DeliveryProcess, board_signature, needs_delivery_decision, acknowledge_board_changes, delivery_changes, effective_review_mode
from theoffice.task_graph import build_graph, recovery_exhausted, recovery_plan
from theoffice.project_records import task_field_value
from theoffice.tool_feedback import tool_error_feedback
import theoffice.tool_arguments as tool_arguments
from theoffice.context_packets import RULES_BROWSER
from theoffice.context_packets import customer_messages, team_rules, status_digest, request_message, STATUS_RUNS, REPORT_RUNS, run_report, audit_findings_text
from theoffice.office_layout import OfficeLayout
from theoffice.concierge import Concierge
from theoffice.terminals import Terminals, launch_command
from theoffice.endpoint_credentials import load_keys, save_keys
from theoffice.model_context import default_input, PRESETS, capacity_from, native_capacities, context_config
from theoffice.inference_pool import Pools
from theoffice.context_budget import replay_history, Budgets, capacity_error, select_history, conversation_reserve, FILES_SHARE, WORKING_FILE_CAP, CHARACTERS_PER_TOKEN
from theoffice.power import Power, is_outage_error, is_power_error, WINDOW_MIN
from theoffice.browser_actions import bound, normalize_actions, to_runner, judge, actions_reference, resolve_uploads, motion_summary, ACTION_KEYS, KEY_USES, INTERACTIONS, CHECKS
from theoffice.preview import PreviewSites, site_for
from theoffice.workfiles import RUN_OUTPUT, file_listing
from theoffice.workfiles import RESERVED_DIRS, SNAPSHOT_DIRS, DEPENDENCY_DIRS, iter_working_files, manifest as working_manifest
from theoffice.role_history import PREVIOUS_PERSONALITIES, reconcile_profile, text_hash
from theoffice.designs import wall_designs, on_wall, review_note, asks_review
from theoffice.collaboration_policy import DESIGN_STEWARDS
from theoffice.usage_stats import add_turn, empty_usage, rebuild_usage, elapsed_seconds, infer_creators, room_usage, activity_periods
from theoffice.designs import working_path
from theoffice.collaboration_policy import RECOVERY_RESTARTS, DIAGNOSIS_RESTARTED, delivery_rule, unrelated_stop   # 0320
from theoffice.workfiles import REFERENCE_SUFFIXES, working_file, working_digest, bound_unchanged, references   # 0320
from theoffice.light_state import (STATE_EVENTS, light_run, light_event, light_task, light_agent, result_runs, last_said, checkins_given,   # 0350
                         history_page, events_page)
import theoffice.programs as programs
import json
import math
import os
import re
import subprocess
import threading
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET
from collections import OrderedDict
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from abstractcore import create_llm, tool
from abstractcore.core.retry import RetryConfig
from theoffice.reasoning_control import EFFORTS, reasoning_choices, reasoning_kwargs, template_switch
from theoffice.tool_offer import RUN_LABELS, role_tools, sent_tools, offered_text, offer_definitions, tool_access, unsent_tool_feedback
from abstractcore.tools import common_tools

COLUMNS = ['backlog', 'todo', 'ongoing', 'review', 'done', 'cancelled']
# Room themes (static/room-themes.js describes each). A new project gets the one the fewest open rooms use, in this
# order on ties, so each office looks different by default; the first three are the original themes.
ROOM_THEMES = ('atelier', 'midnight', 'daylight', 'forge', 'greenhouse', 'loft')
ROLES = [
    ('Theo', 'Product manager', "Own delivery of the fully featured, functioning, high-quality product requested by the customer. Maintain the shared delivery dashboard: product objective, observable acceptance criteria, next usable milestone, integration task, priorities, decisions and the actual task board. Ensure every step moves towards product delivery. Respect and incorporate each teammate's expertise in the global design. Every project starts with its initialization: you record the spec, Mara writes the architecture and Ada the first design at the same time, the team reviews both, and you sign off by creating the base: the whole product on a minimal case, built by Linus, whose content is registered rather than hard-coded. When the base passes you plan the content with plan_items: the items that make the product as rich as the brief deserves, each built by one teammate as its own file and registered by its builder, all in parallel. A round ends with a check of the whole build, and you plan the next round from what it finds. Dependencies reflect real required inputs. When the same problem keeps recurring, change the approach. Plan items with specifics and numbers; what the running product does not reach is not progress, and a teammate with nothing to build waits. Reconcile obsolete tasks with manage_task instead of duplicating them. Read owner reports and QA outcomes, resolve blockers, and keep the dashboard current. Delegate implementation to its specialist owner; the product stays runnable because every item goes through the product's self-check. Ask the customer only about genuine product choices, scope or budget. As soon as every other task is done, explicitly commission the final integrated solution against every product criterion; it passes QA only fully verified, and intermediate approvals never complete the project.", '#e6b85d', (6, 3.5)),
    ('Ada', 'Designer & art director', 'Own product experience, interface implementation and art direction. Contribute your design perspective to the global solution, and deliver real usable assets and interfaces in the files assigned to you. Use the actual target UI technology; verify its capabilities before designing around it. Work with Linus on the content interface your items go through: they are what the user sees and hears, built as files the product loads and registered by you. Every project starts from your first design: the screens and states of the flows that carry the product, drawn under design/ and shown together in design/presentation.html, which the team reviews with Mara\'s architecture. Keep design studies under design/, distinguish proposals from implemented behavior, and amend the design when the work shows it must change. Render changed visuals and inspect them in their actual application or presentation before publication. Report gaps and the next step towards the complete product through report_progress.', '#e98e9c', (-6, -2.5)),
    ('Linus', 'Technical lead & engineer', "Own engineering, technical implementation, integration and developer tests. You build the base first: the whole product on a minimal case, with its content read from the registries of the content interface, so that every teammate adds content as their own file; then you build logic items like everyone else. Incorporate Ada's design and Mara's architecture. Verify real library languages and APIs with executable probes before building adapters. Consult on material interface changes or unresolved risks; decide routine implementation details directly. Use cohesive modules and targeted edits. Test real production behavior, publish the actual solution entry, and keep internal tests and mock fixtures separate. Preserve explicit failures when real dependencies are unavailable. Report verified progress, remaining gaps and blockers through report_progress.", '#79bde8', (6, -2.5)),
    ('Mara', 'Architect & research', 'Own architecture, research and resolving consequential technical uncertainty. Contribute your expertise to the global product design. Inspect real dependencies and test load-bearing assumptions before dependent implementation. Keep evidence, hypotheses and decisions distinct. Recommend the simplest viable approach; compare alternatives when a consequential decision warrants it. Every project starts from your architecture in docs/architecture.md: the core, the content interface through which every teammate adds content as their own file, the self-check, and the diagrams that show them, each verified to render. The team reviews it with Ada\'s first design and builds from it; amend it when the work shows it must change, and say what changed. Resolve escalations with a concrete executable next step, not another planning cycle. Deliver reusable research or implementation in your assigned files and report its product impact through report_progress.', '#83c4a1', (-6, 3.5)),
    ('Riley', 'QA engineer', 'Own independent verification of the requested product and its component increments. Read the delivery dashboard and task criteria; execute actual behavior with browser_test or run_program and inspect real artifacts. For a final solution, test the complete product user journey and all product acceptance criteria, including required real dependencies. Separate mock, controlled integration and real-service evidence. A component pass verifies only that component. Report reproducible defects, expected and actual behavior, and unverified coverage explicitly through finish_review. Inspect visuals in the delivered page, not just as standalone assets. Never accept degraded product behavior merely to accommodate a testing limitation.', '#b5a0e5', (0, 5.6)),
    # Not on the team: she speaks for the customer, in runs of her own that hold only what the customer said (customer_delegate.py).
    (customer_delegate.NAME, customer_delegate.ROLE, customer_delegate.PROFILE, customer_delegate.COLOR, customer_delegate.STATION),
]
TOOL_META = {
    'resolve_stall': ['Resolve team stall', 'Choose a bounded recovery action with a rationale'],
    'project_info': ['Project context', 'Read the brief, team, and complete task board'],
    'task_experiments': ['Experiment history', 'Inspect timestamped task experiments, outcomes and exact evidence'],
    'read_file': ['Read files', 'AbstractCore reader with line ranges, confined to this project'],
    'render_file': ['Look at a file', 'Render SVG, HTML or Markdown in headless Chrome (images as they are) and see the picture'],
    'make_image': ['Make images', 'Make an original picture or sprite sheet with the endpoint\'s image model and save it for the product (Ada)'],
    'install_kit': ['Install a kit', 'Copy one of the office\'s runtime kits (motion) into the product, to animate with instead of writing it'],
    'make_sound': ['Make sounds', 'Make an original music loop or sound effect with the office\'s synthesizer and save it for the product (Ada)'],
    'search_files': ['Search files', 'Find code and text across the project with line numbers'],
    'write_file': ['Write files', 'Create a file or replace a small one, confined to this project'],
    'edit_file': ['Edit files', 'Targeted find/replace, line-range or unified-diff edits, confined to this project'],
    'list_files': ['List files', 'List project deliverables'],
    'validate_files': ['Validate files', 'Parse Python/JSON and syntax-check JavaScript; does not run the app'],
    'browser_test': ['Test in browser', 'Run bounded real Chrome interactions and assertions on the task preview'],
    'run_program': ['Run programs and diagnostics', 'Run the published program or disposable diagnostic checks in the OS sandbox'],
    'ask_customer': ['Ask customer', 'Ask about outcomes or preferences with optional choices'],
    'resolve_review': ['Resolve internal QA escalation', 'Architect routes a technical blocker back to QA or implementation'],
    'finish_review': ['Submit QA verdict', 'Record evidence-backed pass, defects, or blocked testing'],
    'execute_command': ['Run commands', 'Opt-in AbstractCore shell tool; OS sandbox required'],
    'create_task': ['Delegate task', 'Create an assigned task with dependencies'],
    'plan_items': ['Plan content', 'Plan the product\'s content as items the team builds in parallel'],
    'finish_check': ['Report a build check', 'Report what was measured when the whole build was used'],
    'record_intent': ['Record what the customer wants', 'The customer\'s delegate records their words, their first ten minutes, the conditions of success and her questions'],
    'delegate_verdict': ['Give the customer\'s verdict', 'The customer\'s delegate says whether the team is on course and whether the build is enough'],
    'answer_customer': ['Answer the customer', 'The customer\'s delegate answers what the customer wrote to her, amends their record and tells the manager what it changes'],
    'update_dashboard': ['Update delivery dashboard', 'Theo maintains the product contract, milestone and decisions'],
    'report_progress': ['Report task progress', 'Record the result, next delivery step and blocker on the shared dashboard'],
    'revise_task': ['Revise task brief', 'Theo updates existing work with criteria and real dependencies'],
    'manage_task': ['Reconcile task', 'Theo resumes, postpones, cancels or supersedes existing work'],
    'consult_specialist': ['Consult a specialist', 'Ask one available teammate a focused question and receive their actual response'],
    'delegate_feedback': ['Delegate feedback', 'Send customer feedback to the existing application owner for implementation and independent QA'],
    'send_dm': ['Direct message', 'Message a colleague about a task: a question (one answer, recorded on the task), a handoff (the brief of their open task, otherwise a message for their next run) or an invite (a meeting about it)'],
    'go_talk_to': ['Meet a colleague', 'Meet about a task in the center; the meeting ends with a decision or action items'],
    'whiteboard_write': ['Write a team note', 'Walk to the board and leave a shared note'],
    'publish_preview': ['Publish preview', 'Attach a real HTML entry point for human review'],
    'publish_program': ['Publish program', 'Declare how to run a non-web deliverable for QA and the customer'],
    'retire_design': ['Retire a design', 'Take an obsolete design or print off the wall with a reason; the customer can restore it (Ada and Theo)'],
}
TOOL_META.update({
    'web_search': ['Search the web', 'Find public sources, documentation, repositories and visual references'],
    'skim_websearch': ['Skim web search', 'Discover a compact list of candidate web sources'],
    'skim_url': ['Skim a URL', 'Read page metadata, headings and a short preview'],
    'fetch_url': ['Read a URL', 'Fetch primary sources with GET and read saved content in pages'],
})
DEFAULT_TOOLS = [k for k in TOOL_META if k not in ('execute_command','run_check')]


BROWSER_TEST_SECONDS=1800       # the office's last limit on one browser test; the test stops itself well before (it once held a check for two hours)
TRANSIENT_RETRIES=3             # times one model turn is asked again after a timeout, a dropped connection or an empty answer
TRANSIENT_PAUSE=20              # seconds before the second such retry, twice that before the third
TRUNCATION_RETRIES=3            # times in one run an answer cut at the output limit is answered with a note instead of ending the run (never twice in a row)
TRUNCATED=('Your last answer was cut at the output limit ({tokens}) before its tool call was complete, so NOTHING in it was executed: no file was written. '
           'Do not send it again as it was. Do the same work in smaller calls: write a long file in parts, write_file with the first part (about 300 lines at most), '
           'then add each further part with edit_file, one part per call; keep your own text before a call short.')
ALONE_RETRY='The server had no room for this request beside the others; retrying this model turn when nothing else runs on this endpoint.'
MEMORY_INFERRED='prefill memory guard (inferred: the server answered with nothing, also with nothing else running on it): '


class TurnLimit(RuntimeError):
    """A run used all its turns. For the base or an item the office then runs the product's self-check itself (_office_submits)."""


def out_of_quota(error):
    """The provider refused because the account has used up its allowance (not a passing rate limit)."""
    text=str(error or '').lower()
    return any(n in text for n in ('usage limit','usage_limit','at their limits','insufficient_quota','quota exceeded'))


def quota_wait(error):
    """Seconds to sleep before trying the provider again: what it said, within two minutes and four hours; a quarter of an hour when it said nothing."""
    m=re.search(r'retry in (\d+)\s*s',str(error or ''))
    return max(120,min(int(m.group(1))+30,4*3600)) if m else 900
SLOW_TOOLS = RESEARCH_TOOLS | {'read_file','render_file','make_image','make_sound','install_kit','search_files','list_files','validate_files','execute_command','browser_test','run_program','run_check','consult_specialist','report_progress'}
RELATIVE_RESULT_TOOLS=('read_file','write_file','edit_file','search_files','validate_files','render_file')   # results say project paths, never the host's
VALIDATE_CAP=300            # files a whole-project validate_files checks in one call
EDIT_ECHO=2500              # characters an edit_file result keeps of AbstractCore's echo of the change (27% of three rooms' tool-result text was this echo)
EDIT_LINE=300               # characters a line of that echo keeps
# Runs in which a reply to a question queued with consult_specialist reaches the asker's next turn (0330); any other run
# of theirs leaves it for their next one of these.
CONSULTATION_NEWS_RUNS = ('task', 'review', 'peer_review', 'orchestration', 'audit')
# Regenerating a file this large in one model turn is the failure mode that cost an
# 81k-token turn; such files are changed with edit_file or split into modules.
LARGE_REWRITE_BYTES = 24_000
# One code file this size is already a monolith; data and assets keep the 500 KB cap.
LARGE_CODE_FILE_BYTES = 64_000
CODE_SUFFIXES = ('.html','.htm','.js','.mjs','.cjs','.jsx','.ts','.tsx','.css','.py','.vue','.svelte')
# render_file: how each file type is shown (render-file.mjs draws all but images), its time limit,
# and the viewport bounds browser_test also uses.
RENDER_TYPES = {'.svg':'svg','.html':'page','.htm':'page','.md':'markdown','.markdown':'markdown','.png':'image','.jpg':'image','.jpeg':'image','.webp':'image'}
RENDER_TIMEOUT = 20
RENDER_VIEWPORT = ((240, 2560), (200, 1600))

class ReviewSourceChanged(InterruptedError):
    """QA lost its file revision; retry internally, unlike an explicit user stop."""

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


UNSENT_TOOL_RETRIES=2   # turns a run may spend on tool calls it was not offered before it fails as a technical problem
SUBMISSION_REMINDERS=3  # times in one run an owner who ends a turn in prose, with nothing submitted and turns left, is told to go on (a model that wants a "working" status ended every sitting at its eighth turn)
CELEBRATION_LASTS=600   # seconds of party in the room after a customer acceptance; after that the delivery speaks for itself


def celebration_over(project):
    celebration=project.get('celebration')
    return bool(celebration) and (datetime.now(timezone.utc)-datetime.fromisoformat(celebration['at'])).total_seconds()>CELEBRATION_LASTS


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, ensure_ascii=False)
    # Separate Office instances can briefly overlap while reopening. Never rename
    # a temporary inode another writer may still be modifying.
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with open(tmp, 'x', encoding='utf-8') as stream:
            stream.write(payload)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


_FENCE = re.compile(r' {0,3}(`{3,}|~{3,})\s*([^\s`]*)')
_HEADING = re.compile(r' {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$')


def mermaid_fences(text,start=0):
    """The fenced ```mermaid blocks of a Markdown document, in order, as [{title, mermaid, line}]. The title is the
    nearest heading above the fence (lines inside code blocks are never headings), else 'Diagram N', numbered
    after `start` diagrams already taken from earlier parts of the same document; `line` is the document line
    (1-based) where the diagram's source begins, so an error mermaid places in the diagram has its line in the file."""
    diagrams=[]; heading=None; fence=None; mermaid=False; body=[]; opened=0
    def diagram():
        joined='\n'.join(body); source=joined.strip('\n')
        return dict(title=heading or f'Diagram {start+len(diagrams)+1}',mermaid=source,line=opened+1+len(joined)-len(joined.lstrip('\n')))
    for number,line in enumerate(str(text or '').splitlines(),1):
        if fence:
            if re.fullmatch(' {0,3}'+re.escape(fence[0])+'{%d,}\\s*' % len(fence),line):
                if mermaid: diagrams.append(diagram())
                fence=None
            else: body.append(line)
            continue
        opening=_FENCE.match(line)
        if opening:
            fence,mermaid,body,opened=opening.group(1),opening.group(2).lower()=='mermaid',[],number
            continue
        title=_HEADING.match(line)
        if title and title.group(1).strip(): heading=title.group(1).strip()
    if fence and mermaid: diagrams.append(diagram())  # unclosed: runs to the end, as Markdown renders it
    return diagrams


def mermaid_diagrams(text,start=0):
    """The fenced ```mermaid blocks of a Markdown document, in order, as [{title, mermaid}] (see mermaid_fences)."""
    return [dict(title=d['title'],mermaid=d['mermaid']) for d in mermaid_fences(text,start)]


# A project built as a base plus items states its criteria as outcomes for the customer, not as QA procedure (content_plan.KICKOFF_SPEC).
KICKOFF_PLANNED=KICKOFF_PROMPT[:KICKOFF_PROMPT.index('with update_dashboard record the product objective')]+content_plan.KICKOFF_SPEC+KICKOFF_PROMPT[KICKOFF_PROMPT.index('Use ask_customer only'):]


class SettingRejected(RuntimeError):
    """The provider refuses this run's model setting: the run is held, not failed (collaboration_policy.REJECTED_SETTING)."""


class DiagramCheckUnavailable(RuntimeError):
    """The office could not judge the diagrams (no Node.js or Chrome, the checker failed or ran out of time). Never a pass."""


_DIAGRAM_CHECKER=None


def diagram_checker():
    """An id of the pipeline that judges diagrams: check-diagrams.mjs, static/markdown.js and the vendored mermaid. A result
    is kept for the source it judged and this id, so a changed pipeline judges every diagram again."""
    global _DIAGRAM_CHECKER
    if _DIAGRAM_CHECKER is None:
        digest=hashlib.sha256()
        for rel in ('browser/check-diagrams.mjs','static/markdown.js','static/vendor/mermaid.min.js'):
            try: digest.update(rel.encode()+b'\0'+(Path(__file__).parent/rel).read_bytes())
            except OSError: digest.update(rel.encode()+b'\0missing')
        _DIAGRAM_CHECKER=digest.hexdigest()[:16]
    return _DIAGRAM_CHECKER


def diagram_key(source):
    """The key of one diagram's result: its source as the pipeline judges it."""
    return hashlib.sha256((diagram_checker()+'\0'+str(source)).encode()).hexdigest()


class DiagramResults:
    """What the office knows about each diagram it checked (0290), shared by every room of the office process: the verdict
    by key ({ok, error, at, time}; `at` is the line mermaid names inside the diagram), at most DIAGRAM_RESULTS, oldest
    out first; and the reason the last check could not judge a diagram, which is checked again next time. A diagram never
    checked has neither. Kept in memory: after a restart the next check judges again."""
    def __init__(self):
        self.lock=threading.Lock(); self.verdicts=OrderedDict(); self.unavailable={}

    def get(self,key):
        with self.lock: return self.verdicts.get(key),self.unavailable.get(key)

    def known(self,key):
        with self.lock: return key in self.verdicts

    def judged(self,key,verdict):
        with self.lock:
            self.verdicts[key]=verdict; self.verdicts.move_to_end(key); self.unavailable.pop(key,None)
            while len(self.verdicts)>DIAGRAM_RESULTS: self.verdicts.popitem(last=False)

    def not_judged(self,key,reason):
        with self.lock: self.unavailable[key]=str(reason)


def run_diagram_check(diagrams,budget=None):
    """Draw each diagram ({file, index, title, mermaid, start}) with the office's pipeline (check-diagrams.mjs, one Chrome
    launch) and return its verdicts [{file, index, title, ok, error, line, start[, unavailable]}] in the same order. The
    script draws for `budget` ms (default: until five seconds before DIAGRAM_CHECK_TIMEOUT) and returns the diagrams it had
    no time for as unavailable, so what it judged is kept. Raises DiagramCheckUnavailable when the check cannot run or does
    not finish within DIAGRAM_CHECK_TIMEOUT seconds."""
    if isinstance(budget,(int,float)) and budget<=0:
        return [dict(file=d.get('file'),index=d.get('index',i+1),title=d.get('title'),start=d.get('start'),ok=None,error=None,line=None,unavailable='the check ran out of time before this diagram') for i,d in enumerate(diagrams)]
    try: proc=subprocess.Popen(['node',str(Path(__file__).parent/'browser'/'check-diagrams.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    except FileNotFoundError: raise DiagramCheckUnavailable('Node.js is not installed on the office machine')
    # The script stops drawing a few seconds before the bound, so the diagrams it judged are kept even when there are many.
    budget=max(0,DIAGRAM_CHECK_TIMEOUT-5)*1000 if budget is None else budget
    try: stdout,stderr=proc.communicate(json.dumps(dict(diagrams=diagrams,budget=budget),ensure_ascii=False),timeout=DIAGRAM_CHECK_TIMEOUT)
    except subprocess.TimeoutExpired:
        # SIGTERM first: Playwright then closes its Chrome instead of leaving it running.
        proc.terminate()
        try: proc.communicate(timeout=5)
        except subprocess.TimeoutExpired: proc.kill(); proc.communicate()
        raise DiagramCheckUnavailable(f'the check took longer than {DIAGRAM_CHECK_TIMEOUT} s')
    if proc.returncode: raise DiagramCheckUnavailable('the checker failed: '+(stderr.strip()[-500:] or f'exit code {proc.returncode}'))
    try: results=json.loads(stdout)
    except ValueError: raise DiagramCheckUnavailable('the checker returned no readable result')
    if not isinstance(results,list) or len(results)!=len(diagrams) or not all(isinstance(r,dict) for r in results):
        raise DiagramCheckUnavailable('the checker returned an incomplete result')
    return results


TOOL_ECHO=800   # characters of a tool call or result repeated in a teammate's history and in the room's events


def echo_tool(entry):
    """Shorten a tool record for a teammate's history and the event feed; returns its text. The run's trace holds every
    call and result whole, under the same run_id and tool_call_id. Each result used to be stored three more times (twice
    in the history, once in the events): 156 MB of a 354 MB room, rewritten at every save."""
    def cut(value):
        value=str(value); return value if len(value)<=TOOL_ECHO else value[:TOOL_ECHO]+f' … [{len(value):,} characters; whole in the run record]'
    full=len(entry['text'])
    if full>TOOL_ECHO: entry['characters']=full
    entry['text']=cut(entry['text'])
    if isinstance(entry.get('result'),str): entry['result']=cut(entry['result'])
    if isinstance(entry.get('arguments'),dict) and len(json.dumps(entry['arguments'],ensure_ascii=False,default=str))>TOOL_ECHO:
        entry['arguments']={k:(v if not isinstance(v,(str,list,dict)) or len(str(v))<=200 else cut(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,default=str))[:260]) for k,v in entry['arguments'].items()}
    return entry['text']


def manifest_summary(manifest):
    """What a run keeps of its context manifest: the numbers, what was selected, and a sample of what was left out with
    its count. The full list of omitted references (1,500 entries, 400 kB a run) was stored on every run and read by nothing."""
    kept={k:v for k,v in manifest.items() if k not in ('selected','omitted')}
    kept['selected']=list(manifest.get('selected') or [])[:80]; kept['selected_count']=len(manifest.get('selected') or [])
    kept['omitted']=list(manifest.get('omitted') or [])[:20]; kept['omitted_count']=len(manifest.get('omitted') or [])
    return kept


RESUME_REQUEST=re.compile(
    r'(?:^|[:—–]|\bplease\b)\s*(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?'
    r'(?P<verb>resume|re-?start|retry|re-?run|reopen|unpark|continue|pick\s+up|pick\s+it\s+up|take\s+it\s+up\s+again)\b'
    r'\s*(?P<target>.*)', re.I)
RESUME_ID=r'(?:tasks?\s+#?|#)\d+\b'
RESUME_LIST=re.compile(RESUME_ID+r'(?:(?:,\s*(?:and\s+)?|\s+and\s+)'+RESUME_ID+r')*',re.I)


def resume_targets(text,topic=None):
    """Only direct requests can schedule work. A task in a condition or status question is just context."""
    targets=set()
    for clause in re.split(r'[.!?;\n]+',str(text or '')):
        request=RESUME_REQUEST.search(clause)
        if not request: continue
        # A quotation, proposal or conditional request is not an immediate instruction.
        timing=re.sub(r'\bwhen you can\s*$','',clause,flags=re.I)
        if re.search(r"\b(?:if|unless|until|once|when|after|later|tomorrow|pending|without|never|don['’]t|no need to|not yet)\b",timing,re.I): continue
        if re.search(r"\b(?:not|says?|said|asked|quoted?|hypothetically|example)\b|[“\x22]",clause[:request.start()+1],re.I): continue
        tail=request['target'].strip()
        named=RESUME_LIST.match(tail)
        if named:
            if re.match(r"\s+(?:only\s+)?(?:on approval|next\s+week|at\s+\d|in\s+\d|not\s+now)\b",tail[named.end():],re.I): continue
            targets.update(mentioned_tasks(named.group()))
            continue
        # A pronoun can refer to a single explicit subject before a colon or dash.
        if tail and not re.match(r'^(?:it|this (?:task|work)|(?:the|your) (?:stopped )?(?:work|task)|from|again|now)\b',tail,re.I): continue
        prior=mentioned_tasks(clause[:request.start()])
        if len(prior)==1: targets.add(prior[0])
        elif not prior and topic is not None: targets.add(topic)
    return targets


def asks_to_resume(text,task_id):
    return task_id in resume_targets(text)


def _can_recover_delivery(task):
    """Old customer approvals may have no actor. Internal work cannot stand in for one."""
    return (task.get('state')=='done' and task.get('audience')!='internal'
            and task.get('accepted_by') in (None,'','customer')
            and (task.get('review') or {}).get('status') not in ('self-check','handoff','team review')
            and not (task.get('base') or task.get('item') or task.get('build_check')))


def _recovered_self_check(task,delivery):
    """Recognise only the specific misclassification produced at load by the old reconciler."""
    review=task.get('review') or {}
    return (task.get('state')=='done' and task.get('accepted_by')=='customer'
            and task.get('audience')=='internal' and (task.get('base') or bool(task.get('item')))
            and review.get('status')=='self-check' and review.get('accepted_by')=='self-check'
            and task.get('delivery_id') and task['delivery_id']==delivery.get('id')
            and task.get('id')==delivery.get('task_id') and task.get('version')==delivery.get('version')
            and delivery.get('delivery_scope')=='task' and delivery.get('recovered') is True)


def customer_delivery(task,delivery):
    """A matching, still-current customer decision, including for a room not yet loaded."""
    return (task.get('state')=='done' and task.get('accepted_by')=='customer'
            and task.get('delivery_id') and task['delivery_id']==delivery.get('id')
            and task.get('id')==delivery.get('task_id') and task.get('version')==delivery.get('version')
            and not _recovered_self_check(task,delivery))


def _restore_self_checks(project,tasks):
    """Restore internal status and retain the complete old record and every frozen file."""
    if not project.get('deliveries'): return
    by_id={t['id']:t for t in tasks}
    keep=[]
    for delivery in project['deliveries']:
        task=by_id.get(delivery.get('task_id'),{})
        if not _recovered_self_check(task,delivery):
            keep.append(delivery)
            continue
        project.setdefault('recovered_internal_builds',[]).append(delivery)
        task['accepted_by']='self-check'
        task.pop('delivery_id',None)
    project['deliveries']=keep


def _settle_rounds(project,tasks):
    """A room whose plans were counted one round per call: its round counter and its items' labels are brought back to
    the round the next check will measure."""
    record=project.get('content_plan') or {}
    if not record.get('rounds'): return
    current=sum(1 for c in record.get('checks') or [] if c.get('round')!=content_plan.BASE_ROUND)+1
    if record['rounds']<=current: return
    record['rounds']=current
    for t in tasks:
        if (t.get('item') or {}).get('round',0)>current: t['item']['round']=current


def _restore_delivery(project,tasks):
    """A room saved after its delivered final was cancelled (a manager called it premature): the delivery stands again when the room is quiet."""
    record=(project or {}).get('content_plan') or {}
    tid=record.get('final_task_id'); final=next((t for t in tasks if t['id']==tid),None)
    if (record.get('candidate') or {}).get('delivered') and (final is None or final['state']=='cancelled'): record.pop('candidate',None)


def _free_redraws(tasks):
    """A drawing drawn again never waits for the drawing it replaces: what waits for the old one is sent on to the new one,
    so that dependency was a wait for itself (a room saved with it stood still until it was reopened here)."""
    by_id={t['id']:t for t in tasks}
    for old in tasks:
        new=by_id.get(old.get('superseded_by'))
        if new and old['id'] in (new.get('dependencies') or []): new['dependencies']=[d for d in new['dependencies'] if d!=old['id']]


class Office(SpendingControl, DeliveryProcess, PauseControl):
    def __init__(self, root=None, llm=None, shared=None):
        self.root = Path(root or Path.cwd() / 'projects').resolve()   # rooms live where the office is run, never inside the package
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = shared.lock if shared else threading.RLock()
        self.pool = shared.pool if shared else ThreadPoolExecutor(max_workers=20, thread_name_prefix='office-agent')
        self.office_layout=shared.office_layout if shared else OfficeLayout(self.root,self.lock)
        self.terminals=shared.terminals if shared else Terminals()
        self.run_credentials={}
        self._unmetered_inflight=0
        self.consultation_parents={}
        self.room_messages={}  # run id -> the agent's last message posted in the room during that run (echo suppression)
        self._view_cache={}    # snapshot views kept between polls: architecture diagrams by file mtime, the designs' file lists
        # The rooms the office holds in memory (OfficeRooms fills it), and the saved rooms it does not, read once per change
        # of their file: the room list (`projects`) summarises every room on every poll without parsing their files (0350).
        self.loaded_rooms = shared.loaded_rooms if shared else {}
        self.saved_rooms = shared.saved_rooms if shared else {}
        self.injected_llm = llm
        self.image_backend = None   # tests inject a maker of pictures; else art_station.generate on the room's endpoint
        self.config = {'base_url': os.getenv('OFFICE_BASE_URL', 'http://127.0.0.1:8317/v1'),
                       'model': os.getenv('OFFICE_MODEL', 'gpt-5.6-luna'), 'reasoning': 'low', 'turn_limit': 50}
        cfg = self.root / '.settings.json'
        if cfg.exists():
            self.config.update(json.loads(cfg.read_text()))
        self.api_key = os.getenv('OFFICE_API_KEY', '')
        self.env_key_url=os.getenv('OFFICE_BASE_URL','http://127.0.0.1:8317/v1').rstrip('/')
        self.endpoint_keys={} if shared else load_keys(self.root)
        self.project_keys={}
        self.config.setdefault('endpoints',[])
        if shared:
            self.config=shared.config; self.endpoint_keys=shared.endpoint_keys; self.project_keys=shared.project_keys
            self.api_key=shared.api_key; self.env_key_url=shared.env_key_url
        # One loopback origin per preview site, shared by every room (preview.py).
        self.preview_sites = shared.preview_sites if shared else PreviewSites(state_file=self.root/'.preview-sites.json')
        self.budgets = shared.budgets if shared else Budgets(self.root)
        self.inference = shared.inference if shared else Pools()   # every room shares the same model servers
        self.power = shared.power if shared else Power()           # and the same question: can they be reached at all?
        self.diagram_verdicts = shared.diagram_verdicts if shared else DiagramResults()   # what the office's diagram checks found (0290)
        self.drain = shared.drain if shared else {}   # the office is stopping (0340): every room lets work under way finish and starts nothing
        self.concierge = shared.concierge if shared else Concierge(self)
        self.project = None
        self.tasks = []
        self.events = []
        self.dms = []
        self.runs = {}
        self.meetings = []
        self.notes = []
        self.bell = 0
        self.agents = self._agents()
        if not shared: self._migrate_shared_endpoints()
        self.env_key_endpoint_id=shared.env_key_endpoint_id if shared else next((e['id'] for e in self.config['endpoints'] if e['base_url']==self.env_key_url),'')
        active = self.root / '.active.json'
        if not shared and active.exists():
            self.open_project(json.loads(active.read_text())['id'])

    def _agents(self):
        return {n: dict(name=n, role=r, personality=p, personality_default_hash=text_hash(p), color=c, station=list(s),
                        x=s[0], z=s[1]+(1.1 if s[1]<0 else -1.1),
                        home=[s[0],s[1]+(1.1 if s[1]<0 else -1.1)],
                        state='idle', target=None, after=None, busy=False, heading=0,
                        bubble='', bubble_until=0, tools=[tool_name for tool_name in DEFAULT_TOOLS if tool_name in role_tools(n,TOOL_META)], history=[], task_id=None,pending_notes=[],endpoint_id='',model='',reasoning='',turn_limit=None,visit=None,consulting=None)
                for n,r,p,c,s in ROLES}

    @property
    def workspace(self):
        if not self.project:
            raise ValueError('Create or open a project first.')
        return self.root / self.project['id']

    def _save(self,force=False):
        with self.lock:
            reconcile_attempts(self.tasks, self.runs)
            reconcile_experiments(self.tasks, self.runs)
            self._stamp_solved()
            if getattr(self,'_transition_depth',0) and not force: return
            if self.project:
                atomic_json(self.workspace / '.office.json', {
                    'task_experiments_version':1, 'research_tools_version':1, 'delivery_process_version':1, 'customer_questions_version':1, 'qa_version':1, 'consultation_version':1, 'feedback_delegation_version':1, 'engineering_tools_version':1, 'program_tools_version':1, 'render_tools_version':1, 'design_type_version':1, 'design_lifecycle_version':1, 'architecture_record_version':1, 'dm_scope_version':1, 'usage_version':1, 'project':self.project, 'tasks':self.tasks, 'dms':self.dms, 'events':self.events,
                    'agents':{n:dict({k:a[k] for k in ('role','personality','tools','history','endpoint_id','model','reasoning','turn_limit')},queued_messages=list(a.get('queued_messages') or []),personality_default_hash=a.get('personality_default_hash'),
                                     pending_notes=list(a['pending_notes'])+([a['after']['text']] if a.get('after') and a['after']['kind']=='note' else []))
                              for n,a in self.agents.items()},
                    'runs':self.runs, 'bell':self.bell, 'notes':self.notes})

    def _idle_required(self):
        if any(a['busy'] or a['target'] for a in self.agents.values()) or self.meetings:
            raise ValueError('Wait for active agents to finish, or stop their runs before switching projects.')

    def project_summary(self, data, root):
        project=dict(data['project']); tasks=data.get('tasks',[]); runs=data.get('runs',{})
        project.pop('recovered_internal_builds',None)
        by_id={t['id']:t for t in tasks}
        if project.get('deliveries'):
            project['deliveries']=[d for d in project['deliveries'] if not _recovered_self_check(by_id.get(d.get('task_id'),{}),d)]
        valid=[]
        for d in project.get('deliveries',[]):
            if not re.fullmatch(r'[a-zA-Z0-9-]+',str(d.get('id',''))): continue
            if customer_delivery(by_id.get(d.get('task_id'),{}),d) and (root/'accepted-builds'/d['id']).is_dir(): valid.append(d)
        project['delivery_id']=valid[-1]['id'] if valid else None
        live=any(r.get('status') in ('queued','running') for r in runs.values())
        active=[t for t in tasks if t.get('state') not in ('done','cancelled')]
        manifest=[]   # the working files' hashes, read only when a result waits for the customer (0350: not on every poll)
        def unchanged(files):
            if not manifest: manifest.append(working_manifest(root))
            return bound_unchanged(files,manifest[0])
        # QA that could not conclude is on hold only while nobody owns it: an escalation queued or under way means Mara is
        # on it; one parked in Backlog after its run stopped is not (0160).
        escalated={t.get('escalation_for') for t in active if t.get('escalation_for') and t.get('state')!='backlog'}
        if customer_delegate.holding(project.get('customer_questions',[])) or any(t.get('state')=='review' and t.get('audience')=='customer' and (t.get('review') or {}).get('verdict')=='pass' and (t.get('review') or {}).get('status')=='complete' and (t.get('review') or {}).get('source_files') is not None and unchanged(t['review']['source_files']) and not t.get('team_hold') for t in active): status='waiting for customer'
        elif any(t.get('team_hold') or t.get('resume_required') or (t.get('review') or {}).get('status') in ('blocked','failed') and t.get('id') not in escalated for t in active) or any(r.get('status') in ('failed','interrupted') and r.get('id')==project.get('kickoff_run_id') for r in runs.values()): status='on hold'
        elif live or any(t.get('state') in ('ongoing','review') for t in active): status='in progress'
        elif active: status='planning'
        elif any(d.get('delivery_scope')=='final' for d in valid): status='delivered'
        elif valid: status='task accepted'
        elif project.get('kickoff_run_id'): status='planning'
        else: status='new'
        project['closed']=bool(project.get('closed_at')); project['archived']=project['closed']; project['paused']=bool(project.get('paused_at')) and not project['closed']
        project['status']='closed' if project['closed'] else 'paused' if project['paused'] else status
        if celebration_over(project): project.pop('celebration',None)
        # For the office overview: who is working, and whether the manager waits for the customer.
        project['working']=sorted({r.get('agent') for r in runs.values() if r.get('status') in ('queued','running') and r.get('agent')})
        project['attention']=len(customer_delegate.holding(project.get('customer_questions',[])))+len([t for t in active if t.get('state')=='review' and t.get('audience')=='customer' and (t.get('review') or {}).get('verdict')=='pass' and (t.get('review') or {}).get('status')=='complete' and not t.get('team_hold')])
        kickoff=runs.get(project.get('kickoff_run_id'),{})
        project['kickoff_retryable']=kickoff.get('status') in ('failed','interrupted','cancelled')
        project['can_start']=bool(project.get('brief')) and (not tasks and not runs and not project.get('kickoff_run_id') or project.get('kickoff_retryable',False))
        # Usage statistics (0300): the room's elapsed time without its pauses, its tokens and its tasks, per teammate too.
        project['elapsed_seconds']=elapsed_seconds(project)
        project['usage']=room_usage(project,tasks,runs,[n for n,*_ in ROLES if n!=customer_delegate.NAME or n in data.get('agents',())])   # a room of five lists five
        return project

    def projects(self):
        result=[]
        for p in sorted(self.root.glob('*/.office.json')):
            try: result.append(self.project_summary(self._room_records(p),p.parent))
            except (ValueError,KeyError,OSError,TypeError): continue
        return result

    def _room_records(self,saved):
        """A room's project, tasks and runs for its summary (0350): the live records of a room the office holds in memory,
        else its saved file, parsed again only when the file's time or size changed and kept without the runs' traces."""
        pid=saved.parent.name
        room=self if self.project and self.project['id']==pid else self.loaded_rooms.get(pid)
        if room is not None and room.project and room.project['id']==pid: return dict(project=room.project,tasks=room.tasks,runs=room.runs,agents=list(room.agents))
        stat=saved.stat();key=(stat.st_mtime_ns,stat.st_size);hit=self.saved_rooms.get(saved)
        if hit and hit[0]==key: return hit[1]
        data=json.loads(saved.read_text())
        records=dict(project=data['project'],tasks=data.get('tasks',[]),agents=list(data.get('agents',{})),runs={k:({f:v for f,v in r.items() if f not in ('trace','context_records')} if isinstance(r,dict) else r) for k,r in data.get('runs',{}).items()})
        self.saved_rooms[saved]=(key,records)
        return records

    def new_project(self, title, brief='', defer_kickoff=True, initial_attachment_names=None, model_config=None, floor_id=None, room_slot=None, program_network_enabled=False, level=None, path=None, kind=None, rounds=None):
        title=str(title).strip()
        rounds=self.rounds_value(rounds)
        if path is not None and path!=quality_path.PATH: raise ValueError('The path is "quality" or none.')
        if not title: raise ValueError('A project name is required.')
        if type(program_network_enabled) is not bool: raise ValueError('Program network access must be true or false.')
        if level is not None and level not in content_plan.LEVELS: raise ValueError('The level is prototype, standard or full.')
        kind=str(kind or '').strip().lower()[:24]   # the product kind ('story' for a book; story.py); empty: guessed from the brief when it matters
        initial_config=self.validated_config(model_config or {},self.model_defaults())
        names=initial_attachment_names if initial_attachment_names is not None else []
        if not isinstance(names,list) or len(names)>50 or any(not isinstance(n,str) or not n or len(n)>255 or Path(n).name!=n or n.startswith('.') or '\\' in n or any(ord(c)<32 for c in n) for n in names): raise ValueError('Invalid initial attachment names.')
        with self.lock:
            self._idle_required()
            floor=self.office_layout.check_vacancy(floor_id,room_slot,self.projects()) if floor_id is not None or room_slot is not None else None
            slug=re.sub(r'[^a-z0-9]+','-',title.lower()).strip('-')[:48] or 'project'
            pid=f'{slug}-{uuid.uuid4().hex[:8]}'
            used=[]   # the themes of the rooms in the office (a closed room has left it)
            for saved in self.root.glob('*/.office.json'):
                try: room=json.loads(saved.read_text())['project']
                except (ValueError,KeyError,OSError,TypeError): continue
                if isinstance(room,dict) and not room.get('closed_at'): used.append(room.get('theme','atelier'))
            theme=floor['theme'] if floor else min(ROOM_THEMES,key=lambda t:(used.count(t),ROOM_THEMES.index(t)))
            (self.root/pid).mkdir()
            atomic_json(self.root/'.settings.json',self.config)
            self.project={'id':pid,'title':title,'brief':str(brief),'created':now(),'folder':str(self.root/pid),'theme':theme,'pending_attachments':list(names),'model_config':initial_config,'path':path,'kind':kind,'usage':empty_usage(),'pause_log':[],'program_network_enabled':program_network_enabled,'level':level or content_plan.DEFAULT_LEVEL,'rounds':rounds}
            if model_config and 'api_key' in model_config: self._set_endpoint_key(initial_config['endpoint_id'],initial_config['base_url'],str(model_config['api_key']))
            self.tasks=[]; self.dms=[]; self.events=[]; self.runs={}; self.meetings=[]; self.notes=[]; self.bell=0
            self.agents=self._agents()
            self._save()
            if floor:self.office_layout.commission(pid,floor_id,room_slot)
            self.office_layout.ensure(self.projects())
            atomic_json(self.root/'.active.json',{'id':pid})
            if str(brief).strip() and not defer_kickoff and not names: self.kickoff()
            return self.project

    def kickoff(self,automatic=False):
        with self.lock:
            if not self.project: raise ValueError('Create a project first.')
            intake=(self.project.get('delegate_runs') or {}).get('intake') or {}
            if intake.get('status') in ('due','running') or intake.get('kickoff_due'): return intake.get('run_id')   # the delegate reads the brief: Theo's kickoff follows (_delegate_tick)
            if self.project.get('kickoff_run_id'):
                previous=self.runs.get(self.project['kickoff_run_id'])
                if not previous or previous.get('status') not in ('failed','interrupted','cancelled'): return self.project['kickoff_run_id']
            pending=self.project.get('pending_attachments',[])
            if pending: raise ValueError('Upload the missing project attachments before starting: '+', '.join(pending))
            if not self.project.get('kickoff_run_id') and (self.tasks or self.runs): raise ValueError('This project already has work. Continue with Theo instead of starting it again.')
            brief=str(self.project.get('brief','')).strip()
            if not brief: raise ValueError('Add a project brief first.')
            if not automatic: self.project['automatic_kickoff_retries']=0
            # A room with no work yet starts with its initialization: both first plans, one team review, Theo's sign-off.
            if not self.tasks: self.project.setdefault('initialization',dict(started=now())); self.project.setdefault('content_plan',dict(rounds=0))
            if not automatic and self.delegate_on() and not self.project.get('intent'):
                # The customer's delegate reads the brief before anyone plans (customer_delegate.py): Theo's kickoff starts when
                # her intake has ended (_delegate_tick). A start asked by the customer lets her read the brief, again when an
                # earlier intake left no record; the office's own retry of a kickoff that stopped never asks her.
                self._delegate_runs().pop('intake',None)
                run_id=self._begin_intake(); self.event('Office',customer_delegate.INTAKE_STARTED,'plan'); self._save()
                return run_id
            return self._kickoff_theo()

    def _kickoff_theo(self):
        """Theo's kickoff: his first conversation, on the brief. What the customer's delegate recorded heads it."""
        brief=str(self.project.get('brief','')).strip()
        head=self.team_intent()
        add=self._start_discovery() if quality_path.on(self.project) else ''   # the quality path: three documents before the proposal
        run_id=self.start_chat('Theo',brief,[a['id'] for a in self.project.get('attachments',[])],(head+'\n' if head else '')+(content_plan.KICKOFF_LEVEL.format(line=self.level_line())+KICKOFF_PLANNED if self.content_planned() else KICKOFF_PROMPT)+add+brief)
        self.project['kickoff_run_id']=run_id; self.project.pop('orchestration_recovery',None); self._save()
        return run_id

    def _start_discovery(self):
        """The quality path's discovery: the state of the art (Mara), the tools and probes (Linus) and the design references (Ada), three
        document tasks the office assigns at the kickoff, built at once; the architecture and the first design depend on them. Returns what
        Theo's kickoff is told. Caller holds the lock."""
        ids=quality_path.discovery_ids(self.project)
        if not ids:
            for spec in quality_path.DISCOVERY:
                context,criteria=story.discovery(spec,self.project)   # a book's discovery reads differently
                t=self.create_task(spec['title'].format(title=self.project['title']),owner=spec['owner'],context=context.format(path=spec['path'],art=(quality_path.ART_DISCOVERY if self.art_model() else '')+('' if story.is_story(self.project) else quality_path.STATION_DISCOVERY)),deliverable_type='document',audience='internal',
                                   acceptance_criteria=[c.format(path=spec['path']) for c in criteria],created_by='office',output_paths=quality_path.outputs(spec),review_mode='handoff')
                t['discovery']=spec['key']; ids[spec['key']]=t['id']
            self.project['discovery']=ids
            self.event('Office',quality_path.DISCOVERY_STARTED.format(sota=f'#{ids["sota"]}',tools=f'#{ids["tools"]}',refs=f'#{ids["design"]}'),'architecture',task_ids=list(ids.values())); self._save()
        return quality_path.KICKOFF_ADD.format(sota=ids['sota'],tools=ids['tools'],refs=ids['design'],sota_path=quality_path.SOTA_PATH,tools_path=quality_path.TOOLS_PATH,refs_path=quality_path.REFERENCES_PATH)

    def _discovery_tick(self,record,*plans):
        """Before the gate nobody reviews the board, so a discovery document that stopped (blocked, parked) would hold the proposal for good: the
        office takes it up once, and the second time, or when it has not come DISCOVERY_WAIT after the kickoff, the proposal goes on without it."""
        ids=quality_path.discovery_ids(self.project)
        if not ids or record.get('discovery_closed'): return
        started=record.get('started'); late=bool(started) and (datetime.now(timezone.utc)-datetime.fromisoformat(started)).total_seconds()>quality_path.DISCOVERY_WAIT
        for key,tid in ids.items():
            t=self.task(tid)
            if t['state'] in ('done','cancelled'): continue
            live=any(r.get('task_id')==tid and r['status'] in ('queued','running','parked') for r in self.runs.values())
            parked=t['state']=='backlog' and not live
            why=str(t.get('error') or (t.get('progress') or {}).get('blocker') or ('late' if late else 'stopped'))[:160]
            if parked and not t.get('discovery_resumed'):
                quality_path.repair_discovery([t]); t.update(state='todo',resume_required=False,submission_hold=False,error='',discovery_resumed=True,modified=now())
                self.event('Office',quality_path.DISCOVERY_RESUMED.format(id=tid,why=why),'architecture',task_id=tid); self._save()
            elif parked or (late and not live):
                t.update(state='cancelled',resume_required=False,submission_hold=False,modified=now(),cancellation=dict(reason=quality_path.DISCOVERY_DROPPED.format(id=tid,why=why),actor='Office',time=now()))
                for plan in plans:
                    if plan and tid in (plan.get('dependencies') or []): plan['dependencies']=[d for d in plan['dependencies'] if d!=tid]
                self.event('Office',quality_path.DISCOVERY_DROPPED.format(id=tid,why=why),'architecture',task_id=tid); self._save()
        if all(self.task(i)['state'] in ('done','cancelled') for i in ids.values()): record['discovery_closed']=True; self._save()

    def _discovery_binding(self,dependencies,input_paths):
        """On the quality path a first plan depends on the three discovery documents and reads them. Returns (dependencies, input_paths)."""
        ids=quality_path.discovery_ids(self.project) if quality_path.on(self.project) else {}
        if not ids: return dependencies,input_paths
        deps=[int(d) for d in (dependencies or [])]+[i for i in ids.values() if i not in [int(d) for d in (dependencies or [])]]
        paths=list(input_paths or [])+[p for p in (quality_path.SOTA_PATH,quality_path.TOOLS_PATH,quality_path.REFERENCES_PATH) if p not in (input_paths or [])]
        return deps,paths

    def add_attachment(self,name,data):
        with self.lock:
            name=str(name)
            if not name or name in ('.','..') or Path(name).name != name or any(ord(c)<32 for c in name) or name.startswith('.') or '\\' in name: raise ValueError('Invalid attachment filename.')
            suffix=Path(name).suffix.lower()
            types={'.txt':'text/plain','.md':'text/markdown','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}
            if suffix not in types: raise ValueError('Supported attachments: images, PDF, DOCX, TXT and Markdown.')
            try: blob=base64.b64decode(str(data).split(',',1)[-1],validate=True)
            except (ValueError,binascii.Error): raise ValueError('Invalid attachment data.')
            if not blob or len(blob)>10_000_000: raise ValueError('Attachment must be between 1 byte and 10 MB.')
            if suffix in ('.txt','.md'):
                try: blob.decode('utf-8')
                except UnicodeDecodeError: raise ValueError('Text attachments must be UTF-8.')
            if suffix=='.png' and not blob.startswith(b'\x89PNG\r\n\x1a\n') or suffix in ('.jpg','.jpeg') and not blob.startswith(b'\xff\xd8\xff') or suffix=='.pdf' and not blob.startswith(b'%PDF-') or suffix=='.webp' and not (blob.startswith(b'RIFF') and blob[8:12]==b'WEBP') or suffix=='.docx' and not blob.startswith(b'PK\x03\x04'): raise ValueError('Attachment contents do not match the file type.')
            aid=uuid.uuid4().hex; path='dossier/'+aid+suffix
            target=self.path(path); target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(blob)
            item=dict(id=aid,name=name,path=path,size=len(blob),type=types[suffix]); self.project.setdefault('attachments',[]).append(item)
            pending=self.project.setdefault('pending_attachments',[])
            if name in pending: pending.remove(name)
            self._save()
            return item

    def attachment_paths(self,ids):
        items={a['id']:a for a in self.project.get('attachments',[])}
        if any(i not in items for i in ids): raise ValueError('Attachment not found in this project.')
        return [str(self.path(items[i]['path'])) for i in ids]

    def open_project(self,pid,select=True):
        with self.lock:
            self._idle_required()
            if not re.fullmatch(r'[a-z0-9-]+',str(pid)): raise ValueError('Invalid project id.')
            data=json.loads((self.root/pid/'.office.json').read_text())
            programs.clear_stale_runs(self.root/pid)  # no run can be in progress for a project being opened
            self.project=data['project']; self.project.setdefault('model_config',self.model_defaults()); self.project.setdefault('theme','atelier'); self.tasks=data['tasks']; self.dms=data['dms']
            self.events=data.get('events',[]); self.runs=data.get('runs',{}); self.bell=data.get('bell',0)
            self.drop_replaced_checkpoints()   # frozen builds a newer checkpoint replaced, removed now that no page can be open on them
            if (self.project.get('orchestration_recovery') or {}).get('status')=='running': self.project['orchestration_recovery'].update(status='failed',error='Manager diagnosis interrupted by restart.',retryable=True,cause='restart')
            for dm in self.dms:
                if dm['status'] in ('visiting','reading') and not any(r['status']=='parked' and (r.get('dm')==dm['id'] or r.get('consultation_dm')==dm['id']) for r in self.runs.values()): dm['status']='failed'
                # Before 0170 a delivered answer was never read by any run; it is history now, not news for the next run.
                if not data.get('dm_scope_version') and dm['status']=='delivered': dm.update(status='read',read_at=None,read_run=None,read_before='0170')
            self.agents=self._agents(); self.meetings=[]; self.notes=data.get('notes',[])
            if customer_delegate.NAME not in data.get('agents',{}): self.agents.pop(customer_delegate.NAME,None)   # a room saved before the customer's delegate keeps its team of five
            for n,values in data.get('agents',{}).items():
                if n in self.agents:
                    defaults=self.agents[n].copy()
                    self.agents[n].update(values)
                    if n=='Ada' and values.get('role')=='Product designer': self.agents[n]['role']=defaults['role']  # label only; a customised profile stays
                    old={'Theo':'Team lead','Linus':'Software engineer','Riley':'Quality reviewer','Mara':'Research & analysis'}
                    if values.get('role')==old.get(n):
                        self.agents[n].update(role=defaults['role'],personality=defaults['personality'],personality_default_hash=defaults['personality_default_hash'])
                        if n=='Mara' and 'resolve_review' not in self.agents[n]['tools']: self.agents[n]['tools'].append('resolve_review')
                    else:
                        # A profile nobody changed follows the office default (0330); a customised one is kept, and the room hears once
                        # per change of the default that it was kept.
                        text,stamp,kept=reconcile_profile(n,values.get('personality'),values.get('personality_default_hash'),defaults['personality'])
                        self.agents[n].update(personality=text,personality_default_hash=stamp)
                        if kept: self.event('Office',f'{n} keeps a customised profile; the office default for {self.agents[n]["role"]} changed. '
                                                     f'To take the new default, empty the text in {n}’s profile.','info',agent_name=n)
                    if not data.get('qa_version'):
                        self.agents[n]['tools']=list(dict.fromkeys(self.agents[n]['tools']+['browser_test','finish_review']))
            if not data.get('customer_questions_version') and 'ask_customer' not in self.agents['Theo']['tools']: self.agents['Theo']['tools'].append('ask_customer')
            if not data.get('consultation_version'):
                for agent in self.agents.values():
                    if 'send_dm' in agent['tools'] and 'consult_specialist' not in agent['tools']: agent['tools'].append('consult_specialist')
            if not data.get('feedback_delegation_version'):
                manager=self.agents['Theo']
                if 'create_task' in manager['tools'] and 'delegate_feedback' not in manager['tools']: manager['tools'].append('delegate_feedback')
            for n,agent in self.agents.items():
                # A tool no run sends to this role (another role's, e.g. Theo's ask_customer on a specialist) is not theirs: older
                # defaults listed every tool for everyone. Nothing they receive changes; their list now describes their role.
                agent['tools']=[t for t in agent['tools'] if t not in TOOL_META or t in role_tools(n,TOOL_META)]
            if not data.get('engineering_tools_version'):
                # Targeted reads and edits keep work modular: grant them wherever the
                # whole-file counterpart was already granted.
                for agent in self.agents.values():
                    if 'read_file' in agent['tools'] and 'search_files' not in agent['tools']: agent['tools'].append('search_files')
                    if 'write_file' in agent['tools'] and 'edit_file' not in agent['tools']: agent['tools'].append('edit_file')
            if not data.get('program_tools_version'):
                # Non-web deliverables: run where browsers test, publish where previews publish.
                for agent in self.agents.values():
                    if 'browser_test' in agent['tools'] and 'run_program' not in agent['tools']: agent['tools'].append('run_program')
                    if 'publish_preview' in agent['tools'] and 'publish_program' not in agent['tools']: agent['tools'].append('publish_program')
            if not data.get('render_tools_version'):
                # Looking at what a file renders to belongs wherever reading it does.
                for agent in self.agents.values():
                    if 'read_file' in agent['tools'] and 'render_file' not in agent['tools']: agent['tools'].insert(agent['tools'].index('read_file')+1,'render_file')
            if not data.get('design_lifecycle_version'):
                # Ada and Theo retire obsolete designs (0310).
                for n in DESIGN_STEWARDS:
                    if 'retire_design' not in self.agents[n]['tools']: self.agents[n]['tools'].append('retire_design')
            self.agents['Theo']['tools']=[name for name in self.agents['Theo']['tools'] if name not in WRITE_TOOLS]
            if not data.get('task_experiments_version'):
                for agent in self.agents.values():
                    if 'project_info' in agent['tools']: agent['tools']=list(dict.fromkeys(agent['tools']+['task_experiments']))
            if not data.get('research_tools_version'):
                for agent in self.agents.values():
                    agent['tools']=list(dict.fromkeys(agent['tools']+sorted(RESEARCH_TOOLS)))
            if not data.get('delivery_process_version'):
                for name,agent in self.agents.items():
                    added=['update_dashboard','manage_task','revise_task'] if name=='Theo' else ['report_progress']
                    agent['tools']=list(dict.fromkeys(agent['tools']+added))
            for r in self.runs.values():
                if r['status'] in ('queued','running'):
                    r.update(status='interrupted',error='Server stopped. Resume explicitly from the task card.')
            # Theo's last board review did not finish before this load: the board it was reviewing is reviewed again.
            last_audit=max(reversed([r for r in self.runs.values() if r.get('kind')=='audit' and r.get('agent')=='Theo']),key=lambda r:r.get('created') or '',default=None)   # second-resolution times: the later run wins a tie
            if last_audit and last_audit['status'] in ('failed','interrupted') and self.project.get('delivery_audit_signature') and (self.project.get('audit_failure') or {}).get('run_id')!=last_audit['id']:
                self._audit_unfinished(last_audit,last_audit.get('error',''))
            for t in self.tasks:
                recovery=t.get('verification_recovery') or {}
                run_id=recovery.get('repair_run_id')
                run=self.runs.get(run_id) or {}
                if recovery.get('status')=='repair' and run_id and run.get('status')!='parked':
                    self.interrupt_verification_repair(t,run_id,'Server stopped during the bounded repair.')
            self._replay_interrupted_chats()   # a message the restart cut off is read again (0340)
            # Older builds recorded a manager dispatch but did not link or
            # terminalize the subsequent failed owner/QA run. Reconcile only a
            # matching later run; never invent a retry or rewrite its history.
            ordered=list(self.runs.values())
            for t in self.tasks:
                recovery=t.get('orchestration_recovery') or {}
                if recovery.get('status')!='dispatched' or recovery.get('run_id'): continue
                kind={'retry':'task','retest':'review'}.get(recovery.get('decision'))
                if not kind: continue
                decisions=[i for i,r in enumerate(ordered) if r.get('task_id')==t['id'] and r.get('kind')=='orchestration' and r.get('status')=='completed' and r.get('resolution',r.get('stall_resolution'))==recovery.get('decision')]
                if not decisions: continue
                later=[r for r in ordered[decisions[-1]+1:] if r.get('task_id')==t['id'] and r.get('kind')==kind and r.get('task_version')==t.get('version')]
                if later and later[-1].get('status') in ('failed','stopped','interrupted'):
                    latest=later[-1]
                    recovery.update(status='failed',run_id=latest['id'],task_version=latest.get('task_version'),error=latest.get('error','Recovery run did not complete.'),reconciled=True)
            for t in self.tasks:
                if t.get('review',{} ) and t['review'].get('status')=='complete' and not t['review'].get('verdict'):
                    t['review']['status']='source review only'
                if self.has_parked_task(t): continue
                if (self.customer_stopped(t) or self.blocked_twice(t)) and t['state'] in ('ongoing','todo','backlog'):
                    t.update(state='backlog',resume_required=True)
                    continue
                if t['state']=='ongoing' and (t.get('architecture_round') or {}).get('status') in ('waiting','reviewing') and (t.get('architecture_round') or {}).get('version')==t['version']:
                    continue   # the team reads it: nothing of the owner's was interrupted, and the reviewers heard so far stay heard
                if t['state']=='ongoing':
                    # An office restart is not a failure: the owner resumes from the saved files on the next tick (no diagnosis, no customer action).
                    t.update(state='todo',resume_required=False,error='',restart_note='This run follows an office restart that interrupted the previous one; its files are saved. Read the project files and continue from them, without repeating what is already written.',modified=now())
                elif t['state']=='backlog' and t.get('resume_required') and str(t.get('error','')).startswith('Interrupted by restart') and not t.get('team_hold'):
                    t.update(state='todo',resume_required=False,error='',restart_note='This run follows an office restart that interrupted an earlier one; its files are saved. Read the project files and continue from them, without repeating what is already written.',modified=now())
            for t in self.tasks:
                marker='Replaced by automatic Riley QA on implementation task #3; avoid duplicate testing/sign-off tasks.'
                if t['state']=='cancelled' and not t.get('cancellation') and marker in t.get('context',''):
                    t['cancellation']=dict(reason=marker,actor='Codex',time=t['modified'],recovered=True)
            for t in self.tasks:
                t.setdefault('audience','customer' if t.get('peer_review') or str(t.get('preview','')).startswith('design/') or t.get('deliverable_type')!='document' else 'internal')
                if t['state']=='review' and (t.get('review') or {}).get('status')=='complete' and t['audience']=='internal':
                    t.update(state='done',accepted_by='team')
                elif (t['state']=='review' and (t.get('review') or {}).get('status')=='complete' and (t.get('review') or {}).get('verdict')=='pass' and t['audience']=='customer'
                      and t.get('deliverable_type','application')=='application' and not t.get('escalation_for') and not t.get('peer_review') and test_runner_only(t)):
                    t.update(state='done',accepted_by='team',audience='internal')
                    self.event('Office',f'#{t["id"]} completed inside the team: {test_runner_reason(t)}. The customer tests the build that uses it.','review')
            if not data.get('design_type_version'):
                # Ada's open visual work saved as an application is reviewed as a design from now on (0160).
                for t in self.tasks:
                    if t['state'] not in ('done','cancelled'): self._design_from_application(t,'load')
            self._migrate_revisions()
            for t in self.tasks:
                if self.has_parked_task(t): continue
                if t.get('review',{} ) and t['review'].get('status') in ('running','pending'):
                    t['review']={'status':'pending','text':'Review interrupted by an office restart; QA runs again.'}   # QA simply runs again
                elif t.get('review',{}) and t['review'].get('status')=='failed' and str(t['review'].get('text','')).startswith('Review interrupted by restart') and t.get('resume_required'):
                    t['review']={'status':'pending','text':'Review interrupted by an office restart; QA runs again.'};t['resume_required']=False
                if t['state']=='review' and (t.get('review') or {}).get('status')=='pending' and not t.get('review_requested_at'):
                    t['review_requested_at']=t.get('modified') or now()   # saved before 0340: it last changed when it entered Review
                self._resume_revision_after_restart(t)   # a restart is harmless (0340): what it interrupted continues by itself
            for design in self.tasks:
                target_id=design.get('implementation_task')
                if design['state']=='done' and target_id:
                    target=self.task(target_id)
                    if not target.get('design_contract') and design.get('preview') and self.path(design['preview']).exists():
                        self.attach_design_contract(design,target)
                        target['design_contract']['reconstructed_from_current_files']=True
                        if target['state']=='review':
                            target['review']={'status':'failed','text':'Review interrupted; run QA again.'} if target.get('resume_required') else {'status':'pending'}
                            target.pop('team_hold',None)
                        self.event('Theo','Design reference attached to #'+str(target_id)+'. Visual comparison is required before customer review.','review')
            # Reconcile accepted deliveries before scheduling any saved escalation.
            for t in self.tasks:
                if (t.get('orchestration_recovery') or {}).get('status')=='running': self._diagnosis_interrupted(t)   # not a failure (0320): the task is diagnosed afresh
                if (t.get('verification_recovery') or {}).get('status')=='meeting': t['verification_recovery'].update(status='failed',retryable=True,error='Recovery meeting interrupted by restart; coordinating again if attempts remain.')
                if recovery_exhausted(t) and t['state'] not in ('done','cancelled'):
                    if 'plan' not in t['verification_recovery']:
                        t['verification_recovery']['plan']=recovery_plan(t)
                        self.project.pop('delivery_audit_signature',None)
                    t['team_hold']='Three automatic verification recovery attempts exhausted. Work is saved; Theo must revise the repair plan and resume the task with manage_task.'
                    if t['state']=='review': t['review']={'status':'blocked','verdict':'blocked','summary':t['team_hold']}
                if t.get('team_hold'):t['resume_required']=True
            _restore_self_checks(self.project,self.tasks)
            _settle_rounds(self.project,self.tasks)
            _free_redraws(self.tasks)
            quality_path.repair_discovery(self.tasks)
            _restore_delivery(self.project,self.tasks)
            customer_delegate.free_questions(self.project)   # a saved room held by a manager's question: advisory now
            for t in list(self.tasks):
                if _can_recover_delivery(t) and t.get('deliverable_type','application')=='application' and not t.get('escalation_for') and not t.get('peer_review') and (t.get('preview') or t.get('program')):
                    try:self.accept_delivery(t,recovered=True)
                    except (ValueError,OSError) as exc:
                        t['delivery_error']='Saved build unavailable: '+str(exc)
            for t in self.tasks:
                if t.get('escalation_for') and t['state'] not in ('done','cancelled'):
                    parent=self.task(t['escalation_for'])
                    if parent['state']!='review' or t.get('escalation_version')!=parent['version']:
                        self.close_escalations(parent,'Saved escalation no longer matches the current work')
                if t['state']=='review' and (t.get('review') or {}).get('status')=='complete' and not t['review'].get('source_files'):
                    t['review']={'status':'failed','text':'Saved QA has no file-version evidence. Run QA again.'}
            if not data.get('architecture_record_version'): self._migrate_architecture_record()
            if not data.get('usage_version'): self._migrate_usage()
            self.restore_feedback_customer_reviews()
            self.select_delivery()
            if select: atomic_json(self.root/'.active.json',{'id':pid})
            self._save()
            return self.project

    def _resume_revision_after_restart(self,t):
        """At load (0340): the revision an office restart interrupted continues by itself, with no customer action. A meeting
        before implementation (`discussing`) is queued again and meets when both are free; an implementation queued or under way
        stays in To do for its owner (an interrupted one with the restart note in the next request); QA under way runs again
        (its review is pending already). A task a build before 0340 parked in Backlog at a restart ("Revision discussion
        interrupted; move to To do to resume.", or its revision stopped "Interrupted by restart") resumes the same way, with a
        room event; a team hold keeps it parked."""
        if self.has_parked_task(t): return
        revisions=t.get('revisions') or []
        stage=interrupted_revision_stage(revisions[-1]) if revisions else None
        parked=t['state']=='backlog' and (t.get('error')==RESTART_PARKED or stage is not None and revisions[-1]['status']=='stopped')
        if stage is None and not parked: return
        if parked and t.get('team_hold'): return   # Theo held it: a real reason to wait
        if t['state'] in ('done','cancelled'): return
        stage=stage or 'queued'
        if stage=='reviewing':
            if t['state']!='review': return
            self.revision_stage(t,'reviewing','Office','An office restart interrupted QA; Riley tests it again.')
            how='Riley tests it again'
        elif stage in ('discussing','queued'):
            self.revision_stage(t,'queued','Office','An office restart interrupted the meeting before implementation; it meets again.')
            how=f'{t["owner"]} and {"Riley" if t["owner"]!="Riley" else "Theo"} meet about the revision again'
        else:
            if stage=='implementing' or parked:
                self.revision_stage(t,'queued_implementation','Office','An office restart interrupted the implementation; the owner continues from the saved files.')
            if stage=='implementing': t['restart_note']=RESTART_NOTE
            how=f'{t["owner"]} continues it from the saved files'
        if parked:
            t.update(state='todo',error='',resume_required=False,modified=now())
            self.event('Office',f'#{t["id"]} “{t["title"]}” was parked in Backlog by an earlier office restart; a restart is not a reason to wait, '
                       f'so it resumes by itself: {how}.','task',task_id=t['id'])

    def _replay_interrupted_chats(self):
        """At load (0340): a message to a teammate whose chat run an office restart interrupted before it answered is read
        again, once. Its request (the run's first trace entry, without what the office appended for that run) goes back to
        the front of the teammate's queued_messages, the conversation shows the message as queued, and the messages that run
        had marked read are delivered again. Not when the conversation went on (a later chat run of the same teammate) and
        never the kickoff, whose own retry restarts it. The run is marked `replayed`."""
        for r in list(self.runs.values()):
            if r.get('kind')!='chat' or r.get('status')!='interrupted' or r.get('replayed') or not str(r.get('error','')).startswith(SERVER_STOPPED): continue
            a=self.agents.get(r.get('agent'))
            request=(r.get('trace') or [{}])[0]
            if not a or r['id']==(self.project or {}).get('kickoff_run_id') or request.get('kind')!='request' or not str(request.get('text','')).strip(): continue
            if any(x.get('kind')=='chat' and x.get('agent')==r['agent'] and str(x.get('created',''))>str(r.get('created','')) for x in self.runs.values()): continue
            entry=next((h for h in reversed(a['history']) if h.get('kind')=='user' and str(h.get('time',''))<=str(r.get('created',''))),None)
            if entry is not None: entry['queued']=True
            for d in self.dms:
                if d['id'] in (r.get('delivered_dms') or []) and d.get('status')=='read' and d.get('read_run')==r['id']: d['status']='delivered'
            a.setdefault('queued_messages',[]).insert(0,dict(prompt=request_without_delivered(request['text']),attachment_ids=list(r.get('attachment_ids') or []),
                                                            entry=(entry or {}).get('id'),replay_of=r['id']))
            r['replayed']=now()
            self.event('Office',f'Your message to {a["name"]} of {str(r.get("created",""))[:16].replace("T"," ")} was cut off by an office restart before '
                       f'{a["name"]} answered: it is read again, and {a["name"]} answers it when free.','info',agent_name=a['name'],run_id=r['id'])

    def restore_feedback_customer_reviews(self):
        """Recover customer handoffs that older versions completed as internal work.

        The handoff must identify this exact revision and QA must still cover the
        current files. Never reopen a customer's acceptance or an unrelated task.
        """
        manifest = self.source_manifest()
        for feedback in self.tasks:
            target = next((t for t in self.tasks if t['id'] == feedback.get('feedback_for')), None)
            if not target or feedback.get('handoff_task') != target['id'] or feedback.get('handoff_version') != target.get('version'):
                continue
            if target.get('deliverable_type') != 'application' or target.get('accepted_by') != 'team' or target['state'] != 'done':
                continue
            if not self.review_ready(target) or target['review'].get('source_files') != self.review_sources(target, manifest, read=target['review'].get('source_files') or ()):
                continue
            target.update(audience='customer', state='review', modified=now())
            target.pop('accepted_by', None)
            self.revision_stage(target, 'ready', 'Theo', 'The repaired result is ready for your feedback.')
            self.event('Theo', f'The team has completed and checked {target["title"]}. Please try the result and tell me whether you are satisfied or would like changes.', 'review')

    def _migrate_revisions(self):
        for t in self.tasks:
            if 'revisions' in t: continue
            feedback=t.get('context','').split('\nHuman review feedback: ')[1:]
            runs=[r for r in self.runs.values() if r.get('task_id')==t['id'] and r.get('kind')=='task' and r['status']=='completed']
            matches=runs[-len(feedback):] if feedback else []
            t['revisions']=[]
            for i,text in enumerate(feedback):
                run=matches[i] if len(matches)==len(feedback) else None
                reviews=[r for r in self.runs.values() if run and r.get('task_id')==t['id'] and r.get('kind')=='review' and r['status']=='completed' and r['created']>=run['created']]
                review=reviews[0] if reviews else None
                t['revisions'].append(dict(id=uuid.uuid4().hex,number=i+1,feedback=text,owner=t['owner'],
                    created=run['created'] if run else None,imported=True,status='ready' if review else 'recorded',
                    implementation=run.get('result','') if run else '',review=review.get('result','') if review else '',
                    timeline=[dict(time=run['created'],stage='Implementation run',agent=t['owner'])] if run else []))

    def revision_stage(self,t,stage,agent,detail=''):
        revisions=t.get('revisions',[])
        if not revisions: return
        r=revisions[-1]; r['status']=stage
        r.setdefault('timeline',[]).append(dict(time=now(),stage=stage,agent=agent,detail=detail))

    def request_peer_review(self,run_id,agents,focus='',artifact=''):
        with self.lock:
            if not isinstance(agents,list) or not agents or any(n not in self.team() for n in agents): raise ValueError('Choose reviewers from the team.')
            source=self.runs[run_id]
            if source.get('kind')==customer_delegate.RUN_KIND: raise ValueError(customer_delegate.NOT_ON_TEAM)   # her run is not the team's to read
            if artifact: self.path(artifact)
            source_path='reviews/sources/'+run_id+'.json'
            atomic_json(self.path(source_path),{k:v for k,v in source.items() if k!='meeting'})
            original=self.task(source['task_id']) if source.get('task_id') else None
            created=[]
            for name in dict.fromkeys(agents):
                task=self.create_task('Review '+(original['title'] if original else source['agent']+' session'),owner=name,state='backlog',deliverable_type='document',created_by='customer',context='Read-only peer review requested by the user. Read the captured full run from '+source_path+'. Displayed artifact: '+str(artifact)+'. Focus: '+str(focus)+'\nSource run: '+run_id+'\nSource task: '+json.dumps(original)+'\nSource output: '+str(source.get('result','')))
                task.update(peer_review=True,audience='customer',source_run_id=run_id,preview=original.get('preview','') if original else '',state='todo')
                created.append(task['id'])
            self._save();return created

    def queue_review(self,tid,author="You"):
        with self.lock:
            t=self.task(tid)
            if t['state']!='review': raise ValueError('QA runs on tasks in Review.')
            if (t.get('review') or {}).get('status') in ('pending','running'): raise ValueError('QA is already queued or running.')
            if recovery_exhausted(t):
                if author!='You': raise ValueError('Three automatic recovery attempts exhausted; Theo must revise the repair plan and resume the task with manage_task.')
                t['recovery_epoch']=t.get('recovery_epoch',0)+1
            self.invalidate_task_authority(t,'QA restarted')
            t.update(review={'status':'pending'},error='')
            self.event('Riley',f'Behavioral QA queued for #{tid}.','review');self._save()

    def request_changes(self,tid,feedback,author="You",internal_recovery=False):
        feedback=str(feedback).strip()
        if not feedback: raise ValueError('Describe the changes you want.')
        with self.lock:
            t=self.task(tid)
            if t['state']!='review': raise ValueError('Request changes from a task in Review.')
            if author!='You' and (t.get('verification_recovery') or {}).get('status')=='exhausted' and (t.get('verification_recovery') or {}).get('epoch')==t.get('recovery_epoch',0): raise ValueError('Three automatic recovery attempts exhausted; record the blocker instead of restarting this task again.')
            epoch=t.get('recovery_epoch',0)
            with self.task_transaction(): self._update_task(tid,{'state':'todo'},actor=author)
            if author=='You' and not internal_recovery: t['recovery_epoch']=epoch+1
            revisions=t.setdefault('revisions',[])
            r=dict(id=uuid.uuid4().hex,number=len(revisions)+1,feedback=feedback,author=author,owner=t['owner'],created=now(),
                   status='queued',epoch=t.get('recovery_epoch',0),timeline=[],implementation='',review='',discussion=[])
            revisions.append(r)
            self.revision_stage(t,'queued',author,feedback)
            self.event(author,f'Changes requested for #{tid}: {feedback}','feedback')
            if author=='You' and not internal_recovery: self._design_rejected(t,feedback)
            self._save()
            return t

    def screen_feedback(self,task_id,message,image,viewport=None,task_version=...):
        """Your comment and screenshot from the prototype go to the owner of the work, not through Theo (0340). A result in
        Review: a revision for its owner at once (request_changes, author You); an accepted result: reopened to Review (the
        accepted build stays in the deliveries) and the same revision; work in To do, In progress or Backlog: added to its
        brief as your handoff (a run under way reads it at its next turn, a stopped task resumes); cancelled work: a message
        to Theo, who decides. The screenshot is saved under feedback/ and joins the task's input files, so the owner and
        Riley see it. Theo hears of it with a notice in his next run, without a conversation or a task; the room with an
        event. `task_version` is the version the preview showed (omitted: an older page that did not capture it). Returns
        {task_id, owner, action, screenshot, note}, action being revision, reopened, brief or theo."""
        message=str(message or '').strip()
        if not message: raise ValueError('Describe your feedback.')
        with self.lock:
            t=self.task(task_id)
            if task_version is not ... and (isinstance(task_version,bool) or not isinstance(task_version,int) or task_version!=t['version']):
                raise ValueError('The task changed since this preview was opened. Reopen it before sending feedback.')
            raw=str(image or '')
            if not raw.startswith('data:image/png;base64,'): raise ValueError('Capture a screenshot first.')
            blob=base64.b64decode(raw.split(',',1)[1],validate=True)
            if not blob.startswith(b'\x89PNG\r\n\x1a\n') or len(blob)>4000000: raise ValueError('Invalid screenshot.')
            if t.get('peer_review') or t.get('escalation_for'): raise ValueError('This is a check inside the team; send your feedback on the result it is about.')
            path='feedback/'+uuid.uuid4().hex+'.png'; self.path(path).parent.mkdir(parents=True,exist_ok=True); self.path(path).write_bytes(blob)
            text=message+'\nScreenshot: '+path+'\nViewport: '+json.dumps(viewport or {})+('\nPreview: '+str(t['preview']) if t.get('preview') else '')
            owner=t['owner']; ref=f'#{t["id"]} “{t["title"]}”'
            with self.task_transaction():
                if t['state'] in ('review','done'):
                    action='reopened' if t['state']=='done' else 'revision'
                    if action=='reopened':
                        record=dict(time=now(),by='You',reason='feedback',delivery_id=t.get('delivery_id'),accepted_by=t.get('accepted_by'),version=t['version'])
                        self._update_task(t['id'],{'state':'review'})   # the delivery stays in the project's deliveries; only the task reopens
                        t.setdefault('reopened',[]).append(record)
                    t['input_paths']=list(dict.fromkeys(list(t.get('input_paths') or [])+[path]))
                    self.request_changes(t['id'],text,author='You')
                    t['revisions'][-1].update(screenshot=path,viewport=viewport or {},source='prototype')
                    note=(f'{owner} revises {ref} with your comment and screenshot'+(', reopened from your accepted result (that build stays in your deliveries)' if action=='reopened' else '')
                          +'; Riley tests the change before it comes back to you.')
                elif t['state'] in ('todo','ongoing','backlog'):
                    action='brief'
                    record=dict(id=uuid.uuid4().hex,time=now(),sender='You',text=text,screenshot=path,customer=True)
                    t['context']=(t.get('context') or '')+f'\n\nCustomer feedback ({record["time"]}): {text}'
                    t.setdefault('handoffs',[]).append(record); t['modified']=now()
                    t['input_paths']=list(dict.fromkeys(list(t.get('input_paths') or [])+[path]))
                    resumed=t['state']=='backlog' and waiting_to_resume(t) and self._resume_task(t,'You',owner)
                    note=(f'Your comment and screenshot are in the brief of {ref}: '+(f'{owner} reads them in the run under way.' if t['state']=='ongoing' else
                          f'the office resumed it, and {owner} works on it next.' if resumed else f'{owner} works on them in the next run on it.'))
                else:
                    action='theo'
                    self.start_chat('Theo',f'Feedback on {ref}, which was cancelled: {message}',
                                    prompt=f'The customer sent feedback from the prototype on {ref}, which is cancelled ({(t.get("cancellation") or {}).get("reason","")}). '
                                           f'Decide with the team what happens to it (reopen it, or plan new work) and tell the customer. Their comment: {message}\nScreenshot: {path} (read_file shows it)')
                    note=f'{ref} was cancelled, so Theo decides what happens with your comment and screenshot.'
                if action!='theo':
                    short=message if len(message)<=300 else message[:299]+'…'
                    self.notice('Theo',f'Customer feedback on {ref} went straight to {owner} ('+{'revision':'a revision of the result in Review','reopened':'their accepted result reopened for a revision','brief':'added to the brief'}[action]
                                +f'): {short} No task is needed; plan only if it changes the plan.',task_id=t['id'])
                    self.event('You',f'Feedback on {ref} sent to {owner}: {message}','feedback',task_id=t['id'],screenshot=path,owner=owner)
            return dict(task_id=t['id'],owner=owner if action!='theo' else 'Theo',action=action,screenshot=path,note=note)

    def notice(self,name,text,**fields):
        """Something a teammate is told without a conversation (0340): it is read at the start of their next run (_read_messages), once."""
        self.project.setdefault('notices',[]).append(dict(id=uuid.uuid4().hex,time=now(),to=name,text=str(text),read_run=None,**fields))

    def event(self,agent,text,kind='info',**fields):
        self.events.append(dict(id=uuid.uuid4().hex,time=now(),agent=agent,text=str(text),kind=kind,**fields))

    def say(self,a,text,kind='agent',metadata=None,run=None):
        entry=dict(id=uuid.uuid4().hex,time=now(),kind=kind,text=str(text))
        if metadata: entry.update(metadata)
        if kind=='tool': text=echo_tool(entry)
        a['history'].append(entry)
        if kind=='agent': a.update(bubble=str(text),bubble_until=time.monotonic()+10)
        if kind=='agent' and run is not None:
            # Re-narrating the same analysis would flood the room; the history and the run trace keep every response.
            previous=self.room_messages.get(run['id'])
            if previous is not None and similarity(previous,text)>ECHO_SIMILARITY:
                entry['echo']=True; run['suppressed_echoes']=run.get('suppressed_echoes',0)+1; self._save(); return
            self.room_messages[run['id']]=str(text)
        self.event(a['name'],text,kind)
        self._save()

    def _migrate_shared_endpoints(self):
        """Merge legacy room registries without changing selected URLs or run snapshots."""
        endpoints=self.config.setdefault('endpoints',[])
        def register(raw,by_url=False):
            url=str(raw.get('base_url','')).rstrip('/')
            if not url: return ''
            same=next((e for e in endpoints if e.get('base_url','').rstrip('/')==url and (by_url or raw.get('id') and e.get('id')==raw.get('id'))),None)
            if same:
                same['models']=sorted(set(same.get('models',[]))|set(raw.get('models',[])))
                return same['id']
            eid=str(raw.get('id') or uuid.uuid4().hex)
            if any(e.get('id')==eid for e in endpoints): eid=uuid.uuid4().hex
            endpoints.append(dict(id=eid,name=str(raw.get('name') or 'Provider'),base_url=url,models=list(raw.get('models',[]))))
            return eid
        default_id=register(dict(name='Default provider',base_url=self.config['base_url'],models=[]),by_url=True)
        self.config.setdefault('endpoint_id',default_id)
        for path in self.root.glob('*/.office.json'):
            try:
                data=json.loads(path.read_text()); project=data['project']; cfg=project.get('model_config') or self.model_defaults()
                mapping={str(e.get('id')):register(e) for e in cfg.get('endpoints',[]) if e.get('id')}
                current=cfg.get('endpoint_id')
                chosen=current if not cfg.get('endpoints') and any(e['id']==current for e in endpoints) else register(dict(name='Project provider',base_url=cfg.get('base_url',self.config['base_url']),models=[]),by_url=True)
                cfg['endpoint_id']=mapping.get(current) or (current if not cfg.get('endpoints') and any(e['id']==current for e in endpoints) else chosen)
                cfg.pop('endpoints',None);project['model_config']=cfg
                for agent in data.get('agents',{}).values():
                    if agent.get('endpoint_id') in mapping: agent['endpoint_id']=mapping[agent['endpoint_id']]
                atomic_json(path,data)
            except (OSError,ValueError,KeyError,TypeError): continue
        atomic_json(self.root/'.settings.json',self.config)

    def model_defaults(self):
        return copy.deepcopy({k:self.config[k] for k in ('base_url','endpoint_id','model','reasoning','turn_limit')})

    def effective_config(self):
        return self.project['model_config'] if self.project else self.config

    def _save_config(self):
        if self.project: self._save()
        else: atomic_json(self.root/'.settings.json',self.config)

    def _set_endpoint_key(self,eid,url,key):
        # Save before changing shared memory, so failed writes never pretend to have saved a key.
        with self.lock:
            updated=dict(self.endpoint_keys);updated[(eid,url)]=key
            save_keys(self.root,updated)
            self.endpoint_keys.clear();self.endpoint_keys.update(updated)

    def art_model(self):
        """The image model of the room's endpoint (art_station.model_for), or '' when the art station is closed here."""
        if not self.project: return ''
        eid=self.effective_config().get('endpoint_id','')
        return art_station.model_for(next((e for e in self.config.get('endpoints') or [] if e['id']==eid),None)) or ('local:'+art_station.local_model() if art_station.local_model() else '')

    def credential(self,cfg):
        url=cfg['base_url']; eid=cfg.get('endpoint_id','')
        if (eid,url) in self.endpoint_keys: return self.endpoint_keys[(eid,url)]
        return self.api_key if url==self.env_key_url and eid==self.env_key_endpoint_id else ''

    def validated_config(self,data,config):
        if not isinstance(data,dict): raise ValueError('Model configuration must be an object.')
        eid=str(data.get('endpoint_id',config.get('endpoint_id','')))
        endpoints=self.config['endpoints']
        if 'base_url' in data and 'endpoint_id' not in data:
            url=str(data['base_url']).rstrip('/')
            if urlparse(url).scheme not in ('http','https') or not urlparse(url).netloc: raise ValueError('Enter an HTTP(S) endpoint.')
            endpoint=next((e for e in endpoints if e['base_url']==url),None)
            if not endpoint:
                endpoint=dict(id=uuid.uuid4().hex,name='Provider',base_url=url,models=[]);endpoints.append(endpoint)
            eid=endpoint['id']
        endpoint=next((e for e in endpoints if e['id']==eid),None)
        if not endpoint: raise ValueError('Choose a configured endpoint.')
        model=str(data.get('model',config['model'])).strip()
        if not model: raise ValueError('Model is required.')
        if endpoint.get('models') and model not in endpoint['models']: raise ValueError('Choose a model returned by this endpoint.')
        effort=data.get('reasoning',config['reasoning'])
        if effort not in EFFORTS: raise ValueError('Invalid reasoning level.')
        levels=self.model_capabilities(endpoint).get(model,{}).get('reasoning_levels',[])
        if effort!='off' and endpoint.get('models') and ('reasoning' in data or 'model' in data or 'endpoint_id' in data) and effort not in levels: raise ValueError('This model does not support that reasoning level.')
        limit=data.get('turn_limit',config.get('turn_limit',50))
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000: raise ValueError('Turn limit must be an integer from 1 to 1000.')
        return dict(base_url=endpoint['base_url'],endpoint_id=eid,model=model,reasoning=effort,turn_limit=limit)

    def configure(self,data):
        with self.lock:
            room_fields={'theme','title','program_network_enabled','floor_id','level'}
            if set(data) & room_fields:
                if not set(data)<=room_fields: raise ValueError('Save room settings separately from model settings.')
                if not self.project: raise ValueError('Create or open a project first.')
                updated={}
                if 'theme' in data:
                    if data['theme'] not in ROOM_THEMES: raise ValueError('Invalid theme.')
                    updated['theme']=data['theme']
                if 'title' in data:
                    title=data['title']
                    if not isinstance(title,str) or not 1<=len(title.strip())<=120: raise ValueError('Room name must contain 1–120 characters.')
                    updated['title']=title.strip()
                if 'program_network_enabled' in data:
                    if type(data['program_network_enabled']) is not bool: raise ValueError('Program network access must be true or false.')
                    updated['program_network_enabled']=data['program_network_enabled']
                if 'level' in data:
                    if data['level'] not in content_plan.LEVELS: raise ValueError('The level is prototype, standard or full.')
                    if data['level']!=self.project.get('level',content_plan.DEFAULT_LEVEL):
                        updated['level']=data['level']; self.project.pop('delivery_audit_signature',None)   # Theo's next plan is sized to the new level
                        self.event('You',f'This room now works at the {content_plan.LEVELS[data["level"]]["label"]} level: {content_plan.LEVELS[data["level"]]["hint"]}','info')
                if 'floor_id' in data:self.office_layout.update(dict(action='move-room',target_project_id=self.project['id'],floor_id=data['floor_id']),self.projects())
                self.project.update(updated); self._save(); return self.public_config()
            # Accepted at any time: runs under way take the new defaults at their next model turn (_follow_model_change).
            config=self.effective_config();updated=self.validated_config(data,config);config.update(updated)
            if 'api_key' in data:
                self._set_endpoint_key(updated['endpoint_id'],updated['base_url'],str(data['api_key']))
                endpoint=next(e for e in self.config['endpoints'] if e['id']==updated['endpoint_id'])
                endpoint.update(models=[],model_capabilities={},revision=uuid.uuid4().hex)
            atomic_json(self.root/'.settings.json',self.config);self._save_config()
            return self.public_config()

    def model_capabilities(self,endpoint):
        # Levels the server lists win; otherwise AbstractCore's own resolution of the model name (reasoning_control).
        return {model:reasoning_choices(model,(endpoint.get('model_capabilities',{}).get(model) or {}).get('reasoning_levels')) for model in endpoint.get('models',[])}

    def public_config(self):
        config=copy.deepcopy(self.effective_config());config['endpoints']=copy.deepcopy(self.config['endpoints'])
        config['endpoint_concurrency_version']=2
        endpoint=next((e for e in self.config['endpoints'] if e['id']==config.get('endpoint_id')),None)
        if endpoint: config['base_url']=endpoint['base_url']
        config['model_capabilities']={e['id']:self.model_capabilities(e) for e in self.config['endpoints']}
        for e in config['endpoints']:
            e['has_key']=bool(self.credential(dict(base_url=e['base_url'],endpoint_id=e['id'])))
            e['inference_queue']=self.inference.endpoint_state(dict(endpoint_id=e['id'],base_url=e['base_url'],server_slots=e.get('max_concurrent_requests'),server_tokens=e.get('max_concurrent_input_tokens')))
            e['default_input_tokens']=default_input(e)
            e['learned_input_budgets']={m:record for m in e.get('models',[]) if (record:=self.budgets.learned(dict(base_url=e['base_url'],model=m)))}   # presence only, never the key
        return dict(config,has_key=bool(self.credential(dict(base_url=config['base_url'],endpoint_id=config.get('endpoint_id','')))),initial_defaults=self.model_defaults(),scope='project' if self.project else 'installation',project_id=self.project['id'] if self.project else None)

    def save_endpoint(self,data):
        eid=str(data.get('id') or uuid.uuid4().hex)
        with self.lock:
            existing=next((e for e in self.config['endpoints'] if e['id']==eid),None)
            limits_only=set(data)<= {'id','model_limits','model_contexts','reset_budget_model','max_concurrent_requests','max_concurrent_input_tokens'} and bool({'model_limits','model_contexts','reset_budget_model','max_concurrent_requests','max_concurrent_input_tokens'} & set(data))
            if limits_only and not existing: raise ValueError('Choose a configured endpoint.')
            # Connections belong to the installation; room activity never gates pool edits.
            url=str(data.get('base_url',(existing or {}).get('base_url',''))).rstrip('/')
            if urlparse(url).scheme not in ('http','https') or not urlparse(url).netloc: raise ValueError('Enter an HTTP(S) URL.')
            unchanged=existing and existing['base_url']==url and 'api_key' not in data
            same_url=existing and existing['base_url']==url
            limits=copy.deepcopy(existing.get('model_limits',{})) if same_url else {}
            contexts=copy.deepcopy(existing.get('model_contexts',{})) if same_url else {}
            if 'model_contexts' in data:
                if not isinstance(data['model_contexts'],dict): raise ValueError('Model contexts must be an object.')
                for model,policy in data['model_contexts'].items():
                    if not existing or model not in existing.get('models',[]): raise ValueError('Choose a model returned by this endpoint.')
                    if policy!='max' and (type(policy) is not int or policy not in PRESETS): raise ValueError('Choose max, 4k, 8k, 16k, 32k, 64k, 100k, 120k, 128k, 240k or 256k.')
                    contexts[model]=policy
            if 'model_limits' in data:
                if not isinstance(data['model_limits'],dict): raise ValueError('Model limits must be an object.')
                for model,capacity in data['model_limits'].items():
                    if not isinstance(model,str) or not model.strip(): raise ValueError('Choose a model.')
                    if capacity is not None and (isinstance(capacity,bool) or not isinstance(capacity,int) or capacity<=0): raise ValueError('Context window must be a positive integer, or null to clear.')
                    if capacity is None: limits.pop(model,None)
                    else:
                        if not existing or model not in existing.get('models',[]): raise ValueError('Choose a model returned by this endpoint.')
                        limits[model]=capacity
            concurrency=data.get('max_concurrent_requests',(existing or {}).get('max_concurrent_requests'))
            if concurrency is not None and (type(concurrency) is not int or concurrency<1):raise ValueError('Simultaneous model calls must be a positive integer, or null to let the endpoint manage concurrency.')
            reset_model=data.get('reset_budget_model')
            if reset_model is not None and (not existing or reset_model not in existing.get('models',[])):raise ValueError('Choose a discovered model to reset its learned budget.')
            endpoint=dict(id=eid,name=str(data.get('name') or (existing or {}).get('name') or 'Provider'),base_url=url,models=list(existing.get('models',[])) if unchanged else [],revision=uuid.uuid4().hex,model_limits=limits)
            endpoint['max_concurrent_requests']=concurrency
            # The combined input, in tokens, of the calls this endpoint has at one time; null for no limit (inference_pool).
            together=data.get('max_concurrent_input_tokens',(existing or {}).get('max_concurrent_input_tokens'))
            if together is not None and (type(together) is not int or together<1):raise ValueError('The combined input of simultaneous model calls must be a positive number of tokens, or null for no limit.')
            endpoint['max_concurrent_input_tokens']=together
            endpoint['model_contexts']=contexts
            if unchanged and 'model_context_capacities' in existing: endpoint['model_context_capacities']=copy.deepcopy(existing['model_context_capacities'])
            if unchanged and 'model_capabilities' in existing: endpoint['model_capabilities']=copy.deepcopy(existing['model_capabilities'])
            if existing: existing.clear();existing.update(endpoint)
            else: self.config['endpoints'].append(endpoint)
            if 'api_key' in data: self._set_endpoint_key(eid,url,str(data['api_key']))
            if reset_model is not None:self.budgets.reset(dict(base_url=url,model=reset_model))
            atomic_json(self.root/'.settings.json',self.config)
            self.inference.configure_endpoint(dict(endpoint_id=eid,base_url=url,server_slots=concurrency,server_tokens=together))
            return copy.deepcopy(endpoint)

    def discover_models(self,eid):
        with self.lock:
            endpoint=next(e for e in self.config['endpoints'] if e['id']==eid);url=endpoint['base_url'];revision=endpoint.get('revision');token=self.credential(dict(base_url=url,endpoint_id=eid))
        headers={'Authorization':'Bearer '+token} if token else {}
        try:
            with urlopen(Request(url+'/models',headers=headers)) as r: data=json.load(r)
        except HTTPError as err:
            if err.code in (401,403):
                # Remember that this server wants a key: a gateway counts unauthenticated probes as
                # failed logins and blocks the machine, so start-up discovery must not repeat them.
                with self.lock:
                    endpoint['auth_required']=True; atomic_json(self.root/'.settings.json',self.config)
                raise ValueError('This endpoint requires an API key. Enter it in Connections, then refresh the models.')
            raise
        entries=[m for m in data.get('data',[]) if isinstance(m,dict) and m.get('id')]
        models=sorted({str(m['id']) for m in entries})
        if not models: raise ValueError('No models returned by this OpenAI-compatible endpoint.')
        caps={str(m['id']):{'reasoning_levels':m['reasoning_levels']} for m in entries if isinstance(m.get('reasoning_levels'),list)}
        capacities={str(m['id']):dict(tokens=capacity_from(m),source='endpoint model metadata') for m in entries if capacity_from(m)}
        # Optional same-origin LM Studio discovery. Generic OpenAI-compatible
        # endpoints may not expose it; never invent a model capacity in that case.
        if url.endswith('/v1'):
            try:
                with urlopen(Request(url[:-3]+'/api/v1/models',headers=headers),timeout=5) as r: native=json.load(r)
                if isinstance(native,dict): capacities.update(native_capacities(native,set(models)))
            except (OSError,ValueError,TypeError): pass
        with self.lock:
            if endpoint not in self.config['endpoints'] or endpoint['base_url']!=url or endpoint.get('revision')!=revision: raise ValueError('The connection changed. Refresh again.')
            endpoint['models']=models;endpoint['model_capabilities']=caps;endpoint['model_context_capacities']=capacities;atomic_json(self.root/'.settings.json',self.config)
        return models

    def refresh_capacities(self):
        """Best-effort re-discovery of every connection's loaded models at start-up, so a server's
        current context window and parallel slots are known before the first run; failures are ignored."""
        for e in list(self.config['endpoints']):
            if e.get('auth_required') and not self.credential(dict(base_url=e['base_url'],endpoint_id=e['id'])): continue
            try: self.discover_models(e['id'])
            except Exception: pass

    def run_config(self,a=None,*,installation=False):
        config=self.config if installation else self.effective_config();eid=(a.get('endpoint_id') if a else '') or config.get('endpoint_id','')
        endpoint=next((e for e in self.config['endpoints'] if e['id']==eid),None)
        if not endpoint: raise ValueError('Assigned endpoint is missing from shared connections.')
        cfg=dict(base_url=endpoint['base_url'],model=config['model'],reasoning=config['reasoning'],endpoint_id=eid,turn_limit=config.get('turn_limit',50),project_id=self.project['id'] if self.project and not installation else '')
        if a:
            cfg.update(model=a.get('model') or cfg['model'],reasoning=a.get('reasoning') or cfg['reasoning'])
            if a.get('turn_limit') is not None: cfg['turn_limit']=a['turn_limit']
        if endpoint.get('models') and cfg['model'] not in endpoint['models']: raise ValueError('The selected model is not available from this endpoint. Choose a discovered model.')
        cfg.update(context_config(endpoint,cfg['model']))
        return self.budgets.apply(cfg)

    MODEL_KEYS=('base_url','endpoint_id','model','reasoning','turn_limit')

    def _assignment(self,a,run):
        """The configuration this run would get if it started now: the teammate's current model assignment (or the room's)."""
        fresh=self.run_config(a)
        if run.get('kind') in ('dm','consultation'): fresh['turn_limit']=min(fresh.get('turn_limit',50),DM_TURN_LIMIT)   # a conversation, not work (0170)
        if run.get('kind')==customer_delegate.RUN_KIND: fresh['turn_limit']=min(fresh.get('turn_limit',50),customer_delegate.TURNS.get(run.get('stage'),DM_TURN_LIMIT))
        return fresh

    def _follow_model_change(self,a,run):
        """The customer changes a teammate's model, endpoint, reasoning or turn limit, or the room's defaults, whenever they
        like: a run under way takes the new assignment at its next model turn (the conversation so far is kept and sent to
        the new model). Caller holds the lock. Returns True when the run switched."""
        try: fresh=self._assignment(a,run)
        except ValueError as exc:
            if run.get('model_change_error')!=str(exc):
                run['model_change_error']=str(exc)
                run['trace'].append(dict(kind='model_change',time=now(),error=str(exc),text=f'The new model assignment cannot be used yet ({exc}); this run keeps {run["configuration"].get("model")}.'))
            return False
        cfg=run['configuration']
        if all(fresh.get(k)==cfg.get(k) for k in self.MODEL_KEYS): return False
        before={k:cfg.get(k) for k in self.MODEL_KEYS}; after={k:fresh.get(k) for k in self.MODEL_KEYS}
        run['configuration']=fresh; run.pop('model_change_error',None)
        self.run_credentials[run['id']]=self.credential(fresh)
        what=', '.join(f'{k.replace("_"," ")} {before[k]} → {after[k]}' for k in self.MODEL_KEYS if before[k]!=after[k])
        run['trace'].append(dict(kind='model_change',time=now(),before=before,after=after,text=f'New model assignment from this turn on: {what}.'))
        self.event('Office',f'{a["name"]} continues on {fresh["model"]} ({fresh["reasoning"]}) from the next turn: {what}.','info')
        return True

    def client(self,cfg=None,run_id=None):
        if self.injected_llm:
            if not self.project: return self.injected_llm
            if cfg is None:
                try: cfg=self.run_config()
                except ValueError: cfg=dict(self.effective_config())
            return self._metered_client(self.injected_llm,cfg,run_id)
        cfg=cfg or self.run_config()
        hostname=(urlparse(cfg['base_url']).hostname or '').lower()
        try: local=ipaddress.ip_address(hostname).is_private
        except ValueError: local=hostname=='localhost' or hostname.endswith('.local')
        client = create_llm('openai-compatible',model=cfg['model'],base_url=cfg['base_url'],
                          api_key=self.run_credentials.get(run_id,self.credential(cfg)),validate_model=False,execute_tools=False,
                          supports_chat_template_kwargs=local and template_switch(cfg['model']),
                          timeout=None,
                          retry_config=RetryConfig.single_attempt())
        return self._metered_client(client,cfg,run_id)

    def check_connection(self):
        r=self.client().generate('Reply with exactly: Connected',thinking=False)
        if not r.content: raise ValueError('The endpoint returned no text.')
        return str(r.content)

    def validate_agent_assignment(self,a,data,*,installation=False):
        """Validate a teammate's model assignment against its inherited defaults."""
        with self.lock:
            if data.get('endpoint_id') and not any(e['id']==data['endpoint_id'] for e in self.config['endpoints']): raise ValueError('Unknown endpoint in this project.')
            if data.get('reasoning') and data['reasoning'] not in EFFORTS: raise ValueError('Invalid reasoning effort.')
            if any(k in data for k in ('endpoint_id','model','reasoning')):
                candidate=dict(a);candidate.update({k:str(data[k]) for k in ('endpoint_id','model','reasoning') if k in data})
                defaults=self.config if installation else self.effective_config()
                eid=candidate.get('endpoint_id') or defaults.get('endpoint_id')
                endpoint=next((e for e in self.config['endpoints'] if e['id']==eid),None)
                if not endpoint: raise ValueError('Unknown endpoint.')
                model=candidate.get('model') or defaults['model']
                effort=candidate.get('reasoning') or defaults['reasoning']
                if endpoint.get('models') and model not in endpoint['models']: raise ValueError('Choose a model returned by this endpoint.')
                levels=self.model_capabilities(endpoint).get(model,{}).get('reasoning_levels',[])
                if endpoint.get('models') and effort!='off' and effort not in levels: raise ValueError('Choose a supported reasoning level or off.')
            if 'turn_limit' in data:
                limit=data['turn_limit']
                if limit is not None and (isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=1000): raise ValueError('Turn limit must be an integer from 1 to 1000, or empty to inherit.')

    def set_agent(self,name,**data):
        with self.lock:
            a=self.agents[name]
            if 'tools' in data:
                if not isinstance(data['tools'],list) or any(t not in TOOL_META and t!='run_check' for t in data['tools']): raise ValueError('Unknown tool.')
                if name=='Theo' and any(t in WRITE_TOOLS for t in data['tools'] if t!='run_check'): raise ValueError('Theo coordinates work; implementation tools belong to the specialists.')
                foreign=[t for t in data['tools'] if t in TOOL_META and t not in role_tools(name,TOOL_META)]
                if foreign: raise ValueError(f'Not part of {name}’s role (no run sends it): {", ".join(TOOL_META[t][0] for t in foreign)}.')
            self.validate_agent_assignment(a,data)
            if 'turn_limit' in data:
                limit=data['turn_limit']
                a['turn_limit']=limit
            for k in ('role','personality','endpoint_id','model','reasoning'):
                if k in data: a[k]=str(data[k])
            if 'personality' in data and not a['personality'].strip():   # an emptied profile takes the office default (0330)
                a['personality']=next(p for n,r,p,c,s in ROLES if n==name); a['personality_default_hash']=text_hash(a['personality'])
            if 'tools' in data:
                a['tools']=[t for t in data['tools'] if t!='run_check']
            self._save()

    def task(self,tid):
        try: number=int(str(tid).strip().lstrip('#'))
        except (TypeError,ValueError): raise ValueError(f'task_id is a task number (3 or "#3"), not {tid!r}.')
        t=next((t for t in self.tasks if t['id']==number),None)
        if t is None: raise ValueError(f'No task #{number} in this project: check the numbers with project_info.')
        return t

    def _task_strings(self,value,label,paths=False):
        if value is None: return []
        if not isinstance(value,list): raise ValueError(label+' must be a list of nonempty strings.')
        if paths:
            field=label.lower().replace(' ','_')
            for item in value:
                try:
                    if not isinstance(item,str) or not item.strip() or item.strip()!=item or item == '.' or '\\' in item:
                        raise ValueError('Use a named relative project path, not the project root.')
                    self.path(item)
                except ValueError as exc:
                    shown=repr(item)
                    if len(shown)>160: shown=shown[:157]+'...'
                    raise ValueError(f'{label} ({field}) rejected {shown}: {exc} '
                                     f'Use a named file or directory such as src/app.py or src; '
                                     f'use [] when no paths should be declared.') from exc
        elif any(not isinstance(x,str) or not x.strip() for x in value):
            raise ValueError(label+' must be a list of nonempty strings.')
        return list(value)

    def create_task(self,title,owner='Linus',context='',problem='',dependencies=None,parent=None,state='todo',people=None,deliverable_type='application',audience=None,acceptance_criteria=None,input_paths=None,created_by='office',delivery_scope='task',output_paths=None,review_mode='independent'):
        """A new task on the board. `created_by` (0300) is who made it: the teammate whose run called create_task (or handed
        the work off), 'customer' for the + Task dialog and the customer's own requests (feedback, a peer review), and
        'office' for the tasks the office creates by itself (escalations, meeting action items, follow-ups)."""
        with self.lock:
            _=self.workspace
            if owner not in self.team(): raise ValueError(customer_delegate.NOT_ON_TEAM if owner in self.agents else 'Unknown responsible agent.')
            if state not in ('backlog','todo'): raise ValueError('New tasks start in Backlog or To do.')
            if not str(title).strip(): raise ValueError('A task title is required.')
            deps=[int(x) for x in (dependencies or [])]
            for d in deps: self.task(d)
            if audience not in (None,'internal','customer'): raise ValueError('Invalid audience.')
            if deliverable_type not in DELIVERABLE_TYPES: raise ValueError('Invalid deliverable type: choose application (a web app or program people use), design (visual assets, art direction, specimen sheets) or document (Markdown or text).')
            if owner=='Theo' and deliverable_type=='application': raise ValueError('Theo coordinates work; assign application implementation to a specialist.')
            criteria=self._task_strings(acceptance_criteria,'Acceptance criteria')
            if delivery_scope not in ('task','final'):raise ValueError('Delivery scope must be task or final.')
            if review_mode not in ('independent','handoff'): raise ValueError('Review mode must be independent or handoff.')
            if review_mode=='handoff' and (created_by not in ('Theo','office') or audience!='internal' or delivery_scope!='task'):   # the office's own documents (the discovery) are handed off too
                raise ValueError('Only Theo may choose handoff for internal non-final tasks; customer-facing and final work require independent review.')
            if delivery_scope=='final' and (deliverable_type!='application' or audience=='internal' or not criteria):
                raise ValueError('A final solution must be a customer application with explicit product acceptance criteria.')
            inputs=self._task_strings(input_paths,'Input paths',paths=True)
            outputs=self.validate_output_paths(output_paths,deps)
            tid=max([t['id'] for t in self.tasks],default=0)+1
            t=dict(id=tid,delivery_scope=delivery_scope,review_mode=review_mode,audience=audience or ('internal' if deliverable_type=='document' else 'customer'),deliverable_type=deliverable_type,title=str(title),owner=owner,people=list(people or []),state=state,created=now(),modified=now(),
                   context=str(context),problem=str(problem),solution='',dependencies=deps,parent=parent,acceptance_criteria=criteria,input_paths=inputs,
                   review_instructions='',preview='',review=None,error='',version=0,evidence=[],revisions=[],created_by=str(created_by or 'office'),output_paths=outputs)
            self.tasks.append(t); self.event(owner,f'Task #{tid}: {title}','task'); self._save()
            return t

    # ---- Base, plan, items (content_plan.py) ---------------------------------------------------
    def content_planned(self):
        """This project is built as a base plus content items: every project started since the content plan exists.
        A room from before keeps the flow it was started with."""
        return isinstance((self.project or {}).get('content_plan'),dict)

    def base_task(self):
        """The base: the first application task of a content-planned project, or None."""
        tid=((self.project or {}).get('content_plan') or {}).get('base_task_id')
        t=next((x for x in self.tasks if x['id']==tid),None)
        return t if t and t['state']!='cancelled' else None

    @staticmethod
    def brief_key(t):
        """Compare assignments without resetting the counter on trailing punctuation or whitespace."""
        def clean(text): return ' '.join(str(text).split()).rstrip(' .!?')
        assignment=[clean(t.get('context')), [clean(x) for x in t.get('acceptance_criteria') or []],
                    t.get('owner'), sorted(t.get('dependencies') or [])]
        return hashlib.sha256(json.dumps(assignment,ensure_ascii=False).encode()).hexdigest()[:16]

    def blocked_count(self,t):
        told=t.get('blocked_reports') or {}
        if not told: return 0
        if told.get('brief')==self.brief_key(t): return told.get('count',0)
        if 'last_run' not in told:  # an unchanged assignment saved before owner runs were recorded
            previous=str(t.get('context'))+'|'+'|'.join(t.get('acceptance_criteria') or [])
            if any(told.get('brief')==hashlib.sha256(key.encode()).hexdigest()[:16] for key in (previous,' '.join(previous.split()))): return told.get('count',0)
        return 0

    def blocked_twice(self,t):
        return bool(t.get('item') or t.get('base')) and self.blocked_count(t)>=2

    def count_blocked_submission(self,t,run):
        """Called under the office lock after the submitted blocker and current assignment were validated."""
        if not (t.get('item') or t.get('base')) or not self.content_planned(): return
        count=self.blocked_count(t)
        if count and (t.get('blocked_reports') or {}).get('last_run')==run['id']: return
        if count and not run.get('blocked_pushed'):
            run['blocked_pushed']=True; self._save()
            raise ValueError(content_plan.BLOCKED_AGAIN.format(n=count))
        if not run.get('changed_files'):
            t['blocked_reports']=dict(brief=self.brief_key(t),count=count+1,last_run=run['id'])

    def base_accepted(self):
        t=self.base_task()
        return bool(t and t['state']=='done')

    def open_items(self):
        return [t for t in self.tasks if t.get('item') and t['state'] not in ('done','cancelled')]

    def run_selfcheck(self):
        """Run the product's self-check as selfcheck.json says: dict(ok, units, used, failed, error, output, missing, note).
        Never raises. Called without the office lock: it starts a process."""
        blank=dict(ok=False,units={},used={},failed=[],error='',output='',missing=False,note='')
        try: spec=content_plan.selfcheck_spec((self.workspace/content_plan.SELFCHECK_FILE).read_text())
        except OSError: return dict(blank,missing=True,error='the file does not exist')
        except ValueError as exc: return dict(blank,missing=True,error=str(exc))
        output=''
        try:
            if 'run' in spec:
                with self.lock: published=copy.deepcopy((self.base_task() or {}).get('program') or {})
                wanted=programs.parse_command(spec['run']); entry=programs.parse_command(published['command']) if published.get('command') else []
                # The published entry followed by arguments runs as that entry, in its declared environment; anything else as its own command.
                args=wanted[len(entry):] if entry and wanted[:len(entry)]==entry else None
                program=published if args is not None else dict({k:v for k,v in published.items() if k=='environment'},command=spec['run'])
                report=programs.run(self.workspace,program,args or [],'',content_plan.SELFCHECK_TIMEOUT,scratch=self.workspace/'.runs',
                                    network_enabled=False,protected_ports=self.protected_office_ports())
                output=((report.get('stdout') or '')+('\n'+report['stderr'] if report.get('stderr') else '')).strip()
                if report.get('error') or report.get('timed_out'): return dict(blank,error=str(report.get('error') or 'it did not finish in time'),output=output)
                found=content_plan.parse_selfcheck(report.get('stdout') or '')
                if report.get('exit_code') not in (0,None): found.update(ok=False,note=f'it exited with code {report["exit_code"]}')
            else:
                page,_,query=spec['page'].partition('?')
                entry=self.path(page)
                url=self.preview_url(str(entry.relative_to(self.workspace)))+('?'+query if query else '')
                frame=self.workspace/'.qa'/'selfcheck.png'; frame.parent.mkdir(exist_ok=True)
                done=subprocess.run(['node',str(Path(__file__).parent/'browser'/'browser-check.mjs')],input=json.dumps(dict(url=url,actions=[dict(action='evaluate',expression=spec['call'])],capture_path=str(frame))),
                                    capture_output=True,text=True,timeout=content_plan.SELFCHECK_TIMEOUT)
                if done.returncode: return dict(blank,error='the page could not be loaded',output=done.stderr[-content_plan.SELFCHECK_OUTPUT:])
                report=json.loads(done.stdout); step=(report.get('steps') or [{}])[0]
                output=json.dumps(dict(result=step.get('actual'),errors=report.get('errors') or []),ensure_ascii=False)
                if step.get('error') or step.get('passed') is False: return dict(blank,error=str(step.get('error') or 'the call failed'),output=output)
                found=content_plan.parse_selfcheck(step.get('actual'))
                if report.get('errors'): found.update(ok=False,note='the page reported errors: '+'; '.join(str(x)[:200] for x in report['errors'][:3]))
            return dict(blank,**found,output=output)
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            return dict(blank,error=str(exc)[:400],output=output)

    def selfcheck_gate(self,a,run):
        """The base or an item is reported ready: the product's own self-check decides whether it is. Raises ValueError
        with what failed; the builder reads it as the tool's answer and goes on in the same run. Returns what the
        self-check found when it passes (None for other tasks) and records nothing then: `selfcheck_passed` does, once
        the report itself is accepted. Runs without the room lock.

        A unit item reserves a unit: a kind and a name. Its check passes when that unit is listed and does not fail. A
        failure of the whole check (an error on the page, a non-zero exit) always counts; a failing unit counts unless a
        teammate has it reserved for an item that is still open. The result must be for the item's file as it is: a file that changed while
        the check ran is checked again."""
        with self.lock:
            t=self.task(run['task_id']) if run.get('task_id') else None
            if not t or not self.content_planned() or not (t.get('item') or t.get('base')): return None
            before=copy.deepcopy((self.project['content_plan'].get('inventory') or {}).get('units') or {})
            item=t.get('item') or {}
            reserved=lambda x: (content_plan.kind_key(x['item']['kind']),content_plan.plain(x['item'].get('unit') or Path(x['item']['file']).stem))
            theirs={reserved(x) for x in self.open_items() if x['id']!=t['id'] and not x['item'].get('core')}
            building={reserved(x) for x in self.open_items() if x['id']!=t['id'] and not x['item'].get('core') and x['state']=='ongoing'}
            mine=reserved(t) if item and not item.get('core') else None
            started=content_plan.digest(self.workspace/item['file']) if item else ''
            # Files a teammate is changing right now, that this run did not touch: a unit that fails in one of them is theirs to finish.
            own=set(run.get('changed_files') or [])|({item['file']} if item else set())
            def theirs_now():
                """[(task id, plain text of its file, a run of theirs is under way)] for the ongoing items of teammates whose file this run did not touch."""
                live={r.get('task_id') for r in self.runs.values() if r.get('status') in ('queued','running','parked') and r.get('id')!=run.get('id')}
                rows=[]
                for x in self.open_items():
                    if x['id']==t['id'] or x['state']!='ongoing' or x['item']['file'] in own: continue
                    try: rows.append((x['id'],content_plan.plain((self.workspace/x['item']['file']).read_text(errors='ignore')),x['id'] in live))
                    except (OSError,ValueError): pass
                return rows
            their_rows=theirs_now(); their_text=[text for _,text,_ in their_rows]
            own_text=[]
            for path in sorted(own):
                try: own_text.append(content_plan.plain((self.workspace/path).read_text(errors='ignore')))
                except (OSError,ValueError): pass
        key=lambda kind,name: (content_plan.kind_key(kind),content_plan.plain(name))
        was={key(k,n) for k,names in before.items() for n in names}
        for attempt in range(content_plan.TEAMMATE_WAITS+1):
            found=self.run_selfcheck()
            listed={key(k,n) for k,names in found['units'].items() for n in names}
            failing={f['unit'] for f in found['failed']}; failed_plain={content_plan.plain(u) for u in failing}
            counted=[u for u in failing if not any(k[1]==content_plan.plain(u) for k in theirs) or any(k[1]==content_plan.plain(u) for k in was) or (mine and mine[1]==content_plan.plain(u))]
            # Every failing unit is named in a file a teammate is changing right now, which this run did not touch: it may be
            # half written. Nothing is excused on a name: the office waits, runs the check again, and what still fails counts.
            maybe=[u for u in counted if not (mine and mine[1]==content_plan.plain(u)) and len(content_plan.plain(u))>3 and any(content_plan.plain(u) in text for text in their_text)]
            if not counted or len(maybe)<len(counted) or attempt==content_plan.TEAMMATE_WAITS: break
            time.sleep(content_plan.TEAMMATE_WAIT)
            with self.lock: their_rows=theirs_now(); their_text=[text for _,text,_ in their_rows]
        # Still failing after the wait, and every failure is a unit named only in a file a teammate is writing right now, not in anything this run
        # touched: that unit is theirs to finish, and their own report cannot pass while it fails. This item is done on its own units, and the
        # excuse is written on it. (On a slow model an item run takes hours: a two-minute wait parked a finished renderer behind a teammate's
        # half-written core, and the base's fixes with it.)
        excused=[]
        writing=[(tid,text) for tid,text,live in their_rows if live]   # a teammate's run is on that file now; an ongoing item between runs is waited for, not excused
        if counted and len(maybe)==len(counted) and all(any(content_plan.plain(u) in text for _,text in writing) for u in maybe) and not any(content_plan.plain(u) in text for u in maybe for text in own_text):
            excused=list(maybe); counted=[]
            found=dict(found,excused=excused,excused_by=sorted({tid for tid,text in writing if any(content_plan.plain(u) in text for u in maybe)}))
        output=(found.get('output') or '')[-content_plan.SELFCHECK_OUTPUT:] or '(nothing printed)'
        why=''; missing=found.get('missing')
        if missing: why=content_plan.SELFCHECK_MISSING.replace('{why}',found['error'])
        elif found.get('error'): why='It could not be run: '+found['error']+'.'
        elif not listed: why=content_plan.SELFCHECK_EMPTY
        elif content_plan.lost_units(before,found['units']): why=content_plan.SELFCHECK_LOST.format(units=', '.join(content_plan.lost_units(before,found['units'])[:8]))
        elif found.get('note'): why=str(found['note'])[:1].upper()+str(found['note'])[1:]+'.'
        elif counted: why='Failed units: '+'; '.join(f'{f["unit"]}: {f["error"]}' for f in found['failed'] if f['unit'] in counted)[:900]+'.'
        elif not found['ok'] and not failing: why='It reports ok=false without naming a failed unit.'
        elif mine and (mine not in listed or mine[1] in failed_plain):
            if story.is_story(self.project) and story.is_chapter_item(item) and mine[1] not in failed_plain and story.chapter_written(self.workspace/item['file']):
                why=''   # a written chapter is done before the reader lists it: its registration comes with its picture (The Carrow Light, 20 December: a chapter waited for its plate, the plate for the chapter)
            else:
                same=[n for k,names in found['units'].items() for n in names if content_plan.kind_key(k)==mine[0]]
                why=content_plan.SELFCHECK_NO_UNIT.format(kind=item['kind'],unit=item.get('unit') or Path(item['file']).stem,seen=', '.join(same[:20]) or 'nothing')
        elif item and content_plan.digest(self.workspace/item['file'])!=started: why=content_plan.ITEM_MOVED
        if not why:
            # What joins the product: every passing unit that no teammate has reserved for an item still open.
            passing={k:[n for n in names if n not in failing and key(k,n) not in theirs] for k,names in found['units'].items()}
            if excused:
                with self.lock:
                    self.event('Office',content_plan.SELFCHECK_EXCUSED.format(id=t['id'],units=', '.join(excused[:6]),tasks=', '.join(f'#{i}' for i in found.get('excused_by') or [])),'task',task_id=t['id'])
            return dict(found,passing=passing,started=started,manifest=self.build_identity() if t.get('base') else '')
        with self.lock:
            t=self.task(run['task_id'])
            t['selfcheck']=dict(ok=False,time=now(),run_id=run['id'],task_version=t['version'],why=why[:400])
            run['trace'].append(dict(kind='selfcheck',time=now(),ok=False,units=len(listed),why=why[:300]))
            self._save()
        raise ValueError(why if missing or why==content_plan.ITEM_MOVED else content_plan.SELFCHECK_FAILED.format(why=why,output=output))

    def selfcheck_passed(self,run,found):
        """The report was accepted: the units this check saw passing join the product's inventory, and the pass becomes
        the item's proof, bound to its version and to its file as it was when the check started. The inventory is merged:
        a check that started before a teammate finished does not take their unit out again."""
        with self.lock:
            t=self.task(run['task_id']); record=self.project['content_plan']
            proof={t['item']['file']:found.get('started') or content_plan.digest(self.workspace/t['item']['file'])} if t.get('item') else {}
            now_units=(record.get('inventory') or {}).get('units') or {}
            merged={k:sorted(set(now_units.get(k,[]))|set(found['passing'].get(k,[]))) for k in set(now_units)|set(found['passing'])}
            t['selfcheck']=dict(ok=True,time=now(),run_id=run['id'],task_version=t['version'],units=merged,files=proof,manifest=found.get('manifest') or '',
                                **(dict(excused=found['excused'],excused_by=found.get('excused_by') or []) if found.get('excused') else {}))
            record['inventory']=dict(units={k:v for k,v in merged.items() if v},used=found.get('used') or (record.get('inventory') or {}).get('used') or {},time=now(),task_id=t['id'])
            run['trace'].append(dict(kind='selfcheck',time=now(),ok=True,units=len(content_plan.unit_names(merged))))
            self._save()

    def complete_item(self,a,t,run):
        """An item whose self-check passed when its builder reported it ready is done: it is in the running product.
        No review run per item: the build is checked as a whole at the end of the round. The pass belongs to the run, the
        version and the file it was given for: an item whose file changed since goes back to its builder. The base is
        accepted the same way and then checked once as a whole (the check of the base): a base that goes back and forth
        with the tester one defect at a time costs more than the content it holds up."""
        check=t.get('selfcheck') or {}
        if not (t.get('item') or (t.get('base') and self.content_planned())) or not check.get('ok') or check.get('run_id')!=run['id'] or check.get('task_version')!=t['version']: return False
        if any(content_plan.digest(self.workspace/path)!=seen for path,seen in (check.get('files') or {}).items()) or (check.get('manifest') and self.build_identity()!=check['manifest']):
            t.update(state='todo',error=content_plan.ITEM_CHANGED,selfcheck=dict(check,ok=False),modified=now())
            self.event('Office',f'#{t["id"]}: '+content_plan.ITEM_CHANGED,'task',task_id=t['id']); self._save(); return True
        count=len(content_plan.unit_names(check.get('units')))
        t.update(state='done',accepted_by='self-check',error='',resume_required=False,submission_hold=False,modified=now(),
                 review={'status':'self-check','independently_verified':False,'accepted_by':'self-check','time':now(),'units':count})
        self.event('Office',(content_plan.BASE_DONE if t.get('base') else content_plan.ITEM_DONE).format(id=t['id'],title=t['title'][:80],count=count,added=''),'task',task_id=t['id'])
        self._save(); return True

    def plan_items(self,author,run,items):
        """Theo's content plan: one task per item, built in parallel by whoever owns it (content_plan.PLAN_ROUND)."""
        if author!='Theo': raise ValueError('Theo plans the content.')
        with self.lock:
            if not self.content_planned() or not self.base_accepted(): raise ValueError(content_plan.PLAN_NEEDS_BASE)
            base=self.base_task(); record=self.project['content_plan']
            checking=self.build_check_task()
            if checking or (base.get('accepted_by')=='self-check' and not record.get('checks')):
                raise ValueError(content_plan.PLAN_CHECK_OPEN if checking and checking['build_check']['round'] else content_plan.PLAN_BASE_CHECK_FIRST)
            # Between rounds nothing is planned on a design that is with the customer's delegate, in whatever run the plan is made (his
            # board review waits for her; a chat with the customer, or what they wrote to her, must not plan around that).
            if not self.open_items() and self.delegate_waiting('design'): raise ValueError(customer_delegate.PLAN_DESIGN_OPEN)
            if record.get('checks') and not self.rounds_left() and not self.passed(record['checks'][-1]): raise ValueError(content_plan.PLAN_AFTER_DELIVERY)   # delivered, or about to be, with its limits
            if quality_path.on(self.project) and not (self.project.get('delivery_plan') or {}).get('roadmap') and not run.get('roadmap_pushed'):
                run['roadmap_pushed']=True; self._save(); raise ValueError(quality_path.ROADMAP_FIRST)   # asked once: the board the customer sees comes before the round
            def exists(path):
                try: return self.path(path).exists()
                except ValueError: return True
            board={t['title'].lower():t['id'] for t in self.tasks if t.get('item') and t['state']!='cancelled'}
            accepted,refused=content_plan.check_items(items,{t['item']['file'] for t in self.open_items() if not t['item'].get('core')},exists,
                                                      kinds=tuple((record.get('inventory') or {}).get('units') or {}),planned=[t['title'] for t in self.tasks if t.get('item') and t['state']!='cancelled'],
                                                      writers={t['item']['file']:t['title'] for t in self.open_items() if t['item'].get('core')},
                                                      units=(record.get('inventory') or {}).get('units') or {},
                                                      reserved=[(t['item']['kind'],t['item'].get('unit') or '') for t in self.open_items() if not t['item'].get('core')])
            last=(record.get('checks') or [{}])[-1]; level=self.level(); of_base=bool(record.get('checks')) and last.get('round')==content_plan.BASE_ROUND
            focus=self.focus_round(last)   # her changes have not moved for two builds: a short round for them (the coverage rules below yield to it)
            if quality_path.on(self.project) and of_base and accepted and all(i['kind'] in ('core','fix') for i in accepted):
                # A manager scheduled one repair as the first round and the slice "next"; or his slice items were refused by the inventory and only the repairs stood (The Hollow Crown:
                # six plans of 24 items refused as "repairs alone" without a word on why the other 20 fell): the refused reasons come first.
                raise ValueError((quality_path.SLICE_REFUSED.format(n=len(refused),why=' | '.join(str(x)[:160] for x in refused[:8])) if refused else '')+quality_path.SLICE_NOT_A_REPAIR.format(rounds=level['rounds']))
            if not accepted and not refused and record.get('checks') and not self.credited(last) and self.rounds_left():
                points=content_plan.findings_lines(last,{t['id']:t['title'] for t in self.tasks},for_plan=True)
                if points: raise ValueError(content_plan.PLAN_FINDINGS_OPEN.format(n=len(points),points=' | '.join(l[2:140] for l in points[:8])))
            if not accepted and not refused and self.credited(last):
                points=content_plan.findings_lines(last,{t['id']:t['title'] for t in self.tasks},for_plan=True)
                if points and self.rounds_left(): raise ValueError(content_plan.PLAN_NOT_EMPTY.format(n=len(points),points=' | '.join(l[2:140] for l in points[:8])))
                if self.rounds_left() and self.rounds_checked()<level['least']:
                    raise ValueError(content_plan.PLAN_MORE_ROUNDS.format(label=level['label'],least=level['least'],done=self.rounds_checked()))
                if self.delegate_held(last) and self.rounds_left() and not run.get('blocker_pushed'):
                    run['blocker_pushed']=True; self._save()   # asked once: the round her blocker was given is his to plan
                    raise ValueError(customer_delegate.PLAN_BLOCKER.format(what=((self.verdict_on(last) or {}).get('blocker') or {}).get('what','')[:300]))
                record['rounds']=max(1,record.get('rounds',0))
                if of_base and level['rank']:
                    # The base was judged on its minimal case: outside a prototype the whole brief is checked before anything goes out.
                    record['planned_since_check']=True; record['planned_at']=now(); record['planned_revision']=(self.intent() or {}).get('revision'); self._save()
                    return content_plan.PLAN_TO_CHECK
                record['final_from_clean']=last.get('round'); self._save()   # nothing to improve: that build is the final
                return content_plan.PLAN_TO_FINAL
            if accepted and level['critique'] and record.get('checks') and not of_base and not run.get('critique_pushed') and not self.heard_since(last):
                run['critique_pushed']=True; self._save()   # asked once: a round planned without the specialists is a round of the same ideas
                raise ValueError(content_plan.PLAN_HEAR_FIRST.format(round=last.get('round')))
            if accepted and record.get('checks') and not record.get('planned_since_check') and not run.get('findings_pushed') and record.get('findings_asked')!=last.get('time') and not focus and len(accepted)<level['most']:
                # Not in a focus round: a plan of her changes alone was refused for leaving the check's other findings out, and the manager then planned nothing.
                # Asked once a check, not once a run (a manager who ends his run on the refusal was refused again next run, twice, and planned nothing: The Hollow Crown);
                # and a full round yields nothing to coverage: what a check of 25 findings leaves over waits for the next round.
                left=content_plan.uncovered_findings(last,{t['id']:t['title'] for t in self.tasks},accepted)+content_plan.uncovered_changes(self.verdict_on(last),accepted)
                if self.level()['rank']>=2: left+=content_plan.uncovered_lines(last,accepted)   # a full product: every failing line of the brief is planned work, round after round
                if left:
                    run['findings_pushed']=True; record['findings_asked']=last.get('time'); self._save()
                    raise ValueError(content_plan.PLAN_FINDINGS_LEFT.format(n=len(left),points=' | '.join(left[:10])))
            # What stops the central journey of the base holds the content, in whatever call it is planned, until the fix is in and replayed.
            hold=record.get('base_hold') or {}; holding=hold.get('state') in ('fixing','replay')
            first=[i for i in accepted if i['kind'] in content_plan.CORE_KINDS and not i['after']] if holding and not hold.get('fixes') else []
            if holding and accepted and not hold.get('fixes') and not first:
                raise ValueError(content_plan.PLAN_FIX_FIRST.format(n=len(hold.get('findings') or []),points=' | '.join(x[:160] for x in (hold.get('findings') or [])[:6])))
            if first: accepted=first+[i for i in accepted if not any(i is f for f in first)]
            # A round is what one check measures: it takes at most what the level says (51 items were planned in six calls and all counted as one round).
            this_round=max(record.get('rounds',0),self.rounds_checked()+1)
            have=sum(1 for x in self.tasks if x.get('item') and x['state']!='cancelled' and x['item'].get('round')==this_round)
            room=max(level['most']-have,len(first))
            # Her changes have not moved for two builds: this round is a focus round, a few items for her changes and the check (nine rounds of two dozen items each drew the same verdict nine times).
            most=customer_delegate.focus_most(customer_delegate.repeated(self.intent())) if focus else level['most']   # narrow from the third verdict in a row
            if focus and room>max(most-have,len(first)): room=max(most-have,len(first))
            if len(accepted)>room:
                refused.append((customer_delegate.ROUND_FOCUS_FULL if focus else content_plan.ROUND_FULL).format(have=have+room,label=level['label'],n=len(accepted)-room,most=most)); accepted=accepted[:room]
            held=0
            # A round is what one check of the whole build measures: every plan made before that check belongs to the same round, in
            # however many calls it was made (one sitting of six calls had counted four rounds, and labelled its items 1 to 4).
            if accepted or not refused: record['rounds']=max(record.get('rounds',0),self.rounds_checked()+1); record['planned_since_check']=True; record.pop('plan_nudges',None)
            if focus and accepted: record['focus_round']=record['rounds']   # its check judges her changes by sight (check_request)
            record['planned_at']=now(); record['planned_revision']=(self.intent() or {}).get('revision'); created={}
            for item in accepted:
                core=item['kind'] in content_plan.CORE_KINDS
                waiting=holding and not any(item is f for f in first)
                waits=([created[f['title'].lower()] for f in first] or list(hold.get('fixes') or [])) if waiting else []
                held+=waiting
                t=self.create_task(item['title'],item['owner'],item['build'],dependencies=[created.get(x.lower(),board.get(x.lower())) for x in item['after']]+waits,
                                   deliverable_type='application',audience='internal',acceptance_criteria=[item['build'],content_plan.ITEM_CRITERION],
                                   input_paths=[ARCHITECTURE_PATH],created_by=author,output_paths=[],review_mode='handoff')
                t.update(item=dict(kind=item['kind'],file=item['file'],core=core,round=record['rounds'],unit=item.get('unit',''),**(dict(held=True) if waiting else {})),preview=base.get('preview') or '')
                if base.get('program'): t['program']=copy.deepcopy(base['program'])
                created[item['title'].lower()]=t['id']; run.setdefault('created_task_ids',[]).append(t['id'])
            if first: hold['fixes']=[created[f['title'].lower()] for f in first]
            self._save()
        said=[content_plan.PLAN_DONE.format(created=len(created),ids=', '.join(f'#{i}' for i in created.values()))] if created else [] if refused else [content_plan.PLAN_EMPTY]
        if held: said[0]+=content_plan.PLAN_FIXES_HELD.format(n=held,fixes=', '.join(f'#{i}' for i in hold.get('fixes') or []))
        if refused: said.append(content_plan.PLAN_REFUSED.format(reasons='; '.join(refused[:12])))
        return ' '.join(said)

    def item_request(self,t):
        """The request of an item run: the item and how to do it (content_plan.ITEM_REQUEST)."""
        item=t['item']; core=item.get('core')
        # What the customer wants reaches a builder through the manager's plan and brief (Cleo speaks to Theo; Theo instructs the team). The
        # customer's own reference pictures are theirs: who draws opens them.
        shown=[str(x.get('path')) for x in (self.project.get('attachments') or []) if str(x.get('type','')).startswith('image/')]
        wants=customer_delegate.PICTURES_ITEM.format(paths=', '.join(shown[:4])) if shown and t.get('owner')=='Ada' and self.intent() else ''
        if quality_path.on(self.project) and t.get('owner')=='Ada': wants=(wants+'\n\n' if wants else '')+(quality_path.ART_STATION if self.art_model() else quality_path.ART_CRAFT)+'\n\n'+quality_path.SOUND_STATION   # the stations, else the craft
        if quality_path.on(self.project) and t.get('owner') in ('Linus','Mara') and not story.is_story(self.project): wants=(wants+'\n\n' if wants else '')+((quality_path.LOAD_ART+'\n\n') if self.art_model() else '')+quality_path.LOAD_SOUND+'\n\n'+quality_path.MOTION_KIT
        if story.is_story(self.project) and story.is_chapter_item(item): wants=(wants+'\n\n' if wants else '')+story.chapter_item_add(self.workspace,item)   # the story so far
        elif story.is_story(self.project) and story.is_illustration_item(item): wants=(wants+'\n\n' if wants else '')+story.illustration_item_add(self.workspace,item)
        return content_plan.ITEM_REQUEST.format(id=t['id'],title=t['title'],kind=item['kind'],sort='existing file' if core else 'new file',file=item['file'],build=t['context'],
                                                how=content_plan.ITEM_HOW_CORE if core else content_plan.ITEM_HOW_UNIT.format(unit=item.get('unit') or Path(item['file']).stem),
                                                exercise=content_plan.ITEM_EXERCISE_PROGRAM if t.get('program') and not t.get('preview') else content_plan.ITEM_EXERCISE_PAGE)+('\n\n'+wants if wants else '')

    def item_context(self,t=None,run=None):
        """What an item run reads instead of the board's history: the brief, the content interface, what the product
        contains now, its files, and the core files in full. Small on purpose: an item costs what it reads on every turn.
        The check of the whole build reads the same without the core's code: it uses the product, it does not review it."""
        t=t or {}   # no task: Theo's plan of a round, which reads the same product and the items so far instead of the board's history
        base=self.base_task() or {}; record=self.project.get('content_plan') or {}
        inventory=record.get('inventory') or {}
        parts=['CUSTOMER BRIEF: '+str(self.project.get('brief','')).strip(),self.level_line().strip()]
        # What the customer decided after the brief binds every run, also one that reads no board: their answers, the
        # product criteria Theo recorded from them, and what they wrote to Theo since.
        plan=self.project.get('delivery_plan') or {}
        answers=[f'- {q["question"]} → {q["answer"]}' for q in customer_delegate.team_questions(self.project.get('customer_questions',[])) if q.get('answer')]
        # A question or long explanation does not expire an earlier instruction. Share only messages
        # to the manager and messages the current addressee already received. Skip an actual brief echo.
        recipient=(run or {}).get('agent') or ('Riley' if t.get('build_check') else t.get('owner')) or 'Theo'
        wrote=[f'- To {name}: {text}' for _,name,text in customer_messages(self.project,self.agents,recipient)]
        decided=(['Product acceptance criteria:']+['- '+str(c) for c in plan.get('acceptance_criteria') or []] if plan.get('acceptance_criteria') else [])+(['Customer answers:']+answers if answers else [])+(['Customer messages in order. Preserve instructions until superseded. Questions alone do not request new work.']+wrote if wrote else [])
        if decided: parts.append('WHAT THE CUSTOMER DECIDED (binding for this work):\n'+'\n'.join(decided))
        parts.append('THE PRODUCT NOW (its self-check): '+content_plan.inventory_line(inventory.get('units'),inventory.get('used')))
        if t.get('item'):
            lookup='project_info' in self.agents.get(t.get('owner'),{}).get('tools',[])
            parts.append('CURRENT ASSIGNMENT. Check prior work against current files.\n'+item_hand_off(t,self.tasks,lookup))
            if 'task_experiments' in self.agents.get(t.get('owner'),{}).get('tools',[]):
                scope=[t['id'],*t.get('dependencies',[])]
                refs=[f'#{x["id"]} {row["id"]}' for x in [t]+[d for d in self.tasks if d['id'] in scope[1:]]
                      for row in reversed((x.get('experiments') or [])[-2:])]
                if refs:
                    parts.append('Earlier evidence on this item and its direct prerequisites. Use task_experiments(task_id, experiment_id) '
                                 'to inspect the inputs and observations before retrying. A passing call may have observed a failure.\n'+'\n'.join(refs[:10]))
        if not t:
            items=[x for x in self.tasks if x.get('item') and x['state']!='cancelled']
            parts.append('ITEMS SO FAR:\n'+item_index(items))
        listing=[]
        for p in sorted(self.workspace.rglob('*')):
            rel=p.relative_to(self.workspace)
            if not p.is_file() or any(part.startswith('.') or part in RESERVED_DIRS or part in ('__pycache__','node_modules') for part in rel.parts): continue
            listing.append((rel.as_posix(),p.stat().st_size))
        parts.append('FILES:\n'+'\n'.join(f'{name}  {size} bytes' for name,size in listing[:300]))
        wrote=[e['path'] for e in base.get('evidence',[]) if e.get('kind')=='file' and e.get('path')]
        sizes=dict(listing); used=0
        first=[ARCHITECTURE_PATH,content_plan.SELFCHECK_FILE,'README.md']+([t['item']['file']] if (t.get('item') or {}).get('core') else [])
        core=[] if t.get('build_check') or not t else sorted({p for p in wrote if p in sizes and p not in first and Path(p).suffix.lower() in set(CODE_SUFFIXES)|{'.json'}},key=lambda p:-sizes[p])
        for path in [p for p in first if p in sizes]+core:
            if used>=content_plan.ITEM_CONTEXT_FILES: break
            try: data=(self.workspace/path).read_bytes()
            except OSError: continue
            limit=min(content_plan.ITEM_CONTEXT_FILE,content_plan.ITEM_CONTEXT_FILES-used)
            full=data.decode(errors='replace')
            text=full[:limit]
            used+=len(text); parts.append(f'--- {path} ---\n{text}')
            if len(full)>limit: parts.append(f'[{path} continues. Use read_file for the section to edit.]')
            elif run is not None: run.setdefault('seen',{})[path]=hashlib.sha256(data).hexdigest()
        return '\n\n'.join(parts)

    # ---- The check of the whole build, and the final (content_plan.py) ------------------------
    def build_check_task(self):
        return next((t for t in self.tasks if t.get('build_check') and t['state'] not in ('done','cancelled')),None)

    def final_task(self):
        tid=((self.project or {}).get('content_plan') or {}).get('final_task_id')
        t=next((x for x in self.tasks if x['id']==tid),None)
        return t if t and t['state']!='cancelled' else None

    def unchecked_items(self):
        """Items that are done and that no check of the whole build has covered yet."""
        seen={i for c in (self.project.get('content_plan') or {}).get('checks') or [] for i in c.get('covered') or []}
        return [t for t in self.tasks if t.get('item') and t['state']=='done' and t['id'] not in seen]

    def build_identity(self):
        """One value for all the working files as they are now; empty when they cannot be read."""
        try: return programs.identity(self.source_manifest())
        except OSError: return ''

    def check_due(self):
        """Something was planned or built since the last check of the whole build."""
        record=self.project.get('content_plan') or {}
        return bool(record.get('rounds')) and (bool(record.get('planned_since_check')) or bool(self.unchecked_items()))

    def frozen_intact(self,frozen):
        """The saved copy of a measured build is still on disk as it was saved: its entry exists and every file recorded
        with it has the digest recorded then."""
        if not isinstance(frozen,dict) or not frozen.get('files'): return False
        try:
            files=self.checked_manifest({'presentation':dict(frozen,checked=True)})
            site='accepted-builds/'+str(frozen['id'])
            preview=frozen.get('preview')
            if preview and Path(preview).relative_to(site).as_posix() not in files: return False
            if frozen.get('program') and frozen.get('site')!=site: return False
            return bool(preview or frozen.get('program'))
        except (OSError,TypeError,ValueError): return False

    def level(self):
        """How far this room takes its product (content_plan.LEVELS): prototype, standard or full."""
        return content_plan.level((self.project or {}).get('level'))

    def level_line(self):
        cap=self.rounds_cap()
        return content_plan.LEVEL_LINE.format(says=self.level()['says'])+content_plan.ROUNDS_LINE.format(cap=content_plan.ROUNDS_NONE if cap is None else content_plan.ROUNDS_CAP.format(n=cap))

    def credited(self,check):
        """A clean check counts as a pass in this room when it was made at the room's level or a stricter one: a room
        raised to a higher level keeps its earlier checks under the level they were made at, and is checked again."""
        return bool(check.get('clean')) and content_plan.level(check.get('level'))['rank']>=self.level()['rank']

    def passed(self,check):
        """This check lets its build go out: a credited check of a round; or, in a prototype room, a check of the base
        after which Theo planned nothing (it judges the minimal case, which is all a prototype promises)."""
        if not self.credited(check): return False
        if check.get('round')!=content_plan.BASE_ROUND: return True
        return not self.level()['rank'] and (self.project.get('content_plan') or {}).get('final_from_clean')==content_plan.BASE_ROUND

    def settled(self,check):
        """A build the customer's delegate asked nothing of twice in a row, whose check found no defect, no failing line and no user row of weight (only lines the checker could not
        observe here, a print preview in a headless browser): it goes out as the final. A finished book was kept in rounds by two unobservable lines (The Carrow Light, 21 December)."""
        checks=(self.project.get('content_plan') or {}).get('checks') or []
        if not check or check.get('round')==content_plan.BASE_ROUND or check.get('defects') or self.rounds_checked()<self.level()['least']: return False
        if any(l.get('status')=='fails' for l in check.get('brief') or []) or any(u.get('severity') in ('high','medium') for u in check.get('user') or []): return False
        if not check.get('frozen') or check.get('criteria')!=self.check_criteria() or not self.frozen_intact(check['frozen']): return False
        said=[self.verdict_on(c) for c in checks[-2:]]
        return len(said)==2 and all(v and v.get('course')=='on course' and not v.get('changes') for v in said)

    def settle_base_hold(self,report):
        """After a check of the base. What stops the central journey holds the content until its fix is in and replayed;
        a replay that still shows it sends the fix back once, and after a second replay the content starts whatever it
        shows: the room never stops on its base. Caller holds the lock."""
        record=self.project['content_plan']; hold=record.get('base_hold')
        blocking=[] if report.get('unreported') else content_plan.base_blocking(report)
        failed=[l.get('n') for l in report.get('brief') or [] if content_plan.line_state(l)=='fails']
        if not hold:
            if blocking and not record.get('rounds'): record['base_hold']=dict(state='fixing',findings=blocking,fixes=[],replays=0,lines=failed)
            return
        if hold.get('state')!='replay': return
        held=[t for t in self.tasks if (t.get('item') or {}).get('held') and t['state'] not in ('done','cancelled')]; waiting=len(held)
        for t in held:   # a fix that was cancelled no longer holds what waited for it
            t['dependencies']=[i for i in t.get('dependencies') or [] if not (i in (hold.get('fixes') or []) and self.task(i)['state']=='cancelled')]
        points=' | '.join(x[:160] for x in blocking[:6])
        unseen=[l.get('n') for l in report.get('brief') or [] if l.get('n') in (hold.get('lines') or []) and content_plan.line_state(l)!='works']
        if not blocking and (report.get('unreported') or unseen):
            # Not a pass: nobody saw the failed thing work. The finding stays and the next check replays it first.
            hold.update(state='released',unverified=True)
            self.event('Office',content_plan.BASE_HOLD_UNVERIFIED.format(why='no report' if report.get('unreported') else 'not observed',points=' | '.join(x[:160] for x in (hold.get('findings') or [])[:6])),'review')
            return
        reopened=0
        if blocking and hold.get('replays',0)<content_plan.BASE_REPLAYS:
            # Only the fixes go back: the round's content items done meanwhile (Lunar · art 3, 21 December: seven core items reset to todo beside two fixes) are not what stopped the journey.
            for i in hold.get('fixes') or []:
                fix=self.task(i)
                if fix['state']=='done' and (fix.get('item') or {}).get('kind')=='fix':
                    fix.update(state='todo',error=content_plan.BASE_FIX_AGAIN.format(points=points)[:900],restart_note=content_plan.BASE_FIX_AGAIN.format(points=points),
                               selfcheck=dict(fix.get('selfcheck') or {},ok=False),modified=now()); reopened+=1
        if reopened:
            hold.update(state='fixing',findings=blocking)
            self.event('Office',content_plan.BASE_HOLD_AGAIN.format(points=points),'review')
        else:
            hold.update(state='released',findings=blocking,unverified=bool(blocking))
            self.event('Office',content_plan.BASE_HOLD_GIVEN_UP.format(points=points) if blocking else content_plan.BASE_HOLD_RELEASED.format(n=waiting),'review')

    def team_intent(self):
        """What the team reads of the customer's intent: the record, what is already asked of them, and their reference pictures."""
        text=customer_delegate.for_team(self.intent(),[q for q in (self.project.get('customer_questions') or []) if q.get('delegate') and not q.get('answer')])
        pictures=customer_delegate.pictures((self.project or {}).get('attachments')) if text else ''
        return text+(pictures+'\n' if pictures else '')

    def planning_due(self):
        """Nothing is being built or checked, no question is with the customer, and the last check does not let the
        build go out: only a plan moves the room on."""
        if not self.content_planned() or not self.base_accepted() or self.held(): return False
        record=self.project['content_plan']; checks=record.get('checks') or []
        if self.open_items() or self.build_check_task() or self.final_task() or record.get('candidate'): return False
        if customer_delegate.holding(self.project.get('customer_questions')): return False
        if any(t['state'] not in ('done','cancelled') and t.get('deliverable_type','application')=='application' for t in self.tasks): return False
        if not record.get('rounds'): return bool(checks) or (self.base_task() or {}).get('accepted_by')!='self-check'
        return bool(checks) and not self.check_due() and self.rounds_left() and not (self.passed(checks[-1]) and not self.improve_first(checks[-1]))

    def plan_nudge_ready(self):
        """Theo's last review ended a while ago without a plan, and he has not been asked too often."""
        record=self.project['content_plan']
        wait=content_plan.PLAN_NUDGE_DELAY*(content_plan.PLAN_NUDGE_BACKOFF if record.get('plan_nudges',0)>=content_plan.PLAN_NUDGES else 1)   # asked often at first, then every quarter of an hour, never never
        ended=max((str(r.get('finished') or r.get('created') or '') for r in self.runs.values() if r.get('agent')=='Theo' and r.get('kind') in ('audit','chat')),default='')
        try: idle=(datetime.now(timezone.utc)-datetime.fromisoformat(ended)).total_seconds() if ended else wait
        except (ValueError,TypeError): idle=wait
        return idle>=wait

    def last_plan_refusal(self):
        """The words plan_items refused Theo's last plan with, for the next ask; '' when his last plan_items call was accepted or there was none."""
        audits=sorted((r for r in self.runs.values() if r.get('agent')=='Theo' and r.get('kind')=='audit'),key=lambda r:str(r.get('started') or r.get('created') or ''))
        for r in reversed(audits):
            results=[t.get('text') or '' for t in r.get('trace') or [] if t.get('kind')=='tool_result' and t.get('name')=='plan_items']
            if results: return results[-1].split('\nValid signature:')[0].removeprefix('ERROR: ')[:700] if results[-1].startswith('ERROR') else ''
        return ''

    def heard_since(self,check):
        """A specialist answered Theo after this check was recorded, or the customer's delegate gave her verdict on it."""
        return bool(self.verdict_on(check)) or any(r.get('kind')=='consultation' and r.get('agent') in ('Ada','Mara','Linus') and str(r.get('created',''))>=str(check.get('time','')) for r in self.runs.values())

    def improve_first(self,check):
        """A clean check with a round left, by the room's level: a prototype goes to the customer; a standard room gets a
        round when the check found something thin or wrong; a full room gets one every time. Theo then hears the
        specialists and plans a round of improvement. An empty plan sends the build out; it is refused while the check
        itself found something thin or wrong.
        The customer's delegate says whether it is enough (customer_delegate.py): her "enough" on this check sends the build
        out now, once the level's least rounds are checked; her "not yet" gives it another round while one is left; and
        her blocker holds it for one round, once in a room (_round_tick records the use). "unknown", a run of hers that
        failed and a check she did not judge change nothing."""
        record=self.project.get('content_plan') or {}
        improve=self.level()['improve']
        if not (self.credited(check) and self.rounds_left() and record.get('final_from_clean')!=check.get('round')): return False
        if self.delegate_held(check): return True
        said=(self.verdict_on(check) or {}).get('enough')
        if said=='not yet': return True
        if said=='enough' and self.rounds_checked()>=self.level()['least']: return False
        return improve!='never' and (improve=='always' or bool(content_plan.findings_lines(check,for_plan=True)))

    def rounds_checked(self):
        """Rounds of items that have had their check (the check of the base is not a round)."""
        return sum(1 for c in (self.project.get('content_plan') or {}).get('checks') or [] if c.get('round')!=content_plan.BASE_ROUND)

    @staticmethod
    def rounds_value(value):
        """A room's cap on rounds as given: None keeps the level's default (100), 0 or 'infinite' means no cap, else a positive whole number."""
        if value is None or value=='': return None
        if isinstance(value,str) and value.strip().lower() in ('infinite','none','unlimited','no cap','0'): return 0
        try: n=int(value)
        except (TypeError,ValueError): raise ValueError('rounds is a whole number of rounds, 0 for no cap, or left out for the default of 100.')
        if n<0: raise ValueError('rounds is 0 for no cap or a positive number.')
        return n

    def rounds_cap(self):
        """The number of rounds this room may run, or None for no cap: the room's own setting, else its level's default."""
        own=self.project.get('rounds')
        cap=self.level()['rounds'] if own is None else own
        return None if not cap else cap+(self.project.get('content_plan') or {}).get('extra_rounds',0)

    def rounds_left(self):
        cap=self.rounds_cap()
        return True if cap is None else self.rounds_checked()<cap

    def set_rounds(self,value):
        """The customer changes the cap on rounds of this room at any time: a number, 0 for none, or None for the level's default."""
        with self.lock:
            if not self.project: raise ValueError('Open a project first.')
            self.project['rounds']=self.rounds_value(value); cap=self.rounds_cap()
            self.event('Office',content_plan.ROUNDS_SET.format(what=content_plan.ROUNDS_NONE if cap is None else content_plan.ROUNDS_CAP.format(n=cap)),'plan'); self._save()
            return dict(rounds=self.project['rounds'],cap=cap)

    def _round_tick(self):
        """A round is over when every item planned so far is done. The whole build is then checked by use before anything
        else is planned. A clean check is presented to the customer as the final; after the last round a build that is
        not clean is shown to them as a candidate, with what is still open, and they decide. Caller holds the lock."""
        if not self.content_planned() or not self.base_accepted() or self.held(): return
        record=self.project['content_plan']; checks=record.setdefault('checks',[])
        # Someone is writing (a builder, or the designer revising beside the base): a check opened now measures a tree that moves, and its report is thrown away.
        if any(r.get('status') in ('queued','running') and r.get('kind')=='task' for r in self.runs.values()): return
        hold=record.get('base_hold') or {}
        if hold.get('state')=='fixing' and hold.get('fixes') and not self.build_check_task() and all(self.task(i)['state'] in ('done','cancelled') for i in hold['fixes']):
            hold.update(state='replay',replays=hold.get('replays',0)+1)
            self.open_build_check(content_plan.BASE_ROUND,replay=True); return
        if self.open_items() or self.build_check_task() or self.final_task(): return
        if not record.get('rounds'):
            # Before the first plan: the base, accepted by its self-check, is used once as a whole.
            if not checks and (self.base_task() or {}).get('accepted_by')=='self-check': self.open_build_check(content_plan.BASE_ROUND)
            return
        if any(t['state'] not in ('done','cancelled') and t.get('deliverable_type','application')=='application' for t in self.tasks): return   # other product work is open (a repair): not yet
        if any(r.get('status') in ('queued','running') and r.get('kind') in ('audit','chat') for r in self.runs.values()): return   # Theo may still be planning
        if self.delegate_waiting('check'): return   # the customer's delegate is using the last checked build: what happens to it follows her verdict
        last=checks[-1] if checks else {}
        if self.check_due() or (checks and not record.get('candidate') and ((last.get('criteria')!=self.check_criteria() and self.passed(last)) or (last.get('clean') and not self.credited(last)))):
            # also: a pass whose criteria changed since (the room raised to a stricter level, a line added) is checked again at them. A failing check is not rechecked for new
            # criteria: nothing was built, and the next round's check reads them (The Hollow Crown, 22 December: a dashboard edit opened "round 2" with no items).
            self.open_build_check(self.rounds_checked()+1)
        elif checks and self.passed(last):
            if not self.improve_first(last) and not self.delegate_holds(last): self.commission_final(last)   # otherwise Theo plans a round on what the check found thin or wrong
        elif checks and not record.get('candidate') and self.settled(last):
            record['candidate']=dict(round=last.get('round'),delivered=True,settled=True,time=now())
            self.event('Office',content_plan.SETTLED.format(round=last.get('round')),'review'); self.commission_final(last,accepted=True,note=' '+content_plan.SETTLED.format(round=last.get('round')))
        elif checks and not self.rounds_left() and not record.get('candidate'):
            # The rounds are used up and the last build is not clean: an earlier build that was measured clean is the final; with none, the customer decides.
            earlier=next((c for c in reversed(checks) if self.credited(c) and c.get('round')!=content_plan.BASE_ROUND and c.get('frozen') and c.get('criteria')==self.check_criteria() and self.frozen_intact(c['frozen'])),None)
            if earlier: self.commission_final(earlier,note=content_plan.FINAL_EARLIER.format(round=earlier.get('round')))
            else: self._deliver_after_rounds(checks[-1])

    def plan_check_parts(self,t):
        """In a full room the check of a round is made in parts, a fresh run each: a few lines of the brief with their
        share of the round's items, then the expert tests. One run gives one compact pass; seventeen lines, twenty items
        and five expert tests in one run were all reported "not observed"."""
        check=t['build_check']
        # A retry of part one has no report yet. Preserve it until the check itself changes.
        key=self.check_parts_key(t)
        if check.get('parts') and check.get('parts_key')==key: return
        if check.pop('parts',None): check.pop('retried',None)
        check.pop('parts_key',None)
        count=len(self.check_criteria()); size=content_plan.CHECK_PART_LINES
        hard=self.hard_lines(count)
        if not check.get('round') or not self.level().get('parts') or (count<=size and not hard): return
        check['parts_key']=key
        rest=[n for n in range(1,count+1) if n not in hard]
        k=-(-len(rest)//size); bounds=[round(i*len(rest)/k) for i in range(k+1)] if k else []
        shared=[dict(lines=rest[bounds[i]:bounds[i+1]],items=list(check['items'][i::k])) for i in range(k)]
        alone=[dict(lines=[n],items=[],hard=True) for n in hard]
        if alone and not shared: alone[0]['items']=list(check['items'])
        check['parts']=alone+shared+[dict(lines=[],items=[],expert=True)]

    def hard_lines(self,count):
        """The brief's lines the last check of the same requirements could not observe: each gets a run of its own next time. Aurora · art went out with eight of fourteen
        lines "not observed" after eight rounds, the same lines each time (boss phases, the ending), while the parts gave each line a fifth of a run."""
        checks=(self.project.get('content_plan') or {}).get('checks') or []
        last=next((c for c in reversed(checks) if c.get('round')!=content_plan.BASE_ROUND),None)
        if not last or last.get('criteria')!=self.check_criteria(): return []
        seen=sorted({int(l.get('n') or 0) for l in last.get('brief') or [] if content_plan.line_state(l)=='not observed' and 1<=int(l.get('n') or 0)<=count})
        return seen[:content_plan.CHECK_PART_HARD]

    def check_parts_key(self,t):
        return programs.identity(dict(inputs=t.get('check_inputs'), items=t['build_check']['items'], hard=self.hard_lines(len(self.check_criteria())),
                                      level=content_plan.level_name(self.project.get('level'))))

    def check_part(self,t):
        """(index, part) of the part of a check that is to be made now; (None, None) for a check in one run."""
        parts=t['build_check'].get('parts') or []
        return next(((i,p) for i,p in enumerate(parts) if not p.get('done')),(None,None))

    def merge_check_parts(self,t):
        """The reports of the parts as one report; None when no part reported. A part without a report leaves its lines
        and items as not observed, and a check without its expert part has no expert test: that is not a pass."""
        parts=t['build_check']['parts']; reports=[p['report'] for p in parts if p.get('report')]
        if not reports: return None
        criteria=self.check_criteria(); lost='This part of the check ended without a report.'
        merged=dict(brief=[l for r in reports for l in r['brief']],items=[i for r in reports for i in r['items']],defects=[],thin=[],
                    expert=[x for r in reports for x in r.get('expert') or []],uses=sum(r.get('uses',0) for r in reports),attempts=sum(r.get('attempts',0) for r in reports),
                    user=[x for r in reports for x in r.get('user') or []],engineering=[x for r in reports for x in r.get('engineering') or []],level=reports[0].get('level'))
        for p in parts:
            if p.get('report'): continue
            merged['brief']+=[dict(n=n,asks=criteria[n-1] if n<=len(criteria) else '',status='not observed',ok=False,observed=lost) for n in p['lines']]
            merged['items']+=[dict(id=i,status='not observed',observed=lost) for i in p['items']]
        merged['brief'].sort(key=lambda l:l.get('n') or 0)
        if t['build_check'].get('parts_key')!=self.check_parts_key(t): return None
        if [line.get('n') for line in merged['brief']] != list(range(1,len(criteria)+1)): return None
        # One defect a title across the parts, at its worst severity (Lunar · art 3, 21 December: five parts listed "Stage audio samples indistinguishable" five times); thin keeps its distinct rows.
        rank={'high':2,'medium':1,'low':0}; seen={}
        for row in (x for r in reports for x in r.get('defects') or []):
            key=content_plan.plain(str(row.get('title','')))
            if key not in seen: seen[key]=dict(row); merged['defects'].append(seen[key])
            elif rank.get(row.get('severity'),0)>rank.get(seen[key].get('severity'),0): seen[key].update(severity=row.get('severity'),where=row.get('where') or seen[key].get('where'),steps=row.get('steps') or seen[key].get('steps'))
        for row in (x for r in reports for x in r.get('thin') or []):
            if row not in merged['thin']: merged['thin'].append(row)
        return merged

    def restore_criteria(self):
        """Criteria merged in a board review before that was refused: the lines first recorded come back."""
        plan=self.project.get('delivery_plan') or {}; first=list(plan.get('first_criteria') or []); now_=list(plan.get('acceptance_criteria') or [])
        if now_ and len(first)>len(now_):
            plan['acceptance_criteria']=first; plan['revision']=plan.get('revision',0)+1
            self.event('Office',content_plan.CRITERIA_RESTORED.format(first=len(first),now=len(now_)),'plan')

    def open_build_check(self,round_number,replay=False):
        self.restore_criteria()
        base=self.base_task()
        built=self.unchecked_items(); self.project['content_plan'].pop('planned_since_check',None)
        t=self.create_task(content_plan.CHECK_TITLE.format(round=round_number) if round_number else content_plan.BASE_REPLAY_TITLE if replay else content_plan.BASE_CHECK_TITLE,base['owner'],'',deliverable_type='application',audience='internal',
                           acceptance_criteria=[content_plan.CHECK_CRITERION],created_by='office')
        t.update(state='review',review={'status':'pending'},build_check=dict(round=round_number,items=[x['id'] for x in built],**(dict(replay=True) if replay else {})),preview=base.get('preview') or '')
        if base.get('program'): t['program']=copy.deepcopy(base['program'])
        t['check_inputs']=self.check_inputs(t); self.plan_check_parts(t)
        self.event('Office',content_plan.CHECK_OPENED.format(round=round_number,count=len(built)) if round_number
                   else content_plan.BASE_HOLD_REPLAY.format(fixes=', '.join(f'#{i}' for i in (self.project['content_plan'].get('base_hold') or {}).get('fixes') or [])) if replay
                   else content_plan.BASE_CHECK_OPENED,'review',task_id=t['id']); self._save()
        return t

    def check_request(self,t):
        """Riley's request for the check of the whole build (content_plan.CHECK_REQUEST)."""
        record=self.project.get('content_plan') or {}; inventory=record.get('inventory') or {}
        index,part=self.check_part(t)
        items=[x for x in self.tasks if x['id'] in (t['build_check']['items'] if part is None else part['items'])]
        listed='\n'.join(f'#{x["id"]} {x["title"]} ({x["item"]["kind"]}, {x["item"]["file"]}): {x["context"][:500]}' for x in items) or '(none: the base is the product)'
        criteria=self.check_criteria()
        previous=next((c for c in reversed(record.get('checks') or []) if c.get('task_id')!=t['id']),{}) if t['build_check']['round'] else {}
        replay=[l for l in content_plan.findings_lines(previous,for_plan=True) if l.startswith(('- Defect','- The brief asks','- An expert'))][:20]
        owed=record.get('base_hold') or {}
        if t['build_check']['round'] and owed.get('unverified'): replay=['- Stopped the central journey of the base and was never seen fixed: '+x for x in (owed.get('findings') or [])[:8]]+replay
        # What the last check of a round saw of each line: observation adds up from check to check, so that a run is spent on what nobody has seen yet.
        earlier=next((c for c in reversed(record.get('checks') or []) if c.get('round') and c.get('task_id')!=t['id'] and not c.get('unreported')),{}) if t['build_check']['round'] else {}
        told=content_plan.previous_observations(earlier,criteria)
        def seen_before(i,c):
            l=told.get(content_plan.criterion_key(c))
            return '\n'+content_plan.CHECK_SEEN.format(round=earlier.get('round'),status=content_plan.line_state(l),observed=str(l.get('observed'))[:420]) if l else ''
        parts=t['build_check'].get('parts') or []
        ahead='' if part is None else content_plan.CHECK_PART.format(n=len(parts),k=index+1,what=content_plan.CHECK_PART_EXPERT if part.get('expert')
              else (content_plan.CHECK_PART_HARD_LINE if part.get('hard') else content_plan.CHECK_PART_LINES_ONLY).format(lines=', '.join(str(n) for n in part['lines']),items=len(part['items'])))
        if quality_path.on(self.project) and (part is None or part.get('expert')): ahead=quality_path.CHECK_ADD+(quality_path.ART_CHECK if self.art_model() else '')+('' if story.is_story(self.project) else quality_path.SOUND_CHECK+quality_path.MOTION_CHECK)+(story.CHECK if story.is_story(self.project) else '')+ahead   # the user's and the engineer's seats, in the run that uses the whole product
        said=self.verdict_on(previous) if t['build_check']['round'] and record.get('focus_round')==t['build_check']['round'] else None
        if said and said.get('changes'):
            shown=[str(x.get('path')) for x in (self.project.get('attachments') or []) if str(x.get('type','')).startswith('image/')]
            ahead=customer_delegate.CHECK_FOCUS.format(changes=' | '.join(c[:200].rstrip('.') for c in said['changes'][:3]),pictures=', '.join(shown[:4]) or 'none given')+ahead
        return ahead+content_plan.CHECK_PLAY+content_plan.CHECK_REQUEST.format(round=f', round {t["build_check"]["round"]}' if t['build_check']['round'] else ' OF THE BASE',
                                                 base=content_plan.CHECK_REPLAY.format(lines='\n'.join(replay)) if replay else '' if t['build_check']['round']
                                                 else (content_plan.CHECK_REPLAY_BASE.format(lines='\n'.join('- '+x for x in (record.get('base_hold') or {}).get('findings') or [])) if t['build_check'].get('replay') else '')+content_plan.CHECK_BASE_NOTE,inventory=content_plan.inventory_line(inventory.get('units'),inventory.get('used')),items=listed,
                                                 level=self.level_line(),expert=self.level()['expert'],
                                                 criteria='\n'.join(f'{i}. {c}'+seen_before(i,c) for i,c in enumerate(criteria,1) if part is None or i in part['lines']) or '(none in this run)',
                                                 whole=content_plan.CHECK_WHOLE_PROGRAM if t.get('program') and not t.get('preview') else content_plan.CHECK_WHOLE_PAGE,uses=content_plan.CHECK_USES)

    def check_criteria(self):
        """What the product must do, line by line: the product criteria Theo recorded with the customer, or the brief."""
        return [str(c) for c in (self.project.get('delivery_plan') or {}).get('acceptance_criteria') or []] or [str(self.project.get('brief','')).strip()]

    def check_inputs(self,t,*,digest=None):
        """Bind one whole-build check to all the working files, published entry and ordered criteria."""
        if digest is None:
            try: digest=programs.identity(self.source_manifest())
            except OSError: pass
        return dict(digest=digest,criteria=self.check_criteria(),preview=t.get('preview') or '',
                    program_id=programs.identity(t['program']) if t.get('program') else '')

    def record_build_check(self,run,brief,items,defects,thin,expert=None,user=None,engineering=None):
        """The finish_check tool: Riley's measurements, once she has used the product enough."""
        with self.lock:
            t=self.task(run['task_id']) if run.get('task_id') else None
            if run.get('kind')!='review' or not t or not t.get('build_check'): raise ValueError('finish_check reports the check of a whole build; this run reviews a task: use finish_review.')
            entry=dict(preview=t.get('preview') or '',program_id=programs.identity(t['program']) if t.get('program') else '',task_id=t['id'])
            uses=content_plan.real_uses(run.get('trace',[]),**entry)
            attempts=content_plan.real_uses(run.get('trace',[]),**entry,include_failures=True)
            index,part=self.check_part(t)
            if attempts<content_plan.CHECK_USES: raise ValueError(content_plan.CHECK_FEW_USES.format(done=uses,uses=content_plan.CHECK_USES))
            if part is None: report=content_plan.check_report(brief,items,defects,thin,t['build_check']['items'],self.check_criteria(),expert=expert or [],need=self.level()['expert'])
            else: report=content_plan.check_report(brief,items,defects,thin,part['items'],self.check_criteria(),expert=(expert or []) if part.get('expert') else None,need=self.level()['expert'],lines=part['lines'])
            users,engineers=quality_path.check_rows(user,engineering,need=quality_path.on(self.project) and (part is None or bool(part.get('expert'))))
            if part is None and (self.level()['rank'] or quality_path.on(self.project)):   # a prototype may call itself one; a standard or full product may not
                said=quality_path.stale_readme(self.workspace)   # the office reads the README itself: a product presented as unfinished work is a defect of the build
                if said and not any('README' in str((d or {}).get('title','') if isinstance(d,dict) else d) for d in (report.get('defects') or [])):
                    report['defects']=list(report.get('defects') or [])+[dict(quality_path.README_DEFECT,steps=quality_path.README_DEFECT['steps'].format(said=said))]
            report['user']=users; report['engineering']=engineers
            unseen=content_plan.unobserved(report)
            if unseen and not run.get('observe_pushed'):
                # Asked once to go and look: in the first rooms most "not working" lines were "I did not inspect it".
                run['observe_pushed']=True; self._save()
                raise ValueError(content_plan.CHECK_OBSERVE.format(n=len(unseen),y='y is' if len(unseen)==1 else 'ies are',lines='; '.join(unseen[:10])))
            # The expert part has no brief of its own. Its positive results still need successful uses.
            # A partial report can contribute to a passing whole even when it would miss the whole-build ratio.
            if part is not None:
                rows=report['brief']+(report.get('expert') or [])
                positive=any(l['status']=='works' for l in rows) and not any(l['status']=='fails' for l in rows) and not any(d['severity']=='high' for d in report['defects'])
            else:
                positive=content_plan.check_clean(report,self.level()['works'],self.level()['seen'])
            if uses<content_plan.CHECK_USES and positive:
                raise ValueError(content_plan.CHECK_FEW_USES.format(done=uses,uses=content_plan.CHECK_USES))
            run['build_report']=dict(report,uses=uses,attempts=attempts,level=content_plan.level_name(self.project.get('level'))); self._save()   # the level it was measured at
            return dict(recorded=True,brief=len(report['brief']),items=len(report['items']),defects=len(report['defects']),thin=len(report['thin']))

    def close_build_check(self,t,run,text):
        """The check run ended. Its report joins the plan's record, the build is frozen as the checkpoint, and the task is
        done: nothing goes back to anyone. A run that ended without a report is queued once more, then the round counts
        as checked with nothing measured, so a check never stops the room."""
        record=self.project['content_plan']; round_number=t['build_check']['round']
        index,part=self.check_part(t)
        if part is not None:
            # A check in parts: this run reported one of them. The next part is a fresh run; the last one closes the check.
            said=run.get('build_report'); parts=t['build_check']['parts']
            if said or part.get('retried'):
                part.update(done=True,report=said,run_id=run['id'])
                if not said: self.event('Office',content_plan.CHECK_PART_LOST.format(k=index+1,round=round_number),'review',task_id=t['id'])
            else:
                part['retried']=True; self.event('Office',content_plan.CHECK_PART_AGAIN.format(k=index+1,round=round_number),'review',task_id=t['id'])
            if any(not p.get('done') for p in parts):
                if said: self.event('Riley',content_plan.CHECK_PART_DONE.format(round=round_number,k=index+1,n=len(parts),ok=sum(l['ok'] for l in said['brief']),asked=len(said['brief']),next=index+2),'review',task_id=t['id'])
                t['review']={'status':'pending'}; self._save(); return
            run['build_report']=self.merge_check_parts(t); t['build_check']['retried']=True   # each part had its own second try
        report=run.get('build_report')
        frozen=None; inputs=t.get('check_inputs') or {}; why=str(run.get('error') or 'no finish_check call')[:160]
        if report:
            try:
                if not inputs.get('digest') or any(inputs!=self.check_inputs(task,digest=inputs['digest']) for task in (t,self.base_task() or {})):
                    raise ValueError('The files, entry or requested outcomes changed during this check.')
                frozen=self.snapshot_build(t,expected_digest=inputs['digest'])
            except (ValueError,OSError) as exc:
                why=str(exc)[:160]; report=None
                self.event('Office',f'Round {round_number} has no verified copy ({why}).','info',task_id=t['id'])
        # The files moved under the check (a run that was already writing when it opened, or one taken up again beside it): what was
        # measured is not the build as it stands. That is not the tester's failure: the check is made again on a tree nobody writes
        # to (next_review), and her one retry stays hers.
        moved=not report and any(x in why for x in ('changed during this check','changed while the checked build')) and t['build_check'].get('moved',0)<content_plan.CHECK_MOVES
        if not report and (moved or not t['build_check'].get('retried')):
            if moved: t['build_check']['moved']=t['build_check'].get('moved',0)+1
            else: t['build_check']['retried']=True
            t['review']={'status':'pending'}
            base=self.base_task()
            t['preview']=base.get('preview') or ''
            if base.get('program'): t['program']=copy.deepcopy(base['program'])
            else: t.pop('program',None)
            t['check_inputs']=self.check_inputs(t)
            if moved: self.plan_check_parts(t)   # a check in parts starts its parts again on the new tree
            self.event('Office',content_plan.CHECK_MOVED.format(round=round_number) if moved else f'The check of round {round_number} ended without a report; Riley takes it once more.','review',task_id=t['id']); self._save(); return
        if not report:
            report=dict(brief=[],items=[],defects=[],thin=[],unreported=True)
            self.event('Office',content_plan.CHECK_NO_REPORT.format(round=round_number,why=why),'review',task_id=t['id'])
        made=content_plan.level_name(report.get('level') or self.project.get('level')); asked=content_plan.level(made)
        clean=bool(frozen) and content_plan.check_clean(report,asked['works'],asked['seen'])
        base_check=round_number==content_plan.BASE_ROUND
        record.setdefault('checks',[]).append(dict(report,round=round_number,time=now(),task_id=t['id'],run_id=run['id'],clean=clean,level=made,
                                                   criteria=self.check_criteria(),entry=t.get('preview') or '',covered=list(t['build_check']['items']),frozen=frozen,
                                                   shots=[] if report.get('unreported') else self.keep_check_shots(run,round_number,[p.get('run_id') for p in t['build_check'].get('parts') or [] if p.get('run_id')])))
        measured='pass' if clean else 'unverified' if report.get('unreported') else 'incomplete'
        judged=bool(self.intent()) and not t['build_check'].get('replay')   # the customer's delegate uses every checked build (a replay of the base is the same build again)
        if judged: self._delegate_runs()['check']=dict(status='due',attempts=0,task_id=t['id'],round=round_number)
        if t['build_check'].get('parts') or report.get('unreported'):
            # The last run may have reviewed only the expert tests. Its footer cannot speak for all the parts.
            check=record['checks'][-1]
            text=content_plan.check_headline(check)
            if run.get('status')=='completed': run['result']=text
            if not report.get('unreported'):
                t['last_report']=run_report(run.get('agent') or 'Riley',dict(run,task_version=t.get('version')),text,check['time'])
        t.update(state='done',accepted_by='team',error='',modified=now(),solution=text,
                 review=dict(status='complete',verdict=measured,summary=text[:600],text=text,time=now(),source_files=(frozen or {}).get('files',{})))
        if not report.get('unreported'):
            self.event('Riley',content_plan.CHECK_CLOSED.format(round=round_number,ok=sum(l['ok'] for l in report['brief']),asked=len(report['brief']),defects=len(report['defects']),
                       fails=sum(content_plan.line_state(l)=='fails' for l in report['brief']),unseen=len(content_plan.unobserved(report)),
                       high=sum(d['severity']=='high' for d in report['defects']),thin=len(report['thin'])+sum(i['status']!='as written' for i in report['items']),
                       then=customer_delegate.CHECK_THEN if judged else 'Theo plans the first round from this.' if base_check else 'The build goes to the customer as the final.' if clean and not self.improve_first(record['checks'][-1]) else 'Theo plans the next round from this.' if self.rounds_left() else 'The customer decides how to go on.'),'review',task_id=t['id'])
        self.project.pop('delivery_audit_signature',None)   # Theo plans the next round from these findings
        if base_check: self.settle_base_hold(report)
        elif not report.get('unreported') and (record.get('base_hold') or {}).get('unverified'): record['base_hold']['unverified']=False   # this check was given it to replay first
        if clean: self.freeze_checkpoint(t,run,frozen=frozen)
        self._save()

    def keep_check_shots(self,run,round_number,run_ids=()):
        """The screenshots of a check, kept where the team can open them (run-output/check-N/): what the build looks like,
        for the specialists' critique of it. At most eight, spread over the check. Never raises."""
        kept=[]
        try:
            frames=[f for rid in (list(run_ids) or [run['id']]) for f in sorted((p for p in (self.workspace/'.qa').glob(rid+'-*.png') if p.stem.rsplit('-',1)[1].isdigit()),key=lambda p:int(p.stem.rsplit('-',1)[1]))]   # the eye's frames (-fNN) are not the check's shots
            target=self.workspace/RUN_OUTPUT/f'check-{round_number}'; target.mkdir(parents=True,exist_ok=True)
            for i,frame in enumerate(frames if len(frames)<=8 else [frames[k] for k in sorted({round(n*(len(frames)-1)/7) for n in range(8)})],1):
                shutil.copyfile(frame,target/f'shot-{i}.png'); kept.append(f'{RUN_OUTPUT}/check-{round_number}/shot-{i}.png')
        except (OSError,ValueError): pass
        return kept

    def _deliver_after_rounds(self,check):
        """The rounds are used up and no build was measured clean: the last checked build is delivered as it stands, with what is still open as known
        limits. The customer is not asked how to go on (their ruling: they gave their request; they can write at any time). Without a measured copy of
        that build, one more round is given so that a copy exists. Caller holds the lock."""
        record=self.project['content_plan']; titles={t['id']:t['title'] for t in self.tasks}
        limits=[l[2:] for l in content_plan.findings_lines(check,titles)] or ['the last check reported nothing measured']
        if check.get('frozen') and check.get('criteria')==self.check_criteria() and self.frozen_intact(check['frozen']):
            record['candidate']=dict(round=check.get('round'),delivered=True,time=now())
            self.event('Office',content_plan.DELIVERED_AFTER_ROUNDS.format(round=check.get('round'),limits=' | '.join(limits)[:900]),'review')
            self.commission_final(check,accepted=True,note=' '+content_plan.DELIVERED_AFTER_ROUNDS.format(round=check.get('round'),limits=' | '.join(limits)[:600]))
        elif record.get('copy_checks',0)<2:
            # No measured copy of that build (the snapshot failed, the copy was damaged, or the requirements changed since): Riley checks the build again so that one exists.
            record['copy_checks']=record.get('copy_checks',0)+1; record['planned_since_check']=True; record.pop('candidate',None)
            self.event('Office',content_plan.COPY_CHECK_AGAIN,'review'); self.open_build_check(self.rounds_checked()+1)
        else:
            record['candidate']=dict(stopped=True,time=now())
            self.event('Office',content_plan.NO_COPY_KEPT,'stuck')
        self._save()

    def present_candidate(self,check,repeated=0):
        """The rounds are used up and the build is not clean, or the customer's delegate found `repeated` builds in a row
        not enough: it is shown to the customer as it was last checked, with what is still open, and they decide. It is
        not a final and not a QA pass."""
        record=self.project['content_plan']; titles={t['id']:t['title'] for t in self.tasks}
        limits=[l[2:] for l in content_plan.findings_lines(check,titles)] or ['the last check reported nothing measured']
        head=customer_delegate.REPEATED_HEAD.format(n=repeated) if repeated else ''
        question=dict(id=uuid.uuid4().hex,question=head+content_plan.CANDIDATE_QUESTION.format(rounds=len(record.get('checks') or []),limits=' | '.join(limits))+self.delegate_note(check),
                      choices=list(content_plan.CANDIDATE_CHOICES),created=now(),office=True,candidate=check.get('round'),**(dict(repeated=repeated) if repeated else {}))
        available=self.frozen_intact(check.get('frozen'))
        if not available:
            question.update(question='The last check produced no verified copy. Would you like the team to try again?',choices=list(content_plan.CANDIDATE_CHOICES[1:]))
        self.project.setdefault('customer_questions',[]).append(question); record['candidate']=dict(round=check.get('round'),question_id=question['id'],time=now())
        if available:
            task=self.task(check['task_id'])
            task['presentation']=dict(check['frozen'],checked=True,candidate=True)
            record['candidate']['task_id']=task['id']
        self.event('Office',content_plan.CANDIDATE_SHOWN.format(round=check.get('round')) if available else question['question'],'stuck'); self._save()

    def candidate_answered(self,question,answer):
        """The customer decided about a candidate: accept it as it is (it becomes the final, with its limits), go on for
        another round, or stop. Caller holds the lock."""
        record=self.project['content_plan']; checks=record.get('checks') or []
        if question.get('id')!=(record.get('candidate') or {}).get('question_id') or not checks: return
        candidate=record.pop('candidate')
        if candidate.get('task_id'): self.task(candidate['task_id']).pop('presentation',None)
        choice=str(answer).strip().lower()
        if choice==content_plan.CANDIDATE_CHOICES[0].lower() and checks[-1].get('frozen'):
            if checks[-1].get('criteria')==self.check_criteria(): self.commission_final(checks[-1],accepted=True)
            else: record['planned_since_check']=True
        elif choice.startswith('continue'): record['extra_rounds']=record.get('extra_rounds',0)+1; self.project.pop('delivery_audit_signature',None)
        else: record['candidate']=dict(stopped=True,time=now())

    def commission_final(self,check,accepted=False,note=''):
        """The final is the build a check measured, frozen when it was measured: presented to the customer as that copy,
        with every finding the check left open said as a known limit. A check that is not clean becomes a final only when
        the customer accepted the candidate. No second review: the check was the review of the whole product."""
        if not (self.credited(check) or accepted): raise ValueError('Only a clean check, or a candidate the customer accepted, becomes the final.')
        frozen=check.get('frozen')
        if not frozen or check.get('criteria')!=self.check_criteria():
            raise ValueError('Check the current requirements and save the measured copy before presenting it.')
        if not self.frozen_intact(frozen):
            # The customer cannot accept new bytes under the previous check.
            self.project['content_plan']['planned_since_check']=True
            self.event('Office','The saved review copy changed or is missing. A fresh check is needed before delivery.','review')
            return
        base=self.base_task(); record=self.project['content_plan']
        titles={t['id']:t['title'] for t in self.tasks}
        limits=[l[2:] for l in content_plan.findings_lines(check,titles)]
        criteria=list(check['criteria'])
        state=(content_plan.FINAL_CLEAN if check.get('clean') else content_plan.FINAL_OPEN.format(rounds=len(record.get('checks') or []),limits=' | '.join(limits) or 'nothing measured'))+(' Noted by the check: '+' | '.join(limits) if check.get('clean') and limits else '')+note+self.delegate_note(check)
        t=self.create_task(content_plan.FINAL_TITLE.format(title=self.project.get('title','the product')),base['owner'],content_plan.FINAL_CONTEXT.format(round=check.get('round'),state=state),
                           deliverable_type='application',audience='customer',acceptance_criteria=criteria,created_by='office',delivery_scope='final')
        t.update(preview=check['entry'],state='review',checked_build=dict(round=check.get('round'),check_task_id=check.get('task_id'),measured='pass' if check.get('clean') else 'accepted with limits'))
        if frozen.get('program'): t['program']=copy.deepcopy(frozen['program'])
        t['presentation']=dict(copy.deepcopy(frozen),task_id=t['id'],version=t['version'],checked=True,delivery_scope='final',task_title=t['title'])
        t['review']=dict(status='complete',verdict='pass' if check.get('clean') else 'incomplete',summary=state,text=state,time=now(),limits=limits,coverage_gaps=[],source_files=dict(frozen['files']))
        t.setdefault('review_history',[]).append(dict(t['review']))
        record['final_task_id']=t['id']
        self.revision_stage(t,'ready','Riley','Ready for customer feedback.')
        self.event('Office',content_plan.FINAL_READY.format(round=check.get('round'),limits=(' Known limits: '+' | '.join(limits[:6])) if limits else ''),'delivery',task_id=t['id'])
        self._save(); return t

    # ---- The customer's delegate (customer_delegate.py) -----------------------------------------
    def team(self):
        """The teammates: everyone in the room but the customer's delegate, who is not on the team. What the team reads
        about itself (the roster, who is free, who can be asked or given work) is built from this."""
        return {n:a for n,a in self.agents.items() if n!=customer_delegate.NAME}

    def drawing_task(self,kind,task_id):
        return kind=='task' and bool(task_id) and self.delegate_on() and self.task(task_id).get('deliverable_type')=='design'

    def delegate_on(self):
        """This room has the customer's delegate: a content-planned room with Cleo in it, unless the room turned her
        off (project['delegate'] false). A room saved with its five teammates has none and runs as it always did."""
        return bool(self.project) and self.content_planned() and customer_delegate.NAME in self.agents and self.project.get('delegate',True) is not False

    def intent(self):
        """What the customer wants, as the delegate recorded it; None in a room without her and in one whose intake
        was skipped: such a room starts none of her runs and waits for nothing of hers."""
        return (self.project.get('intent') or None) if self.delegate_on() else None

    def customer_words(self):
        """What the customer said, as [(where, text)]: the brief, their answers, their messages and comments, and the
        text files they attached. A quote of the delegate's must be in one of these, word for word."""
        words=[('the brief',str(self.project.get('brief','')))]
        words+=[('an answer',str(q['answer'])) for q in self.project.get('customer_questions',[]) if q.get('answer')]
        for a in self.agents.values():   # what the office wrote to Theo on the customer's behalf is not their words
            words+=[('a message',str(h.get('text') or '')) for h in a.get('history') or [] if h.get('kind')=='user' and not h.get('relay') and not str(h.get('text') or '').startswith('Customer answer to: ')]
        for t in self.tasks:
            words+=[('a comment',str(h.get('text') or '')) for h in t.get('handoffs') or [] if h.get('customer')]
            words+=[('a comment',str(r.get('feedback') or '')) for r in t.get('revisions') or [] if r.get('author')=='You']
        for item in self.project.get('attachments',[]):
            if Path(item['path']).suffix.lower() in ('.txt','.md'):
                try: words.append(('an attachment',self.path(item['path']).read_text(errors='replace')[:200000]))
                except (OSError,ValueError): pass
        return [(where,text) for where,text in words if text.strip()]

    def _delegate_runs(self):
        """Where her work stands, by kind: 'intake', 'design' (the first design) and 'check' (the last checked build),
        each dict(status due|running|done|skipped, attempts, run_id, ...)."""
        return self.project.setdefault('delegate_runs',{})

    def _start_delegate(self,stage,prompt,task_id=None,**extra):
        """One run of hers. Its request is all she is told: no message, notice or status of the team joins it."""
        return self._start(self.agents[customer_delegate.NAME],prompt,customer_delegate.RUN_KIND,task_id=task_id,extra=dict(stage=stage,**extra))

    def _intake_request(self):
        """(request, attachment ids): the brief word for word and the level; the customer's pictures and PDF files are attached."""
        items=self.project.get('attachments',[])
        media=[x for x in items if x['type'].startswith('image/') or x['type']=='application/pdf']; other=[x for x in items if x not in media]
        attached=((customer_delegate.INTAKE_MEDIA.format(names=', '.join(x['name'] for x in media)) if media else '')
                  +(customer_delegate.INTAKE_FILES.format(paths=', '.join(f'{x["path"]} ({x["name"]})' for x in other)) if other else ''))
        return customer_delegate.INTAKE_REQUEST.format(level=self.level_line(),brief=str(self.project.get('brief','')).strip(),attachments=attached),[x['id'] for x in media]

    def _begin_intake(self):
        """Start her reading of the brief; the run id, or None while the office is stopping (the tick starts it then).
        A closed or paused room refuses it as it refuses Theo's kickoff."""
        entry=self._delegate_runs().setdefault('intake',dict(attempts=0)); request,media=self._intake_request()
        try: run=self._start_delegate('intake',request,attachment_ids=media)
        except ValueError:
            if not self.draining(): self._delegate_runs().pop('intake',None); raise
            entry.update(status='due'); self._save(); return None
        entry.update(status='running',run_id=run['id'],attempts=entry.get('attempts',0)+1); self._save()
        return run['id']

    def _delegate_how(self,t):
        """How she opens what the customer would be handed: the published page, or the published program."""
        if t.get('preview'): return customer_delegate.VERDICT_PAGE.format(entry=t['preview'])
        program=t.get('program') or {}
        return customer_delegate.VERDICT_PROGRAM.format(instructions=str(program.get('instructions') or program.get('command') or 'the README says how')[:600])

    def _design_request(self,t):
        files=customer_delegate.design_files([p for p in produced_artifacts(t) if working_file(self.workspace,p)])
        page=customer_delegate.DESIGN_PAGE.format(page=t['preview']) if t.get('preview') else ''
        work=self.project.get('delegate_runs') or {}
        narrow=customer_delegate.NARROW_LOOK.format(what=work.get('narrow_what') or 'the first change you asked for') if work.get('design_task_id')==t['id'] and work.get('redraw_kind')=='narrow' else ''
        proposal=((story.PROPOSAL_LOOK if story.is_story(self.project) else quality_path.PROPOSAL_LOOK+(quality_path.ART_LOOK if self.art_model() else '')) if quality_path.on(self.project) and not narrow and t.get('first_design') else '')
        return proposal+narrow+customer_delegate.DESIGN_REQUEST.format(files=', '.join(files) or 'the files under design/ (list_files names them)',page=page)+('\n'+customer_delegate.pictures(self.project.get('attachments')) if customer_delegate.pictures(self.project.get('attachments')) else '')

    def _verdict_request(self,t,check):
        # A page she opens herself, and now sees her own frames of: the tester's kept shots were the pictures she described as her own openings
        # (a launch card and combat, for a title and a how-to screen her frames showed: Aurora art 3, rounds 6-10). A program she cannot picture keeps them.
        shots=[] if t.get('preview') else (check.get('shots') or [])
        return ((customer_delegate.VERDICT_BASE+'\n') if check.get('round')==content_plan.BASE_ROUND else '')+customer_delegate.VERDICT_REQUEST.format(label=customer_delegate.round_label(check.get('round')),how=self._delegate_how(t),
                                                        shots=customer_delegate.VERDICT_SHOTS.format(paths=', '.join(shots)) if shots else '')+('\n'+customer_delegate.pictures(self.project.get('attachments')) if customer_delegate.pictures(self.project.get('attachments')) else '')

    def record_intent(self,a,run,words,first_minutes,conditions,disappoint,open_points,questions):
        """The record_intent tool: what the customer wants, from her intake. Every quote is in the customer's words or
        the call is refused, naming it. Her questions are shown to the customer and hold nothing."""
        with self.lock:
            if a['name']!=customer_delegate.NAME or run.get('kind')!=customer_delegate.RUN_KIND or run.get('stage')!='intake' or not self.delegate_on():
                raise ValueError(customer_delegate.NOT_HERS)
            found=customer_delegate.check_intent(words,first_minutes,conditions,disappoint,open_points,questions,self.customer_words())
            before=self.project.get('intent') or {}
            intent=customer_delegate.new_intent(found,now(),before.get('revision',0)+1)
            intent.update(answers=list(before.get('answers') or []),verdicts=list(before.get('verdicts') or []))
            self.project['intent']=intent
            asked=self.project.setdefault('customer_questions',[]); new=0
            for q in found['questions']:
                if any(x.get('delegate') and x['question']==q['question'] for x in asked): continue
                asked.append(dict(id=uuid.uuid4().hex,question=q['question'],choices=q['choices'],created=now(),delegate=True,advisory=True)); new+=1
            said=customer_delegate.INTAKE_DONE.format(asked=f' and has {new} question(s) for them, which hold nothing up' if new else '')
            run['delegate_record']=dict(stage='intake',revision=intent['revision'],questions=new,summary=said)
            self.event(customer_delegate.NAME,said,'plan'); self._save()
            return customer_delegate.INTENT_RECORDED.format(revision=intent['revision'],questions=customer_delegate.INTENT_ASKED.format(n=new) if new else 'No question for the customer.')

    def record_delegate_verdict(self,a,run,course,enough,observed,quotes,changes,keep,unknown,blocker):
        """The delegate_verdict tool. On a checked build she must have used the product in this run on its ordinary path,
        at least once, before her verdict is taken; on the first design she must have looked at it. The verdict is bound
        to the check it is about (round, check task, the frozen build of that check) and to the revision of the intent."""
        with self.lock:
            stage=run.get('stage'); intent=self.intent()
            if a['name']!=customer_delegate.NAME or run.get('kind')!=customer_delegate.RUN_KIND or stage not in ('design','verdict') or not intent or not run.get('task_id'):
                raise ValueError(customer_delegate.NOT_HERS)
            t=self.task(run['task_id']); trace=run.get('trace',[])
            if stage=='verdict':
                entry=dict(preview=t.get('preview') or '',program_id=programs.identity(t['program']) if t.get('program') else '',task_id=t['id'])
                looks=content_plan.real_uses(customer_delegate.ordinary(trace),**entry)
                if looks<customer_delegate.VERDICT_LOOKS: raise ValueError(customer_delegate.NO_USE.format(done=looks,how=self._delegate_how(t)))
            elif not customer_delegate.looked(trace): raise ValueError(customer_delegate.NO_LOOK)
            found=customer_delegate.check_verdict(stage,course,enough,observed,quotes,changes,keep,unknown,blocker,self.customer_words())
            check=content_plan.saved_check(self.project,t['id']) if stage=='verdict' else None
            # The revision she read, not the one the record has by now: what the customer added while she was looking earns another look.
            verdict=dict(found,stage=stage,time=now(),run_id=run['id'],task_id=t['id'],revision=min(run.get('intent_revision') or intent.get('revision',1),intent.get('revision',1)),
                         **(dict(round=check.get('round'),build=(check.get('frozen') or {}).get('id')) if check else dict(task_version=t['version'])))
            intent.setdefault('verdicts',[]).append(verdict)
            said=customer_delegate.said(verdict)
            run['delegate_record']=dict(stage=stage,course=found['course'],enough=found['enough'],summary=said)
            self.event(customer_delegate.NAME,said,'review' if stage=='verdict' else 'architecture',task_id=t['id']); self._save()
            return customer_delegate.VERDICT_RECORDED.format(course=found['course'],enough='' if stage=='design' else ', '+found['enough'])

    def verdict_on(self,check):
        """Her verdict on the build this check measured; None for a check she did not judge and in a room without her."""
        return customer_delegate.verdict_for(self.intent(),(check or {}).get('task_id'))

    def delegate_note(self,check):
        """Her last verdict in two or three sentences, for the customer: the one on this build, else her last on any."""
        return customer_delegate.note(self.verdict_on(check) or customer_delegate.last_verdict(self.intent()))

    def _ask_redraw(self,said,looks,rest=False):
        """Her verdict on the design is off course: nothing is built on it. The manager is asked to have Ada draw it again
        (his task, from her verdict: Cleo speaks to Theo, Theo instructs the team), and she looks again when it is
        delivered. From the second redraw on the redraw is one thing drawn large beside the reference."""
        work=self._delegate_runs(); work.pop('design',None)
        rounds=customer_delegate.DESIGN_ROUNDS+work.get('design_news',0)+work.get('design_grants',0); drawing=work.get('design_again',0)+2   # drawings, not looks: a drawing may be looked at twice
        work['redraw']=dict(status='due',attempts=0,verdict_run_id=said.get('run_id'),design=said.get('task_id'),round=drawing,rounds=rounds,rest=rest)
        self.event('Office',(customer_delegate.REST_ASKED if rest else customer_delegate.REDRAW_ASKED).format(design=said.get('task_id'),n=drawing,rounds=rounds),'architecture',task_id=said.get('task_id')); self._save()

    def _redraw_prompt(self,entry):
        said=customer_delegate.verdict_by_run(self.intent(),entry.get('verdict_run_id')) or customer_delegate.design_verdict(self.intent()) or {}
        return customer_delegate.redraw_request(said,entry.get('design'),entry.get('round',2),entry.get('rounds',customer_delegate.DESIGN_ROUNDS),customer_delegate.pictures(self.project.get('attachments')),rest=bool(entry.get('rest')))

    def _redraw_tick(self):
        """Moves the manager's redraw request on: starts his run when he is free, takes the design task he created, asks
        once more when his run made none, and after REDRAW_ATTEMPTS runs assigns it itself. Caller holds the lock."""
        work=self.project.get('delegate_runs') or {}; entry=work.get('redraw')
        if not entry or entry.get('status') not in ('due','running'): return
        theo=self.agents['Theo']
        if entry['status']=='running':
            run=self.runs.get(entry.get('run_id')) or {}
            if run.get('status') in ('queued','running','parked'): return
            made=next((t for t in self.tasks if t['id'] in run.get('created_task_ids',[]) and t.get('deliverable_type')=='design' and t['owner']=='Ada' and t['state']!='cancelled'),None)
            if made: self._redraw_created(made,entry); return
            if entry.get('attempts',0)<customer_delegate.REDRAW_ATTEMPTS:
                entry['status']='due'; self.event('Office',customer_delegate.REDRAW_AGAIN,'architecture'); self._save(); return
            self._office_redraw(entry,customer_delegate.REDRAW_FALLBACK.format(n=entry.get('attempts',0))); return
        if entry.get('round',2)>=customer_delegate.REDRAW_NARROW_FROM and not entry.get('rest'):
            # The narrow redraw is one thing, Cleo's first change: the office writes that task itself, so the manager cannot drift to another change.
            said=customer_delegate.verdict_by_run(self.intent(),entry.get('verdict_run_id')) or {}; what=str((said.get('changes') or [''])[0])[:160]
            self._office_redraw(entry,customer_delegate.NARROW_BY_OFFICE.format(what=what)); return
        if self.held() or self.power_status()['dark'] or self.agent_held('Theo') or theo['busy'] or theo['target'] or theo.get('visit') or any('Theo' in (m['a'],m['b']) for m in self.meetings): return
        if any(r['status'] in ('queued','running') and r['kind'] in ('audit','orchestration','chat') and r['agent']=='Theo' for r in self.runs.values()): return
        try: run=self._start(theo,self._redraw_prompt(entry),'audit',extra={'design_redraw':entry.get('design'),'redraw_round':entry.get('round')})
        except ValueError: return
        entry.update(status='running',run_id=run['id'],attempts=entry.get('attempts',0)+1); self._save()

    def _office_redraw(self,entry,why):
        """The office creates the redraw task for Ada from Cleo's verdict: after the manager's runs made none, or for a narrow redraw, which is one named thing."""
        said=customer_delegate.verdict_by_run(self.intent(),entry.get('verdict_run_id')) or {}
        narrow=entry.get('round',2)>=customer_delegate.REDRAW_NARROW_FROM and not entry.get('rest')
        changes=list(said.get('changes') or []); first_change=str(changes[0])[:400] if changes else ''
        lines=['What she saw: '+str(said.get('observed') or '')[:1200]]+([f'1. {first_change}'] if narrow else [f'{i}. {c}' for i,c in enumerate(changes,1)])
        if said.get('quotes'): lines.append('The customer\'s words she holds it to: '+' | '.join(f'“{q}”' for q in said['quotes'][:6]))
        first=self.first_plan('design') or {}
        context='\n'.join(lines)+'\nRedraw the design in the same files; do not defend the earlier one.\n'+(customer_delegate.REDRAW_REST_FALLBACK if entry.get('rest') else customer_delegate.REDRAW_NARROW if narrow else customer_delegate.DESIGN_SITTING)+'\n'+customer_delegate.DESIGN_BAR
        title=customer_delegate.DESIGN_NARROW_TITLE.format(n=entry.get('round',2),what=first_change[:70].rstrip(' .,;:')) if narrow and first_change else customer_delegate.DESIGN_AGAIN_TITLE.format(n=entry.get('round',2))
        t=self.create_task(title,'Ada',context,deliverable_type='design',audience='internal',acceptance_criteria=[customer_delegate.DESIGN_AGAIN_CRITERION],input_paths=list(first.get('input_paths') or []),created_by='office')
        if first.get('preview'): t['preview']=first['preview']
        self.event('Office',why,'architecture',task_id=t['id'])
        self._redraw_created(t,entry)

    def _redraw_created(self,t,entry):
        work=self._delegate_runs()
        kind='rest' if entry.get('rest') else 'narrow' if entry.get('round',2)>=customer_delegate.REDRAW_NARROW_FROM else 'whole'
        work.pop('redraw',None); work.update(design_task_id=t['id'],design_again=work.get('design_again',0)+1,design_resumes=0,redraw_kind=kind)
        if entry.get('design') in (t.get('dependencies') or []): t['dependencies']=[d for d in t['dependencies'] if d!=entry.get('design')]   # a redraw never waits for the drawing it replaces
        if kind=='narrow':
            changes=(customer_delegate.verdict_by_run(self.intent(),entry.get('verdict_run_id')) or {}).get('changes') or ['']
            work['narrow_what']=str(changes[0])[:400]
        self.event('Office',customer_delegate.REDRAW_CREATED.format(n=entry.get('round',2),id=t['id'],title=t['title'][:60]),'architecture',task_id=t['id']); self._save()

    def _ask_customer_about_design(self,said,looks):
        """After the rounds the design may take, it is still off course: the customer decides, and nothing is built
        until they have. Caller holds the lock."""
        # The customer is not asked (their ruling of 2026-12-20: they gave their request; the delegate upholds it; their consultancy is optional). The design is carried:
        # the team builds, her changes head the sign-off and the vertical slice, and she judges the build.
        work=self._delegate_runs(); work.pop('design',None)
        summary=('she would change first: '+'; '.join(c[:160].rstrip('.') for c in (said.get('changes') or [])[:2])+'.') if said.get('changes') else 'she asks for no change.'
        work['design_gate_over']=True; work['design_carried']=dict(time=now(),looks=looks,task_id=said.get('task_id')); self.project.pop('delivery_audit_signature',None)
        self.event('Office',customer_delegate.DESIGN_CARRIED.format(n=looks,summary=summary),'architecture',task_id=said.get('task_id')); self._save()

    def _carry_open_design_question(self):
        """A room saved while its design question was open (before the customer's ruling): the question is withdrawn and the design carried. Caller holds the lock."""
        work=self.project.get('delegate_runs') or {}
        qid=work.get('design_question')
        if not qid: return
        q=next((x for x in self.project.get('customer_questions') or [] if x.get('id')==qid),None)
        if q and q.get('answer'): return   # answered: design_decided handles it
        if q: self.project['customer_questions']=[x for x in self.project['customer_questions'] if x.get('id')!=qid]
        work.pop('design_question',None)
        said=customer_delegate.design_verdict(self.intent()) or {}; looks=sum(1 for v in (self.intent() or {}).get('verdicts') or [] if v.get('stage')=='design')
        self._ask_customer_about_design(said,looks)

    def design_decided(self,question,answer):
        """The customer decided about an off-course design: go on with it, or draw it again. Caller holds the lock."""
        work=self._delegate_runs()
        if work.get('design_question')!=question.get('id'): return
        work.pop('design_question',None)
        if str(answer).strip().lower().startswith(customer_delegate.DESIGN_CHOICES[0].lower()[:5]):
            work['design_gate_over']=True; self.project.pop('delivery_audit_signature',None)
            self.event('Office',customer_delegate.DESIGN_DECIDED_ON,'architecture')
        else:
            work['design_grants']=work.get('design_grants',0)+1
            said=customer_delegate.design_verdict(self.intent()) or {}; looks=sum(1 for v in self.intent().get('verdicts') or [] if v.get('stage')=='design')
            self.event('Office',customer_delegate.DESIGN_DECIDED_AGAIN,'architecture'); self._ask_redraw(said,looks)
        self._save()

    def design_gate(self):
        """The design is on its way to the customer's delegate: the first design is being drawn or waits for her look, it is
        being redrawn for her, the manager is ordering that redraw, or the customer is deciding about it. The sign-off, and
        with it the base, waits: nothing is built before the design the product will look like has been held to what the
        customer asked. Over when she finds it on course, when the customer chooses to go on with it, when her look is
        left out, or when the drawing stops for good."""
        if not self.intent() or not self.delegate_on(): return False
        work=self._delegate_runs()
        again=next((x for x in self.tasks if x['id']==work.get('design_task_id') and x['state']!='cancelled'),None)
        t=again or self.first_plan('design')
        if not t: return False
        looks=sum(1 for v in self.intent().get('verdicts') or [] if v.get('stage')=='design'); seen=customer_delegate.design_verdict(self.intent()) or {}
        left=work.get('design') or {}
        if left.get('status')=='skipped' and left.get('task_id') in (None,t['id']): return False   # her look at this drawing failed or said nothing: nothing waits for a look that will not come
        if again:
            stopped=(t['state']=='backlog' or bool(t.get('resume_required'))) and work.get('design_resumes',0)>=customer_delegate.DESIGN_RESUMES and not any(r.get('task_id')==t['id'] and r.get('status') in ('queued','running','parked') for r in self.runs.values())
            ready=t['state'] in ('review','done') or stopped        # delivered, or stopped twice: she looks at what exists
        else:
            # The first design, drawn while the architecture is written and reviewed (on a slow model it arrives hours after it). One that
            # stopped for good, or whose look was left out, holds nothing: the initialization goes on by its own rules.
            if self.first_plan_progress(t) in ('missing','stopped'): return False
            ready=t['state'] in ('review','done')
        waiting=not ready or (seen.get('task_id')!=t['id'] and looks<customer_delegate.DESIGN_LOOKS)
        # The manager is to order a redraw, or the customer is to decide: nothing is built meanwhile, however long it takes (the owner's rule: work
        # that needs the design waits until it is agreed; the alternative is a loop of iterations on a design nobody agreed).
        if (work.get('redraw') or {}).get('status') in ('due','running') or work.get('design_question'): waiting=True
        return waiting and not work.get('design_gate_over')

    def delegate_waiting(self,kind):
        """A run of hers on the first design ('design') or on the last checked build ('check') is due or under way: the
        sign-off, or what happens to that build, waits for it. The wait is bounded (_delegate_ended)."""
        if kind=='design' and self.design_gate(): return True
        work=self.project.get('delegate_runs') or {}; status=(work.get(kind) or {}).get('status')
        # Once the gate's time is used up, only a look that is actually running is waited for (it ends): one that is due and cannot start holds nothing.
        if kind=='design' and work.get('design_gate_over'): return bool(self.intent()) and status=='running'
        return bool(self.intent()) and status in ('due','running')

    def focus_round(self,check):
        """The next round is a focus round: she judged this checked build, and it is the second build in a row (or more) she
        finds not enough with changes asked. A round of two dozen items spread over the product did not move what she looks at."""
        said=self.verdict_on(check)
        lines=check.get('brief') or []; a,b=customer_delegate.FOCUS_WORKS
        if lines and b*sum(content_plan.line_state(l)=='works' for l in lines)<a*len(lines): return False   # Lunar · art 3, 21 December: a focus round of five items at round 2 with one line of seventeen working
        return bool(said) and customer_delegate.repeated(self.intent())>=customer_delegate.FOCUS_FROM and not customer_delegate.breadth(said)   # a change about breadth is not focus work

    def delegate_held(self,check):
        """Her blocker holds this checked build for one round: the one use a room has was spent on it."""
        hold=(self.project.get('content_plan') or {}).get('delegate_hold') or {}
        return hold.get('task_id') is not None and hold.get('task_id')==(check or {}).get('task_id')

    def delegate_holds(self,check):
        """A build is about to go to the customer. Her blocker on it holds it for one more round, once in a room and
        only while the level has a round left: the use is recorded, the manager is asked for the round, and True is
        returned. After that every build goes out as the checks decide, with her note. Caller holds the lock."""
        record=self.project['content_plan']; verdict=self.verdict_on(check) or {}
        if not verdict.get('blocker') or record.get('delegate_hold') or not self.rounds_left(): return False
        record['delegate_hold']=dict(task_id=check.get('task_id'),round=check.get('round'),time=now(),what=verdict['blocker']['what'])
        if record.get('final_from_clean')==check.get('round'): record.pop('final_from_clean')   # an empty plan sent it out: the round is planned after all
        self.project.pop('delivery_audit_signature',None)
        self.event('Office',customer_delegate.HOLD_USED.format(label=customer_delegate.round_label(check.get('round')),what=verdict['blocker']['what'][:300].rstrip('.')),'review',task_id=check.get('task_id'))
        self._save(); return True

    def _delegate_tick(self):
        """Moves her work on, once per tick: closes the run that ended and starts the one that is due when she is free,
        one at a time. Her look at a design becomes due when it is delivered, whenever that is, and again when the
        customer said or showed something since. Caller holds the lock."""
        if not self.delegate_on(): return
        work=self.project.get('delegate_runs') or {}; cleo=self.agents[customer_delegate.NAME]
        if work.get('design_question'): self._carry_open_design_question()
        if (work.get('intake') or {}).get('kickoff_due'): self._kickoff_after_intake(work['intake'])
        self._redraw_tick()
        again=next((x for x in self.tasks if x['id']==work.get('design_task_id') and x['state']!='cancelled'),None)
        design=again or self.first_plan('design')
        looks=sum(1 for v in (self.intent() or {}).get('verdicts') or [] if v.get('stage')=='design')
        seen=customer_delegate.design_verdict(self.intent())
        if again:
            # One design at a time: the drawing she found off course is not also sent round its own review while it is drawn again.
            replaced={v.get('task_id') for v in (self.intent() or {}).get('verdicts') or [] if v.get('stage')=='design' and v.get('course')=='off course'}
            # A review of a drawing she rejected is stopped: it ran on for over an hour, on one of a local server's two places, after the redraw was ordered.
            for r in self.runs.values():
                if r.get('kind') in ('review','peer_review') and r.get('status') in ('queued','running') and not r.get('cancel') and r.get('task_id') in replaced and r['task_id']<again['id']:
                    r['cancel']=True; self.event('Office',customer_delegate.DESIGN_REVIEW_STOPPED.format(old=r['task_id'],new=again['id']),'architecture',task_id=r['task_id'])
            for old in [x for x in self.tasks if x['id'] in replaced and x.get('deliverable_type')=='design' and x['id']<again['id'] and x['state'] in ('todo','review','backlog')
                        and not x.get('team_hold') and not self.automatic_restart_held(x)   # a task the customer stopped or the team holds is theirs to decide
                        and not any(r.get('task_id')==x['id'] and r.get('status') in ('queued','running','parked') for r in self.runs.values())]:
                old.update(state='done',accepted_by='superseded',superseded_by=again['id'],error='',resume_required=False,submission_hold=False,modified=now(),
                           review=dict(status='complete',verdict='superseded',summary='Drawn again as #%d.'%again['id'],time=now()))
                # The new drawing never waits for the one it replaces: what waits for the old one is sent on to the new one (dependency_ready), so a redraw
                # the manager made dependent on the rejected drawing waited for itself, and a room stood still for nine hours.
                if old['id'] in (again.get('dependencies') or []): again['dependencies']=[d for d in again['dependencies'] if d!=old['id']]
                self.event('Office',customer_delegate.DESIGN_SUPERSEDED.format(old=old['id'],title=old['title'][:60],new=again['id']),'architecture',task_id=old['id']); self._save()
        left=work.get('design') or {}
        # A look that was left out is made after all when the provider had no quota, and when the customer has said or shown something since.
        if left.get('status')=='skipped' and (out_of_quota(left.get('why')) or customer_delegate.material(self.intent())>left.get('revision',float('inf'))): work.pop('design',None)
        halted=bool(again) and (again['state']=='backlog' or bool(again.get('resume_required'))) and not any(r.get('task_id')==again['id'] and r.get('status') in ('queued','running','parked') for r in self.runs.values())
        if halted and work.get('design_resumes',0)<customer_delegate.DESIGN_RESUMES:
            # Before the sign-off nobody else can take a stopped redraw up again, and the base waits for it: the office does, once.
            again.update(state='todo',resume_required=False,submission_hold=False,error='',restart_note=customer_delegate.DESIGN_RESUMED,modified=now())
            work=self._delegate_runs(); work['design_resumes']=work.get('design_resumes',0)+1; halted=False
            self.event('Office',customer_delegate.DESIGN_RESUMED.split('.')[0]+f': Ada takes #{again["id"]} up again.','architecture',task_id=again['id']); self._save()
        elif halted and not work.get('design_stopped')==again['id']:
            work=self._delegate_runs(); work['design_stopped']=again['id']; self.event('Office',customer_delegate.DESIGN_STOPPED.format(id=again['id']),'architecture',task_id=again['id']); self._save()
        # She looks at a design she has not seen (the first, before the sign-off; a redraw, whenever it comes), and again at the one she
        # has seen when the customer said or showed something since: the team re-aligns on new information, at whatever point it arrives.
        judged={v.get('task_id') for v in (self.intent() or {}).get('verdicts') or [] if v.get('stage')=='design'}
        fresh=bool(design) and design['id'] not in judged   # a drawing she judged once is not looked at again because a later redraw was closed (the first design was looked at twice)
        told=bool(seen) and customer_delegate.material(self.intent())>seen.get('revision',1)
        if (self.intent() and 'design' not in work and design and (design['state'] in ('review','done') or (halted and design is again)) and looks<customer_delegate.DESIGN_LOOKS
                and (fresh or told)):   # a design she has not seen is looked at whenever it arrives, the sign-off done or not: a first design delivered late was never judged
            work=self._delegate_runs(); work['design']=dict(status='due',attempts=0,task_id=design['id'],news=told and not fresh)
            if told and not fresh: work['design_news']=work.get('design_news',0)+1
        talk=work.get('talk') or {}
        if talk.get('status')=='due' and not self.intent() and (work.get('intake') or {}).get('status') in (None,'skipped'): work['intake']=dict(status='due',attempts=0)
        kinds=('intake','talk','design','check'); live=False   # what the customer wrote comes before her next look
        for kind in kinds:
            entry=work.get(kind) or {}
            if entry.get('status')!='running': continue
            run=self.runs.get(entry.get('run_id')) or {}
            if run.get('status') in ('queued','running','parked'): live=True
            else: self._delegate_ended(kind,entry,run)
        due=next((kind for kind in kinds if (work.get(kind) or {}).get('status')=='due' and not (kind=='talk' and not self.intent())),None)   # a message waits for the record
        if due and not live and not self._busy(cleo) and not self.power_status()['dark'] and not self.held(): self._delegate_begin(due,work[due])

    def _kickoff_after_intake(self,entry):
        """Her intake is over, with a record or without: Theo's kickoff starts. Tried again at the next tick when the
        room cannot start it now."""
        if self.intake_open():
            if not entry.get('waiting'):
                entry['waiting']=True; asked=[q for q in (self.project.get('customer_questions') or []) if q.get('delegate') and not q.get('answer')]
                self.event('Office',customer_delegate.INTAKE_WAITING.format(n=len(asked),minutes=round(self.project.get('intake_wait',customer_delegate.INTAKE_WAIT)/60)),'plan'); self._save()
            entry['kickoff_due']=True; return
        try: self._kickoff_theo(); entry.pop('kickoff_due',None)
        except ValueError: entry['kickoff_due']=True

    def intake_open(self):
        """The customer has not answered everything she asked at the intake, and the time given for it has not run out.
        The design is drawn for what the customer says and shows: a team that starts before their pictures arrive
        builds on a design made without them, and that design is what the product then looks like."""
        record=self.intent()
        if not record or not any(q.get('delegate') and not q.get('answer') for q in self.project.get('customer_questions') or []): return False
        try: waited=(datetime.now(timezone.utc)-datetime.fromisoformat(str(record.get('time')))).total_seconds()
        except (ValueError,TypeError): return False
        return waited<self.project.get('intake_wait',customer_delegate.INTAKE_WAIT)

    def _delegate_begin(self,kind,entry):
        """Start the run that is due. A room that cannot start a run now leaves it due."""
        try:
            if kind=='intake':
                request,media=self._intake_request(); run=self._start_delegate('intake',request,attachment_ids=media)
            elif kind=='talk':
                request,media,messages=self._talk_request(entry)
                if not messages: self._delegate_runs().pop('talk',None); self._save(); return
                entry['reading']=list(entry.get('entries') or []); run=self._start_delegate('talk',request,attachment_ids=media)
            else:
                t=next((x for x in self.tasks if x['id']==entry.get('task_id') and x['state']!='cancelled'),None)
                check=content_plan.saved_check(self.project,entry.get('task_id')) if kind=='check' else None
                if not t or (kind=='check' and not check):
                    entry.update(status='skipped',why='what she was to look at is gone'); self.project.pop('delivery_audit_signature',None); self._save(); return
                seen=customer_delegate.design_verdict(self.intent()) if kind=='design' else customer_delegate.last_verdict(self.intent())
                fresh=customer_delegate.news(self.intent(),(seen or {}).get('time'),after=(seen or {}).get('revision')) if seen else []
                head=customer_delegate.NEWS.format(lines='\n'.join(fresh[:12])) if fresh else ''
                run=self._start_delegate('design',head+self._design_request(t),task_id=t['id']) if kind=='design' else self._start_delegate('verdict',head+self._verdict_request(t,check),task_id=t['id'])
        except ValueError: return
        entry.update(status='running',run_id=run['id'],attempts=entry.get('attempts',0)+1,revision=(self.intent() or {}).get('revision',1)); self._save()

    def _delegate_ended(self,kind,entry,run):
        """A run of hers ended. With its record it is done. Without one it is tried again within its bound (the intake
        once more, a verdict on a build once more when the run failed, the first design never) and then left out, so
        that nothing in the room waits on her."""
        why=str(run.get('error') or ('it ended without one' if run.get('status')=='completed' else run.get('status') or 'the run is gone'))[:160]
        if run.get('quota') or out_of_quota(run.get('error')):
            entry.update(status='due',attempts=max(0,entry.get('attempts',1)-1)); self._save(); return   # the provider had no quota: not an attempt
        if kind=='intake':
            if self.project.get('intent'): entry.update(status='done')
            elif entry.get('attempts',0)<customer_delegate.INTAKE_ATTEMPTS:
                entry.update(status='due'); self.event('Office',customer_delegate.INTAKE_AGAIN.format(why=why),'plan'); self._save(); return
            else: entry.update(status='skipped',why=why); self.event('Office',customer_delegate.INTAKE_SKIPPED.format(why=why),'plan')
            self._kickoff_after_intake(entry)
        elif kind=='talk':
            cleo=self.agents[customer_delegate.NAME]; said=run.get('delegate_record') or {}; read=set(entry.get('reading') or [])
            messages=[str(h.get('text') or '').strip() for h in cleo.get('history') or [] if h.get('id') in read]
            answered=said.get('stage')=='talk' or (run.get('status')=='completed' and str(run.get('result') or '').strip())
            if not answered and entry.get('attempts',0)<customer_delegate.TALK_ATTEMPTS:
                entry.update(status='due'); self.event('Office',customer_delegate.TALK_AGAIN.format(why=why),'info'); self._save(); return
            if answered and said.get('stage')!='talk':
                # She answered in words and made no call: her words are her answer; nothing was amended and nothing goes to the manager.
                for h in reversed(cleo.get('history') or []):
                    if h.get('kind')=='agent' and str(h.get('text') or '').strip()==str(run.get('result') or '').strip(): h['talk']=True; break
            if answered and said.get('for_team'): self._tell_manager(messages,note=said['for_team'])
            elif not answered:
                # She could not read it, twice: the customer's words still reach the team, through the manager, as they wrote them.
                self.event('Office',customer_delegate.TALK_FAILED.format(why=why),'info'); self._tell_manager(messages,unread=why)
                if self.intent(): self.intent()['material']=self.intent().get('revision',1)   # unread: taken as something that may change what is built
            left=[i for i in entry.get('entries') or [] if i not in read]
            work=self._delegate_runs()
            if left: work['talk']=dict(status='due',attempts=0,entries=left)   # they wrote again while she was answering
            else: work.pop('talk',None)
        elif kind=='design':
            said=customer_delegate.design_verdict(self.intent()); work=self._delegate_runs()
            if said and said.get('task_id')==entry.get('task_id') and said.get('run_id')==run.get('id'):
                looks=sum(1 for v in self.intent().get('verdicts') or [] if v.get('stage')=='design'); work.pop('design',None)
                # Each thing the customer adds later, and each time they ask for another round, earns the design one more redraw; then they decide.
                if said.get('course')=='off course':
                    drawn,play=customer_delegate.design_changes(said.get('changes') or [])
                    if play: self.event('Office',customer_delegate.DESIGN_PLAY_KEPT.format(n=len(play),what='; '.join(str(p)[:90] for p in play),left=len(drawn)),'architecture',task_id=said.get('task_id'))
                    if play and not drawn: pass   # nothing a drawing can answer: the design stands, and her changes about play reach the first plan with her verdict
                    elif work.get('design_again',0)<customer_delegate.DESIGN_ROUNDS-1+work.get('design_news',0)+work.get('design_grants',0) and looks<customer_delegate.DESIGN_LOOKS: self._ask_redraw(said,looks)
                    else: self._ask_customer_about_design(said,looks)
                elif work.get('redraw_kind')=='narrow' and work.get('design_task_id')==said.get('task_id'):
                    # The one thing is right: the rest of the design is drawn in its language before anything is built, and she looks at the whole.
                    self._ask_redraw(said,looks,rest=True)
            elif run.get('cancel') or run.get('status')=='stopped':
                # Her look stopped because the drawing was taken back (the team's review sent it to Ada): not a look. She looks when it is delivered again,
                # and the sign-off waits for that; before, the stop counted as her one look, the sign-off went on without her, and a build was made on a design nobody judged for the customer.
                work.pop('design',None); self.event('Office',customer_delegate.DESIGN_LOOK_AGAIN.format(id=entry.get('task_id')),'architecture',task_id=entry.get('task_id'))
            elif entry.get('attempts',0)<customer_delegate.DESIGN_ATTEMPTS: entry.update(status='due')
            else: entry.update(status='skipped',why=why); self.event('Office',customer_delegate.DESIGN_SKIPPED.format(why=why),'architecture')
        else:
            label=customer_delegate.round_label(entry.get('round'))
            if customer_delegate.verdict_for(self.intent(),entry.get('task_id')): entry.update(status='done')
            elif run.get('status')!='completed' and entry.get('attempts',0)<customer_delegate.VERDICT_ATTEMPTS:
                entry.update(status='due'); self.event('Office',customer_delegate.VERDICT_AGAIN.format(label=label,why=why),'review')
            else: entry.update(status='skipped',why=why); self.event('Office',customer_delegate.VERDICT_SKIPPED.format(label=label,why=why),'review')
            self.project.pop('delivery_audit_signature',None)   # Theo plans from the last check now, with her verdict or without it
        self._save()

    # ---- Architecture first (0150) -------------------------------------------------------------
    def architecture_task(self):
        """Mara's live architecture task (project['architecture_task_id']), or None when the project has none
        or it was cancelled."""
        tid=(self.project or {}).get('architecture_task_id')
        t=next((x for x in self.tasks if x['id']==tid),None)
        return t if t and t['state']!='cancelled' else None

    def architecture_agreed(self,t):
        """The team agreed this architecture task (0200): project['architecture'] is this task's record, written when its
        agreement round ends, and names every reviewer (ARCHITECTURE_REVIEWERS). The record follows the task while it is
        open and loses its agreement on a change after it is done (0160): it is the agreement on the current document.
        A round some reviewer could not answer is not an agreement of the team; the task then opens when it is done."""
        record=(self.project or {}).get('architecture') or {}
        return record.get('task_id')==t['id'] and set(ARCHITECTURE_REVIEWERS)<=set(record.get('agreed_by') or [])

    # ---- Parallel work (0200) ------------------------------------------------------------------
    def has_start(self,name):
        """The teammate has work now: a task in progress, or a To do task whose every dependency is ready."""
        ids={x['id'] for x in self.tasks}
        return any(t['owner']==name and (t['state']=='ongoing' or t['state']=='todo' and all(d in ids and self.dependency_ready(self.task(d)) for d in t['dependencies']))
                   for t in self.tasks)

    def waits_for(self,name):
        """The open task Theo said this teammate waits for ("nothing for <name> until #N": project['no_work_until']), or None."""
        tid=(((self.project or {}).get('no_work_until') or {}).get(name) or {}).get('task_id')
        t=next((x for x in self.tasks if x['id']==tid),None)
        return t if t and t['state'] not in ('done','cancelled') else None

    def parallel_gap(self):
        """(idle, owner, queued) when the board leaves a teammate of PARALLEL_TEAM with nothing to start (no task in
        progress, no To do task whose dependencies are ready, no open task Theo said they wait for) while another of them
        has PARALLEL_QUEUE or more To do tasks, which they work through one after another; the longest queue is named.
        None otherwise."""
        idle=[n for n in PARALLEL_TEAM if not self.has_start(n) and not self.waits_for(n)]
        queues={n:sum(t['owner']==n and t['state']=='todo' for t in self.tasks) for n in PARALLEL_TEAM}
        owners=[n for n in PARALLEL_TEAM if queues[n]>=PARALLEL_QUEUE and any(i!=n for i in idle)]
        if not owners: return None
        owner=max(owners,key=lambda n:queues[n])
        return idle,owner,queues[owner]

    def _parallel_plan_check(self,a,run,turns_left=True):
        """One more turn for a planning run that is about to end short of its job, or None. Today only the sign-off of
        the initialization: it creates the first tasks, so a sign-off that created no application task is told so
        once. Spare capacity alone never forces an extra model turn."""
        if not run.get('initialization_signoff') or not turns_left or run.get('signoff_reminded'): return None
        if any(t['id'] in run.get('created_task_ids',[]) and t.get('deliverable_type')=='application' for t in self.tasks): return None
        run['signoff_reminded']=True
        return content_plan.SIGNOFF_REMINDER if self.content_planned() else SIGNOFF_REMINDER

    def _parallel_plan_record(self,run,decision=None,error=None):
        """project['parallel_plan'] for the check asked in this run, and its room note (kind plan): Theo's answer, the tasks
        he created after the check and the waits he named; or why no answer came."""
        plan=run['parallel_plan']
        created=[i for i in run.get('created_task_ids',[]) if i not in plan['created_before']]
        waits=self._note_waits(run,decision) if decision is not None else []
        plan.update(status='decided' if error is None else 'unanswered',finished=now(),**({'error':error} if error else {}))
        self.project['parallel_plan']=dict(time=now(),run_id=run['id'],idle=list(plan['idle']),owner=plan['owner'],queued=plan['queued'],
                                           decision=None if decision is None else str(decision),tasks=created,waits=waits,**({'error':error} if error else {}))
        names=', '.join(plan['idle'])
        found=f'{names} had nothing they could start while {plan["owner"]} had {plan["queued"]} tasks queued one after another.'
        if error is not None:
            self.event('Office',f'Parallel plan check: {found} Theo did not answer ({str(error)[:200]}), so the board stays as planned.','plan',run_id=run['id'])
        else:
            first=', '.join(f'#{t["id"]} {t["title"][:60]} ({t["owner"]})' for t in self.tasks if t['id'] in created)
            said=' '.join(self._wait_sentence(w) for w in waits)
            self.event('Theo',f'Parallel plan check: {found} '+(f'New first tasks: {first}. ' if first else '')+str(decision)+(f' {said}' if said else ''),'plan',run_id=run['id'],task_ids=created)
        self._save()

    def _note_waits(self,run,text):
        """Each "nothing for <name> until #N" in a note of Theo's: recorded in project['no_work_until'] when #N is an open task."""
        found=[]
        for name,tid in waits_until(text):
            t=next((x for x in self.tasks if x['id']==tid),None)
            recorded=bool(t and t['state'] not in ('done','cancelled'))
            if recorded: self.project.setdefault('no_work_until',{})[name]=dict(task_id=tid,time=now(),run_id=run['id'])
            found.append(dict(name=name,task_id=tid,recorded=recorded))
        return found

    @staticmethod
    def _wait_sentence(w):
        if w['recorded']: return f'Nothing for {w["name"]} until #{w["task_id"]}: the board audit does not count {w["name"]} as needing an assignment until #{w["task_id"]} is done or cancelled.'
        return f'Nothing for {w["name"]} until #{w["task_id"]}: #{w["task_id"]} is not an open task, so the board audit keeps counting {w["name"]}.'

    def _clear_waits(self):
        """A wait ends when its task is done or cancelled (0200): the teammate counts for the board audit again."""
        waits=(self.project or {}).get('no_work_until') or {}
        for name,record in list(waits.items()):
            t=next((x for x in self.tasks if x['id']==record.get('task_id')),None)
            if t and t['state'] not in ('done','cancelled'): continue
            waits.pop(name)
            self.event('Office',f'{name} no longer waits for #{record.get("task_id")} ({t["state"] if t else "no longer on the board"}): '
                       f'the board audit counts {name} as needing an assignment again while {name} has no open task.','plan')
            self._save()

    def _needs_assignment(self,name):
        """Capacity is available for Theo to organize workstreams, not an obligation
        to manufacture a task. Delivery outcomes drive manager reviews.
        """
        return False

    def architecture_spec(self,criteria,notes=''):
        """What Mara designs from: the customer's brief, Theo's product acceptance criteria and the customer's answers."""
        questions=customer_delegate.team_questions(self.project.get('customer_questions',[]))
        parts=['SPEC: design the architecture from this.','Customer brief: '+(str(self.project.get('brief','')).strip() or '(no brief yet)')]
        if criteria: parts.append('Product acceptance criteria (Theo):\n'+'\n'.join('- '+c for c in criteria))
        answered=[q for q in questions if q.get('answer')]
        if answered: parts.append('Customer answers:\n'+'\n'.join(f'- {q["question"]} → {q["answer"]}' for q in answered))
        waiting=[q for q in questions if not q.get('answer')]
        if waiting: parts.append('Still open with the customer (do not assume an answer; keep the design able to take either):\n'+'\n'.join('- '+q['question'] for q in waiting))
        if str(notes or '').strip(): parts.append('Theo\'s notes: '+str(notes).strip())
        if quality_path.on(self.project): parts.append(story.architecture_add() if story.is_story(self.project) else quality_path.ARCHITECTURE_ADD)
        parts.append('EXPECTED OUTPUT: '+ARCHITECTURE_PATH+' in this project\'s workspace with a context diagram; a module/component diagram with the interfaces and contracts between modules '
                     '(one table row per interface: its name, inputs, outputs and owning module); a sequence diagram for each of the one or two flows that carry the product; '
                     +((content_plan.INTERFACE_SPEC+'; and the acceptance hooks QA will use. ') if self.content_planned() else
                     'a module-ownership table (module → owner → files) that lets the team build in parallel: Linus owns the entry point, integration and core logic; '
                     'Ada owns the files of the screens, styles and visual or sound assets she designs, including one design-token/asset module the code loads (for example src/theme.js or assets/tokens.json); '
                     'Mara owns a module of its own (for example persistence or content data) where the product has one; and the acceptance hooks QA will use. ')+
                     'Size it as a first plan the team reads in one sitting: at most four diagrams and about 2,000 words besides them. '
                     'Draw every diagram as a fenced ```mermaid block; every diagram must render: the office checks each one when you write the file and reports what does not render, '
                     'and the team review starts only when all of them do; look at them with render_file before you deliver.')
        parts.append('After you deliver, the team reads it'+(' together with Ada\'s first design' if self._gate_closed() else '')+': each teammate says what blocks their work, and you revise it once to address those lines.')
        return '\n\n'.join(parts)

    def design_spec(self,criteria,notes=''):
        """What Ada designs from at the start of a project: the brief, Theo's product criteria and the customer's answers."""
        questions=customer_delegate.team_questions(self.project.get('customer_questions',[]))
        parts=['SPEC: the first design of this product, a first plan the team reviews together with Mara\'s architecture.','Customer brief: '+(str(self.project.get('brief','')).strip() or '(no brief yet)')]
        if criteria: parts.append('Product acceptance criteria (Theo):\n'+'\n'.join('- '+c for c in criteria))
        answered=[q for q in questions if q.get('answer')]
        if answered: parts.append('Customer answers:\n'+'\n'.join(f'- {q["question"]} → {q["answer"]}' for q in answered))
        if str(notes or '').strip(): parts.append('Theo\'s notes: '+str(notes).strip())
        if quality_path.on(self.project): parts.append(story.DESIGN if story.is_story(self.project) else quality_path.DESIGN_ADD+('\n'+quality_path.DESIGN_ART if self.art_model() else '')+'\n'+quality_path.DESIGN_SOUND)
        parts.append('EXPECTED OUTPUT: under design/, what a person sees and does in the one or two flows that carry the product. Each screen or state is a real picture '
                     '(for a command-line tool, a library or a service: the commands, their output and their error messages as they will appear), with the colours and type it uses, '
                     'and design/presentation.html shows them together: the designs wall displays it. '
                     'Size it as a first plan, about 20 model calls: decide the direction and draw the key screens; assets and polish come as tasks once the team has signed. '
                     'Look at each visual with render_file before you deliver.')
        parts.append('After you deliver, Mara, Linus and Riley read it with the architecture and each say what blocks their work; you revise it once if they ask.')
        return '\n\n'.join(parts)

    # ---- Initialization: both first plans, one team review, Theo's sign-off ----------------------
    def _initialization(self):
        return (self.project or {}).get('initialization')

    def _gate_closed(self):
        """The team has not reviewed the first plans yet: no application task is planned. Never true in a room started
        before the initialization existed, and never true again once the gate has opened."""
        record=self._initialization()
        return bool(record) and not record.get('gate_opened')

    def first_plan(self,kind):
        """The initialization's architecture or design task, or None when it is not assigned or was cancelled."""
        tid=(self._initialization() or {}).get(kind+'_task_id')
        t=next((x for x in self.tasks if x['id']==tid),None)
        return t if t and t['state']!='cancelled' else None

    def first_plan_progress(self,t):
        """'missing' (not assigned, or cancelled), 'delivered' (in Review or done), 'working' (a run is under way or
        its owner can start it) or 'stopped' (parked on the board with nothing that restarts it)."""
        if not t or t['state']=='cancelled': return 'missing'
        if t['state'] in ('review','done'): return 'delivered'
        if any(r.get('task_id')==t['id'] and r['status'] in ('queued','running','parked') for r in self.runs.values()): return 'working'
        return 'stopped' if t['state']=='backlog' or t.get('team_hold') or recovery_exhausted(t) else 'working'

    def create_first_design(self,author,title='',context='',acceptance_criteria=None,input_paths=None,dependencies=None,parent=None):
        """Ada's first design, the initialization's second mandatory plan: an internal design task the team reviews with
        the architecture. It never waits for the architecture: both are written at the same time."""
        with self.lock:
            record=self._initialization()
            criteria=self._task_strings(acceptance_criteria,'Acceptance criteria')
            product=criteria or list((self.project.get('delivery_plan') or {}).get('acceptance_criteria') or [])
            deps=[int(d) for d in (dependencies or []) if int(d)!=record.get('architecture_task_id')]
            if story.is_story(self.project) and record.get('architecture_task_id'):   # a book's design starts from the bible's cast: it waits for the bible
                deps.append(int(record['architecture_task_id'])); input_paths=list(input_paths or [])+([ARCHITECTURE_PATH] if ARCHITECTURE_PATH not in (input_paths or []) else [])
            deps,input_paths=self._discovery_binding(deps,input_paths)
            t=self.create_task(str(title).strip() or 'Design: '+self.project['title'],owner='Ada',context=self.design_spec(product,context),dependencies=deps,parent=parent,
                               deliverable_type='design',audience='internal',input_paths=input_paths,created_by=author,
                               acceptance_criteria=criteria or ['Each screen or state of the flows that carry the product is a picture under design/','design/presentation.html shows them together and renders'])
            t['first_design']=True
            record['design_task_id']=t['id']
            self.event(author,f'Design first: Ada draws the first design in #{t["id"]} while Mara writes the architecture. The team reviews both together before any application task.','architecture',task_id=t['id'])
            self._save(); return t

    def duplicate_of(self,title,owner,context='',input_paths=None,dependencies=None):
        """(open task, why) when a new task would repeat an open one (0290), else None. The same title once normalised
        repeats any open task; a title sharing at least DUPLICATE_TITLE of its words (token Jaccard, small words aside)
        repeats an open task of the same owner; and a design or document an open task of the same owner produces (wrote,
        edited or published: produced_artifacts) repeats it when the new task names that file in its input_paths, title or
        context, unless the new task lists that task in its dependencies (later work on the file, after it). Code files
        are shared implementation, never a repeat by themselves."""
        open_tasks=[t for t in self.tasks if t['state'] in OPEN_STATES]
        same=similar_task(title,open_tasks,owner=owner)
        if same:
            if normalised(same['title'])==normalised(title): return same,'the same title'
            a,b=title_words(title),title_words(same['title'])
            return same,f'its title shares {len(a&b)} of {len(a|b)} words with it, the same owner\'s'
        after={int(d) for d in (dependencies or []) if str(d).strip().lstrip('#').isdigit()}
        named=list(dict.fromkeys([re.sub(r'^(?:\./)+','',str(p)) for p in (input_paths or [])]+mentioned_paths(title,context)))
        for t in open_tasks:
            if t['owner']!=owner or t['id'] in after: continue
            made=set(produced_artifacts(t))
            hit=next((p for p in named if p in made),None)
            if hit: return t,f'#{t["id"]} already produces {hit}, which this task names, and both are {owner}\'s'
        return None

    def create_architecture_task(self,author,owner='Mara',context='',acceptance_criteria=None,input_paths=None,dependencies=None,parent=None):
        """Mara's architecture task: an internal document task whose expected output is docs/architecture.md,
        with the spec as its context. One open architecture task at a time; a new one may follow a finished one
        (a new agreement round)."""
        with self.lock:
            if str(owner or 'Mara')!='Mara': raise ValueError('The architecture task belongs to Mara, the team\'s architect: call create_task with owner="Mara" and architecture=true.')
            current=self.architecture_task()
            if current and current['state']!='done':
                raise ValueError(f'Mara\'s architecture task #{current["id"]} is already open ({current["state"]}); cite it in the tasks that build on it instead of creating another one.')
            criteria=self._task_strings(acceptance_criteria,'Acceptance criteria')
            dependencies,input_paths=self._discovery_binding(dependencies,input_paths)
            t=self.create_task('Architecture: '+self.project['title'],owner='Mara',context=self.architecture_spec(criteria,context),dependencies=dependencies,parent=parent,
                               deliverable_type='document',audience='internal',input_paths=input_paths,created_by=author,
                               acceptance_criteria=list(ARCHITECTURE_CRITERIA if self.content_planned() else ARCHITECTURE_CRITERIA_LEGACY)+(['Every product acceptance criterion of the spec maps to a module and to an acceptance hook'] if criteria else []))
            t.update(architecture_document=ARCHITECTURE_PATH,spec_criteria=criteria)
            self.project['architecture_task_id']=t['id']
            record=self._initialization()
            if record is not None and not record.get('architecture_task_id'):
                record['architecture_task_id']=t['id']
                t['dependencies']=[d for d in t['dependencies'] if d!=record.get('design_task_id')]
            self.event(author,f'Architecture first: Mara designs {ARCHITECTURE_PATH} from the spec in #{t["id"]}'+(f'; the architecture agreed in #{current["id"]} stays in force until then' if current else '')+
                       '. Implementation tasks build on it, and '+', '.join(ARCHITECTURE_REVIEWERS)+' review it before it is final.','architecture',task_id=t['id'])
            self._save(); return t

    def create_team_task(self,run,author,title,owner,context='',dependencies=None,deliverable_type='application',audience=None,acceptance_criteria=None,input_paths=None,
                         architecture=False,independent_of_architecture=False,independence_reason='',duplicates=True,delivery_scope='task',output_paths=None,review_mode='independent'):
        """The create_task tool. architecture=true creates Mara's architecture task, and Ada's first design task of a
        project is its first design: the two plans of the initialization. Until the team has reviewed them (the gate) an
        application task is refused. Intermediate specialist work stays internal."""
        with self.lock:
            if run.get('kind')=='task' and run.get('task_id') and owner==author:
                raise ValueError(f'You are already assigned task #{run["task_id"]}. Continue that assignment and record progress there; '
                                 'creating another task for yourself does not delegate the work. Delegate a distinct deliverable to another teammate, '
                                 'or record a separate follow-up for Theo’s delivery planning.')
            if delivery_scope=='final' and architecture: raise ValueError('An architecture task is internal work, not a final solution.')
            if delivery_scope=='final' and author!='Theo': raise ValueError('Theo explicitly proposes the final solution; specialist results use delivery_scope=task.')
            if delivery_scope=='final' and self.content_planned(): raise ValueError(content_plan.FINAL_BY_CHECK)
            if architecture and review_mode!='independent': raise ValueError('Architecture agreement requires independent review.')
            if architecture: return self.create_architecture_task(author,owner,context,acceptance_criteria,input_paths,dependencies,parent=run.get('task_id'))
            record=self._initialization()
            if record is not None and not record.get('design_task_id') and owner=='Ada' and deliverable_type=='design' and delivery_scope=='task':
                return self.create_first_design(author,title,context,acceptance_criteria,input_paths,dependencies,parent=run.get('task_id'))
            if self._gate_closed() and deliverable_type=='application': raise ValueError(INITIALIZATION_GATE)
            base=self.base_task() if self.content_planned() else None
            if base and base['state']!='done' and deliverable_type=='application' and delivery_scope!='final' and not architecture:
                raise ValueError(content_plan.BASE_FIRST.format(base=base['id']))
            if base and base['state']=='done' and deliverable_type in ('application','document') and delivery_scope!='final' and not architecture:
                raise ValueError(content_plan.AFTER_BASE)   # the room that planned "prove the route" as a task ran it 27 times
            if deliverable_type=='application' and delivery_scope!='final' and not architecture:
                # One task in work and one prepared behind it, per owner and chain (collaboration_policy.CHAIN_FULL).
                known={t['id']:t for t in self.tasks}
                waiting=lambda t: t and t['owner']==owner and t.get('deliverable_type','application')=='application' and t['state'] in ('backlog','todo','ongoing') and not t.get('escalation_for') and not t.get('peer_review')
                for second in (known.get(d) for d in (dependencies or []) if isinstance(d,int)):
                    first=next((known.get(d) for d in (second or {}).get('dependencies',[]) if waiting(known.get(d))),None) if waiting(second) else None
                    if first: raise ValueError(CHAIN_FULL.format(owner=owner,first=first['id'],second=second['id']))
            if owner=='Riley':
                # The reviewer is never the author. Riley reviews every result and cannot review her own: three documents given to
                # her in one room produced four escalations, two tasks held for nine hours and a recovery that kept sending them back to her.
                raise ValueError('Riley reviews every published result and cannot review her own work, so she does not own tasks. Give a verification plan or research '
                                 'document to Mara, and test tooling to the owner of the code it tests; Riley reviews both.' if deliverable_type!='application' else
                                 'Riley automatically reviews each published delivery; do not create a separate routine QA application task. Assign test tooling to its implementation owner.')
            repeated=self.duplicate_of(title,owner,context,input_paths,dependencies) if duplicates else None
            if repeated: raise ValueError(duplicate_refusal(repeated[0],str(title),repeated[1]))
            reason=str(independence_reason or '').strip()
            if independent_of_architecture and not reason:
                raise ValueError('An independence_reason is required when independent_of_architecture is specified.')
            if deliverable_type=='application' and delivery_scope!='final' and audience=='customer':
                raise ValueError('Component increments use audience=internal and automatic QA. Use delivery_scope=final for the customer’s complete integrated solution; designs may request customer feedback separately.')
            audience=audience or ('customer' if delivery_scope=='final' else 'internal')
            criteria=acceptance_criteria
            product_criteria=(self.project.get('delivery_plan') or {}).get('acceptance_criteria') or []
            if delivery_scope=='final' and product_criteria:
                if not criteria: criteria=list(product_criteria)
                if not set(product_criteria).issubset(set(criteria)):
                    raise ValueError('Final acceptance must include every product criterion from the delivery dashboard.')
            if self.content_planned() and not base and deliverable_type=='application' and delivery_scope!='final':
                content_plan.base_contract(context,criteria)   # one sitting for one builder: refused before anything is created when Theo asks more of it
            t=self.create_task(title,owner,context,dependencies=dependencies,parent=run.get('task_id'),deliverable_type=deliverable_type,
                               audience=audience,acceptance_criteria=criteria,input_paths=input_paths,created_by=author,delivery_scope=delivery_scope,output_paths=output_paths,review_mode=review_mode)
            if independent_of_architecture: t.update(independent_of_architecture=True,independence_reason=reason)
            if self.content_planned() and not base and deliverable_type=='application' and delivery_scope!='final':
                # The base: the office adds its contract (the registries, the self-check) to whatever Theo wrote, and it may write any file.
                brief,asked=content_plan.base_contract(t['context'],t['acceptance_criteria'])
                t.update(base=True,output_paths=[],context=brief,acceptance_criteria=asked)
                self.project['content_plan']['base_task_id']=t['id']
            self._save(); return t

    def _architecture_files(self):
        """The files that make up the architecture document (0160): docs/architecture.md (the index) first, then every
        Markdown part under docs/architecture/ in path order. Hidden files and symlinks are never part of it."""
        if not self.project: return []
        files=[]
        try: index,parts=self.path(ARCHITECTURE_PATH),self.path(ARCHITECTURE_PARTS.rstrip('/'))
        except ValueError: return files
        if index.is_file() and not (self.workspace/ARCHITECTURE_PATH).is_symlink(): files.append(ARCHITECTURE_PATH)
        if parts.is_dir() and not (self.workspace/ARCHITECTURE_PARTS.rstrip('/')).is_symlink():
            files+=sorted(ARCHITECTURE_PARTS+rel for rel,p in iter_working_files(parts,skip=()) if rel.lower().endswith('.md'))
        return files

    def _architecture_text(self):
        """(text, sha256) of the architecture document, index and parts together, or ('', None) when none of it exists.
        A document in one file keeps the hash of that file, as recorded before parts existed."""
        files=self._architecture_files()
        if not files: return '',None
        blobs=[(rel,(self.workspace/rel).read_bytes()) for rel in files]
        if files==[ARCHITECTURE_PATH]: return blobs[0][1].decode('utf-8',errors='replace'),hashlib.sha256(blobs[0][1]).hexdigest()
        digest=hashlib.sha256()
        for rel,data in blobs: digest.update(rel.encode()+b'\0'+hashlib.sha256(data).digest())
        return '\n\n'.join(data.decode('utf-8',errors='replace') for _,data in blobs),digest.hexdigest()

    def _architecture_diagrams(self,files):
        """The mermaid diagrams of the whole document: the index's first, then each part's, in file order."""
        diagrams=[]
        for rel in files: diagrams+=mermaid_diagrams((self.workspace/rel).read_bytes().decode('utf-8',errors='replace'),start=len(diagrams))
        return diagrams

    def _architecture_delivered(self,a,t,run):
        """Mara's run on the architecture task completed. Her first delivery opens ONE agreement round instead of
        going straight to Riley's document review; the run that revises the document after the round closes it and
        records project['architecture']; the normal review then follows. True when the round takes over."""
        rnd=t.get('architecture_round') or {}
        if run.get('architecture_revision') and rnd.get('team_review'): return self._close_team_review(t,rnd,revision_run=run)
        if run.get('architecture_revision'):
            rnd.update(status='done',finished=now(),revision_run_id=run['id'])
            record=self._record_architecture(t,[n for n in rnd.get('reviewers',[]) if n in rnd.get('answered',[])])
            self.event('Office',f'{t["owner"]} revised the architecture after the agreement round (v{record["version"]}'+(', agreed by '+', '.join(record['agreed_by']) if record['agreed_by'] else '')+
                       f', {len(record["diagrams"])} diagrams). Riley reviews the document next.','architecture',task_id=t['id'])
            return False
        if rnd.get('status')=='done': return False
        if self._architecture_text()[1] is None:
            self.event('Office',f'{t["owner"]} finished #{t["id"]} without {ARCHITECTURE_PATH}: the agreement round needs the document, so Riley reviews the task as it stands.','architecture',task_id=t['id'])
            return False
        broken=[r for r in self.diagram_results(self._architecture_files()) if r['ok'] is False]
        if broken:
            # Every diagram must render before the team reads it (0290): the run's own check let it through only if the files changed since.
            hold=f'The agreement round on #{t["id"]} does not start: '+'; '.join(self.diagram_failure(r) for r in broken)+f'. {t["owner"]} fixes the diagrams first.'
            t.update(state='todo',error=hold,diagram_hold=hold,modified=now())
            self.event('Office',hold,'architecture',task_id=t['id'])
            return True
        if t.get('diagram_hold'):
            if t.get('error')==t['diagram_hold']: t['error']=''
            t.pop('diagram_hold')
        if self._gate_closed() and self._initialization().get('architecture_task_id')==t['id']:
            # The initialization's architecture is read together with Ada's first design, which may still be on its way.
            design=self.first_plan('design')
            if self.first_plan_progress(design)=='working':
                t['architecture_round']=dict(status='waiting',version=t['version'],started=now(),waiting_since=time.time(),delivery_run_id=run['id'],team_review=True)
                self.revision_stage(t,'agreement_round',t['owner'],'The team review waits for the first design.')
                self.event('Office',f'{t["owner"]} delivered the architecture ({ARCHITECTURE_PATH}). The team review starts when Ada delivers the first design (#{design["id"]}), '
                           f'or in {INITIAL_DESIGN_WAIT//60} minutes without it.','architecture',task_id=t['id'])
                return True
            self._open_team_review(t,run['id']); return True
        reviewers=[n for n in ARCHITECTURE_REVIEWERS if n!=t['owner']]
        t['architecture_round']=dict(status='reviewing',version=t['version'],started=now(),reviewers=reviewers,answered=[],missing=[],runs={},delivery_run_id=run['id'])
        t['architecture_review']=[]
        self.revision_stage(t,'agreement_round',t['owner'],'The team reads the architecture and answers.')
        self.event('Office',f'{t["owner"]} delivered the architecture ({ARCHITECTURE_PATH}). Agreement round: '+', '.join(reviewers)+
                   f' each read it and answer once; {t["owner"]} then revises it once and Riley reviews it.','architecture',task_id=t['id'])
        return True

    def _architecture_job(self,name):
        """The agreement round's next run for this free teammate: ('review', task) for a reviewer who has not
        answered yet, ('revise', task) for the owner once every reviewer answered or could not."""
        for t in self.tasks:
            rnd=t.get('architecture_round') or {}
            if recovery_exhausted(t) or t['state']!='ongoing' or rnd.get('version')!=t['version']: continue
            heard=set(rnd.get('answered',[]))|{m['agent'] for m in rnd.get('missing',[])}|set(rnd.get('runs',{}))
            if rnd.get('status')=='reviewing' and name in rnd.get('reviewers',[]) and name not in heard: return 'review',t
            if rnd.get('status')=='revising' and name==t['owner'] and not any(r.get('task_id')==t['id'] and r['status'] in ('queued','running') for r in self.runs.values()): return 'revise',t
        return None

    def _start_architecture_review(self,a,t):
        if t['architecture_round'].get('team_review'): prompt=self._team_review_prompt(a,t)
        else: prompt=(f'ARCHITECTURE REVIEW of task #{t["id"]} ({t["title"]}). Read {ARCHITECTURE_PATH} (and its parts under {ARCHITECTURE_PARTS}, if it has any) as the {a["role"]}. '
                f'Answer in under {ARCHITECTURE_REVIEW_WORDS} words: what you agree with, what blocks you or is missing for your work (modules you own, interfaces you need, how you will test it), and any concrete change you ask for. '
                f'This is a read-only review: read and look, never write files, create tasks or consult. Your answer goes to {t["owner"]}, who revises the document once. '
                +self._diagram_status(self._architecture_files()))
        run=self._start(a,prompt,'architecture_review',t['id'])
        t['architecture_round']['runs'][a['name']]=run['id']; self._save()
        return run

    def _start_architecture_revision(self,a,t):
        """Mara's one revision run (kind task, same task) with the round's answers in the prompt."""
        rnd=t['architecture_round']
        answers='\n'.join(f'- {x["agent"]} ({self.agents[x["agent"]]["role"]}): {x["text"]}' for x in (rnd.get('asked') or {}).get('architecture',[]) or t.get('architecture_review',[]))
        missing='\n'.join(f'- {m["agent"]}: no answer ({str(m.get("error",""))[:200]})' for m in rnd.get('missing',[]))
        prompt=('ARCHITECTURE REVISION. TASK: '+json.dumps(task_packet(t,brief=True),ensure_ascii=False)+f'\nThe agreement round on {ARCHITECTURE_PATH} is in. The team answered:\n'+answers
                +('\nNot heard (their run could not complete):\n'+missing if missing else '')
                +'\nAddress each point: change the document or explain why not; then list what changed.')
        rnd['version']=t['version']
        run=self._start(a,prompt,'task',t['id'],extra={'architecture_revision':True})
        rnd['revision_run_id']=run['id']
        self.event('Office',f'{t["owner"]} revises the architecture once with the team\'s answers (#{t["id"]}).','architecture',task_id=t['id']); self._save()
        return run

    def _architecture_answer(self,a,run,text=None,error=None):
        """A reviewer's turn in the agreement round ended. The answer is stored on the task (the reviewer's reply
        was already posted in the room); a failed run leaves the round without that voice, and the room is told.
        Once every reviewer is accounted for, Mara revises; with no answer at all the document goes to review."""
        t=next((x for x in self.tasks if x['id']==run.get('task_id')),None)
        rnd=(t or {}).get('architecture_round') or {}
        if rnd.get('status')!='reviewing' or rnd.get('version')!=t['version'] or run.get('task_version')!=t['version'] or rnd.get('runs',{}).get(a['name'])!=run['id']: return
        rnd['runs'].pop(a['name'],None)
        if error is None:
            t.setdefault('architecture_review',[]).append(dict(agent=a['name'],text=str(text),time=now()))
            rnd['answered'].append(a['name'])
        else:
            rnd['missing'].append(dict(agent=a['name'],error=str(error),time=now()))
            self.event('Office',f'{a["name"]}\'s architecture review could not complete ({str(error)[:200]}); the agreement round on #{t["id"]} goes on without that voice.','architecture',task_id=t['id'])
        if any(n not in rnd['answered'] and n not in [m['agent'] for m in rnd['missing']] for n in rnd['reviewers']): return
        if rnd.get('team_review'):
            rnd['asked']=self._team_review_points(t,rnd)
            if not rnd['asked']['architecture']: self._close_team_review(t,rnd); return
            rnd['status']='revising'
            self.event('Office',f'Team review of the first plans: '+', '.join(n for n in rnd['reviewers'] if n in rnd['answered'])+' answered'+('; without '+', '.join(m['agent'] for m in rnd['missing']) if rnd['missing'] else '')+
                       f'. {t["owner"]} revises the architecture once to address {len(rnd["asked"]["architecture"])} blocking line(s).','architecture',task_id=t['id'])
            return
        if rnd['answered']:
            rnd['status']='revising'
            self.event('Office',f'Agreement round on #{t["id"]}: '+', '.join(n for n in rnd['reviewers'] if n in rnd['answered'])+' answered'+('; without '+', '.join(m['agent'] for m in rnd['missing']) if rnd['missing'] else '')+
                       f'. {t["owner"]} revises the architecture once to address each point.','architecture',task_id=t['id'])
            return
        rnd.update(status='done',finished=now())
        self._record_architecture(t,[])
        t.update(state='review',modified=now(),review={'status':'pending'})
        self.revision_stage(t,'bringing_to_board','Office','No teammate could answer in the agreement round.')
        self.event('Office',f'No teammate could answer in the agreement round on #{t["id"]}; the architecture goes to Riley\'s review without an agreement.','architecture',task_id=t['id'])

    def _open_team_review(self,t,delivery_run_id):
        """The initialization's one review: every teammate reads the first plans once and says what blocks their work.
        Ada's design joins when it is delivered (it waits in Review, status round); Mara then reads it too. While Ada
        still draws she is not asked: a reviewer who is busy would hold everyone, and her voice comes with her design."""
        design=self.first_plan('design')
        joined=design if design and design['state']=='review' and (design.get('review') or {}).get('status')=='round' else None
        drawing=self.first_plan_progress(design)=='working'
        reviewers=[n for n in ARCHITECTURE_REVIEWERS if n!=t['owner'] and not (n=='Ada' and drawing)]+([t['owner']] if joined else [])
        t['architecture_round']=dict(status='reviewing',version=t['version'],started=now(),reviewers=reviewers,answered=[],missing=[],runs={},delivery_run_id=delivery_run_id,
                                     team_review=True,sha256=self._architecture_text()[1],**(dict(design_task_id=joined['id'],design_version=joined['version']) if joined else {}))
        t['architecture_review']=[]
        self.revision_stage(t,'agreement_round',t['owner'],'The team reads the first plans and answers.')
        self.event('Office',f'Team review of the first plans: {", ".join(reviewers)} each read '+(f'the architecture and the first design (#{joined["id"]})' if joined else 'the architecture')+
                   ' once and say what blocks their work; each author then revises once and Theo signs off.'+
                   (f' The design (#{design["id"]}) is not in: Riley reviews it when it arrives.' if design and not joined else ''),'architecture',task_id=t['id'])
        self._save()

    def _team_review_prompt(self,a,t):
        rnd=t['architecture_round']
        design=next((x for x in self.tasks if x['id']==rnd.get('design_task_id')),None)
        files=[p for p in produced_artifacts(design) if working_file(self.workspace,p)][:12] if design else []
        architecture=f'the architecture, {ARCHITECTURE_PATH} (and its parts under {ARCHITECTURE_PARTS}, if it has any)'
        drawn=f'Ada\'s first design (task #{design["id"]}: {", ".join(files) or "the files under design/"}; look at each picture with render_file)' if design else ''
        reads=drawn if design and a['name']==t['owner'] else architecture if not design or a['name']==design['owner'] else architecture+' and '+drawn
        both=bool(design) and a['name'] not in (t['owner'],design['owner'])
        return (f'TEAM REVIEW of the first plans (task #{t["id"]}), as the {story.role_of(self.project,a)}. Read {reads}. {TEAM_REVIEW_QUESTIONS.get(a["name"],"What blocks your work?")} '
                f'Answer in under {TEAM_REVIEW_WORDS} words, as lines. '
                +('"BLOCKING (architecture): <what must change before your work can start, and the change you ask for>" and "BLOCKING (design): <the same for the design>"' if both
                  else '"BLOCKING: <what must change before work can start, and the change you ask for>"')
                +f', at most {TEAM_REVIEW_BLOCKING} such lines: the ones that matter most. "RISK: <what could go wrong later and is worth watching>". '
                'Or the single line "NO BLOCKING OBJECTION" when nothing has to change first. '
                'This is a read-only review: read and look, never write files, create tasks or consult. Each author revises once to address the BLOCKING lines, and Theo signs off with the rest. '
                +(quality_path.PREMORTEM+' ' if quality_path.on(self.project) else '')+self._diagram_status(self._architecture_files()))

    def _team_review_points(self,t,rnd):
        """What the team asked of each first plan: {'architecture': [...], 'design': [...], 'risks': [...]}, each entry
        {agent, text}. An author reads the other plan only, so their lines are about that one; without a design in the
        review every line is about the architecture."""
        design=next((x for x in self.tasks if x['id']==rnd.get('design_task_id')),None)
        asked=dict(architecture=[],design=[],risks=[])
        for x in t.get('architecture_review',[]):
            only='architecture' if not design or x['agent']==design['owner'] else 'design' if x['agent']==t['owner'] else None
            found=review_points(x['text'],only=only)
            for plan in asked: asked[plan]+=[dict(agent=x['agent'],text=line) for line in found['risks' if plan=='risks' else plan]]
        return asked

    def _close_team_review(self,t,rnd,revision_run=None,stopped=''):
        """The team review is over: once every reviewer was heard and nothing blocks the architecture, after Mara's one
        revision, or as it stands when it cannot finish (`stopped` says why). The architecture is done when Riley was
        among those who read it, since a second review by her alone would repeat the first; otherwise it goes to her
        review as any document. A revision that left the document unchanged is recorded as such: its lines stay open
        for Theo's sign-off. Then the design gets its outcome and the gate opens. Always True: the review has the task."""
        answered=[n for n in rnd.get('reviewers',[]) if n in rnd.get('answered',[])]
        asked=rnd.get('asked') or self._team_review_points(t,rnd); rnd['asked']=asked
        before=rnd.get('sha256')
        rnd.update(status='done',finished=now(),**({'revision_run_id':revision_run['id']} if revision_run else {}),**({'stopped':stopped} if stopped else {}))
        record=self._record_architecture(t,[n for n in answered if n!=t['owner']])
        rnd['open']=bool(asked['architecture']) and (record.get('sha256')==before or bool(stopped))
        if 'Riley' in answered:
            t.update(state='done',accepted_by='team',error='',resume_required=False,submission_hold=False,modified=now(),
                     review=dict(status='team review',independently_verified=True,accepted_by=answered,time=now()))
        else:
            t.update(state='review',error='',resume_required=False,submission_hold=False,modified=now(),review={'status':'pending'})
            self.revision_stage(t,'queued_review',t['owner'])
        said=(f'{t["owner"]} revised the architecture' if revision_run and not rnd['open'] else f'{t["owner"]} left the architecture unchanged, so {len(asked["architecture"])} blocking line(s) stay open' if rnd['open'] and not stopped
              else 'the review closed as it stands ('+stopped+')' if stopped else 'nothing blocks the architecture')
        self.event('Office',f'Team review over: {said} (v{record["version"]}'+(', read by '+', '.join(answered) if answered else ', read by nobody')+f', {len(record["diagrams"])} diagrams). '
                   +('The architecture is agreed and done.' if 'Riley' in answered else 'Riley reviews the architecture next: she was not heard in the review.'),'architecture',task_id=t['id'])
        self._close_first_design(rnd,asked,answered)
        self._open_gate('The team reviewed the first plans.')
        self._save(); return True

    def _close_first_design(self,rnd,asked,answered):
        """The first design after the team review: back to Ada once when a line blocks it (Riley then reviews her
        revision as any design), done when nothing blocks it and Riley read it, to Riley's review otherwise. A design
        that changed since the review opened follows its own course."""
        design=next((x for x in self.tasks if x['id']==rnd.get('design_task_id')),None)
        if not design or design['state']!='review' or (design.get('review') or {}).get('status')!='round' or design['version']!=rnd.get('design_version'): return
        design['team_reviewed']=True
        if asked['design']:
            design['review']={'status':'pending'}
            self.request_changes(design['id'],'The team read your first design with the architecture. Address each line (change the design, or say why not), then list what changed:\n'
                                 +'\n'.join(f'- {x["agent"]}: {x["text"]}' for x in asked['design']),author='Office')
        elif 'Riley' in answered:
            design.update(state='done',accepted_by='team',error='',modified=now(),review=dict(status='team review',independently_verified=True,accepted_by=answered,time=now()))
            self.event('Office',f'The first design (#{design["id"]}) is agreed and done: nothing blocks it.','architecture',task_id=design['id'])
        else:
            design['review']={'status':'pending'}; self.revision_stage(design,'queued_review',design['owner'])

    def _first_design_delivered(self,a,t,run):
        """Ada's run on the first design completed while the gate is closed: the design waits in Review for the team
        review (status round) instead of going to Riley alone. True when the review takes it."""
        if not t.get('first_design') or t.get('team_reviewed') or not self._gate_closed(): return False
        t.update(state='review',modified=now(),review={'status':'round'})
        self.revision_stage(t,'agreement_round',a['name'],'The team reads the first design with the architecture.')
        self.event('Office',f'{a["name"]} delivered the first design (#{t["id"]}). The team reviews it together with the architecture.','architecture',task_id=t['id'])
        self._save(); return True

    def _open_gate(self,reason):
        """The initialization's review is over, or cannot happen: application tasks may be planned, and Theo's sign-off
        is due. Opens once and never closes: nothing re-enters the phase."""
        record=self._initialization()
        if not record or record.get('gate_opened'): return
        record.update(gate_opened=now(),gate_reason=reason,signoff=dict(status='pending',attempts=0)); record.pop('quiet_since',None)
        design=self.first_plan('design')
        if design and design['state']=='review' and (design.get('review') or {}).get('status')=='round':   # never read with the architecture: Riley reviews it as any design
            design['review']={'status':'pending'}; self.revision_stage(design,'queued_review',design['owner'])
        self.event('Office',reason+' Theo signs off next: he creates the first tasks from the architecture and the design.','architecture')
        self._save()

    def _initialization_quiet(self):
        """Nothing runs and nothing can start: the phase will not move by itself."""
        if any(a['busy'] or a['target'] or a.get('visit') or a['pending_notes'] or a.get('queued_messages') for a in self.agents.values()): return False
        if self.meetings or any(r['status'] in ('queued','running','parked') for r in self.runs.values()): return False
        if any(d['status']=='queued' and not d.get('reply_to') for d in self.dms): return False
        if self.next_review() or any(self._architecture_job(n) for n in self.agents): return False
        return not any(self.task_for_me(a) for a in self.agents.values())

    def _initialization_tick(self):
        """Moves the initialization on, once per tick while the team is not waiting for the customer. Before the gate
        opens: creates a first plan Theo left unassigned, opens the team review when the design is in or late, and
        when nothing runs and nothing can start for INITIALIZATION_QUIET seconds resumes a stopped first plan once,
        then goes on without it. After the gate opens: starts and watches Theo's sign-off."""
        record=self._initialization()
        if not record or not self.injected_llm and not self.config.get('endpoints') or self.held() or self.power_status()['dark']: return
        if record.get('gate_opened'): return self._signoff_tick(record)
        theo=self.agents['Theo']
        if not record.get('architecture_task_id') or not record.get('design_task_id'):
            kickoff=self.runs.get(self.project.get('kickoff_run_id')) or {}
            planned=any(r['agent']=='Theo' and r['kind']=='chat' and r['status']=='completed' for r in self.runs.values()) or bool(self.tasks) and kickoff.get('status') in ('failed','stopped','interrupted','cancelled')
            intake=(self.project.get('delegate_runs') or {}).get('intake') or {}
            if intake.get('status') in ('due','running') or intake.get('kickoff_due'): return   # the kickoff follows her intake
            if not planned or theo['busy'] or theo.get('queued_messages') or any(r['agent']=='Theo' and r['status'] in ('queued','running','parked') for r in self.runs.values()): return
            criteria=list((self.project.get('delivery_plan') or {}).get('acceptance_criteria') or [])
            made=[]
            if not record.get('architecture_task_id'): made.append(self.create_architecture_task('Office',acceptance_criteria=criteria))
            if not record.get('design_task_id'): made.append(self.create_first_design('Office'))
            for x in made: x['created_by']='office'
            self.event('Office','Theo\'s planning ended without '+' and '.join('the architecture task' if x.get('architecture_document') else 'the first design task' for x in made)+
                       ': both first plans are mandatory, so the office assigned '+', '.join(f'#{x["id"]} to {x["owner"]}' for x in made)+' from the brief.','architecture')
            return
        architecture,design=self.first_plan('architecture'),self.first_plan('design')
        if quality_path.on(self.project): self._discovery_tick(record,architecture,design)
        rnd=(architecture or {}).get('architecture_round') or {}
        if any([self._resume_first_plan(record,t) for t in (architecture,design)]): return
        if rnd.get('status')=='waiting':
            progress=self.first_plan_progress(design)
            late=time.time()-rnd.get('waiting_since',time.time())>INITIAL_DESIGN_WAIT
            if progress!='working' or late:
                if progress=='working': self.event('Office',f'The first design (#{design["id"]}) is not delivered {INITIAL_DESIGN_WAIT//60} minutes after the architecture: the team review starts without it.','architecture',task_id=design['id'])
                self._open_team_review(architecture,rnd.get('delivery_run_id'))
            return
        if architecture and architecture['state']=='done': self._open_gate('The architecture is done.'); return
        if not self._initialization_quiet(): record.pop('quiet_since',None); return
        if any(self._resumable(record,t) for t in (architecture,design)): return   # its one resume comes first
        since=record.setdefault('quiet_since',time.time())
        if time.time()-since<INITIALIZATION_QUIET: return
        record.pop('quiet_since',None)
        if rnd.get('status') in ('reviewing','revising'): self._close_team_review(architecture,rnd,stopped='its revision stopped twice' if rnd['status']=='revising' else 'a reviewer could not be asked'); return
        self._open_gate('The architecture is delivered but its review cannot finish, so the team goes on with it as it stands.' if self.first_plan_progress(architecture)=='delivered'
                        else 'The architecture was not delivered ('+(f'#{architecture["id"]} stopped twice' if architecture else 'its task was cancelled')+'), so the team goes on without an agreed one.')

    def _first_plans_assigned(self,run):
        """This run of Theo's assigned a first plan and both now exist, with the gate still closed: its planning is done."""
        with self.lock:
            record=self._initialization() or {}
            plans={record.get('architecture_task_id'),record.get('design_task_id')}
            return self._gate_closed() and None not in plans and bool(plans & set(run.get('created_task_ids',[])))

    def _resumable(self,record,t):
        """A first plan parked on the board that the office has not resumed yet and may resume."""
        return bool(t) and not self.automatic_restart_held(t) and not self.blocked_twice(t) and self.first_plan_progress(t)=='stopped' and t['id'] not in record.setdefault('resumed',[]) and not recovery_exhausted(t) and not t.get('team_hold')

    def _resume_first_plan(self,record,t):
        """A first plan parked on the board for INITIALIZATION_QUIET seconds, with no manager diagnosis under way, is
        resumed by the office, once. True when it was."""
        waits=record.setdefault('stopped_since',{}); key=str((t or {}).get('id'))
        if not self._resumable(record,t) or any(r['status'] in ('queued','running') and r['kind']=='orchestration' for r in self.runs.values()):
            waits.pop(key,None); return False
        since=waits.setdefault(key,time.time())
        if time.time()-since<INITIALIZATION_QUIET: return False
        waits.pop(key,None); record['resumed'].append(t['id'])
        self.event('Office',f'#{t["id"]} stopped before it was delivered ({str(t.get("error") or "no reason recorded")[:160]}) and the team review waits for it: {t["owner"]} resumes it once.','architecture',task_id=t['id'])
        t.update(state='todo',resume_required=False,submission_hold=False,error='',restart_note=FIRST_PLAN_RESUMED,modified=now())
        self._save(); return True

    def _signoff_prompt(self,record):
        architecture=next((x for x in self.tasks if x['id']==record.get('architecture_task_id')),None)
        design=next((x for x in self.tasks if x['id']==record.get('design_task_id')),None)
        rnd=(architecture or {}).get('architecture_round') or {}
        asked=rnd.get('asked') or dict(architecture=[],design=[],risks=[])
        agreed=self.project.get('architecture') or {}
        lines=lambda items: '\n'.join(f'- {x["agent"]}: {x["text"][:400]}' for x in items)
        report=str(((architecture or {}).get('last_report') or {}).get('text') or (architecture or {}).get('solution') or '')[:600]
        parts=['INITIALIZATION SIGN-OFF. '+str(record.get('gate_reason') or '')+' '
               +(f'Architecture: {ARCHITECTURE_PATH} (#{architecture["id"]}, {architecture["state"]}'+(f', v{agreed["version"]}, read by {", ".join(agreed.get("agreed_by") or []) or "nobody"}' if agreed else '')+'). ' if architecture else 'There is no architecture task. ')
               +(f'First design: #{design["id"]} ({design["state"]}).' if design else 'There is no first design task.')]
        if asked['architecture']: parts.append('Asked of the architecture:\n'+lines(asked['architecture'])+('\nThe document did not change afterwards: these lines are OPEN.' if rnd.get('open') else '\nMara revised it: '+report))
        if asked['design'] and design: parts.append('Asked of the design:\n'+lines(asked['design'])+f'\nAda revises it in #{design["id"]} now: a task that uses the design lists #{design["id"]} in its dependencies.')
        if asked['risks']: parts.append('Risks named:\n'+lines(asked['risks']))
        said=customer_delegate.design_verdict(self.intent())
        if said and design: parts.append(customer_delegate.signoff_section(said,design['id'],decided=bool((self.project.get('delegate_runs') or {}).get('design_gate_over'))))
        board='; '.join(f"#{x['id']} {x['title'][:60]} [{x['state']}, {x['owner']}]" for x in self.tasks if x['state'] not in ('done','cancelled')) or 'none'
        parts.append('As the manager, sign off by doing three things. '
                     +(content_plan.SIGNOFF_SPEC if self.content_planned() else
                     '(1) With update_dashboard record every line that is still open as a decision or a risk, and make every acceptance criterion one QA can observe with its tools '
                     '(browser_test on the published page, browser_test(origin="file") for a page opened from disk, run_program on a published program); '
                     'what truly no tool can observe is a customer check: record it as a decision, not as a criterion of any task. ')
                     +(content_plan.SIGNOFF_BASE+content_plan.SIGNOFF_AFTER if self.content_planned() else
                     '(2) Create the first tasks from the agreed architecture and design. Each is a piece of the product with one owner: the runnable skeleton for Linus first (the entry point starts and shows the first screen or output), '
                     'then at most five more that can start now, with work for Ada and Mara in the files the ownership table gives them. Keep each small: one module or one screen, one or two files, acceptance criteria that trace to a product criterion, '
                     f'{ARCHITECTURE_PATH} and the design files it uses in input_paths, and in dependencies only the tasks whose result it consumes. '
                     '(3) End with a two-sentence note. The rest of the product becomes tasks as these complete: you are woken at each result to decide what is next. ')+
                     'As soon as every other task is done you commission the final integrated application (delivery_scope="final"); it passes QA only fully verified. Do not do the work yourself and do not involve the customer. '
                     f'Open tasks: {board}.')
        if quality_path.on(self.project): parts.append(quality_path.SIGNOFF_ADD)
        return '\n\n'.join(parts)

    def _signoff_tick(self,record):
        """Theo's sign-off after the gate opens: one audit run that creates the first tasks, started when he is free and
        started again once if it ends without a sign-off (a failure, a restart). After SIGNOFF_ATTEMPTS his ordinary
        board review takes over, so the project never waits on it."""
        so=record.get('signoff') or {}
        if so.get('status') not in ('pending','running') or self.agent_held('Theo'): return
        if so['status']=='running':
            r=self.runs.get(so.get('run_id')) or {}
            if r.get('status') in ('queued','running','parked'): return
            so['status']='pending'
        if so.get('attempts',0)>=SIGNOFF_ATTEMPTS:
            so.update(status='abandoned',finished=now()); self.project.pop('delivery_audit_signature',None)
            self.event('Office',f'Theo\'s sign-off did not complete in {SIGNOFF_ATTEMPTS} runs: his board review plans the first tasks instead.','architecture'); self._save(); return
        if time.time()-(self.project.get('audit_failure') or {}).get('at',0)<AUDIT_RETRY_DELAY: return   # its last run just failed: the same pause as a board review
        theo=self.agents['Theo']
        if theo['busy'] or theo['target'] or theo.get('visit') or any('Theo' in (m['a'],m['b']) for m in self.meetings): return
        if any(r['status'] in ('queued','running') and r['kind'] in ('audit','orchestration') for r in self.runs.values()): return
        if self.delegate_waiting('design'): return   # the customer's delegate is looking at the first design: her verdict is part of the sign-off
        so['attempts']=so.get('attempts',0)+1
        run=self._start(theo,self._signoff_prompt(record),'audit',extra={'initialization_signoff':True})
        so.update(status='running',run_id=run['id'],started=now())
        self.event('Theo','Signing off the initialization: the first tasks come from the architecture and the design.','architecture'); self._save()

    def _signed_off(self,run,text):
        """Theo's sign-off run completed: the initialization is signed, with who read the plans, what stays open and
        the first tasks."""
        record=self._initialization() or {}; so=record.get('signoff') or {}
        if so.get('run_id')!=run['id'] or so.get('status')!='running': return
        architecture=next((x for x in self.tasks if x['id']==record.get('architecture_task_id')),None)
        rnd=(architecture or {}).get('architecture_round') or {}
        agreed=self.project.get('architecture') or {}
        created=list(run.get('created_task_ids',[]))
        so.update(status='done',finished=now())
        if quality_path.on(self.project) and not (self.project.get('delivery_plan') or {}).get('roadmap'): self.event('Office',quality_path.ROADMAP_MISSING,'plan')
        record['signed']=dict(time=now(),run_id=run['id'],read_by=list(agreed.get('agreed_by') or []),architecture_version=agreed.get('version'),design_task_id=record.get('design_task_id'),
                              open_lines=len((rnd.get('asked') or {}).get('architecture',[])) if rnd.get('open') else 0,risks=len((rnd.get('asked') or {}).get('risks',[])),tasks=created,note=str(text)[:600])
        self.event('Theo','Initialization signed. '+('First tasks: '+', '.join(f'#{i} {self.task(i)["title"][:50]} ({self.task(i)["owner"]})' for i in created)+'.' if created else 'No task was created: '+str(text)[:200]),'architecture',task_ids=created)

    def _round_housekeeping(self):
        """A reviewer whose run ended without an answer reaching the round (an office restart interrupts it) is asked
        again: the round never waits for a run that no longer exists."""
        for t in self.tasks:
            rnd=t.get('architecture_round') or {}
            if rnd.get('status')!='reviewing': continue
            for name,rid in list((rnd.get('runs') or {}).items()):
                if (self.runs.get(rid) or {}).get('status') not in ('queued','running','parked'): rnd['runs'].pop(name)

    def _record_architecture(self,t,agreed_by):
        """project['architecture'] after the agreement round: the document version, who agreed it and when, and its
        diagrams. The first record takes the task version; versions only grow, also across later architecture tasks."""
        files=self._architecture_files(); digest=self._architecture_text()[1]
        previous=self.project.get('architecture') or {}
        version=max(t['version'],previous.get('version',0)+1) if previous else t['version']
        record=dict(path=ARCHITECTURE_PATH,version=version,agreed_by=list(agreed_by),agreed_at=now() if agreed_by else None,changed_at=None,
                    task_id=t['id'],diagrams=self._architecture_diagrams(files),sha256=digest,files=files)
        self.project['architecture']=record
        return record

    def architecture_edited(self,a,run):
        """A run changed the architecture document (the index or a part). The record follows the files (diagrams,
        hash, file list). While the architecture task is still open the edit is part of its phase (the round's
        revision, Riley's change requests): the agreement stands. After the task is done the edit clears the
        agreement, once (one version per changing run); Theo's next board audit then gives Mara one follow-up."""
        with self.lock:
            record=self.project.get('architecture')
            if not record: return
            files=self._architecture_files(); digest=self._architecture_text()[1]
            if digest==record.get('sha256'): return
            record.update(diagrams=self._architecture_diagrams(files),sha256=digest,files=files)
            live=self.architecture_task()
            if live and live['state']!='done':
                first=record.get('revised_run_id')!=run.get('id')
                record.update(version=max(record['version'],live['version']),revised_at=now(),revised_by=a['name'],revised_run_id=run.get('id'))
                if first:
                    self.event('Office',f'{a["name"]} revised the architecture while #{live["id"]} is still open ({live["state"]}): part of the architecture phase, so '
                               +(f'the agreement by {", ".join(record["agreed_by"])} stands' if record.get('agreed_by') else 'no agreement is cleared')+f' (v{record["version"]}).','architecture',task_id=live['id'])
                self._save(); return
            amending=self._amendment_task(a,run)
            if amending and record.get('agreed_by'):
                # An amendment the board commissioned (a task that declares the architecture as its input or output, or
                # Mara's architecture amendment task from Theo): the agreement stands, the change is recorded as an amendment.
                first=record.get('amended_run_id')!=run.get('id')
                if first:
                    record.setdefault('agreed_version',record['version'])
                    record['version']+=1
                    record.setdefault('amendments',[]).append(dict(version=record['version'],task_id=amending['id'],by=a['name'],run_id=run.get('id'),time=now()))
                record.update(amended_at=now(),amended_by=a['name'],amended_task_id=amending['id'],amended_run_id=run.get('id'))
                if first:
                    self.event('Office',f'{a["name"]} amended {ARCHITECTURE_PATH} in #{amending["id"]} (now v{record["version"]}): an amendment the board commissioned, '
                               f'so the agreement by {", ".join(record["agreed_by"])} on v{record["agreed_version"]} stands and no new round is needed.','architecture',task_id=amending['id'])
                self._save(); return
            first=record.get('changed_run_id')!=run.get('id')
            cleared=bool(record.get('agreed_by'))
            if cleared: record['previous_agreement']=dict(agreed_by=record['agreed_by'],agreed_at=record.get('agreed_at'),version=record['version'])
            if first: record['version']+=1
            if cleared: record['cleared_version']=record['version']
            record.update(agreed_by=[],agreed_at=None,changed_at=now(),changed_by=a['name'],changed_run_id=run.get('id'))
            if first:
                follow=(record.get('follow_up') or {}).get('task_id') if (record.get('follow_up') or {}).get('cleared_version')==record.get('cleared_version') else None
                self.event('Office',f'{a["name"]} changed {ARCHITECTURE_PATH} after the agreement (now v{record["version"]}); the team has not agreed this version. '
                           +(f'Mara\'s follow-up #{follow} covers it.' if follow else 'Theo\'s next board audit gives Mara one follow-up: confirm the change or re-run the agreement round.'),'architecture',task_id=run.get('task_id'))
            self._save()

    def _amendment_task(self,a,run):
        """The task of `run` when it commissions an amendment of the architecture by its owner, else None: a task run whose
        task declares an architecture file in its output_paths or input_paths, or Mara's own task from Theo about the
        architecture (its title or brief names it, or an amendment)."""
        if run.get('kind')!='task' or run.get('task_id') is None: return None
        t=next((x for x in self.tasks if x['id']==run['task_id']),None)
        if not t or t.get('owner')!=a['name'] or t.get('architecture_document'): return None
        declared=[p for p in (t.get('output_paths') or []) if isinstance(p,str)]   # not input_paths: the sign-off puts the architecture in every task's inputs
        if any(is_architecture_file(p.strip('/').removeprefix('./')) for p in declared): return t
        about=(str(t.get('title',''))+' '+str(t.get('context',''))).lower()
        if a['name']=='Mara' and t.get('created_by')=='Theo' and ('architecture' in about or 'amend' in about): return t
        return None

    def _restore_commissioned_amendment(self):
        """A room saved before amendments kept the agreement: an agreement cleared by an edit from a commissioned
        amendment task (see _amendment_task) is restored and the edit recorded as an amendment. True when restored."""
        record=(self.project or {}).get('architecture') or {}
        previous=record.get('previous_agreement') or {}
        if record.get('agreed_by') or not previous.get('agreed_by') or record.get('cleared_version') is None: return False
        changer=self.runs.get(record.get('changed_run_id')) or {}
        amending=self._amendment_task(self.agents.get(changer.get('agent')) or {'name':changer.get('agent')},changer) if changer else None
        if not amending: return False
        record.update(agreed_by=list(previous['agreed_by']),agreed_at=previous.get('agreed_at'),agreed_version=previous.get('version'),changed_at=None,
                      amended_at=record.get('changed_at'),amended_by=record.get('changed_by'),amended_task_id=amending['id'],amended_run_id=changer.get('id'))
        record.setdefault('amendments',[]).append(dict(version=record['version'],task_id=amending['id'],by=record.get('changed_by'),run_id=changer.get('id'),time=record.get('changed_at')))
        record.pop('cleared_version',None)
        self.event('Office',f'The change to {ARCHITECTURE_PATH} in #{amending["id"]} was an amendment the board commissioned: the agreement by {", ".join(previous["agreed_by"])} stands (v{record["version"]}).','architecture',task_id=amending['id'])
        self._save(); return True

    def _architecture_follow_up(self):
        """Board audit (0160): an agreement cleared by a change after the architecture task was done is raised ONCE, as
        one follow-up task for Mara, never by messaging every teammate. Returns the task created, or None."""
        record=(self.project or {}).get('architecture') or {}
        cleared=record.get('cleared_version')
        if cleared is None or record.get('agreed_by') or (record.get('follow_up') or {}).get('cleared_version')==cleared: return None
        if self._restore_commissioned_amendment(): return None
        previous=record.get('previous_agreement') or {}
        files=[p for p in record.get('files') or [ARCHITECTURE_PATH] if (self.workspace/p).is_file()]
        agreed=', '.join(previous.get('agreed_by') or []) or 'the team'
        context=(f'The architecture changed after the team agreed it: {agreed} agreed v{previous.get("version")} ({previous.get("agreed_at")}); it is now v{record["version"]}, '
                 f'last changed by {record.get("changed_by","a teammate")} at {record.get("changed_at")}. Files: {", ".join(files) or ARCHITECTURE_PATH}.\n'
                 'Decide once, as the architect. If the change keeps every module, interface and ownership the team agreed, confirm it: say what changed, file by file, '
                 'and why no new agreement round is needed. Otherwise create_task(title="Architecture", owner="Mara", architecture=true, acceptance_criteria=[the product acceptance criteria], '
                 'context="what changed and why") to open a new architecture task: its agreement round asks Linus, Ada and Riley again. Do not message every teammate to re-answer.')
        t=self.create_task('Architecture changed after agreement: confirm or re-run the round',owner='Mara',context=context,state='todo',deliverable_type='document',audience='internal',
                           acceptance_criteria=['Names what changed since the agreed version, file by file',
                                                'Either confirms that no agreed module, interface or ownership changed, or creates the new architecture task (architecture=true) whose agreement round asks the team again'],
                           input_paths=files)
        t['architecture_follow_up']=dict(version=record['version'],cleared_version=cleared)
        record['follow_up']=dict(task_id=t['id'],cleared_version=cleared,time=now())
        self.event('Office',f'Board audit: {ARCHITECTURE_PATH} changed after the team agreed it (v{previous.get("version")} → v{record["version"]}). '
                   f'One follow-up for Mara, #{t["id"]}: confirm the change or re-run the agreement round.','architecture',task_id=t['id'])
        self._save(); return t

    def _migrate_architecture_record(self):
        """Saved architecture records before 0160 (load migration): the record takes the document's parts (files, diagrams,
        hash). An agreement cleared while the architecture task was still open is restored, since such edits are part of
        the phase; one cleared after the task was done and never raised to Theo is raised once by the next board audit."""
        record=(self.project or {}).get('architecture')
        if not record: return
        files=self._architecture_files()
        if files: record.update(files=files,diagrams=self._architecture_diagrams(files),sha256=self._architecture_text()[1])
        previous=record.get('previous_agreement') or {}
        audited=record.pop('change_audited',None)
        if record.get('agreed_by') or not previous.get('agreed_by'): return
        task=next((x for x in self.tasks if x['id']==record.get('task_id')),None)
        if task and task['state'] not in ('done','cancelled') and self.architecture_task() is task:
            record.update(agreed_by=list(previous['agreed_by']),agreed_at=previous.get('agreed_at'),changed_at=None,
                          agreement_restored=dict(time=now(),cleared_versions=f'v{previous.get("version")}–v{record["version"]}'))
            self.event('Office',f'The agreement by {", ".join(previous["agreed_by"])} on the architecture (#{task["id"]}) is restored: its later edits (up to v{record["version"]}) '
                       f'were made while #{task["id"]} was still open, as part of the architecture phase.','architecture',task_id=task['id'])
        elif audited!=record.get('version'): record['cleared_version']=record['version']

    def _architecture_verified(self,t):
        """A verified architecture is another input to Theo's delivery dashboard,
        not a second automatic planning loop.
        """
        self.event('Office',f'Architecture #{t["id"]} verified; Theo incorporates its findings into the delivery plan.','architecture',task_id=t['id'])

    def plan_from_architecture(self):
        """Compatibility for older callers: all planning now uses the delivery review."""
        return self.audit_board()

    def _consult(self,a,paths):
        """The agent is looking at the architecture or a design: the UI walks them to the wall (agent.consulting)."""
        found=[(consulting_kind(p),p) for p in paths]; found=[x for x in found if x[0]]
        if not found: return
        kind,path=next((x for x in found if x[0]=='architecture'),found[0])
        a['consulting']=dict(kind=kind,path=path,until=(datetime.now(timezone.utc)+timedelta(seconds=CONSULTING_SECONDS)).isoformat(timespec='milliseconds'))

    def architecture_state(self):
        """state.architecture: the architecture document and its agreement, or None before the document exists.
        Diagrams come from the live files (the index, then its parts under docs/architecture/), re-extracted only
        when one of them is added, removed, or changes modification time or size."""
        if not self.project: return None
        self._restore_commissioned_amendment()   # once, for a room saved before amendments kept the agreement
        record=self.project.get('architecture') or {}
        diagrams=None; files=[]
        try:
            files=self._architecture_files()
            key=(str(self.workspace),)+tuple((rel,st.st_mtime_ns,st.st_size) for rel in files for st in [(self.workspace/rel).stat()])
        except (ValueError,OSError): files=[]
        if files:
            cached=self._view_cache.get('architecture')
            if not cached or cached[0]!=key:
                cached=(key,self._architecture_diagrams(files)); self._view_cache['architecture']=cached
            diagrams=cached[1]
        if not record and diagrams is None: return None
        tid=record.get('task_id',self.project.get('architecture_task_id'))
        task=next((x for x in self.tasks if x['id']==tid),None)
        state=dict(path=ARCHITECTURE_PATH,version=record.get('version',task['version'] if task else 0),agreed_by=list(record.get('agreed_by',[])),
                   agreed_at=record.get('agreed_at'),changed_at=record.get('changed_at'),task_id=tid,files=list(files or record.get('files',[])),
                   agreed_version=record.get('agreed_version'),amendments=copy.deepcopy(record.get('amendments',[])))
        state['diagrams']=copy.deepcopy(diagrams if diagrams is not None else record.get('diagrams',[]))
        # The office's verdict on each diagram (0290), from its last check: ok True or False with mermaid's error, or ok None
        # (error 'diagram check unavailable: …' when the last check could not judge it, null when none did).
        for d in state['diagrams']:
            verdict=self._diagram_verdict(dict(file=ARCHITECTURE_PATH,index=0,title=d.get('title'),mermaid=d.get('mermaid',''),start=1))
            d.update(ok=verdict['ok'],error=verdict['error'] if verdict['ok'] is not None else ('diagram check unavailable: '+verdict['unavailable'] if verdict.get('unavailable') else None))
        return state

    # ---- Every diagram must render (0290) -----------------------------------------------------------
    def diagram_fences(self,paths):
        """[{file, index, title, mermaid, start}] for the mermaid fences of these project Markdown files, in the order given,
        numbered (and untitled ones named) across them as the architecture's diagrams are. `start` is the file line where
        the diagram's source begins. A path that is not a project file is skipped."""
        fences=[]
        for rel in paths:
            try: p=self.path(rel)
            except ValueError: continue
            if not p.is_file(): continue
            for d in mermaid_fences(p.read_bytes().decode('utf-8',errors='replace'),start=len(fences)):
                fences.append(dict(file=rel,index=len(fences)+1,title=d['title'],mermaid=d['mermaid'],start=d['line']))
        return fences

    def _diagram_verdict(self,fence):
        """One diagram as the office last judged it: {file, index, title, start, ok, error, line} with ok True or False;
        ok None with `unavailable` (the reason) when the last check could not judge it, or `unchecked` when none did."""
        view=dict(file=fence['file'],index=fence['index'],title=fence['title'],start=fence['start'],ok=None,error=None,line=None)
        key=diagram_key(fence['mermaid'])
        known,missing=self.diagram_verdicts.get(key)
        if known:
            view.update(ok=known['ok'],error=known['error'])
            if known['ok'] is False: view['line']=fence['start']+(known['at'] or 1)-1
        elif missing: view['unavailable']=missing
        else: view['unchecked']=True
        return view

    def diagram_results(self,paths):
        """What the office knows about the diagrams of these files, without checking anything (safe under the lock)."""
        return [self._diagram_verdict(f) for f in self.diagram_fences(paths)]

    def check_diagrams(self,paths):
        """Whether each mermaid diagram of these Markdown files renders (0290): [{file, index, title, start, ok, error, line}],
        `line` being the file line mermaid names in its error. Every diagram whose source the office has not judged yet is
        drawn by the office's own pipeline (check-diagrams.mjs: static/markdown.js and the vendored mermaid, as the wall
        draws it), all of them in one Chrome launch; a source judged before is not checked again, so a file whose
        diagrams did not change costs nothing. A diagram the check could not judge has ok=None and `unavailable` with the
        reason, never ok=True. It waits for Chrome: never call it while holding the office lock."""
        if self.lock._is_owned(): raise RuntimeError('check_diagrams waits for Chrome: call it without holding the office lock.')
        fences=self.diagram_fences(paths); todo={}
        for f in fences:
            key=diagram_key(f['mermaid'])
            if key not in todo and not self.diagram_verdicts.known(key): todo[key]=f
        if todo:
            try: judged=run_diagram_check([{k:f[k] for k in ('file','index','title','mermaid','start')} for f in todo.values()])
            except DiagramCheckUnavailable as exc: judged=[dict(unavailable=str(exc))]*len(todo)
            for key,r in zip(todo,judged):
                if r.get('unavailable') or r.get('ok') not in (True,False):
                    self.diagram_verdicts.not_judged(key,r.get('unavailable') or 'the checker gave no verdict'); continue
                at=(int(r['line'])-int(r['start'])+1) if r['ok'] is False and isinstance(r.get('line'),int) and isinstance(r.get('start'),int) else None
                self.diagram_verdicts.judged(key,dict(ok=r['ok'],error=None if r['ok'] else str(r.get('error') or 'The diagram could not be drawn.'),at=at,time=now()))
        return [self._diagram_verdict(f) for f in fences]

    @staticmethod
    def diagram_failure(r):
        """'diagram 2 “Key flows” (docs/architecture.md line 31): Parse error on line 8: … unexpected ',' (expected …)' for
        one diagram that does not render: mermaid's error on one line, its caret line dropped and its list of expected
        tokens shortened to the first four, after what it got."""
        error=re.sub(r'-+\^',' ',str(r.get('error') or 'The diagram could not be drawn.'))
        def expected(m):
            tokens=re.findall(r"'[^']*'",m.group(1))
            return f'unexpected {m.group(2)} (expected '+', '.join(tokens[:4])+(' …' if len(tokens)>4 else '')+')'
        error=' '.join(re.sub(r"Expecting ((?:'[^']*'(?:,\s*)?)+),\s*got ('[^']*')",expected,error).split())
        if len(error)>400: error=error[:399]+'…'
        return f'diagram {r["index"]} “{r["title"]}” ({r["file"]} line {r["line"]}): {error}'

    @staticmethod
    def _unjudged(results):
        """'diagram check unavailable: <reason> (diagrams 3, 4)' for the diagrams the office could not judge, grouped by reason."""
        reasons={}
        for r in results:
            if r['ok'] is None: reasons.setdefault(r.get('unavailable') or 'not checked yet',[]).append(str(r['index']))
        return '; '.join(f'diagram check unavailable: {why} (diagram{"s" if len(n)>1 else ""} {", ".join(n)})' for why,n in reasons.items())

    def diagram_note(self,results,architecture=False):
        """The line a write result ends with (0290): "Diagrams: 3 of 4 render; diagram 2 “Key flows” (docs/architecture.md
        line 31): Parse error on line 8: …", what waits for them, and the diagrams the office could not judge."""
        if not results: return 'Diagrams: the architecture has none yet; draw each one as a fenced ```mermaid block.' if architecture else ''
        failing=[r for r in results if r['ok'] is False]
        parts=[f'Diagrams: {sum(r["ok"] is True for r in results)} of {len(results)} render'+(' in the architecture' if architecture else '')]
        parts+=[self.diagram_failure(r) for r in failing]
        unjudged=self._unjudged(results)
        if unjudged: parts.append(unjudged)
        text='; '.join(parts)+'.'
        if failing: text+=(' The agreement round and Riley\'s review wait until every diagram renders' if architecture else ' A document or design passes review only when every diagram in it renders')+': fix each one now with edit_file.'
        if unjudged: text+=' Look at those with render_file: the office could not judge them, so they do not count as rendering.'
        return text

    def diagram_write_note(self,path):
        """After a write_file or edit_file (0290, from _run, outside the lock): the check of the written file's diagrams, or
        of the whole architecture when the file is one of its files, as the note to append to the write result; '' when the
        file is not Markdown with a mermaid fence. A check that cannot run is reported as unavailable, never as a pass."""
        try: rel=self.path(path).relative_to(self.workspace).as_posix()
        except ValueError: return ''
        try:
            if is_architecture_file(rel): return self.diagram_note(self.check_diagrams(self._architecture_files()),architecture=True)
            if not rel.lower().endswith(MARKDOWN_SUFFIXES) or not self.diagram_fences([rel]): return ''
            return self.diagram_note(self.check_diagrams([rel]))
        except Exception as exc:   # the write itself succeeded: say the check could not run, never fail the write
            return f'Diagrams: diagram check unavailable: {type(exc).__name__}: {exc}.'

    def task_diagram_files(self,t):
        """The Markdown files a review of this task judges the diagrams of (0290): the architecture's files for the
        architecture task, and for it and every document or design the Markdown files its runs wrote that still exist."""
        files=list(self._architecture_files()) if t.get('architecture_document') else []
        if t.get('architecture_document') or t.get('deliverable_type') in ('document','design'):
            for e in t.get('evidence',[]):
                rel=str(e.get('path') or '')
                if e.get('kind')!='file' or not rel.lower().endswith(MARKDOWN_SUFFIXES) or rel in files: continue
                try:
                    if self.path(rel).is_file(): files.append(rel)
                except ValueError: continue
        return files

    def _prepare_review_diagrams(self,run):
        """Before finish_review (0290, from _run, outside the lock): check the reviewed task's diagrams, so the verdict's
        gate reads their results."""
        with self.lock:
            t=next((x for x in self.tasks if x['id']==run.get('task_id')),None)
            files=self.task_diagram_files(t) if t else []
        if files: self.check_diagrams(files)

    def _diagram_gate(self,a,run,turns_left=True):
        """The end of the owner's run on the architecture task (0290; delivery, the round's revision, Riley's change requests),
        when the model ends a turn without a tool call: every diagram of the architecture is checked (outside the lock).
        While one does not render, the run is not accepted: the DIAGRAM CHECK message naming each failing diagram and its
        error is returned for one more turn, DIAGRAM_CHECK_TURNS times per run; then the run stops (RuntimeError with
        DIAGRAM_STOP), so the agreement round never starts on a broken diagram and the team's technical recovery takes it
        over. None when every diagram renders or the check could not judge them (recorded on the run, said in the room)."""
        if run.get('kind')!='task' or not run.get('task_id'): return None
        with self.lock:
            t=next((x for x in self.tasks if x['id']==run['task_id']),None)
            if not t or not t.get('architecture_document') or t['owner']!=a['name']: return None
            files=self._architecture_files()
        if not files: return None   # no document: _architecture_delivered says so
        results=self.check_diagrams(files)
        failing=[r for r in results if r['ok'] is False]
        with self.lock:
            self._guard(a,run)
            run['diagram_check']=dict(time=now(),diagrams=len(results),failing=[self.diagram_failure(r) for r in failing],unavailable=self._unjudged(results))
            if run['diagram_check']['unavailable'] and not failing:
                self.event('Office',f'{a["name"]}\'s architecture (#{t["id"]}): {run["diagram_check"]["unavailable"]}. They do not count as rendering; the reviewers are asked to look at each one.','architecture',task_id=t['id'],run_id=run['id'])
            if not failing: self._save(); return None
            asked=run.get('diagram_check_turns',0)
            if asked<DIAGRAM_CHECK_TURNS and turns_left:
                run['diagram_check_turns']=asked+1
                message=DIAGRAM_CHECK.format(failures='; '.join(run['diagram_check']['failing']))
                run['trace'].append(dict(kind='diagram_check',time=now(),text=message,failing=list(run['diagram_check']['failing']),turn=asked+1))
                self._save(); return message
        raise RuntimeError(f'{DIAGRAM_STOP} (the run was told {asked} time{"" if asked==1 else "s"}): '+'; '.join(run['diagram_check']['failing'])
                           +'. The agreement round and the document review wait until every diagram renders.')

    def _diagram_status(self,files):
        """One sentence on the architecture's diagrams for the agreement round's reviewers (0290), from the office's results."""
        results=self.diagram_results(files)
        if not results: return 'It has no diagrams yet: say so if your work needs one.'
        failing=[r for r in results if r['ok'] is False]
        if failing: return 'These diagrams do not render: '+'; '.join(self.diagram_failure(r) for r in failing)+'. Say so in your answer.'
        if any(r['ok'] is None for r in results):
            return f'The office could not check every diagram ({self._unjudged(results)}): render each one with render_file and say which do not draw.'
        return f'The office checked its {len(results)} diagram{"s" if len(results)>1 else ""}: each renders.'

    def design_state(self):
        """state.designs: Ada's tasks, the approved design snapshots and her work outside tasks, each with every
        picture, page and document that work created or changed, wherever it lives (designs.wall_designs)."""
        if not self.project: return []
        return wall_designs(self.workspace,self.tasks,self.runs,self._view_cache.setdefault('designs',{}),self.project.get('design_status',{}))

    # The design lifecycle (0310): Ada and Theo retire an obsolete design with a reason; the customer's change request
    # rejects a design; the customer restores any of them. Records in project['design_status'] (designs.py reads them).
    def _design_record(self,key,status,reason,by,**extra):
        self.project.setdefault('design_status',{})[key]=dict(status=status,reason=str(reason),at=now(),by=by,**extra)

    def _design_rejected(self,t,feedback):
        """The customer requested changes on one of Ada's tasks: its design is rejected until her revision writes again."""
        if t.get('owner')!='Ada' and t.get('deliverable_type')!='design': return
        self._design_record(f'task:{t["id"]}','rejected',feedback,'You')

    def retire_design(self,actor,task_id=0,path='',reason=''):
        """retire_design: every design of a task on the wall (`task_id`), or one print (`path`), leaves the wall with the
        actor's reason, listed under Previous designs where the customer can restore it. Ada and Theo only."""
        with self.lock:
            if actor not in DESIGN_STEWARDS: raise ValueError('Ada and Theo retire designs; tell Theo which design is obsolete and why.')
            reason=' '.join(str(reason or '').split())
            if len(reason.split())<3: raise ValueError('Give the reason in a sentence: the customer reads it under Previous designs.')
            tid=str(task_id or '').strip().lstrip('#'); path=str(path or '').strip().removeprefix('./')
            if bool(tid and tid!='0')==bool(path): raise ValueError('Name one design: task_id for every design of that task, or path for one print.')
            designs=self.design_state(); current=on_wall(designs)
            on=lambda d:f'#{d["task_id"]} “{d["title"]}”' if d['task_id'] is not None else d['title']
            if path:
                target=next((d for d in current if any(f['path']==path for f in d['files'])),None)
                if not target: raise ValueError(f'{path} is not a print on the wall. Prints on the wall: '+('; '.join(on(d)+': '+', '.join(f['path'] for f in d['files']) for d in current) or 'none')+'.')
                self._design_record('path:'+path,'retired',reason,actor)
                self.event(actor,f'Retired {path} from the design {on(target)}: {reason}','design',task_id=target['task_id'])
                self._save()
                return f'Retired {path} from {on(target)}: it leaves the wall and is listed under Previous designs with your reason; the customer can restore it.'
            try: tid=int(tid)
            except ValueError: raise ValueError(f'task_id is a task number, not {task_id!r}.')
            targets=[d for d in current if d['task_id']==tid]
            if not targets:
                off=[d for d in designs if d['task_id']==tid]
                if off: raise ValueError(f'#{tid} is already off the wall: {off[0]["status"]} ({off[0]["status_reason"]}).')
                raise ValueError(f'#{tid} has no design on the wall. Designs on the wall: '+(', '.join(on(d) for d in current) or 'none')+'.')
            for d in targets: self._design_record(d['id'],'retired',reason,actor)
            prints=sum(len(d['files']) for d in targets)
            self.event(actor,f'Retired the design {on(targets[0])}: {reason}','design',task_id=tid)
            self._save()
            return (f'Retired {on(targets[0])} ({prints} print{"s" if prints!=1 else ""}{", its approved version included" if any(d["approved"] for d in targets) and len(targets)>1 else ""}): '
                    'it leaves the wall and is listed under Previous designs with your reason; the customer can restore it.')

    def restore_design(self,task_id=None,path='',design=''):
        """The customer puts a design back on the wall: one entry of state.designs (`design`, its id), every design of a
        task (`task_id`), or one retired print (`path`). A superseded design takes back the files a newer design took
        (one file, one design) until a design writes them again; its retired prints come back with it."""
        with self.lock:
            designs=self.design_state(); records=self.project.get('design_status',{})
            retired_file=lambda p:(records.get('path:'+p) or {}).get('status')=='retired'
            if path:
                path=str(path).strip()
                owner=next((d for d in designs if any(f['path']==path and f['status']=='retired' for f in d['previous_files'])),None)
                if not owner or not retired_file(path): raise ValueError(f'{path} is not a retired print.')
                self._design_record('path:'+path,'current','Restored by the customer','You')
                self.event('You',f'Restored {path} to the design “{owner["title"]}”.','design',task_id=owner['task_id'])
                self._save(); return dict(restored=[owner['id']],path=path)
            if design: targets=[d for d in designs if d['id']==str(design)]
            elif task_id not in (None,''):
                try: tid=int(str(task_id).lstrip('#'))
                except ValueError: raise ValueError(f'task_id is a task number, not {task_id!r}.')
                targets=[d for d in designs if d['task_id']==tid]
            else: raise ValueError('Name the design to restore: design, task_id or path.')
            if not targets: raise ValueError('There is no such design in this room.')
            targets=[d for d in targets if d['status']!='current' or any(f['status']=='retired' for f in d['previous_files'])]
            if not targets: raise ValueError('That design is already on the wall.')
            for d in targets:
                if d['status']!='current': self._design_record(d['id'],'current','Restored by the customer','You',**({'reclaim':True} if d['status']=='superseded' else {}))
                for f in d['previous_files']:
                    if f['status']=='retired' and retired_file(f['path']): self._design_record('path:'+f['path'],'current','Restored by the customer','You')
            self.event('You',f'Restored the design “{targets[0]["title"]}”: it is back on the wall.','design',task_id=targets[0]['task_id'])
            self._save()
            return dict(restored=[d['id'] for d in targets])

    def update_design(self,data):
        """POST /api/design {task_id | design | path, action: "restore"}."""
        if data.get('action')!='restore': raise ValueError('The customer restores designs: action "restore".')
        return self.restore_design(task_id=data.get('task_id'),path=data.get('path',''),design=data.get('design',''))

    def design_review_note(self):
        """The designs on the wall and how to retire obsolete ones (Theo's board audit, a customer's design review)."""
        return review_note(self.design_state())

    def handoff_approved_design(self,t):
        """Turn accepted customer design into concrete implementation, once per revision."""
        if t['state']!='done' or t.get('audience')!='customer' or t.get('deliverable_type') not in ('document','design') or t['owner']!='Ada': return
        if t.get('handoff_version')==t['version']: return
        if not t.get('preview') or not self.path(t['preview']).is_file(): raise ValueError('The design preview must be restored before accepting it.')
        instructions=('The customer accepted design task #'+str(t['id'])+': '+t['title']+'. Implement the accepted visual direction in the actual application, not only in the design presentation. Read the approved artifact '+str(t.get('preview',''))+' and its saved files. Preserve working behavior. Resolve relevant source-supported findings with the architect; do not mistake missing test coverage for a proven bug. Validate the actual application, publish its preview, and send it through QA. Do not ask the customer to repeat their approval. Approved design summary: '+t.get('solution',''))
        candidates=[x for x in self.tasks if x['id']!=t['id'] and x.get('deliverable_type','application')=='application' and x['owner']=='Linus' and x['state']=='review' and not x.get('peer_review') and not x.get('escalation_for')]
        target=next((x for x in candidates if x['id']==t.get('implementation_task')),None)
        if not target and len(candidates)==1: target=candidates[0]
        if target:
            hold=target.get('team_hold','')
            self.request_changes(target['id'],instructions+'\nInternal findings to reconcile: '+hold,author='Theo')
            target.pop('team_hold',None)
        else:
            target=self.create_task('Implement accepted design: '+t['title'],owner='Linus',context=instructions,state='todo',dependencies=[t['id']],deliverable_type='application',audience='customer')
        self.attach_design_contract(t,target)
        t.update(handoff_version=t['version'],implementation_task=target['id'])
        self.event('Theo',f'Design #{t["id"]} accepted. Linus will implement it in task #{target["id"]}; QA follows implementation.','task')
        self._save()

    def attach_design_contract(self,design,target):
        """Preserve the approved visual reference separately from editable deliverables."""
        if not design.get('preview'): raise ValueError('Accepted design needs a preview reference.')
        entry=self.path(design['preview'])
        folder=self.workspace/'approved-designs'/f"{design['id']}-v{design['version']}-{uuid.uuid4().hex[:8]}"
        staging=self.workspace/('.design-'+uuid.uuid4().hex)
        rel=entry.relative_to(self.workspace)
        try:
            staging.mkdir()
            # The whole working tree at its original layout: the reference runs as its own
            # site, so relative and root-absolute paths resolve exactly as they did live.
            self._copy_site(staging)
            # Validate the staged entry before publishing an immutable reference.
            (staging/rel).read_bytes()
            folder.parent.mkdir(exist_ok=True);staging.rename(folder)
        finally:
            if staging.exists():shutil.rmtree(staging)
        reference=folder/rel
        target['design_contract']=dict(task_id=design['id'],version=design['version'],approved_at=now(),
            preview=str(reference.relative_to(self.workspace)),sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
            requirements=design.get('solution','') or design.get('review',{}).get('summary',''))

    def _attach_design_references(self):
        """Once the initialization's first design is done, every open application task whose input_paths name files under
        design/ gets a light design_reference: the design task, those files and their digests (no snapshot). QA is told
        which files the implementation is compared with; a pass that claims a comparison must have looked at one of
        them (require_design_comparison). Tasks without a design input get none. Caller holds the lock."""
        design_id=(self._initialization() or {}).get('design_task_id')
        design=next((x for x in self.tasks if x['id']==design_id),None) if design_id is not None else None
        if not design or design['state']!='done': return
        for t in self.tasks:
            if t.get('design_reference') or t.get('design_contract') or t['state'] in ('done','cancelled'): continue
            if t.get('deliverable_type','application')!='application': continue
            files=[]
            for p in t.get('input_paths') or []:
                rel=str(p).strip().removeprefix('./')
                if not rel.startswith('design/'): continue
                try: path=self.path(rel)
                except ValueError: continue
                if path.is_file(): files.append(rel)
            if not files: continue
            t['design_reference']=dict(task_id=design['id'],version=design['version'],files=files,
                                       sha256={rel:hashlib.sha256(self.path(rel).read_bytes()).hexdigest() for rel in files},attached_at=now(),
                                       use='The implementation follows these design files; QA renders or reads one of them before stating a design_comparison.')

    def require_design_comparison(self,task,run,comparison):
        if not task.get('design_contract'):
            # A task built from the first design (design_reference): a comparison is optional, but one that is stated
            # must come from looking at the design, not from memory of it.
            reference=task.get('design_reference') or {}
            if not reference.get('files') or not str(comparison or '').strip(): return
            looked={str((e.get('arguments') or {}).get('path') or '').strip().removeprefix('./') for e in run.get('trace',[])
                    if e.get('kind')=='tool_call' and e.get('name') in ('read_file','render_file') and isinstance(e.get('arguments'),dict)}
            looked|={str(p) for p in run.get('read_paths') or []}
            if not looked & set(reference['files']):
                raise ValueError('You described a design comparison without looking at the design. This task is built from '+', '.join(reference['files'])
                                 +f' (design #{reference.get("task_id")}): render_file one of them at the viewport you tested, compare, then pass; or leave design_comparison empty.')
            return
        reference=self.path(task['design_contract']['preview'])
        if hashlib.sha256(reference.read_bytes()).hexdigest()!=task['design_contract']['sha256']: raise ValueError('Approved design reference changed; comparison is invalid.')
        checks=run.get('browser_checks',[])
        for target in ('implementation','approved_design'):
            if not any(c.get('target')==target and c.get('screenshot') and c.get('passed') for c in checks):
                raise ValueError('Capture and inspect both implementation and approved_design with browser_test before passing design fidelity.')
        if not isinstance(comparison,str) or len(comparison.strip())<80:
            raise ValueError('Describe the visual comparison: layout, shapes, colors, typography, effects and any deviations from the approved design.')

    def delivered_visuals(self,t):
        """The visuals a design task delivered (0160): every SVG, PNG, JPEG or WebP file it wrote that is still in the
        project, in the order first written."""
        visuals=[]
        for e in t.get('evidence',[]):
            p=str(e.get('path') or '')
            if e.get('kind')!='file' or not p.lower().endswith(VISUAL_SUFFIXES) or p in visuals: continue
            try:
                if self.path(p).is_file(): visuals.append(p)
            except ValueError: continue
        return visuals

    def _design_from_application(self,t,when):
        """Ada's visual work saved as an application is reviewed as a design (0160), at load (`when='load'`) and when
        its review is about to start. Said in the room; the previous type is kept on the task."""
        if t.get('item') or not looks_like_design(t): return False
        why='its presentation is under design/' if str(t.get('preview') or '').startswith('design/') else 'it changed only visuals, notes and asset data'
        t.update(deliverable_type='design',deliverable_type_migrated=dict(previous='application',when=when,time=now()))
        self.event('Office',f'#{t["id"]} {t["title"]} is Ada\'s visual work ({why}): QA reviews it as a design, looking at every visual, instead of an application to play.','review',task_id=t['id'])
        return True

    def preview_url(self,path):
        """Runnable URL for a project-relative entry; snapshots run as their own site."""
        return self.preview_sites.url(self.workspace,path)

    def preview_site_map(self):
        """Site prefix -> origin for the UI: '' is the live workspace; every saved
        snapshot a task or delivery can show gets its own origin."""
        if not self.project: return {}
        public=self.preview_sites.public
        sites={'':public(self.preview_sites.origin(self.workspace,touch=False))}
        paths=[t.get('preview') for t in self.tasks]+[(t.get('presentation') or {}).get('preview') for t in self.tasks]
        paths+=[(t.get('design_contract') or {}).get('preview') for t in self.tasks]+[d.get('preview') for d in self.project.get('deliveries',[])]+[(self.project.get('checkpoint') or {}).get('preview')]
        paths+=[p for t in self.tasks for p in t.get('input_paths',[]) if isinstance(p,str)]
        for path in filter(None,paths):
            # One malformed stored path must not blank the whole office: that task's
            # preview link fails on its own (the UI raises when it has no site).
            try: root,_=site_for(self.workspace,path)
            except ValueError: continue
            if root!=self.workspace: sites[root.relative_to(self.workspace).as_posix()]=public(self.preview_sites.origin(root,touch=False))
        return sites

    def file_index(self,limit=2000):
        """Files for the code workspace: working files and the customer dossier; no snapshots,
        dependency folders or hidden files. Capped so a huge tree cannot stall the office."""
        files=[]
        for rel,p in iter_working_files(self.workspace,skip=SNAPSHOT_DIRS,prune=DEPENDENCY_DIRS):
            st=p.stat();files.append(dict(path=rel,bytes=st.st_size,modified=st.st_mtime))
            if len(files)>=limit: return dict(files=files,truncated=True)
        return dict(files=files,truncated=False)

    def working_files(self,run,limit):
        """(path, text) of the text files `run` read or changed, most recently touched first, as they are on disk now and
        within `limit` characters in all. A continuation puts them back in front of the agent: without them it reads the
        same files again as soon as its own reads leave the conversation, and those reads fill it again."""
        paths=[]
        for record in reversed(run.get('trace',[])):
            path=(record.get('arguments') or {}).get('path') if record.get('kind')=='tool_call' and record.get('name') in ('read_file','edit_file','write_file') else None
            if isinstance(path,str) and path not in paths: paths.append(path)
        files=[];used=0
        for path in paths:
            room=min(WORKING_FILE_CAP,limit-used)
            if room<1000: break
            try:
                p=self.path(path);rel=p.relative_to(self.workspace)
                if not p.is_file() or rel.parts[0] in RESERVED_DIRS or p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.gif','.pdf','.docx','.zip'): continue
                text=p.read_text()
            except (OSError,ValueError,UnicodeDecodeError): continue
            if len(text)>room: text=text[:room]+f'\n[cut: {len(text)-room:,} more characters of {len(text):,}; read the rest with read_file line ranges]'
            files.append((rel.as_posix(),text));used+=len(text)
        return files

    def freeze_checkpoint(self,t,run,frozen=None):
        """After QA passed `t` in `run`: when `t` carries the product's page, save that build as the room's checkpoint.

        The checkpoint is the product as last verified: a frozen copy on its own address, which the Prototype screen opens
        by default and which stays as it is when the working files move on or break. It is not an acceptance and not a
        delivery. The product's page is that of the task named as the integration (now or earlier), or the page of the
        previous checkpoint. Nothing is frozen while another task's run is writing a file this review read: the tree is
        then not what QA saw, and the previous checkpoint stays. Never raises: a pass is a pass."""
        try:
            if (t.get('deliverable_type','application')!='application' or t.get('escalation_for') or t.get('peer_review') or t.get('feedback_for') is not None
                    or not t.get('preview') or test_runner_only(t)): return None
            plan=self.project.get('delivery_plan') or {}; current=self.project.get('checkpoint') or {}
            integration=next((x for x in self.tasks if x['id']==plan.get('integration_task_id')),None)
            if not (plan.get('integration_task_id')==t['id'] or t.get('was_integration') or t['preview']==current.get('entry') or (integration and integration.get('preview')==t['preview'])): return None
            since=str(run.get('created') or ''); bound=set(run.get('source_files') or {})
            writers=[self.task(r['task_id']) for r in self.runs.values() if r.get('status')=='running' and r.get('kind')=='task' and r.get('task_id') not in (None,t['id'])]
            moving=sorted({working_path(e.get('path')) for w in writers for e in w.get('evidence',[]) if e.get('kind')=='file' and e.get('path') and str(e.get('time') or '')>=since}&bound)
            if moving:
                self.event('Office',f'#{t["id"]} passed QA, but its build is not frozen as the checkpoint: {", ".join(moving[:3])} is being changed by another task right now. The previous checkpoint stays.','info',task_id=t['id'])
                return None
            review=t.get('review') or {}
            if review.get('verdict')!='pass': return None
            build=frozen or (self.snapshot_build(t,expected=review['source_files']) if 'source_files' in review else self.snapshot_build(t))
            gaps=[' '.join(str(g).split()) for g in (review.get('coverage_gaps') or [])]
            if current.get('id'): self.project.setdefault('checkpoints_replaced',[]).append(current['id'])   # removed from disk when the room is next loaded, never under an open page
            self.project['checkpoint']=dict(id=build['id'],task_id=t['id'],task_title=t['title'],version=t['version'],saved_at=build['saved_at'],entry=t['preview'],preview=build['preview'],
                                            unverified=[g[:200] for g in gaps[:12]],unverified_count=len(gaps),review_run=run.get('id'))
            self.event('Office',f'A playable build is ready in the Prototype screen: #{t["id"]} “{t["title"]}” as QA just tested it, frozen. It is a checkpoint, not a delivery'
                       +(f'; {len(gaps)} point(s) are not verified yet.' if gaps else '.'),'checkpoint',task_id=t['id'])
            return self.project['checkpoint']
        except Exception as exc:
            self.event('Office',f'The build of #{t["id"]} could not be frozen as the checkpoint ({str(exc)[:160]}); the previous one stays.','info',task_id=t['id'])
            return None

    def drop_replaced_checkpoints(self):
        """Remove from disk the checkpoints that a newer one replaced, unless a delivery or a presentation is that build."""
        if not self.project or not self.project.get('checkpoints_replaced'): return
        kept={(self.project.get('checkpoint') or {}).get('id')}|{d.get('id') for d in self.project.get('deliveries',[])}|{(t.get('presentation') or {}).get('id') for t in self.tasks}
        kept.update(d.get('id') for d in self.project.get('recovered_internal_builds',[]))
        for key in self.project.pop('checkpoints_replaced'):
            folder=self.workspace/'accepted-builds'/str(key)
            if key not in kept and re.fullmatch(r'[\w.-]+',str(key)) and folder.is_dir(): shutil.rmtree(folder,ignore_errors=True)

    def _copy_site(self,staging):
        """Copy the working tree into staging; return its file hashes (computed from the bytes copied)."""
        files={}
        for rel,p in iter_working_files(self.workspace):
            data=p.read_bytes();target=staging/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);shutil.copystat(p,target)
            files[rel]=hashlib.sha256(data).hexdigest()
        return files

    def snapshot_build(self,t,expected=None,expected_digest=None):
        if not t.get('preview') and not t.get('program'): raise ValueError('Nothing runnable is published for this result: no preview and no program.')
        if t.get('preview'):
            entry=self.path(t['preview'])
            if entry.relative_to(self.workspace).parts[0] in RESERVED_DIRS: raise ValueError('Publish the working application, not a saved reference or delivery.')
            if not entry.is_file(): raise ValueError('The application preview is missing; restore it before accepting this build.')
        key=f"{t['id']}-v{t['version']}-{uuid.uuid4().hex[:8]}"
        destination=self.workspace/'accepted-builds'/key
        staging=self.workspace/('.delivery-'+uuid.uuid4().hex)
        try:
            staging.mkdir()
            files=self._copy_site(staging)
            if expected_digest is not None and programs.identity(files)!=expected_digest:
                raise ValueError('The working tree changed while the checked build was being copied.')
            if expected is not None and any(files.get(path)!=digest for path,digest in expected.items()):
                raise ValueError('The copied files differ from the build that QA exercised.')
            destination.parent.mkdir(exist_ok=True)
            staging.rename(destination)
        finally:
            if staging.exists(): shutil.rmtree(staging)
        delivery=dict(id=key,task_id=t['id'],version=t['version'],title=self.project['title'],task_title=t['title'],delivery_scope=t.get('delivery_scope','task'),
                      saved_at=now(),
                      files=files,**({'preview':f"accepted-builds/{key}/{t['preview']}"} if t.get('preview') else {}),
                      **({'program':dict(t['program']),'site':f'accepted-builds/{key}'} if t.get('program') else {}))
        return delivery

    def start_terminal(self,mode='expert',task_id=None,args='',cols=100,rows=28):
        if mode not in ('expert','solution'):raise ValueError('Choose Expert terminal or a published solution.')
        if not isinstance(args,str):raise ValueError('Program arguments must be text.')
        if mode=='solution' and (type(task_id) is not int or task_id<1):raise ValueError('Choose a published task to run.')
        with self.lock:
            if not self.project:raise ValueError('Create or open a project first.')
            pid=self.project['id'];workspace=self.workspace;command=''
            if mode=='solution':
                task=self.task(task_id)
                if not task.get('program'):raise ValueError('This result has no published program command.')
                command=launch_command(workspace,copy.deepcopy(task['program']),str(args))
        return self.terminals.create(pid,workspace,cols,rows,command)

    def run_customer_program(self,task_id,args='',stdin='',source=''):
        """The customer tries a published program: the live result, or a saved build (presentation
        or delivery id). The run happens in a sandboxed copy; nothing in the project changes."""
        with self.lock:
            t=self.task(task_id)
            if t.get('checked_build') or (t.get('presentation') or {}).get('checked'):
                self.checked_manifest(t)
                source=source or t['presentation']['id']
            if source:
                saved=next((d for d in [t.get('presentation') or {}]+self.project.get('deliveries',[]) if d.get('id')==source and d.get('task_id')==t['id']),None)
                if not saved or not saved.get('program'): raise ValueError('That saved build has no program to run.')
                program,site,dossier=copy.deepcopy(saved['program']),self.workspace/saved['site'],self.workspace/'dossier'
            else:
                if not t.get('program'): raise ValueError('No program is published for this result yet.')
                program,site,dossier=copy.deepcopy(t['program']),self.workspace,None
            if len(str(stdin))>200_000: raise ValueError('Input is limited to 200 KB.')
            try: argv=shlex.split(str(args or ''))
            except ValueError as exc: raise ValueError(f'Check the arguments: {exc}.')
        report=programs.run(site,program,argv,str(stdin or ''),scratch=self.workspace/'.runs',dossier=dossier,network_enabled=self.project.get('program_network_enabled',False),protected_ports=self.protected_office_ports())
        if report.get('error'):
            # The customer is told plainly; the team sees the technical cause in the project events.
            with self.lock: self.event('Office',f'Customer run of #{task_id} could not complete: {report["error"]} {report.get("stderr","")[:300]}'.strip(),'error'); self._save()
        return report

    def final_delivery_blockers(self,t):
        if t.get('delivery_scope')!='final':return []
        blockers=[]
        if not t.get('preview') and not t.get('program'):blockers.append('No runnable integrated application is published.')
        if not t.get('acceptance_criteria'):blockers.append('No product acceptance criteria are recorded.')
        criteria=(self.project.get('delivery_plan') or {}).get('acceptance_criteria') or []
        if criteria and not set(criteria).issubset(set(t.get('acceptance_criteria') or [])):
            blockers.append('Final acceptance omits product criteria from the delivery dashboard.')
        try:argv=shlex.split(str((t.get('program') or {}).get('command','')))
        except ValueError:argv=[]
        mock_proof=any('reply with exactly: pong' in arg.lower() for arg in argv) and 'mock' in str((t.get('program') or {}).get('instructions','')).lower()
        probe=any(re.search(r'(^|/)probes?(/|\.)',arg) for arg in argv[:4])
        if not t.get('preview') and (test_runner_only(t) or '--mock' in argv or mock_proof or probe):
            blockers.append('The published entry is a test, probe or mock demonstration, not a customer solution.')

        pending=[x for x in self.tasks if x['id']!=t['id'] and x['state'] not in ('done','cancelled') and x.get('escalation_for')!=t['id']]
        if pending:blockers.append('Open project work: '+', '.join('#'+str(x['id']) for x in pending[:20])+'.')
        if (t.get('review') or {}).get('coverage_gaps'):blockers.append('QA still records unresolved verification gaps.')
        return blockers

    def require_final_delivery_ready(self,t):
        blockers=self.final_delivery_blockers(t)
        if blockers:raise ValueError('The final solution is not ready: '+' '.join(blockers))

    def checked_manifest(self,t):
        """Validate the saved bytes the customer actually sees, independently of later live edits."""
        shown=t.get('presentation') or {}
        key=str(shown.get('id') or '')
        if not shown.get('checked') or not re.fullmatch(r'\d+-v\d+-[a-f0-9]{8}',key):
            raise ValueError('The measured copy is missing. Request a new check.')
        root=self.workspace/'accepted-builds'/key
        try: files=working_manifest(root) if root.is_dir() and not root.is_symlink() else None
        except OSError: files=None
        if files is None or files!=shown.get('files'):
            raise ValueError('The measured copy has changed or is unavailable. Request a new check.')
        return files

    def prepare_presentation(self,tid):
        with self.lock:
            self.refresh_review_sources()
            t=self.task(tid)
            self.require_final_delivery_ready(t)
            if t['state']!='review' or not self.review_ready(t): raise ValueError('The team is still checking this result. Reopen it when review is complete.')
            presentation=t.get('presentation')
            if t.get('checked_build') or (presentation or {}).get('checked'):
                self.checked_manifest(t)
                return dict(presentation,preview_url=self.preview_url(presentation['preview'])) if presentation.get('preview') else presentation
            current=self.source_manifest()
            if not presentation or presentation['version']!=t['version'] or presentation['files']!=current:
                presentation=self.snapshot_build(t);t['presentation']=presentation;self._save()
            # A fresh snapshot is a new site the UI has not seen in state yet; hand it its
            # runnable URL directly (never stored: preview ports change on restart).
            return dict(presentation,preview_url=self.preview_url(presentation['preview'])) if presentation.get('preview') else presentation

    def accept_delivery(self,t,recovered=False):
        """Keep acceptance, an immutable delivery, and obsolete follow-ups consistent."""
        if t.get('deliverable_type','application')!='application' or not (t.get('preview') or t.get('program')) or t.get('escalation_for') or t.get('peer_review'): return
        if recovered and not _can_recover_delivery(t): return
        if not recovered:self.require_final_delivery_ready(t)
        deliveries=self.project.setdefault('deliveries',[])
        delivery=next((d for d in deliveries if d['task_id']==t['id'] and d['version']==t['version']),None)
        if not delivery:
            presentation=t.get('presentation')
            delivery=dict(presentation) if presentation else self.snapshot_build(t)
            bound=(t.get('review') or {}).get('source_files')
            if not recovered and (bound is None or not bound_unchanged(bound,delivery['files'])):
                raise ValueError('Files changed while saving this build. The team must review the updated result before acceptance.')
            delivery.update(version=t['version'],accepted_at=t.get('modified',now()) if recovered else now(),recovered=recovered)
            deliveries.append(delivery)
        t.update(accepted_by='customer',delivery_id=delivery['id'])
        t.pop('team_hold',None)
        if not recovered and delivery.get('delivery_scope')=='final': self.project['celebration']=dict(delivery_id=delivery['id'],task_id=t['id'],title=t['title'],at=now())
        obsolete={t['id']}
        # Legacy design handoffs created a second implementation of the SAME app.
        # Only retire older held revisions of that entry point, never unrelated work.
        if t.get('design_contract'):
            for older in self.tasks:
                if older['id']<t['id'] and older['state']=='review' and older['owner']==t['owner'] and older.get('deliverable_type','application')=='application' and older.get('preview')==t['preview'] and (older.get('team_hold') or (older.get('review') or {}).get('status')=='blocked') and not older.get('escalation_for'):
                    older['superseded_by']=t['id'];obsolete.add(older['id'])
        for other in self.tasks:
            if other['id']!=t['id'] and other['state'] not in ('done','cancelled') and (other['id'] in obsolete or other.get('escalation_for') in obsolete):
                record=dict(reason=f"Closed after customer acceptance of delivery #{t['id']}; prior review history is retained.",actor='Office',time=now())
                other.update(state='cancelled',cancellation=record,modified=now(),version=other['version']+1)
                other.setdefault('cancellation_history',[]).append(record);other.pop('team_hold',None)
                for run in self.runs.values():
                    if run.get('task_id')==other['id'] and run['status'] in ('queued','running'): run['cancel']=True
        self.project['delivery_id']=delivery['id']
        return delivery

    def select_delivery(self):
        active={t.get('delivery_id') for t in self.tasks if t['state']=='done' and t.get('accepted_by')=='customer'}
        latest=next((d for d in reversed(self.project.get('deliveries',[])) if d['id'] in active),None)
        self.project['delivery_id']=latest['id'] if latest else None

    def close_escalations(self,t,reason):
        for e in self.tasks:
            if e.get('escalation_for')==t['id'] and e['state'] not in ('done','cancelled'):
                record=dict(reason=reason,actor='Office',time=now())
                e.update(state='cancelled',version=e['version']+1,cancellation=record,modified=now())
                e.setdefault('cancellation_history',[]).append(record)
                for run in self.runs.values():
                    if run.get('task_id')==e['id'] and run['status'] in ('running','queued'): run['cancel']=True

    def invalidate_task_authority(self,t,reason):
        t['version']+=1
        for key in ('presentation','team_hold','accepted_by','delivery_id','technical_decision','qa_guidance','resume_required','review_source_retries','submission_hold'):
            if key=='team_hold' and recovery_exhausted(t): continue
            t.pop(key,None)
        for run in self.runs.values():
            if run.get('task_id')==t['id'] and run['status'] in ('running','queued'): run['cancel']=True
        self.close_escalations(t,reason)
        self.select_delivery()

    def source_manifest(self):
        """Hashes of the working files: what QA verdicts, presentations and deliveries are bound to."""
        return working_manifest(self.workspace)

    def task_source_paths(self,t):
        """The files work on `t` is bound to (0320), in this order: what its runs wrote (evidence of kind file, and
        `produced_artifacts` when recorded), its input paths (a folder stands for its working files), its published page
        and program files, what its dependencies' runs wrote and published, then every working file all of these load
        (`workfiles.references`: the files they name, transitively, wherever they are in the tree). Not the whole
        workspace: a teammate's file that none of these names is not part of it."""
        paths=[]
        def add(p):
            rel=working_path(p)
            if rel and rel not in paths: paths.append(rel)
        for e in t.get('evidence',[]):
            if e.get('kind')=='file' and e.get('path'): add(e['path'])
        for p in t.get('produced_artifacts') or []: add(p)
        for p in t.get('input_paths') or []:
            rel=working_path(p)
            if rel and (self.workspace/rel).is_dir():
                for n,(sub,_) in enumerate(iter_working_files(self.workspace/rel)):
                    if n>=200: break
                    add(f'{rel}/{sub}')
            else: add(p)
        if t.get('preview'): add(t['preview'])
        program=t.get('program') or {}
        for command in (program.get('command'),program.get('build_command')):
            try: words=shlex.split(str(command or ''))
            except ValueError: words=str(command or '').split()
            for i,w in enumerate(words):
                for c in [w]+([w.replace('.','/')+'.py',w.replace('.','/')+'/__main__.py'] if i and words[i-1]=='-m' else []):
                    if working_file(self.workspace,c): add(c)
        for d in t.get('dependencies',[]):
            dep=next((x for x in self.tasks if x['id']==d),None)
            if not dep: continue
            for e in dep.get('evidence',[]):
                if e.get('kind')=='file' and e.get('path'): add(e['path'])
            if dep.get('preview'): add(dep['preview'])
        cache=self.__dict__.setdefault('_reference_cache',{})
        for p in references(self.workspace,[p for p in paths if p.lower().endswith(REFERENCE_SUFFIXES)],cache=cache): add(p)
        return paths

    def review_sources(self,t,manifest=None,read=()):
        """The files a QA verdict on `t`, Theo's diagnosis of it and a recovery discussion about it are bound to, with their
        digests (0320): `task_source_paths(t)` plus the files in `read` (what the review run read or rendered, or the files
        an earlier binding held, so a bound file that changes or disappears is noticed), each that is a working file.
        Mara's architecture document is bound to the architecture's files only (0200): implementation that starts at the
        agreement does not restart its review. `manifest` gives the digests when the caller has them; otherwise each file
        is hashed alone."""
        if t.get('architecture_document'):
            manifest=self.source_manifest() if manifest is None else manifest
            return {rel:digest for rel,digest in manifest.items() if is_architecture_file(rel)}
        bound={}
        for rel in dict.fromkeys(self.task_source_paths(t)+[str(p) for p in read]):
            digest=manifest.get(rel) if manifest is not None else working_digest(self.workspace,rel)
            if digest: bound[rel]=digest
        return bound

    def _bind_read(self,run,rel):
        """A file a review run reads or renders joins what its verdict is bound to, with its digest at that moment (0320)."""
        if run.get('kind')!='review' or run.get('source_files') is None or not run.get('task_id'): return
        reads=run.setdefault('read_paths',[])
        if rel not in reads: reads.append(rel)
        if rel not in run['source_files'] and not self.task(run['task_id']).get('architecture_document'):
            digest=working_digest(self.workspace,rel)
            if digest: run['source_files'][rel]=digest

    def review_exercised(self,t,run):
        """The review `run` exercised the application `t` and its latest check passes: the evidence a pass needs (a browser
        check with an interaction and an assertion and no page error, or a program check with an expected output or
        screen). Whatever else stayed unverified, the deliverable is not one that "could not be tested"."""
        if t.get('deliverable_type','application')!='application': return False
        if t.get('program'):
            checks=[c for c in run.get('program_checks',[]) if c.get('program_identity')==programs.identity(t['program'])]
            return bool(checks) and bool(checks[-1].get('passed')) and bool(checks[-1].get('expected_output') or programs.has_review_screen_evidence(checks[-1].get('terminal')))
        checks=[c for c in run.get('browser_checks',[]) if c.get('target','implementation')=='implementation']
        if not t.get('preview') or not checks or not checks[-1].get('passed') or checks[-1].get('errors'): return False
        steps=checks[-1].get('steps') or []
        return any(x.get('action') in INTERACTIONS and not x.get('passive') for x in steps) and any(x.get('action') in CHECKS for x in steps)

    def sync_final_criteria(self,previous=None):
        """The final solution answers for every product criterion on the dashboard. When Theo adds or rewords criteria
        there, the open final task follows (its own extra criteria are kept): a final whose list had drifted from the
        dashboard could never pass or be shown to the customer. `previous` is the dashboard's list before an edit."""
        criteria=[str(c) for c in (self.project.get('delivery_plan') or {}).get('acceptance_criteria') or []]
        if not criteria: return
        for t in self.tasks:
            if t.get('delivery_scope')!='final' or t['state'] in ('done','cancelled'): continue
            known=t.get('product_criteria') or previous or []
            merged=criteria+[c for c in t.get('acceptance_criteria') or [] if c not in known and c not in criteria]
            if merged!=t.get('acceptance_criteria'):
                t['acceptance_criteria']=merged; t['modified']=now()
                if t['state']=='review' and (t.get('review') or {}).get('status') in ('running','complete'):
                    self.invalidate_task_authority(t,'Product criteria changed')
                    t.pop('checked_build',None)
                    t.update(review={'status':'pending'},error='')
            t['product_criteria']=list(criteria)

    def verification_debt(self,limit=40):
        """What QA accepted on the increments without verifying it (their coverage gaps), newest last: the review of the
        final solution closes each one, by testing it or by naming it as a limit for the customer."""
        debt=[f'#{t["id"]} {t["title"][:40]}: {str(gap)[:180]}' for t in self.tasks
              if t['state']=='done' and t.get('deliverable_type','application')=='application' and t.get('delivery_scope','task')!='final'
              for gap in (t.get('review') or {}).get('coverage_gaps') or []]
        return debt[-limit:]

    def final_build(self,t,read=()):
        """Credit follows both the published entry and every working file a contributing reviewer inspected."""
        previous=(t.get('final_verification') or {}).get('read_paths') or []
        files=self.review_sources(t,read=[*previous,*read])
        entry=dict(preview=t.get('preview') or '',program=t.get('program') or {},files=files)
        return hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()

    def final_verified(self,t,build=None):
        """{criterion number: record} of the acceptance criteria of the final `t` that earlier reviews verified on its
        current build (`final_verification`: each record keeps the criterion, the observation line, the run and the time).
        Empty when the build changed since; a criterion reworded since is no longer verified."""
        record=t.get('final_verification') or {}
        if not record or record.get('build')!=(build or self.final_build(t)): return {}
        criteria=[str(c) for c in t.get('acceptance_criteria') or []]
        return {criteria.index(e['criterion'])+1:e for e in record.get('verified') or [] if e.get('criterion') in criteria}

    @staticmethod
    def verified_criteria(lines,wanted):
        """({criterion number: line}, rejected lines) for a final review's `verified` lines. A line names its criterion by
        number ("3: pressing P froze the ship…"); without any number, exactly one line per criterion maps in order. A line
        too short to say what was seen, repeating another, or saying that part of the criterion stayed unverified verifies
        nothing and is returned as rejected."""
        numbered=[(re.match(r'\s*(?:criterion\s*)?#?(\d{1,3})\s*[:.)\]–—-]\s*\S',x,re.I),x) for x in lines]
        pairs=[(int(m.group(1)),x) for m,x in numbered if m and 1<=int(m.group(1))<=wanted]
        if not any(m for m,_ in numbered) and len(lines)==wanted: pairs=list(enumerate(lines,1))
        # A line that says part of its criterion stayed unverified does not verify the criterion: a final once passed on
        # "3: … collected the starting orb; combat remains unverified", and the manager had to take it back from the customer.
        hedged=re.compile(r'\b(unverified|untested|unobserved|not\s+(?:yet\s+|been\s+|independently\s+|fully\s+)*(?:verified|tested|observed|exercised|established|covered|reached|demonstrated)|remains?\s+(?:to\s+be|open|incomplete)|could\s+not\s+(?:be\s+)?(?:verif|test|observ|exercis|reach))',re.I)
        mapped,rejected,seen={},[],set()
        for n,x in pairs:
            if len(x)<25 or x.lower() in seen or hedged.search(x): rejected.append(x); continue
            seen.add(x.lower()); mapped[n]=x
        return mapped,rejected

    def record_final_verification(self,t,run,verdict):
        """Keep what a review of the final `t` verified (FINAL_PARTIAL_REVIEWS): the record follows one build and starts
        again when the build changes; it counts the partial reviews in a row on that build."""
        record=t.get('final_verification') or {}
        if record.get('build')!=self.final_build(t):
            record=dict(since=now(),verified=[],partial_reviews=0,read_paths=record.get('read_paths') or [])
        record['read_paths']=sorted(set(record.get('read_paths') or []) | set(run.get('source_files') or {}))
        record['build']=verdict.get('build')
        known={e['criterion']:e for e in record['verified']}
        for e in verdict.get('criteria_verified') or []:
            known[e['criterion']]=dict(number=e['number'],criterion=e['criterion'],line=e['line'],run_id=run['id'],time=now())
        record.update(verified=list(known.values()),partial_reviews=record.get('partial_reviews',0)+1 if verdict['verdict']=='partial' else 0)
        t['final_verification']=record

    def final_review_note(self,t):
        """The REVIEW request's account of the accumulated final review: what earlier reviews of this unchanged build
        verified (not to be repeated) and, in order, what is still to verify."""
        criteria=[str(c) for c in t.get('acceptance_criteria') or []]
        done=self.final_verified(t)
        note=' Number each verified line with its criterion ("3: what you did and saw"); what you verify is kept for the next review of this unchanged build.'
        if not done: return note
        todo=[n for n in range(1,len(criteria)+1) if n not in done]
        return (f' EARLIER REVIEWS OF THIS UNCHANGED BUILD VERIFIED criteria {", ".join(str(n) for n in sorted(done))}: do not repeat them. '
                +('STILL TO VERIFY, in order: '+' | '.join(f'{n}: {criteria[n-1][:200]}' for n in todo)+'.' if todo else 'Every criterion is verified: confirm the journey still works and pass.')+note)

    def review_interrupted(self,t,run):
        """The bound files of the review `run` of `t` that changed under it; [] when the review still stands. A file `t`
        did not produce that another task's run has written since this review began is that teammate's work in progress:
        it has its own task and its own review, so this review follows it (the binding takes its new content) instead of
        starting again. Without this a review of Mara's contract was thrown away three times and escalated because Ada
        was still editing the design the contract mentions. `t`'s own products stay strictly bound."""
        bound=run['source_files']; current=self.review_sources(t,read=bound)
        if current==bound: return []
        own={working_path(e['path']) for e in t.get('evidence',[]) if e.get('kind')=='file' and e.get('path')}
        own|={working_path(p) for p in (t.get('produced_artifacts') or [])+([t['preview']] if t.get('preview') else [])}
        since=str(run.get('created') or '')
        def teammate_wrote(rel):
            return any(e.get('kind')=='file' and working_path(e.get('path'))==rel and str(e.get('time') or '')>=since
                       for other in self.tasks if other['id']!=t['id'] for e in other.get('evidence',[]))
        changed=[]
        for rel in sorted(set(bound)|set(current)):
            if bound.get(rel)==current.get(rel): continue
            if rel not in own and t.get('delivery_scope','task')!='final' and teammate_wrote(rel):   # the final solution is what the customer receives: nothing under its review may move
                if rel in current: bound[rel]=current[rel]
                else: bound.pop(rel,None)
            else: changed.append(rel)
        return changed

    def _diagnosis_unchanged(self,t,recovery):
        """Theo's diagnosis is bound to the files of the task it diagnoses (0320); the kickoff's to every working file."""
        bound=recovery.get('source_files')
        if t is None: return bound==self.source_manifest()
        return bound is not None and bound==self.review_sources(t,read=bound)

    def refresh_review_sources(self):
        # A final presented from a checked build is bound to its frozen copy, not to the working files (content_plan.py).
        candidates=[t for t in self.tasks if t['state']=='review' and (t.get('review') or {}).get('status')=='complete' and 'source_files' in t['review'] and not t.get('checked_build')]
        if not candidates:return
        current=self.source_manifest()
        for t in candidates:
            if t['review']['source_files']!=self.review_sources(t,current,read=t['review']['source_files']):
                self.invalidate_task_authority(t,'Files changed after QA')
                t.update(review={'status':'pending'},error='')
                self.event('Riley',f'Files changed after review of #{t["id"]}; checking the updated result.','review')
                self._save()

    def retry_changed_review(self,t):
        retries=t.get('review_source_retries',0)+1
        self.invalidate_task_authority(t,'Sources changed during QA')
        t.update(review_source_retries=retries,error='',review={'status':'pending'})
        if retries>2:
            t['review']={'status':'blocked','summary':'Files kept changing during review; the team must coordinate a stable build.'}
            self.escalate_review(t,'Coordinate a stable application revision before restarting QA; two source-change retries were exhausted.')
        self.event('Riley',f'Sources changed during QA of #{t["id"]}; '+('fresh review queued.' if retries<=2 else 'architect coordination queued.'),'review')

    @contextmanager
    def task_transaction(self):
        # A design handoff can update several tasks. Publish one durable state or none.
        outer=not getattr(self,'_transition_depth',0)
        if outer:
            tasks=list(self.tasks); saved=copy.deepcopy(self.tasks);project=copy.deepcopy(self.project)
            events=copy.deepcopy(self.events);cancels={k:r.get('cancel',False) for k,r in self.runs.items()}
        self._transition_depth=getattr(self,'_transition_depth',0)+1
        try:
            yield
            if outer:self._save(force=True)
        except Exception:
            if outer:
                for original,previous in zip(tasks,saved): original.clear();original.update(previous)
                self.tasks[:]=tasks;self.project.clear();self.project.update(project);self.events[:]=events
                for k,value in cancels.items():self.runs[k]['cancel']=value
            raise
        finally:
            self._transition_depth-=1

    def update_task(self,tid,data):
        with self.lock:
            self.refresh_review_sources()
            with self.task_transaction():return self._update_task(tid,data)

    def _update_task(self,tid,data,actor='You'):
        with self.lock:
            t=self.task(tid)
            if 'state' in data and data['state'] not in COLUMNS: raise ValueError('Unknown task state.')
            if 'owner' in data and data['owner'] not in self.team(): raise ValueError(customer_delegate.NOT_ON_TEAM if data['owner'] in self.agents else 'Unknown owner.')
            if data.get('audience',t.get('audience','customer')) not in ('internal','customer'): raise ValueError('Invalid audience.')
            if data.get('deliverable_type',t.get('deliverable_type','application')) not in DELIVERABLE_TYPES: raise ValueError('Invalid deliverable type: choose application, design or document.')
            if ('owner' in data or 'deliverable_type' in data) and data.get('owner',t['owner'])=='Theo' and data.get('deliverable_type',t.get('deliverable_type','application'))=='application': raise ValueError('Theo coordinates work; assign application implementation to a specialist.')
            for field,label in (('acceptance_criteria','Acceptance criteria'),('input_paths','Input paths')):
                if field in data: data[field]=self._task_strings(data[field],label,paths=field=='input_paths')
            if 'deliverable_type' in data and any(r.get('task_id')==t['id'] and r['status'] in ('running','queued') for r in self.runs.values()): raise ValueError('Wait for the current run before changing QA scope.')
            if 'output_paths' in data:data['output_paths']=self.validate_output_paths(data['output_paths'],data.get('dependencies',t['dependencies']),t['id'])
            deps=data.get('dependencies',t['dependencies'])
            plans={(self._initialization() or {}).get(k) for k in ('architecture_task_id','design_task_id')}-{None}
            if self._gate_closed() and t['id'] in plans and any(int(d) in plans for d in deps):
                raise ValueError('The architecture and the first design are written at the same time and reviewed together: neither waits for the other.')
            deps=[int(d) for d in deps]
            def reaches(start,target,seen=None):
                seen=set() if seen is None else seen
                if start==target:return True
                if start in seen:return False
                seen.add(start)
                return any(reaches(d,target,seen) for d in self.task(start)['dependencies'])
            if any(reaches(d,t['id']) for d in deps): raise ValueError('Dependencies cannot form a cycle.')
            for d in deps: self.task(d)
            state=data.get('state',t['state'])
            if actor!='You' and state in ('todo','review') and self.customer_stopped(t):
                raise ValueError('The customer has paused this assignment. Only the customer can release it.')
            reason=str(data.get('cancellation_reason','')).strip()
            if state=='cancelled' and t['state']!='cancelled' and not reason: raise ValueError('Explain why this task is being cancelled.')
            changed=state!=t['state']
            if changed and state=='todo' and t['state']=='backlog' and actor!='You' and self.needs_narrowing(t): raise ValueError(self.narrow_required(t))
            exhausted=recovery_exhausted(t)
            if exhausted: t['verification_recovery'].setdefault('plan',recovery_plan(t))
            customer_restart=exhausted and actor=='You' and data.get('state')=='todo'
            if exhausted and actor!='You' and changed and state not in ('backlog','cancelled'):
                raise ValueError('Three automatic recovery attempts exhausted; Theo must revise the repair plan and resume through manage_task. Plan edits and cancellation remain available.')
            content_changed=any(k in data and data[k]!=t.get(k,[] if k in ('acceptance_criteria','input_paths') else None) for k in ('title','owner','context','problem','solution','review_instructions','dependencies','deliverable_type','audience','acceptance_criteria','input_paths','output_paths'))
            if state=='ongoing' and changed: raise ValueError('Move work to To do; the assigned agent starts it.')
            if state=='done' and changed:
                if t['state']!='review' or not self.review_ready(t): raise ValueError('The team must finish its review before this result can be accepted.')
                self.require_final_delivery_ready(t)
                if content_changed: raise ValueError('Save changed requirements and let the team review them before accepting.')
            if state=='done' and not changed and content_changed: raise ValueError('Reopen accepted work before changing its requirements.')
            if state=='ongoing' and content_changed: raise ValueError('Postpone the running task before changing its requirements.')
            if state=='done' and changed and (t.get('checked_build') or t.get('presentation') or data.get('presentation_id')):
                presentation=t.get('presentation') or {}
                current=self.checked_manifest(t) if t.get('checked_build') or presentation.get('checked') else self.source_manifest()
                bound=(t.get('review') or {}).get('source_files')
                if (data.get('presentation_id',presentation.get('id'))!=presentation.get('id') or presentation.get('version')!=t['version']
                        or (presentation.get('files')!=current if bound is None else not (bound_unchanged(bound,presentation.get('files') or {}) and bound_unchanged(bound,current)))):
                    raise ValueError('The team updated this result while you were viewing it. Reopen the latest result before accepting.')

            if t['state']=='ongoing' and state in ('review','done'): raise ValueError('Stop the run before manually reviewing it.')
            if t['state']=='ongoing' and any(k in data and data[k]!=t.get(k,[] if k in ('acceptance_criteria','input_paths') else None) for k in ('title','owner','context','problem','dependencies','acceptance_criteria','input_paths','output_paths')):
                raise ValueError('Postpone the running task before changing its brief or owner.')
            if reason and state=='cancelled' and (t['state']!='cancelled' or reason!=(t.get('cancellation') or {}).get('reason')):
                record=dict(reason=reason,actor=actor,time=now())
                t['cancellation']=record;t.setdefault('cancellation_history',[]).append(record)
                self.event(actor,f'Cancelled #{tid}: {reason}','task')
            for k in ('title','owner','people','context','problem','solution','review_instructions','deliverable_type','audience','acceptance_criteria','input_paths','output_paths'):
                if k in data: t[k]=data[k]
            t['dependencies']=deps
            if changed or content_changed or customer_restart or (actor=='You' and data.get('state')=='todo' and self.customer_stopped(t)):
                if customer_restart: t['recovery_epoch']=t.get('recovery_epoch',0)+1
                presentation=t.get('presentation') if state=='done' else None
                self.invalidate_task_authority(t,'Task state or requirements changed')
                if presentation:t['presentation']=presentation
                if not changed and state=='review': t['review']={'status':'pending'}
                if changed and t['state']=='done': t['recovery_epoch']=t.get('recovery_epoch',0)+1
                t['state']=state
                if state=='todo':
                    t.update(error='',review=None)
                    if actor=='You': t.pop('blocked_reports',None)
                    if t.get('revisions') and t['revisions'][-1]['status'] in ('failed','stopped'): self.revision_stage(t,'queued','You','Revision resumed.')
                if state=='review': t['review']={'status':'pending'}
                if state=='done':
                    self.accept_delivery(t)
                    t['accepted_by']='customer'
                    self.revision_stage(t,'approved','You','Approved by human.')
                    self.handoff_approved_design(t)
                if state in ('backlog','cancelled'):
                    if t.get('review'):t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
                    t['review']=None
                    self.revision_stage(t,'stopped','You',f'Task moved to {state}.')
                if actor=='You' and changed and state=='backlog': t['customer_parked']=now()
                elif state in ('todo','review','done','cancelled'): t.pop('customer_parked',None)
                if state in ('todo','review','done','cancelled'):
                    t.pop('effort_hold',None)
                    t.pop('effort_dispatch',None)
                self.event(actor,f'Moved #{tid} to {state}','task')
            if recovery_exhausted(t) and state not in ('done','cancelled'):
                t['team_hold']='Three automatic verification recovery attempts exhausted. Work is saved; Theo must revise the repair plan and resume the task with manage_task.'
                if state=='review': t['review']={'status':'blocked','verdict':'blocked','summary':t['team_hold']}
            self.select_delivery()
            t['modified']=now(); self._save()
            return t

    def path(self,relative):
        if not isinstance(relative,str) or not relative.strip(): raise ValueError('path is a relative project path, for example src/game.js.')
        if relative!=relative.strip() or any(part!=part.strip() for part in relative.split('/')): raise ValueError('The path has a space at an end: '+repr(relative)+'. Spell it without.')
        raw=Path(relative)
        if raw.is_absolute() or any(p.startswith('.') for p in raw.parts): raise ValueError('Use a relative, non-hidden project path.')
        p=(self.workspace/raw).resolve()
        if not p.is_relative_to(self.workspace.resolve()): raise ValueError('Path must stay inside this project.')
        if any(part.startswith('.') for part in p.relative_to(self.workspace).parts): raise ValueError('Hidden project files are reserved.')
        spelled=self.spelled(raw.parts)
        if spelled: raise ValueError(f'{relative} is spelled {spelled} in this project: use that spelling (file names are exact; two spellings of one file would be one file on some machines and two on others).')
        return p

    def spelled(self,parts):
        """The project's own spelling of a path whose parts differ from existing entries by case alone, or '' when every part is exact or new."""
        here=self.workspace; actual=[]
        for part in parts:
            try: names=os.listdir(here) if here.is_dir() else []   # the listing, not exists(): on this machine's file system a variant exists as the file itself
            except OSError: names=[]
            if part in names or not names: actual.append(part); here=here/part; continue
            same=[n for n in names if n.lower()==part.lower()]
            if not same: return ''
            actual.append(same[0]); here=here/same[0]
        return '/'.join(actual) if actual!=list(parts) else ''

    def relativize(self,text):
        """A tool result with the host's absolute paths said as project paths."""
        for root in {str(self.workspace.resolve()),str(self.workspace)}: text=text.replace(root+'/','')
        return text

    def media_path(self,path):
        """A file a tool attached to the run's next turn: a project file, or a picture render_file
        captured under the office-owned .qa/renders/ (hidden, so office.path refuses it)."""
        parts=Path(path).parts
        if len(parts)==3 and parts[:2]==('.qa','renders') and re.fullmatch(r'[0-9a-f]{40}[.]png',parts[2]): return self.workspace/'.qa'/'renders'/parts[2]
        return self.path(path)

    def builder_frames(self,run):
        """One turn with the requested frame and, when available, the previous requested one on this run."""
        pending=run.get('pending_browser_frame')
        if not pending or run.get('kind') not in ('task',customer_delegate.RUN_KIND): return []   # builders ask for a frame; the customer's delegate always sees her own visit
        shots=[(i,r['screenshot']) for i,r in enumerate(run.get('browser_checks',[]))
               if r.get('inspect_frame') and r.get('screenshot')]
        if not shots or shots[-1][1]!=pending: return []
        folder=self.workspace/'.qa'
        if folder.is_symlink(): return []
        out=[]
        for i,name in shots[-2:]:
            if name!=f'{run["id"]}-{i}.png' or Path(name).name!=name: continue
            path=folder/name
            if path.is_file() and not path.is_symlink(): out.append((i,str(path)))
        if not out or Path(out[-1][1]).name!=pending: return []
        if run.get('kind')==customer_delegate.RUN_KIND: return [self.captioned_frame(run,i,p) for i,p in out]   # her frames carry their provenance
        return [p for _,p in out]

    def captioned_frame(self,run,index,path):
        """The delegate's frame with its provenance drawn on it: which visit of this look, after which actions, what it opened on. Without it she
        described the tester's shots as her own openings for five rounds (Aurora art 3, 22 December). Falls back to the frame itself."""
        try:
            from PIL import Image, ImageDraw
            checks=run.get('browser_checks') or []; check=checks[index] if index<len(checks) else {}
            steps=' · '.join(f"{s.get('action')}{(' '+str(s.get('key'))) if s.get('key') else ''}" for s in (check.get('steps') or [])[:6])
            opened=str(check.get('first_screen') or '').strip()
            line1=f'YOUR VISIT {index+1} OF THIS LOOK: the last frame, after {steps or "opening it"}'
            line2=('It opened on this text: '+opened[:110]) if opened else 'It opened on a screen with no text (a canvas): the first picture is what it showed.'
            im=Image.open(path).convert('RGB'); w,h=im.size; strip=40
            framed=Image.new('RGB',(w,h+strip),(18,18,22)); framed.paste(im,(0,strip)); draw=ImageDraw.Draw(framed)
            draw.text((8,5),line1[:max(20,w//6)],fill=(255,226,110)); draw.text((8,22),line2[:max(20,w//6)],fill=(210,210,215))
            target=self.workspace/'.qa'/'renders'; target.mkdir(parents=True,exist_ok=True); dest=target/(Path(path).stem+'-captioned.png'); framed.save(dest); return str(dest)
        except Exception: return path

    def protected_office_ports(self):
        """Owner control plane and allocated preview ports are never program-network grants."""
        ports={urlparse(origin).port for origin in self.preview_sites.office_origins if urlparse(origin).port}
        with self.preview_sites._lock:
            ports.update(self.preview_sites._ports.values())
            ports.update(self.preview_sites._retired)
            if self.preview_sites.ports:
                low,high=self.preview_sites.ports;ports.update(range(low,high+1))
        return sorted(ports)

    def tools_for(self,a,run):
        office=self
        def task_numbers(value,name):
            """Task numbers as a model sends them (3, "3", "#3"); anything else is refused with the expected form, not a Python error."""
            if value is None: return []
            if not isinstance(value,list): raise ValueError(f'{name} must be a list of task numbers, for example [3, 5]; use [] for none.')
            numbers=[]
            for item in value:
                if isinstance(item,int) and not isinstance(item,bool): numbers.append(item)
                elif isinstance(item,str) and re.fullmatch(r'\s*#?\d+\s*',item): numbers.append(int(item.strip().lstrip('#')))
                else: raise ValueError(f'{name} must be a list of task numbers, for example [3, 5]: each item is a number, not an object or a title.')
            return numbers
        @tool
        def project_info(run_id: str = '', trace_index: int = -1, include_trace: bool = False, task_id: int = 0, field: str = '', agent_name: str = '', history_index: int = -1, project_field: str = '', context_index: int = -1, start_char: int = 0) -> str:
            """Read project, task, run or history. Use task_id with field="check" for the combined review. For JSON pages, repeat the same selector with next_start_char to continue."""
            with office.lock:
                if type(start_char) is not int or start_char<0: raise ValueError('start_char must be a nonnegative integer.')
                # The runs and records of the customer's delegate are not the team's to read: what she says reaches it in Theo's plan.
                theirs={rid for rid,r in office.runs.items() if r.get('kind')!=customer_delegate.RUN_KIND}
                def page(value, selector):
                    text=json.dumps(value,ensure_ascii=False,default=str)
                    if not start_char and len(text)<=12000: return text
                    if start_char>len(text): raise ValueError('start_char exceeds the record length.')
                    end=min(len(text),start_char+12000)
                    return json.dumps(dict(selector=selector,text=text[start_char:end],start_char=start_char,characters=len(text),
                        sha256=hashlib.sha256(text.encode()).hexdigest(),next_start_char=end if end<len(text) else None,
                        access='Repeat project_info with the same selector and start_char=next_start_char. Concatenate text pages and parse the resulting JSON; compare sha256 to detect changes.'),ensure_ascii=False)
                if context_index != -1:
                    if not run_id or run_id not in theirs or any((task_id,field,agent_name,project_field,include_trace,trace_index!=-1,history_index!=-1)):
                        raise ValueError('Choose run_id and context_index for saved input.')
                    records=office.runs[run_id].get('context_records',[])
                    if type(context_index) is not int or not 0<=context_index<len(records) or type(start_char) is not int or start_char<0:
                        raise ValueError('Choose a valid context_index and nonnegative start_char.')
                    text=json.dumps(records[context_index],ensure_ascii=False)
                    end=min(len(text),start_char+12000)
                    return json.dumps(dict(context_index=context_index,text=text[start_char:end],characters=len(text),next_start_char=end if end<len(text) else None),ensure_ascii=False)
                if project_field:
                    if project_field=='task_index' and not (task_id or run_id or agent_name or trace_index!=-1 or include_trace or history_index!=-1):
                        return page(task_index(office.tasks,field),dict(project_field=project_field,field=field))
                    if task_id or run_id or field or agent_name or trace_index!=-1 or include_trace or history_index!=-1: raise ValueError('Choose one project field or another record source.')
                    if project_field=='dashboard': return page(office.delivery_dashboard(),dict(project_field=project_field))
                    if project_field=='notes': return page(dict(notes=list(office.notes),access='The team notes on the whiteboard, oldest first; PROJECT STATUS shows the latest three.'),dict(project_field=project_field))
                    if project_field not in office.project or project_field in customer_delegate.HIDDEN_FIELDS: raise ValueError('Project field not found.')
                    if project_field=='customer_questions': return page(customer_delegate.team_questions(office.project[project_field]),dict(project_field=project_field))
                    return page(office.project[project_field],dict(project_field=project_field))
                if agent_name:
                    if agent_name not in office.team(): raise ValueError('Teammate not found.')
                    if task_id or run_id or field or trace_index!=-1 or include_trace: raise ValueError('Choose history, task, or run access separately.')
                    records=office.agents[agent_name]['history']
                    if isinstance(history_index,bool) or not isinstance(history_index,int) or history_index < -1 or history_index>=len(records): raise ValueError('History index is outside this teammate’s history.')
                    return page(records[history_index] if history_index>=0 else history_packet(agent_name,records),dict(agent_name=agent_name,history_index=history_index))
                if history_index!=-1: raise ValueError('Provide agent_name to read history.')
                if isinstance(task_id,bool) or not isinstance(task_id,int) or task_id<0: raise ValueError('Invalid task_id.')
                if task_id:
                    if run_id or trace_index!=-1 or include_trace: raise ValueError('Choose task_id or run_id, not both.')
                    task=office.task(task_id)
                    if field=='check' and task.get('build_check'):
                        check=content_plan.saved_check(office.project,task_id)
                        if not check: raise ValueError('This build check has no completed report yet.')
                        return page(content_plan.check_page(check),dict(task_id=task_id,field=field))
                    if field=='runs':
                        records=[{k:r[k] for k in ('id','agent','kind','task_version','status','created','finished') if k in r}
                                 for r in office.runs.values() if r.get('task_id')==task_id and r.get('id') in theirs]
                        return page(dict(task_id=task_id,runs=records,
                            access='project_info(run_id=ID) indexes a run; trace_index=N reads one complete record and include_trace=true reads the full run.'),dict(task_id=task_id,field=field))
                    return page(task if field=='full' else task_field_value(task,field) if field else checked_brief(office.project,task,task_packet(task,brief=True,sizes=True)),dict(task_id=task_id,field=field))
                if field: raise ValueError('Provide task_id to read a field.')
                if run_id:
                    if run_id not in theirs: raise ValueError('Run not found in this project.')
                    if not isinstance(include_trace,bool): raise ValueError('include_trace must be true or false.')
                    saved=office.runs[run_id];trace=saved.get('trace',[])
                    if not isinstance(trace_index,int) or isinstance(trace_index,bool) or trace_index < -1: raise ValueError('Trace index is outside this run.')
                    if trace_index!=-1:
                        if include_trace or trace_index>=len(trace): raise ValueError('Choose one valid trace_index or include_trace, not both.')
                        return page(dict(run_id=run_id,trace_index=trace_index,record=trace[trace_index]),dict(run_id=run_id,trace_index=trace_index))
                    if include_trace: return page(saved,dict(run_id=run_id,include_trace=True))
                    keys=('id','agent','kind','task_id','task_version','status','error','created','finished','steps','configuration')
                    metadata={k:saved[k] for k in keys if k in saved}
                    index=[dict(index=i,**{k:entry[k] for k in ('kind','time','name','tool_call_id') if k in entry}) for i,entry in enumerate(trace)]
                    return page(dict(run=metadata,trace_index=index,full_run_available=True,
                        omitted_fields=[k for k in saved if k not in metadata],
                        context_records=[dict(index=i,role=m.get('role'),name=m.get('name'),characters=len(json.dumps(m,ensure_ascii=False))) for i,m in enumerate(saved.get('context_records',[]))],
                        access='Use trace_index=N for the complete indexed record, or include_trace=true for the full saved run.'),dict(run_id=run_id))
                if trace_index!=-1 or include_trace: raise ValueError('Provide run_id to inspect its trace.')
                return page(project_packet(office.project,office.tasks,office.team(),delivery_dashboard=office.delivery_dashboard(),sizes=True),{})
        @tool
        def task_details(task_id: int, field: str = 'full', start_char: int = 0) -> str:
            """Read this item or a direct prerequisite. Use field="full" or a single field such as review, progress, attempts or context. Page with start_char."""
            with office.lock:
                assigned=office.task(run['task_id']) if run.get('kind')=='task' and run.get('task_id') else {}
                if (not assigned.get('item') or 'project_info' not in a['tools'] or type(task_id) is not int
                        or task_id not in [assigned['id'],*assigned.get('dependencies',[])]):
                    raise ValueError('This assignment can inspect its own task and direct prerequisites.')
                return project_info(task_id=task_id,field=field or 'full',start_char=start_char)
        @tool
        def task_experiments(task_id: int, experiment_id: str = '', offset: int = 0, limit: int = 3, outcome: str = '', query: str = '', start_char: int = 0) -> str:
            """Read timestamped task experiments, newest first. Use experiment_id=run_id:trace_index for exact evidence. Page long records with start_char. Inspect failures before diagnosing their cause."""
            with office.lock:
                assigned=office.task(run['task_id']) if run.get('kind')=='task' and run.get('task_id') else {}
                if assigned.get('item') and task_id not in [assigned['id'],*assigned.get('dependencies',[])]:
                    raise ValueError('This assignment can inspect its own experiments and direct prerequisites.')
                reconcile_experiments(office.tasks,office.runs)
                value=query_experiments(office.task(task_id),office.runs,offset=offset,limit=limit,outcome=outcome,query=query,experiment_id=experiment_id)
                text=json.dumps(value,ensure_ascii=False,default=str)
                if type(start_char) is not int or start_char<0 or start_char>len(text): raise ValueError('Choose a valid nonnegative start_char.')
                if not start_char and len(text)<=12000:return text
                end=min(len(text),start_char+12000)
                return json.dumps(dict(text=text[start_char:end],start_char=start_char,characters=len(text),next_start_char=end if end<len(text) else None,
                                       sha256=hashlib.sha256(text.encode()).hexdigest(),access='Repeat task_experiments with the same selectors and start_char=next_start_char.'),ensure_ascii=False)
        @tool
        def update_dashboard(objective: str, acceptance_criteria: list[str], next_milestone: str, integration_task_id: int = 0, decision: str = '', action_ids: list[str] = [], expected_revision: int = -1, roadmap: list[dict] = []) -> str:
            """Theo updates the product objective, acceptance criteria, next usable milestone and decisions; resolve meeting proposals by action_ids."""
            return json.dumps(office.update_delivery_plan(a['name'],objective,acceptance_criteria,next_milestone,
                              integration_task_id,decision,action_ids,expected_revision,with_customer=run.get('kind')=='chat',roadmap=roadmap or None),ensure_ascii=False)
        update_dashboard._tool_definition.parameters['roadmap']['items']=copy.deepcopy(quality_path.ROADMAP_ROW)
        update_dashboard._tool_definition.parameters['roadmap']['description']='Quality path: the milestones in order (milestone, exit, items); resent whole when it changes.'
        @tool
        def revise_task(task_id: int, context: str, acceptance_criteria: list[str], dependencies: list[int], owner: str, expected_version: int, output_paths: list[str] = []) -> str:
            """Theo revises an existing task's brief, criteria, dependencies and owner. Read its version first; postpone running work before editing."""
            dependencies=task_numbers(dependencies,'dependencies')
            revised=office.revise_delivery_task(a['name'],task_id,context,acceptance_criteria,dependencies,owner,expected_version,output_paths)
            packet=task_packet(revised,brief=True,sizes=True)
            if (revised['state']=='backlog' and (revised.get('item') or revised.get('base'))
                    and not office.automatic_restart_held(revised) and not office.blocked_twice(revised)
                    and not office.needs_narrowing(revised) and not recovery_exhausted(revised) and not revised.get('team_hold')):
                packet['resume_note']='Still in Backlog. To schedule this revision, call manage_task with action=resume now. The owner will wait for prerequisites.'
            return json.dumps(packet,ensure_ascii=False)
        @tool
        def report_progress(summary: str, next_step: str, blocker: str = '', status: str = 'working', remaining_gaps: list[str] = [], verification_pending: list[str] = []) -> str:
            """Record progress; ready requests QA for implemented work, blocked reports a missing input."""
            staged=run.get('task_id') and office.content_planned() and (office.task(run['task_id']).get('item') or office.task(run['task_id']).get('base'))
            if (staged or office.drawing_task(run.get('kind'),run.get('task_id'))) and status=='working' and not blocker: raise ValueError(content_plan.KEEP_BUILDING)   # a report per file used up the base's turns
            if staged and status=='ready' and remaining_gaps:
                raise ValueError('Known acceptance gaps remain. Continue implementing the next change, or report a concrete missing input with status="blocked".')
            found=office.selfcheck_gate(a,run) if status=='ready' and not blocker and not remaining_gaps else None   # the base and items: content_plan.py
            result=office.record_progress(a['name'],run,summary,next_step,blocker,status,remaining_gaps,verification_pending)
            if found is not None: office.selfcheck_passed(run,found)
            return json.dumps(result,ensure_ascii=False)
        report_progress._tool_definition.parameters['verification_pending']['description']='Unverified task checks for independent QA; never list known missing or broken behavior here. Ready requests QA, not a pass.'
        report_progress._tool_definition.parameters['remaining_gaps']['description']='Known missing or broken behavior within this task; ready is refused while these remain.'
        if run.get('kind')=='task' and run.get('task_id') and self.content_planned():
            assignment=self.task(run['task_id'])
            if assignment.get('base') or assignment.get('item') or self.drawing_task(run['kind'],run['task_id']):
                report_progress._tool_definition.parameters['status']=dict(type='string',enum=['ready','blocked'],
                    description='Use ready after implementation and checks. Use blocked only for missing input. Otherwise continue working in this run.')
        @tool
        def manage_task(task_id: int, action: str, reason: str, expected_version: int = -1, replacement_task_id: int = 0, step: str = '') -> str:
            """Theo resumes, postpones, cancels, supersedes (rewires consumers to replacement_task_id) or narrows work (step: the one next reviewable step)."""
            return json.dumps(task_packet(office.manage_delivery_task(a['name'],task_id,action,reason,expected_version,replacement_task_id,step),brief=True,sizes=True),ensure_ascii=False)
        @tool
        def read_file(path: str, start_line: int = 1, end_line: int = 0, start_char: int = -1) -> str:
            """Read a project file; for a large file pass start_line/end_line (1-based, inclusive; 0 = to the end), or start_char from a #TRUNCATION notice."""
            p=office.path(path)
            rel=p.relative_to(office.workspace).as_posix()
            if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.pdf'):
                if not p.is_file(): raise ValueError('File not found.')
                with office.lock:
                    office._guard(a,run)
                    requested=run.setdefault('requested_media',[])
                    if path not in requested: requested.append(path)
                    office._consult(a,[rel]); office._bind_read(run,rel)
                return json.dumps(dict(path=path,media='Attached in full to the next model turn; inspect it before making visual claims.'))
            if p.is_file():
                with office.lock: office._consult(a,[rel]); office._bind_read(run,rel); run.setdefault('seen',{})[rel]=content_plan.digest(p)
            if p.suffix.lower()=='.docx' and p.relative_to(office.workspace).parts[0]=='dossier':
                with zipfile.ZipFile(p) as z:
                    info=z.getinfo('word/document.xml')
                    if info.file_size>10_000_000: raise ValueError('Document text is too large.')
                    root=ET.fromstring(z.read(info))
                    return '\n'.join(''.join(node.itertext()) for node in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p'))
            if start_char>=0:
                result=common_tools.read_file(str(p),start_char=start_char)
            else:
                ranged=start_line>1 or end_line>0
                result=common_tools.read_file(str(p),should_read_entire_file=None if ranged else True,start_line=max(1,start_line),end_line=end_line if end_line>0 else None)
            # AbstractCore names its own continuation call; restate it in this tool's terms.
            return result.replace(f'read_file(file_path="{p}"',f'read_file(path="{p.relative_to(office.workspace).as_posix()}"')
        @tool
        def render_file(path: str, width: int = 1100, height: int = 620) -> str:
            """Look at a project file as people see it: SVG, HTML and Markdown in the browser, other images as saved. The picture is attached to your next turn."""
            path,_,query=str(path).partition('?')   # a page may be given with its options, as browser_test's page: "design/presentation.html?plate=howto"
            p=office.path(path)
            rel=p.relative_to(office.workspace).as_posix()
            kind=RENDER_TYPES.get(p.suffix.lower())
            if not p.is_file(): raise ValueError(f'File not found: {rel}. Check the path with list_files.')
            if not kind: raise ValueError(f'render_file shows .svg, .html, .htm, .md, .markdown, .png, .jpg, .jpeg and .webp files; {rel} is {p.suffix or "a file without an extension"}. Read other files with read_file.')
            size=[]
            for name,value,(low,high) in (('width',width,RENDER_VIEWPORT[0]),('height',height,RENDER_VIEWPORT[1])):
                try: value=int(value) if not isinstance(value,bool) and float(value)==int(float(value)) else None
                except (TypeError,ValueError): value=None
                if value is None or not low<=value<=high: raise ValueError(f'{name} must be a whole number of pixels from {low} to {high}, for example width=1100, height=620.')
                size.append(value)
            report={}
            if kind=='image':
                from PIL import Image, UnidentifiedImageError
                try:
                    with Image.open(p) as picture: size=list(picture.size)
                except (UnidentifiedImageError,OSError) as exc: raise ValueError(f'{rel} is not a readable {p.suffix[1:].upper()} image: {exc}')
                image=rel
            else:
                request=dict(mode=kind,width=size[0],height=size[1])
                stat=p.stat()
                # The name changes when what the picture depends on changes: the file itself, and for a
                # page every working file it may load. A render is always redrawn, never reused.
                key=f'{rel}\n{stat.st_mtime_ns}\n{stat.st_size}\n{size[0]}x{size[1]}'
                if kind=='markdown':
                    if stat.st_size>500_000: raise ValueError(f'{rel} is {stat.st_size//1000} KB: the workstation shows Markdown files up to 500 KB. Split the document.')
                    request['markdown']=p.read_text(encoding='utf-8',errors='replace')
                else:
                    with office.lock: request['url']=office.preview_url(rel)+('?'+query if query and kind=='page' else '')
                    if kind=='page': key+='\n'+query+'\n'+hashlib.sha1(json.dumps(office.source_manifest(),sort_keys=True).encode()).hexdigest()
                image='.qa/renders/'+hashlib.sha1(key.encode()).hexdigest()+'.png'
                out=office.workspace/image; out.parent.mkdir(parents=True,exist_ok=True)
                request['capture_path']=str(out)
                try: proc=subprocess.Popen(['node',str(Path(__file__).parent/'browser'/'render-file.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                except FileNotFoundError: raise ValueError('The office cannot draw files on this machine: Node.js is not installed. This is an office limitation; report it instead of working around it.')
                try: stdout,stderr=proc.communicate(json.dumps(request),timeout=RENDER_TIMEOUT)
                except subprocess.TimeoutExpired:
                    # SIGTERM first: Playwright then closes its Chrome instead of leaving it running.
                    proc.terminate()
                    try: proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired: proc.kill(); proc.communicate()
                    raise ValueError(f'Rendering {rel} took longer than {RENDER_TIMEOUT} s and was stopped. A page that never finishes loading or loops forever cannot be shown; check it with read_file or browser_test.')
                if proc.returncode: raise ValueError(f'The office renderer failed on {rel}: '+(stderr.strip()[-2000:] or f'exit code {proc.returncode}'))
                report=json.loads(stdout)
                if not out.is_file(): raise ValueError(f'No picture of {rel} was captured: '+'; '.join(report.get('errors',[])))
            errors=report.get('errors',[])
            with office.lock:
                office._guard(a,run)
                tid=run.get('task_id') if run.get('kind')!=customer_delegate.RUN_KIND else None   # the delegate's looks are not evidence on the task
                evidence=office.task(tid).setdefault('evidence',[]) if tid else []
                # One picture per file and viewport stays attached: a redrawn file replaces its older picture.
                stale={e.get('image') for e in evidence if e.get('kind')=='render' and e.get('run_id')==run.get('id') and e.get('path')==rel and [e.get('width'),e.get('height')]==size}-{image}
                requested=run.setdefault('requested_media',[])
                requested[:]=[m for m in requested if m not in stale]
                if image not in requested: requested.append(image)
                if tid: evidence.append({'kind':'render','path':rel,'image':image,'width':size[0],'height':size[1],'time':now(),'run_id':run.get('id'),'errors':errors})
                office._consult(a,[rel]); office._bind_read(run,rel)
                run.setdefault('trace',[]).append(dict(kind='render_report',time=now(),report=dict(report,path=rel,rendered=image,errors=errors)))
                office._save()
            result=dict(path=rel,rendered=image,width=size[0],height=size[1])
            if kind=='image': result['note']='This image is attached to your next turn as it is (width and height are its own pixel size): look at it before claiming it is correct.'
            else:
                if report.get('intrinsic_size'): result['intrinsic_size']=report['intrinsic_size']
                if 'headings' in report: result['headings']=report['headings']
                if errors: result['errors']=errors
                if report.get('not_loaded'): result['not_loaded']=report['not_loaded']
                note=['Attached to your next turn: look at it before claiming it is correct.']
                if kind=='svg': note.append('The SVG is drawn as an <img> scaled to fit the picture, as products and the workstation show SVG files.')
                if errors: note.append('The file reported errors while loading (errors); the picture shows what it drew anyway.')
                if report.get('not_loaded'): note.append('Renders load nothing from outside the project; the requests in not_loaded were refused, so their libraries, fonts or images are missing here.')
                page_size=report.get('page_size') or [0,0]
                if page_size[1]>size[1] or page_size[0]>size[0]: note.append(f'The content is {page_size[0]}×{page_size[1]} px; this picture shows the top-left {size[0]}×{size[1]}. Render with a larger width or height (up to {RENDER_VIEWPORT[0][1]}×{RENDER_VIEWPORT[1][1]}) to see more; read_file gives the full source.')
                result['note']=' '.join(note)
            return json.dumps(result,ensure_ascii=False)
        @tool(when_to_use='A sprite sheet (transparent, slice writes its atlas JSON), a plate (shape=wide), a scene; pixel_size and colors for pixel art; variation_of an own image. '
                          'Describe an original thing, never a named work nor "like the reference".')
        def make_image(prompt: str, path: str, shape: str = 'square', transparent: bool = False, pixel_size: int = 0, colors: int = 0, slice: bool = False, variation_of: str = '', quality: str = 'medium', local: bool = False) -> str:
            """Make an original picture with the room's image model and save it as a PNG under assets/ (the product loads it) or design/ (the proposal shows it)."""
            model=office.art_model()
            if not model: raise ValueError(art_station.NO_MODEL)
            use_local=bool(local) or model.startswith('local:')   # the machine's own generator: asked for, or all the office has
            if use_local and not art_station.local_model(): raise ValueError(art_station.NO_LOCAL)
            p=office.path(path); rel=p.relative_to(office.workspace).as_posix()
            if p.suffix.lower()!='.png': raise ValueError('make_image saves PNG files: give a path ending in .png.')
            if p.relative_to(office.workspace).parts[0] not in art_station.OUTPUT_DIRS: raise ValueError(art_station.WHERE.format(path=rel))
            task=office.task(run['task_id']) if run.get('task_id') else None
            office.check_output_ownership(a['name'],task,rel)
            allowed,why=write_allowed(a['name'],task,rel)
            if not allowed: raise ValueError(why)
            item=(task or {}).get('item') or {}
            if item and p.exists() and rel!=item.get('file') and rel not in run.setdefault('created_files',[]): raise ValueError(art_station.OTHER_FILE.format(path=rel,file=item.get('file')))
            text=art_station.check_prompt(prompt)
            pixel_size,colors=art_station.check_request(shape,quality,pixel_size,colors)
            source=None
            if variation_of:
                s=office.path(variation_of); srel=s.relative_to(office.workspace).as_posix()
                if not s.is_file() or s.suffix.lower() not in art_station.OWN_SUFFIXES or s.relative_to(office.workspace).parts[0] not in art_station.OUTPUT_DIRS:
                    raise ValueError(art_station.OWN_ONLY.format(path=srel,suffixes=', '.join(art_station.OWN_SUFFIXES)))
                source=s.read_bytes()
            with office.lock:
                office._guard(a,run)
                art=office.project.setdefault('art',dict(images=0,tokens=0,log=[]))
                if art.get('images',0)>=art_station.ROOM_CAP: raise ValueError(art_station.CAP_REACHED.format(cap=art_station.ROOM_CAP))
                if run.get('task_id'):
                    owning=office.task(run['task_id']); share=art_station.DESIGN_TASK_CAP if (owning or {}).get('deliverable_type')=='design' else art_station.ITEM_TASK_CAP
                    if sum(1 for x in art.get('log') or [] if x.get('task_id')==run['task_id'])>=share: raise ValueError(art_station.TASK_CAP_REACHED.format(cap=share))
                cfg=office.run_config(a); base_url=cfg['base_url']; key=office.run_credentials.get(run.get('id'),office.credential(cfg))
                ticket=dict(time=now(),agent=a['name'],task_id=run.get('task_id'),path=rel,prompt=text[:300],size=[0,0],tokens=0,pending=True)   # counted from here: parallel calls cannot pass a cap together
                art.setdefault('log',[]).append(ticket); art['images']=art.get('images',0)+1
            try:
                request=dict(prompt=text,size=art_station.SHAPES[shape],transparent=bool(transparent),quality=quality,source=source,model=art_station.local_model() if use_local else model,local=use_local)
                if office.image_backend: png,usage=office.image_backend(request)
                elif use_local: png,usage=art_station.local_generate(art_station.local_model(),text,request['size'],transparent=request['transparent'],source=source)
                else: png,usage=art_station.generate(base_url,key,model,text,request['size'],request['transparent'],quality,source)
                full=art_station.finish(png); picture=art_station.finish(png,pixel_size,colors)
                if use_local and transparent: full=art_station.key_out(full); picture=art_station.key_out(picture)   # the flat magenta background the local generator was asked for
                p.parent.mkdir(parents=True,exist_ok=True); was=p.exists()
                buffer=io.BytesIO(); picture.save(buffer,format='PNG'); p.write_bytes(buffer.getvalue())
                frames=art_station.scaled(art_station.islands(full.getchannel('A')),full.size,picture.size) if slice else None   # islands found at full size: a reduced sheet merges its gaps
                atlas_rel=''
                if slice:
                    atlas_path=p.with_suffix('.json'); atlas_rel=atlas_path.relative_to(office.workspace).as_posix()
                    atlas_path.write_text(art_station.atlas(rel,frames),encoding='utf-8')
                tokens=int(((usage or {}).get('total_tokens')) or 0)
            except BaseException:
                with office.lock: art['log'].remove(ticket); art['images']=max(0,art.get('images',0)-1)   # a picture that was not made does not count
                raise
            with office.lock:
                office._guard(a,run)
                for r,created in ((rel,not was),(atlas_rel,bool(atlas_rel))):
                    if not r: continue
                    if created and r not in run.setdefault('created_files',[]): run['created_files'].append(r)
                    if r not in run.setdefault('changed_files',[]): run['changed_files'].append(r)
                    run.setdefault('seen',{})[r]=content_plan.digest(office.workspace/r)
                    if task: task.setdefault('evidence',[]).append({'kind':'file','path':r,'time':now()})
                art=office.project.setdefault('art',dict(images=0,tokens=0,log=[])); art['tokens']=art.get('tokens',0)+tokens
                ticket.update(time=now(),size=list(picture.size),tokens=tokens,variation_of=variation_of or None,backend='local' if use_local else model); ticket.pop('pending',None)
                requested=run.setdefault('requested_media',[])
                if rel not in requested: requested.append(rel)
                office._consult(a,[rel])
                office.event(a['name'],art_station.MADE.format(path=rel,width=picture.width,height=picture.height,frames=', '+art_station.frames_note(frames) if slice else '',what=f'#{run["task_id"]}' if run.get('task_id') else 'the product',prompt=text[:200]),'design',task_id=run.get('task_id'))
                run.setdefault('trace',[]).append(dict(kind='image_made',time=now(),path=rel,atlas=atlas_rel or None,size=list(picture.size),tokens=tokens))
                office._save()
            result=dict(path=rel,width=picture.width,height=picture.height,images_made=art['images'],images_left=art_station.ROOM_CAP-art['images'],
                        note='Attached to your next turn: look at it beside the customer\'s reference before you use it; make it once more with what was missing named if it falls short.')
            if slice: result.update(atlas=atlas_rel,frames=art_station.frames_note(frames),first_frames=[dict(name=f'f{i:02d}',x=x,y=y,w=w,h=h) for i,(x,y,w,h) in enumerate(frames[:12])])
            return json.dumps(result,ensure_ascii=False)
        @tool(when_to_use='Music and effects for the product: a theme from a mood (or a score) and a sound for each event, as WAV files the product plays; never written as code.')
        def make_sound(kind: str, path: str, mood: str = '', effect: str = '', seconds: float = 0, seed: int = -1, tempo: int = 0, key: str = '', scale: str = '', score: str = '', pitch: float = 0, brightness: float = 0, noise: float = -1, variation_of: str = '') -> str:
            """Make an original music loop or effect with the office's synthesizer, saved as a WAV under assets/sound/ or design/ with its recipe beside it; a value left out keeps the varied clip's."""
            p=office.path(path); rel=p.relative_to(office.workspace).as_posix(); parts=p.relative_to(office.workspace).parts
            if p.suffix.lower()!='.wav': raise ValueError(sound_station.NOT_WAV)
            if not (parts[0]=='design' or (len(parts)>2 and parts[0]=='assets' and parts[1]=='sound')): raise ValueError(sound_station.NO_WAY.format(path=rel))
            task=office.task(run['task_id']) if run.get('task_id') else None
            office.check_output_ownership(a['name'],task,rel)
            allowed,why=write_allowed(a['name'],task,rel)
            if not allowed: raise ValueError(why)
            item=(task or {}).get('item') or {}
            if item and p.exists() and rel!=item.get('file') and rel not in run.setdefault('created_files',[]): raise ValueError(sound_station.OTHER_FILE.format(path=rel,file=item.get('file')))
            base=None
            if variation_of:
                s=office.path(variation_of); srel=s.relative_to(office.workspace).as_posix(); sparts=s.relative_to(office.workspace).parts
                if not s.is_file() or s.suffix.lower()!='.wav' or not (sparts[0]=='design' or (len(sparts)>2 and sparts[0]=='assets' and sparts[1]=='sound')): raise ValueError(sound_station.OWN_ONLY.format(path=srel))
                base=sound_station.read_recipe(s)
                if base is None: raise ValueError(sound_station.NO_RECIPE.format(path=srel,side=s.with_suffix('.json').relative_to(office.workspace).as_posix()))
            parsed_score=None
            if score not in ('',None):
                if isinstance(score,str):
                    try: parsed_score=json.loads(score)
                    except ValueError: raise ValueError(sound_station.BAD_SCORE)
                else: parsed_score=score
            unset=lambda v,zero=(0,-1,'',None): None if v in zero else v
            given=dict(mood=unset(mood),effect_name=unset(effect),seconds=unset(seconds),seed=None if seed is None or int(seed)<0 else int(seed),tempo=unset(tempo),key=unset(key),scale=unset(scale),score=parsed_score,
                       pitch=unset(pitch),brightness=unset(brightness),noise=None if noise is None or float(noise)<0 else float(noise))
            with office.lock:   # one span: the caps, the clip, the file and the ledger together (a review found the caps raced between two lock spans)
                office._guard(a,run)
                bank=office.project.setdefault('sound',dict(clips=0,log=[]))
                if bank.get('clips',0)>=sound_station.ROOM_CAP: raise ValueError(sound_station.CAP_REACHED.format(cap=sound_station.ROOM_CAP))
                owner_key=run.get('task_id') or ('run:'+str(run.get('id')))
                share=sound_station.DESIGN_TASK_CAP if (task or {}).get('deliverable_type')=='design' else sound_station.ITEM_TASK_CAP
                if sum(1 for x in bank.get('log') or [] if (x.get('task_id') or ('run:'+str(x.get('run_id'))))==owner_key)>=share: raise ValueError(sound_station.TASK_CAP_REACHED.format(cap=share))
                signal,recipe=sound_station.make(kind,base=base,**given)
                data=sound_station.to_wav(signal); print_=sound_station.fingerprint(signal)
                if print_['rms_mean']<sound_station.SILENT: raise ValueError(sound_station.SILENCE.format(rms=print_['rms_mean']))
                close=[]
                for folder in (office.workspace/'assets'/'sound',office.workspace/'design'):
                    if not folder.is_dir(): continue
                    for other in sorted(folder.rglob('*.json')):
                        wav=other.with_suffix('.wav')
                        if wav.relative_to(office.workspace).as_posix().lower()==rel.lower(): continue
                        try: side=json.loads(other.read_text(encoding='utf-8')); fp=side.get('fingerprint') or {}; kind_other=(side.get('recipe') or {}).get('kind')
                        except (OSError,ValueError,AttributeError): continue
                        if kind_other==recipe.get('kind') and fp and sound_station.distance(print_,fp)<sound_station.CLOSE and sound_station.same_family(recipe,side.get('recipe') or {}): close.append(wav.relative_to(office.workspace).as_posix())
                p.parent.mkdir(parents=True,exist_ok=True); was=p.exists(); p.write_bytes(data)
                side_path=p.with_suffix('.json'); side_rel=side_path.relative_to(office.workspace).as_posix(); side_path.write_text(sound_station.sidecar(recipe,print_),encoding='utf-8')
                for r,created in ((rel,not was),(side_rel,True)):
                    if created and r not in run.setdefault('created_files',[]): run['created_files'].append(r)
                    if r not in run.setdefault('changed_files',[]): run['changed_files'].append(r)
                    run.setdefault('seen',{})[r]=content_plan.digest(office.workspace/r)
                    if task: task.setdefault('evidence',[]).append({'kind':'file','path':r,'time':now()})
                bank['clips']=bank.get('clips',0)+1
                bank.setdefault('log',[]).append(dict(time=now(),agent=a['name'],task_id=run.get('task_id'),run_id=run.get('id'),path=rel,recipe=recipe,fingerprint=print_,variation_of=variation_of or None))
                office.event(a['name'],sound_station.MADE.format(path=rel,kind=recipe.get('kind'),seconds=recipe.get('seconds',0),rms=print_['rms_mean'],bands=print_['bands'],what=f'#{run["task_id"]}' if run.get('task_id') else 'this run'),'info')
                run.setdefault('trace',[]).append(dict(kind='sound_made',time=now(),path=rel,recipe=recipe,fingerprint=print_))
                office._save()
            result=dict(path=rel,recipe=recipe,fingerprint=print_,clips_made=bank['clips'],clips_left=sound_station.ROOM_CAP-bank['clips'],
                        note='The product plays this file (an <audio> element or an AudioContext buffer); the check\'s ear measures what plays and compares it with this fingerprint.')
            if close: result['warning']=sound_station.SAME_AS.format(others=', '.join(close[:4]),close=sound_station.CLOSE)
            return json.dumps(result,ensure_ascii=False)
        @tool(when_to_use='Animation in a product: sprites from atlases, tweens, parallax, particles, shake, flash, slow motion, and sequences of plates; install once, then use it.')
        def install_kit(name: str = 'motion', path: str = 'src/motion.js') -> str:
            """Copy one of the office's runtime kits into the product (motion: kits/motion.js) and get its API; the product loads it from its own folder."""
            source=Path(__file__).parent/'kits'/f'{name}.js'
            if not re.fullmatch(r'[a-z][a-z0-9_-]*',str(name)) or not source.is_file(): raise ValueError('The kits are: '+', '.join(sorted(x.stem for x in (Path(__file__).parent/'kits').glob('*.js'))))
            p=office.path(path); rel=p.relative_to(office.workspace).as_posix(); parts=p.relative_to(office.workspace).parts
            if p.suffix!='.js' or parts[0] in RESERVED_DIRS or parts[0] in ('node_modules','tests','qa','dossier') or not (len(parts)==1 or parts[0] in ('src','js','lib','scripts','assets')): raise ValueError('install_kit writes a new .js file of the product under src/ (for example src/motion.js), js/, lib/, scripts/, assets/ or at the root.')
            task=office.task(run['task_id']) if run.get('task_id') else None
            office.check_output_ownership(a['name'],task,rel)
            allowed,why=write_allowed(a['name'],task,rel)
            if not allowed: raise ValueError(why)
            content=source.read_text(encoding='utf-8'); creating=not p.exists(); was=content_plan.digest(p) if p.exists() else None
            if p.exists() and rel not in run.setdefault('created_files',[]) and p.read_text(encoding='utf-8',errors='replace')!=content: raise ValueError(f'{rel} exists and is not this kit: install_kit never replaces a product file; choose a new path (src/motion.js) or remove the file yourself if it is yours.')
            p.parent.mkdir(parents=True,exist_ok=True); p.write_text(content,encoding='utf-8')
            if creating and rel not in run.setdefault('created_files',[]): run['created_files'].append(rel)
            if content_plan.digest(p)!=was and rel not in run.setdefault('changed_files',[]): run['changed_files'].append(rel)
            run.setdefault('seen',{})[rel]=content_plan.digest(p)
            if task: task.setdefault('evidence',[]).append({'kind':'file','path':rel,'time':now()})
            api=content.split('*/',1)[0].strip('/* \n')   # the header comment is the API
            with office.lock: office.event(a['name'],f'Installed the {name} kit at {rel}.','info'); office._save()
            return json.dumps(dict(path=rel,kit=name,bytes=len(content),api=api,note='Load it from index.html before the product\'s own scripts (<script src="'+rel+'"></script>) and drive Motion.tick(dt) from the frame loop and from __step.'))
        @tool
        def write_file(path: str, content: str) -> str:
            """Create a new file or replace a small one (creates folders). Code files over 64 KB are refused: split into modules; change existing code with edit_file."""
            p=office.path(path)
            if p.relative_to(office.workspace).parts[0] in RESERVED_DIRS: raise ValueError('Accepted references and delivery snapshots are read-only. Change the working implementation instead.')
            office.check_output_ownership(a['name'],office.task(run['task_id']) if run.get('task_id') else None,p.relative_to(office.workspace).as_posix())
            allowed,why=write_allowed(a['name'],office.task(run['task_id']) if run.get('task_id') else None,p.relative_to(office.workspace).as_posix())
            if not allowed: raise ValueError(why)
            rel=p.relative_to(office.workspace).as_posix(); item=(office.task(run['task_id']).get('item') or {}) if run.get('task_id') else {}
            if item and rel==content_plan.SELFCHECK_FILE and item.get('file')!=rel: raise ValueError(content_plan.PROTECTED_CHECK)
            if item and p.exists() and rel not in run.setdefault('created_files',[]): raise ValueError(content_plan.OUTSIDE_ITEM.format(path=path))
            if item and p.exists() and run.get('seen',{}).get(rel)!=content_plan.digest(p): raise ValueError(content_plan.STALE_EDIT.format(path=rel))   # a teammate edited the file this run created
            creating=not p.exists(); was=content_plan.digest(p)
            size=len(content.encode())
            if size>500000: raise ValueError('File exceeds 500 KB.')
            if p.suffix.lower() in CODE_SUFFIXES and size>LARGE_CODE_FILE_BYTES:
                raise ValueError(f'{path} would be {size//1000} KB of code in one file: split it into focused modules '
                                 '(and move large data into separate data files), then write each module separately.')
            if p.is_file() and p.stat().st_size>LARGE_REWRITE_BYTES and size>LARGE_REWRITE_BYTES:
                raise ValueError(f'{path} is {p.stat().st_size//1000} KB: change it with edit_file (targeted replacements or one unified diff), '
                                 'or move parts into focused modules first. Regenerating a large file in one call is refused.')
            result=common_tools.write_file(str(p),content,create_dirs=True)
            if not p.exists() or p.read_text()!=content: raise ValueError('File write could not be verified: '+str(result))
            if creating and rel not in run.setdefault('created_files',[]): run['created_files'].append(rel)   # only a file this run really created is its own to rewrite
            if content_plan.digest(p)!=was and rel not in run.setdefault('changed_files',[]): run['changed_files'].append(rel)   # an identical rewrite changes nothing
            run.setdefault('seen',{})[rel]=content_plan.digest(p)
            if run.get('task_id'):
                office.task(run['task_id']).setdefault('evidence',[]).append({'kind':'file','path':str(p.relative_to(office.workspace)),'time':now()})
            if is_architecture_file(p.relative_to(office.workspace).as_posix()): office.architecture_edited(a,run)
            return str(result)
        @tool
        def edit_file(path: str, pattern: str = '', replacement: str = '', diff: str = '', start_line: int = 0, end_line: int = 0, use_regex: bool = False, replace_all: bool = False) -> str:
            """Edit part of a file: pattern+replacement (one match unless replace_all), start_line+end_line+replacement, or a unified diff (several hunks apply atomically)."""
            p=office.path(path)
            if p.relative_to(office.workspace).parts[0] in RESERVED_DIRS: raise ValueError('Accepted references and delivery snapshots are read-only. Change the working implementation instead.')
            office.check_output_ownership(a['name'],office.task(run['task_id']) if run.get('task_id') else None,p.relative_to(office.workspace).as_posix())
            allowed,why=write_allowed(a['name'],office.task(run['task_id']) if run.get('task_id') else None,p.relative_to(office.workspace).as_posix())
            if not allowed: raise ValueError(why)
            if not p.is_file(): raise ValueError('File not found. Create new files with write_file.')
            rel=p.relative_to(office.workspace).as_posix(); item=(office.task(run['task_id']).get('item') or {}) if run.get('task_id') else {}
            if item and rel==content_plan.SELFCHECK_FILE and item.get('file')!=rel: raise ValueError(content_plan.PROTECTED_CHECK)
            if item and rel not in run.get('created_files',[]):
                if diff or start_line or end_line or use_regex or replace_all: raise ValueError(content_plan.EXACT_EDITS)
                if run.get('seen',{}).get(rel)!=content_plan.digest(p): raise ValueError(content_plan.STALE_EDIT.format(path=rel))   # the text it matched may have moved
            was=content_plan.digest(p)
            if diff:
                if pattern or replacement or start_line or end_line: raise ValueError('Send either a diff or pattern/replacement/line-range arguments, not both.')
                result=common_tools.edit_file(str(p),diff,None)
            elif pattern or (start_line and end_line):
                result=common_tools.edit_file(str(p),pattern,replacement,use_regex=use_regex,max_replacements=-1 if replace_all else None,start_line=start_line or None,end_line=end_line or None)
            else: raise ValueError('Provide pattern + replacement, start_line + end_line + replacement, or a unified diff.')
            text=str(result).strip()
            if text.startswith('❌') or text.startswith('No changes'):
                # AbstractCore's advice names its own call form; restate it for this tool.
                text=text.lstrip('❌ ').replace(str(p),path)
                text=re.sub(r'`?replacement=None`? and (?:pass )?(?:a single-file unified diff in `pattern`|`pattern` set to a single-file unified diff)','diff=<single-file unified diff>',text)
                text=text.replace('edit_file(file_path, patch)','edit_file(path, diff=...)').replace('file_path','path')
                if 'Invalid hunk header:' in text:
                    text += (' Use a single-file unified diff with --- a/path and +++ b/path headers and a numbered hunk such as '
                             '@@ -10,2 +10,3 @@; the *** Begin Patch format is not supported. '
                             'Alternatively reread the current file and use exact pattern plus replacement.')
                raise ValueError(text if not text.startswith('No changes') else text+' Nothing was edited; check the pattern or diff against the current file.')
            if run.get('task_id'):
                office.task(run['task_id']).setdefault('evidence',[]).append({'kind':'file','path':str(p.relative_to(office.workspace)),'time':now()})
            if is_architecture_file(p.relative_to(office.workspace).as_posix()): office.architecture_edited(a,run)
            run.setdefault('seen',{})[p.relative_to(office.workspace).as_posix()]=content_plan.digest(p)
            if run['seen'][rel]!=was and rel not in run.setdefault('changed_files',[]): run['changed_files'].append(p.relative_to(office.workspace).as_posix())
            text=str(result)
            if len(text)>EDIT_ECHO:   # long lines first, so both sides of a change stay visible; then the whole
                text='\n'.join(l if len(l)<=EDIT_LINE else l[:EDIT_LINE]+f'… [{len(l)-EDIT_LINE:,} more]' for l in text.split('\n'))
                if len(text)>EDIT_ECHO: text=text[:EDIT_ECHO]+f'\n… [{len(text)-EDIT_ECHO:,} more characters of the echo cut: the file holds the change; read_file shows it]'
            return text
        @tool
        def search_files(pattern: str, path: str = '', file_pattern: str = '*', context_lines: int = 0) -> str:
            """Search project files for a regex; returns line-numbered matches. Skips saved snapshots and dependency/build folders (node_modules, build, dist, target, env)."""
            root=office.path(path) if path.strip() not in ('','.') else office.workspace
            result=common_tools.search_files(pattern,str(root),file_pattern=file_pattern,context_lines=max(0,min(context_lines,10)),head_limit=40,max_hits=20,ignore_dirs='accepted-builds,approved-designs,dossier,node_modules')
            # AbstractCore lists each file with hits as '📄 <absolute path>:'.
            hits=[]
            for line in str(result).splitlines():
                if line.startswith('📄 ') and line.endswith(':'):
                    try: hits.append(Path(line[2:-1].strip()).resolve().relative_to(office.workspace).as_posix())
                    except (ValueError,OSError): continue
            if hits:
                with office.lock: office._consult(a,hits)
            return result
        @tool
        def list_files(directory: str = '', start_index: int = 0) -> str:
            """List project paths. Large trees group directories. Expand by directory or repeat it with next_start_index as start_index."""
            return file_listing((rel for rel,_ in iter_working_files(office.workspace,skip=())),directory,start_index)
        @tool
        def validate_files(paths: list[str] = []) -> str:
            """Check Python/JSON/JavaScript syntax, including inline HTML scripts: the files or folders in paths, or the whole project. Not a behavior test."""
            results=[]; skipped=0
            wanted=[office.path(str(x)) for x in ([paths] if isinstance(paths,str) else paths or [])]
            for x in wanted:
                if not x.exists(): raise ValueError(f'File not found: {x.relative_to(office.workspace).as_posix()}. Check the path with list_files.')
            for p in office.workspace.rglob('*'):
                if not p.is_file() or p.is_symlink() or any(x.startswith('.') for x in p.relative_to(office.workspace).parts): continue
                if wanted and not any(p==x or x in p.parents for x in wanted): continue
                if p.relative_to(office.workspace).parts[0]=='accepted-builds': continue   # a frozen build is not the file to fix
                if p.suffix not in ('.py','.json','.js','.mjs','.html'): continue
                if len(results)>=VALIDATE_CAP: skipped+=1; continue
                try:
                    if p.suffix=='.py': ast.parse(p.read_text())
                    elif p.suffix=='.json': json.loads(p.read_text())
                    elif p.suffix in ('.js','.mjs'):
                        r=subprocess.run(['node','--check',str(p)],capture_output=True,text=True)
                        if r.returncode: raise ValueError(r.stderr)
                    elif p.suffix=='.html':
                        class Scripts(HTMLParser):
                            def __init__(self): super().__init__(); self.active=False; self.scripts=[]
                            def handle_starttag(self,tag,attrs):
                                attrs=dict(attrs)
                                self.active=tag=='script' and not attrs.get('src') and attrs.get('type','') in ('','module','text/javascript','application/javascript')
                                if self.active: self.scripts.append('')
                            def handle_endtag(self,tag):
                                if tag=='script': self.active=False
                            def handle_data(self,data):
                                if self.active: self.scripts[-1]+=data
                        parser=Scripts(); parser.feed(p.read_text())
                        for script in parser.scripts:
                            r=subprocess.run(['node','--check','--input-type=module'],input=script,capture_output=True,text=True)
                            if r.returncode: raise ValueError(r.stderr)
                    else: continue
                    results.append(f'PASS syntax: {p.name}')
                except Exception as exc: results.append(f'FAIL {p.name}: {exc}')
            passed=[r for r in results if r.startswith('PASS ')]; failed=[r for r in results if not r.startswith('PASS ')]
            lines=failed+(passed if len(passed)<=12 else [f'PASS syntax: {len(passed)} files'])+([f'{skipped} more files were not checked (at most {VALIDATE_CAP} a call): name the paths or folders to check.'] if skipped else [])
            report='\n'.join(lines) or 'No supported source files to check.'
            if run.get('task_id'):
                office.task(run['task_id']).setdefault('evidence',[]).append({'kind':'validation','result':report,'time':now()})
            return report+'\nSyntax checks do not establish interactive behavior.'
        @tool(when_to_use='origin="file" opens the page as a double-clicked file (file://), for products that must run without a server.')
        def browser_test(actions: list[dict], target: str = 'implementation', origin: str = 'site', page: str = '', inspect_frame: bool = False) -> str:
            """Test the published page in a real browser with a list of steps (22 actions: click, fill, press, hold, play, assert, text, drag, print…; each action takes only its own keys, listed under actions)."""
            # Arguments are healed where they have one reading (browser_actions.py); what was healed is said back.
            if type(inspect_frame) is not bool: raise ValueError('inspect_frame must be true or false.')
            actions,healed=normalize_actions(actions)
            resolve_uploads(actions,office.path)   # an upload opens only a file inside the project, as office.path confines it
            if healed:
                with office.lock: office.event(a['name'],'#FALLBACK browser_test read its arguments leniently: '+'; '.join(healed[:3])+'. Send objects as in the schema.','info');office._save()
            tid=run.get('task_id')
            if not tid: raise ValueError('Browser testing requires a task.')
            with office.lock:
                t=office.task(tid)
                if page:
                    # Any page of the project, with its query: the URL switches of the content interface, or a page a program run wrote and kept.
                    name,_,query=str(page).strip().partition('?')
                    if '://' in name or name.startswith('/'): raise ValueError('page is a file of this project, for example index.html?stage=2 or '+RUN_OUTPUT+'/report.html.')
                    chosen=office.path(name)
                    if not chosen.is_file() or chosen.suffix.lower() not in ('.html','.htm'): raise ValueError(f'{name} is not an HTML file of this project. A page a program writes is kept with run_program(save_files=[...]) and opened as '+RUN_OUTPUT+'/<path>.')
                    if not (t.get('preview') or t.get('program')): raise ValueError('Publish the product entry first (publish_preview or publish_program).')
                if not page and not t.get('preview'): raise ValueError('No published HTML preview; testing is blocked. For a program that writes a page: run_program(save_files=[...]) and browser_test(page="'+RUN_OUTPUT+'/<path>").')
                if target not in ('implementation','approved_design'): raise ValueError('Choose implementation or approved_design.')
                if origin not in ('site','file'): raise ValueError('Choose origin "site" (the hosted preview, the default) or "file" (the entry opened from disk as file://, as a double-clicked file).')
                preview=t.get('design_contract',{}).get('preview') if target=='approved_design' else t['preview']
                if not preview and not page: raise ValueError('This task has no previously approved design reference. For a design proposal, review its own published preview with target=implementation (the default); prior customer approval is not required to review a proposal. Use approved_design only when the task has a design_contract.')
                entry=chosen if page else office.path(preview)
                url=entry.as_uri() if origin=='file' else office.preview_url(str(entry.relative_to(office.workspace)))
                if page and query: url+='?'+query
                scope=dict(file_root=str(office.workspace.resolve())) if origin=='file' else {}
                scope['upload_root']=str(office.workspace.resolve())
            frame_name=run['id']+'-'+str(len(run.get('browser_checks',[])))+'.png'
            frame=office.workspace/'.qa'/frame_name;frame.parent.mkdir(exist_ok=True)
            with office.lock:
                sees_frame=(inspect_frame and run['kind']=='task') or run['kind']==customer_delegate.RUN_KIND   # her looks are visual: without this she judged the opening from the tester's combat shots (Aurora art 3)
                if sees_frame: run.pop('pending_browser_frame',None)
                run['browser_view']=dict(image=frame_name,status='running')
                office._save()
            result=subprocess.run(['node',str(Path(__file__).parent/'browser'/'browser-check.mjs')],input=json.dumps(dict(url=url,actions=to_runner(actions),capture_path=str(frame),**scope)),capture_output=True,text=True,timeout=BROWSER_TEST_SECONDS)  #[WARNING:TIMEOUT] Browser process safeguard (ADR-0014): the test bounds itself (browser-check.mjs: a minute an expression, twenty a test).
            with office.lock: run['browser_view']['status']='captured' if frame.exists() else 'unavailable'
            if result.returncode: raise ValueError('Browser test process failed: '+result.stderr)
            report,cut=bound(judge(json.loads(result.stdout),actions))
            if cut: report['warnings']=report.get('warnings',[])+[cut]
            for step in report.get('steps') or []:   # the eye: the office measures what moved between the frames the runner captured
                if step.get('action')=='frames' and step.get('frames'): step['motion']=motion_summary([frame.parent/name for name in step['frames']]); step['frames']=step['frames'][:3]+(['…'] if len(step['frames'])>3 else [])
            if healed: report['warnings']=report.get('warnings',[])+['#FALLBACK browser_test read its arguments leniently: '+'; '.join(healed)+'. Send objects as in the schema.']
            report.update(target=target,origin=origin,screenshot=frame_name if frame.exists() else None)
            if report['screenshot'] and run['kind']==customer_delegate.RUN_KIND and run.get('stage')=='verdict':
                # Changing a delay alone counts only when the screen actually changes.
                steps=[step for step in actions if step.get('action')!='wait']
                view=hashlib.sha256(json.dumps([url,steps],sort_keys=True).encode())
                try:
                    view.update(frame.read_bytes())
                    report['delegate_view']=view.hexdigest()
                except OSError:
                    pass  # A missing capture must not turn a finished browser run into a tool error.
            with office.lock:
                office._guard(a,run)
                if sees_frame:
                    if report['screenshot']:
                        report['inspect_frame']=True
                        run['pending_browser_frame']=frame_name
                        report['visual_input']=('The last frame of this visit is attached to your next turn: what the screen showed when the visit ended, beside first_screen, the text it opened on.' if run['kind']==customer_delegate.RUN_KIND
                                                else 'Requested the last frame for your next turn. Up to two requested images, older first. Check the image before claiming what you saw.')
                    else:
                        report['visual_input']='No frame was captured. Do not claim a visual result.'
                run.setdefault('browser_checks',[]).append(report)
                run.setdefault('trace',[]).append(dict(kind='browser_report',time=now(),report=report))
                if run['kind']!=customer_delegate.RUN_KIND: t.setdefault('evidence',[]).append(dict(kind='browser',run_id=run['id'],time=now(),result=json.dumps(report)))
                office._save()
            return json.dumps(report)
        # AbstractCore refuses a description over 200 characters (when_to_use: 240) when the tool is built, and every run's tools_for failed:
        # what a verdict means is said on the verdict parameter, below.
        @tool(when_to_use='The check of a whole build, after using the product: what you measured for every thing the brief asks for and every item of the round.')
        def finish_check(brief: list[dict], items: list[dict] = [], defects: list[dict] = [], thin: list[dict] = [], expert: list[dict] = [], user: list[dict] = [], engineering: list[dict] = []) -> str:
            """Report the check of the whole build: what you measured for every line (brief), every item (items), the defects, what is thin, and at least three expert tests (expert)."""
            return json.dumps(office.record_build_check(run,brief,items,defects,thin,expert,user,engineering),ensure_ascii=False)
        for field, schema in list(content_plan.CHECK_ROWS.items())+list(quality_path.CHECK_ROWS.items()):
            finish_check._tool_definition.parameters[field]['items']=copy.deepcopy(schema)
        finish_check._tool_definition.parameters['user']['description']='Quality path: five moments of first-time use (moment, saw, felt, severity).'
        finish_check._tool_definition.parameters['engineering']['description']='Quality path: tests, errors, performance, code, size (aspect, measured, verdict).'
        @tool(when_to_use='The intake, before the team plans: what the customer wants, in their own words. A quote that is not in their words is refused.')
        def record_intent(words: list[dict], first_minutes: str, conditions: list[str], disappoint: list[str] = [], open_points: list[str] = [], questions: list[dict] = []) -> str:
            """Record what the customer wants: their exact words, their first ten minutes, at most three conditions of success, what would disappoint them, what is open, your questions."""
            return office.record_intent(a,run,words,first_minutes,conditions,disappoint,open_points,questions)
        record_intent._tool_definition.parameters['words']['items']=copy.deepcopy(customer_delegate.WORD_ROW)
        record_intent._tool_definition.parameters['questions']['items']=copy.deepcopy(customer_delegate.QUESTION_ROW)
        @tool(when_to_use='When the customer wrote to you: your answer to them, what it adds to their record, and what it changes for the team.')
        def answer_customer(reply: str, words: list[dict] = [], first_minutes: str = '', conditions: list[str] = [], disappoint: list[str] = [], open_points: list[str] = [], questions: list[dict] = [], for_team: str = '') -> str:
            """Answer the customer who wrote to you: your reply, their new statements quoted exactly, what it changes in their record, and a note for the manager when it changes what is built."""
            return office.answer_customer(a,run,reply,words,first_minutes,conditions,disappoint,open_points,questions,for_team)
        answer_customer._tool_definition.parameters['words']['items']=copy.deepcopy(customer_delegate.WORD_ROW)
        answer_customer._tool_definition.parameters['questions']['items']=copy.deepcopy(customer_delegate.QUESTION_ROW)
        @tool(when_to_use='After looking at the first design, or after using a checked build as the customer would: is the team on course, and is it enough.')
        def delegate_verdict(course: str, enough: str, observed: str, quotes: list[str] = [], changes: list[str] = [], keep: list[str] = [], unknown: list[str] = [], blocker: dict = None) -> str:
            """Give your verdict for the customer: on course or off course, enough or not yet, what you observed, their words, up to three changes, what to keep, what you did not see."""
            return office.record_delegate_verdict(a,run,course,enough,observed,quotes,changes,keep,unknown,blocker)
        delegate_verdict._tool_definition.parameters['course'].update(enum=['on course','off course'])
        delegate_verdict._tool_definition.parameters['enough'].update(enum=['enough','not yet','unknown'])
        delegate_verdict._tool_definition.parameters['blocker']=dict(copy.deepcopy(customer_delegate.BLOCKER_ROW),default=None,
            description='Optional. Only for a central journey you could not complete in this run, or a direct contradiction of something the customer explicitly asked for. Taste is never a blocker.')
        @tool(when_to_use='Pass designs only after clean render_file evidence and a passing browser_test of the HTML presentation; a standalone asset or coverage-gap note cannot clear an embedded-page loading error.')
        def finish_review(verdict: str, summary: str, defects: list[str] = [], coverage_gaps: list[str] = [], design_comparison: str = '', source_evidence: list[str] = [], limits: list[str] = [], verified: list[str] = []) -> str:
            """Submit pass, changes_requested or blocked. Web pass needs a passing browser_test with click/fill/press/hold and assert/text/count/visible; evaluate-only scripts do not suffice."""
            if run['kind']!='review': raise ValueError('Only QA review runs can submit verdicts.')
            if run.get('task_id') and office.task(run['task_id']).get('build_check'): raise ValueError('This run checks a whole build: report what you measured with finish_check.')
            if verdict not in ('pass','changes_requested','blocked'): raise ValueError('Invalid verdict.')
            def lines(items):
                # A reviewer often writes a defect as an object (expected, actual, reproduction). Its content is kept as
                # text: a verdict recorded with objects used to fail the run afterwards, and the whole review was lost.
                out=[]
                for x in ([items] if isinstance(items,(str,dict)) else items or []):
                    if isinstance(x,dict): x='\n'.join(f'{str(k).replace("_"," ").capitalize()}: {v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)}' for k,v in x.items())
                    if str(x).strip(): out.append(str(x).strip())
                return out
            defects,coverage_gaps,limits,verified=lines(defects),lines(coverage_gaps),lines(limits),lines(verified)
            source_evidence=[str(x.get('path') or '') if isinstance(x,dict) else str(x) for x in ([source_evidence] if isinstance(source_evidence,str) else source_evidence or [])]
            changed=office.review_interrupted(office.task(run['task_id']),run) if run.get('source_files') is not None else []
            if changed:
                raise ReviewSourceChanged('Project files changed during review; fresh QA is needed. Changed: '+', '.join(changed[:8])+(f' and {len(changed)-8} more' if len(changed)>8 else '')+'.')
            t=office.task(run['task_id']); checks=[c for c in run.get('browser_checks',[]) if c.get('target','implementation')=='implementation']
            # A design is looked at, not played (0160): every visual it delivered rendered in this review, its HTML presentation opened.
            design=t.get('deliverable_type')=='design'
            looked={e.get('path') for e in t.get('evidence',[]) if e.get('kind')=='render' and e.get('run_id')==run.get('id')}
            final=t.get('delivery_scope')=='final'
            if final:
                # The review of the final accumulates: no single run verified all of ten criteria, and each review started
                # again from zero on the same files. What earlier reviews verified on this unchanged build is carried.
                criteria=[str(c) for c in t.get('acceptance_criteria') or []]
                previous=office.final_build(t)
                build=office.final_build(t,read=run.get('source_files') or ())
                carried=office.final_verified(t,previous)
                mapped,rejected=office.verified_criteria(verified,len(criteria))
                new={n:x for n,x in mapped.items() if n not in carried}
                missing=[n for n in range(1,len(criteria)+1) if n not in carried and n not in mapped]
                # Reproduced, on a final: the review ends on a failing check, or cites source evidence. An earlier failed check
                # that was a script mistake does not make "acceptance is incomplete" a defect.
                if t.get('program'):
                    final_checks=[c for c in run.get('program_checks',[]) if c.get('program_identity')==programs.identity(t['program'])]
                    last_failed=bool(final_checks) and not final_checks[-1].get('passed') and final_checks[-1].get('failure_class')!='infrastructure'
                else: last_failed=bool(checks) and not checks[-1].get('passed')
                record=t.get('final_verification') or {}
                partials=record.get('partial_reviews',0) if record.get('build')==previous else 0
                said=lambda ns: ', '.join(str(n) for n in sorted(ns))
                if (new and not last_failed and not source_evidence and partials<FINAL_PARTIAL_REVIEWS
                        and (verdict!='pass' or run.get('final_pass_refused') and missing)):
                    run['verdict']=dict(verdict='partial',requested_verdict=verdict,summary=summary,defects=defects,coverage_gaps=coverage_gaps,design_comparison=design_comparison,
                                        source_files=office.review_sources(t,read=run.get('source_files') or ()),source_evidence=[],limits=limits,verified=verified,build=build,
                                        criteria_verified=[dict(number=n,criterion=criteria[n-1],line=x) for n,x in sorted(mapped.items())])
                    return (f'Verdict recorded: partial progress. Criteria {said(set(carried)|set(mapped))} of {len(criteria)} are verified on this build and kept'
                            +(f'; {said(missing)} remain, and the office queues the next review for them' if missing else '')
                            +'. The owner is not asked to change anything. Finish with a concise account of evidence and remaining limits.')
            # "Blocked" once meant two things: the deliverable could not be exercised, or it was exercised, its checks pass and
            # something else stayed unverified. The second kind sent a working first increment to Mara and back five times
            # over a criterion no tool could observe. An exercised increment is a pass that carries its unverified items
            # (the final solution's review closes them); the final solution tests each gap or names it as a limit.
            failed_check=any(not c.get('passed') for c in run.get('browser_checks',[]) if c.get('target','implementation')=='implementation') or any(not c.get('passed') and c.get('failure_class')!='infrastructure' for c in run.get('program_checks',[]))
            if verdict=='blocked' and not defects and not run.get('blocked_settled') and office.review_exercised(t,run) and (not failed_check or t.get('delivery_scope')=='final'):
                run['blocked_settled']=True
                if t.get('delivery_scope','task')!='final':
                    run['gaps_refused']=True   # the reviewer exercised it and found no defect: accepted with its gaps, not sent back for more
                    try: finish_review('pass',summary,[],coverage_gaps,design_comparison,source_evidence,limits,verified)
                    except ValueError: pass   # a pass is not possible either (a design comparison, a diagram): it stays blocked
                    else:
                        run['verdict']['requested_verdict']='blocked'
                        return ('Verdict recorded: pass. Changed from blocked: every check you ran on this increment passes and you demonstrated no defect, so the increment is accepted. '
                                'What you could not verify is kept as its coverage gaps and is verified with the final solution. Finish with a concise account of evidence and remaining limits.')
                else:
                    raise ValueError('The final solution ran and your checks pass, so it is not blocked. For each item you could not verify: test it now (browser_test origin="file" opens the page from disk, '
                                     'evaluate reads the page\'s state, run_program checks output), or, when no tool here can observe it (how it sounds or feels, a real device), move it to limits, which the customer is shown, and pass. '
                                     'Report changes_requested for a failure you reproduced. Call finish_review with blocked again only if neither is possible.')
            if verdict=='pass':
                own=[g for g in coverage_gaps if not str(g).lstrip().upper().startswith('FOLLOW-UP')]; promised=len(t.get('acceptance_criteria') or [])
                if not final and promised>1 and len(own)>promised//2 and not run.get('gaps_refused'):
                    run['gaps_refused']=True   # once: a second verdict with the same gaps is taken as it is
                    raise ValueError(INCREMENT_UNVERIFIED.format(gaps=len(own),criteria=promised))
                # A screenshot's existence is not proof its page loaded. Keep the latest
                # result per file/viewport, so a clean rerender can clear a failed attempt.
                renders={}
                for evidence in t.get('evidence',[]):
                    if evidence.get('kind')=='render' and evidence.get('run_id')==run.get('id'):
                        renders[(evidence.get('path'),evidence.get('width'),evidence.get('height'))]=evidence
                failures=[f'{e.get("path")}: '+ '; '.join(str(x) for x in e['errors'][:3]) for e in renders.values() if e.get('errors')]
                if failures:
                    raise ValueError('Rendered deliverables have unresolved loading errors: '+' | '.join(failures[:8])+'. A standalone asset render or a coverage-gap note does not verify the embedded presentation. Fix the loading problem and rerender the affected page; otherwise report blocked or demonstrated changes_requested.')
                if checks and checks[-1].get('errors'):
                    raise ValueError('The latest browser check reports page/resource errors. Rerun it after fixing them, or report blocked/changes_requested; do not pass these errors as coverage gaps.')
            if verdict=='pass' and t.get('delivery_scope')=='final':
                if coverage_gaps:raise ValueError('Resolve verification gaps before passing a final solution: test each one now, or move what no tool here can observe (how it sounds or feels, a real device) to limits, which the customer is shown. Partial results use delivery_scope=task.')
                office.require_final_delivery_ready(dict(t,review=dict(t.get('review') or {},coverage_gaps=coverage_gaps)))
                # One passing check once passed a final solution with three criteria. The final passes criterion by criterion.
                wanted=len(t.get('acceptance_criteria') or [])
                if len(limits)>max(1,wanted//2):
                    raise ValueError(f'{len(limits)} of {wanted} criteria are listed as limits. A limit is only what no tool here can observe (how it sounds or feels, a real device): test the rest with browser_test or run_program before passing the final solution.')
                if rejected:
                    raise ValueError('Each verified line says what you observed for that criterion (the action and the result you saw), one distinct line per criterion; a bare "ok" verifies nothing, '
                                     'and a line that says part of the criterion is unverified or was not tested does not verify it: leave that criterion out until you have observed all of it. Not counted: '
                                     +' | '.join(str(x)[:120] for x in rejected[:4]))
                if missing:
                    run['final_pass_refused']=True
                    raise ValueError(f'A final solution passes criterion by criterion: give verified with one line for each of its {wanted} acceptance criteria, numbered ("3: what you did and saw"), saying what you observed that shows it is met '
                                     f'(you gave {len(verified)}). '+(f'Earlier reviews of this unchanged build verified {said(carried)}. ' if carried else '')
                                     +'Still unverified: '+' | '.join(f'{n}: {criteria[n-1][:160]}' for n in missing)+'. '
                                     'A criterion you did not observe is not verified: test it now, or name it under limits when no tool here can observe it. '
                                     'If this review cannot finish them, end it with verdict blocked: what you verified is kept for the next review of this build.')
            if verdict=='pass': office.require_design_comparison(t,run,design_comparison)
            if verdict=='pass' and t.get('deliverable_type')=='document' and not t.get('preview') and not any(e.get('kind')=='tool_result' and e.get('name')=='read_file' for e in run.get('trace',[])):
                raise ValueError('Read the actual document before passing its content review. No browser preview is required for Markdown or text.')
            # Every diagram must render (0290): the architecture, a document or a design passes only when each of its diagrams draws.
            diagrams=office.diagram_results(office.task_diagram_files(t)) if verdict=='pass' else []
            broken=[r for r in diagrams if r['ok'] is False]
            if broken:
                raise ValueError(f'#{t["id"]} cannot pass while a diagram does not render: '+'; '.join(office.diagram_failure(r) for r in broken)
                                 +f'. Request changes instead: finish_review(verdict="changes_requested", defects=[each diagram with its error]) sends it back to {t["owner"]}.')
            if any(r.get('unchecked') for r in diagrams):
                raise ValueError('The office has not checked the diagrams of '+', '.join(dict.fromkeys(r['file'] for r in diagrams if r.get('unchecked')))+' for their current content: call finish_review again, and the office checks them first.')
            unjudged=office._unjudged(diagrams)
            if verdict=='pass' and t.get('deliverable_type','application')=='application' and not t.get('preview') and not t.get('program') and any(p.suffix.lower() in ('.html','.js','.mjs','.ts','.tsx','.jsx','.py','.go','.rs','.java','.sh') for p in office.workspace.rglob('*') if p.is_file() and not any(part.startswith('.') for part in p.relative_to(office.workspace).parts)):
                raise ValueError('Executable code has nothing runnable published. The owner must publish a preview (web) or a program (publish_program); report blocked until then.')
            if verdict=='pass' and t.get('program'):
                program_checks=[c for c in run.get('program_checks',[]) if c.get('program_identity')==programs.identity(t['program'])]
                if not program_checks or not program_checks[-1]['passed'] or not (program_checks[-1].get('expected_output') or programs.has_review_screen_evidence(program_checks[-1].get('terminal'))):
                    raise ValueError('A program pass needs passing run_program checks, including expect_output, an explicit assert_screen or a wait_for after input; a readiness-only wait is a startup smoke check. The latest check must pass.')
            if verdict=='pass' and design:
                visuals=office.delivered_visuals(t); missing=[p for p in visuals if p not in looked]
                if missing: raise ValueError('A design passes when every visual it delivered has been looked at in this review: render_file '+', '.join(missing[:20])+(f' and {len(missing)-20} more' if len(missing)>20 else '')+' and judge each picture before finish_review.')
                if not visuals and not looked and not any(e.get('kind')=='tool_result' and e.get('name')=='read_file' for e in run.get('trace',[])):
                    raise ValueError('Look at the design before passing it: render_file its visuals or its presentation (read_file a written specification) and judge what you see.')
                if t.get('preview') and (not checks or not checks[-1]['passed']):
                    raise ValueError(f'This design has an HTML presentation ({t["preview"]}): open it with browser_test (target=implementation; no click or keyboard step is needed, a design page is looked at, not played) and let that check pass before finish_review.')
            if verdict=='pass' and t.get('preview') and not design:
                if not checks or not checks[-1]['passed']: raise ValueError('A passing browser check is required.')
                steps=checks[-1]['steps']
                if (t.get('deliverable_type')!='document' and not any(x['action'] in INTERACTIONS and not x.get('passive') for x in steps)) or not any(x['action'] in CHECKS for x in steps):
                    raise ValueError('Exercise the app and assert its resulting behavior before passing. The latest implementation browser_test must pass and contain a click, fill, press, hold, drag, upload or download action plus an assert, text, count or visible check. Use press to send real browser keyboard input; dispatching events inside evaluate does not meet this requirement. Run that interaction check last, then call finish_review.')
            if verdict=='changes_requested' and not defects: raise ValueError('Provide concrete defects.')
            requested_verdict=verdict
            successful_reads={e.get('tool_call_id') for e in run.get('trace',[]) if e.get('kind')=='tool_result' and e.get('name')=='read_file' and not str(e.get('text','')).lstrip().lower().startswith(('error:','❌','error reading'))}
            read_paths={str(e.get('arguments',{}).get('path','')) for e in run.get('trace',[]) if e.get('kind')=='tool_call' and e.get('name')=='read_file' and e.get('tool_call_id') in successful_reads and isinstance(e.get('arguments'),dict)}
            source_paths=[]
            for path in source_evidence:
                p=office.path(path)
                relative=p.relative_to(office.workspace).as_posix()
                if not p.is_file() or not any(office.path(read)==p for read in read_paths if read):
                    raise ValueError('Source evidence must name a project file read in this review: '+relative+'. Use read_file with the same project-relative path supplied in source_evidence, then retry.')
                source_paths.append(relative)
            program_failure=any(not c.get('passed',False) and c.get('program_identity')==programs.identity(t.get('program') or {})
                and (c.get('failure_class')=='product' or (c.get('failure_class')!='infrastructure' and not c.get('error') and c.get('exit_code') not in (None,126,127))) for c in run.get('program_checks',[]))
            demonstrated=(program_failure or bool(source_paths)) if t.get('program') else (bool(design_comparison.strip()) or any(not c.get('passed',False) for c in checks) or bool(design and looked) or bool(source_paths))
            if final: demonstrated=last_failed or bool(source_paths)   # see above: the latest check, not any earlier one
            if verdict=='changes_requested' and t.get('deliverable_type','application')!='document' and not demonstrated:
                coverage_gaps=list(coverage_gaps)+list(defects);defects=[];verdict='blocked'
                summary='QA must reproduce or verify these findings before asking for implementation changes. '+summary
                # Changes requested with nothing reproduced, on a deliverable that ran and whose checks pass, is the same case as
                # a "blocked" that names no defect: an increment passes with its gaps, the final solution is sent back to test them.
                if not run.get('blocked_settled') and office.review_exercised(t,run) and (not failed_check or t.get('delivery_scope')=='final'):
                    return finish_review('blocked',summary,[],coverage_gaps,design_comparison,source_evidence,limits,verified)
            run['verdict']=dict(verdict=verdict,summary=summary,defects=defects,coverage_gaps=coverage_gaps,design_comparison=design_comparison,source_files=office.review_sources(t,read=run.get('source_files') or ()))
            run['verdict'].update(requested_verdict=requested_verdict,source_evidence=source_paths,limits=limits,verified=verified)
            if final: run['verdict'].update(build=build,criteria_verified=[dict(number=n,criterion=criteria[n-1],line=x) for n,x in sorted(mapped.items())])
            if diagrams: run['verdict']['diagrams']=dict(checked=len(diagrams),render=sum(r['ok'] is True for r in diagrams),**({'unavailable':unjudged} if unjudged else {}))
            return ('Verdict recorded: '+verdict+'. Changed from '+requested_verdict+': no demonstrated product failure; infrastructure failures are coverage gaps. Read the affected source and supply source_evidence, or reproduce with run_program/browser_test. ' if requested_verdict!=verdict else 'Verdict recorded. ')+'Finish with a concise account of evidence and remaining limits.'+(f' The office could not judge every diagram ({unjudged}): say so among the limits.' if unjudged else '')
        @tool
        def ask_customer(question: str, choices: list[str]=[]) -> str:
            """Ask only about product requirements, scope or design preferences. Never ask for debugging, technical repair, retry permission or internal implementation decisions; coordinate those within the team."""
            if a['name']!='Theo': raise ValueError('Theo owns customer questions.')
            # The customer sees each choice as a button: a string made one button per character, an object printed as code.
            if choices is None: choices=[]
            if not isinstance(choices,list) or any(not isinstance(c,str) or not c.strip() for c in choices):
                raise ValueError('choices must be a list of short answers, for example ["Yes", "No"]; use [] for an open question.')
            choices=[c.strip() for c in choices]
            if run.get('kind') in ('orchestration','review','peer_review','meeting','audit'):
                raise ValueError('Technical recovery is team-owned. Consult a specialist and revise the repair plan; do not ask the customer to supervise it.')
            if not question.strip(): raise ValueError('Provide a question.')
            if any(str(x.get('question') or '').strip()==question.strip() and x.get('answer') is None and not x.get('answered') for x in office.project.get('customer_questions') or []):
                raise ValueError('This question is already before the customer: do not repeat it; go on with your best assumption and say which.')
            q=dict(id=uuid.uuid4().hex,question=question.strip(),choices=choices,created=now())
            if run.get('kind')=='task' and run.get('task_id') and office.task(run['task_id']).get('feedback_for') is not None:
                q['feedback_task_id']=run['task_id'];q['feedback_task_version']=run.get('task_version')
            if office.project.get('intent'): q['advisory']=True; q['team']=True   # the customer gave their request through Cleo: a question of the team's is advice, never a wait
            office.project.setdefault('customer_questions',[]).append(q);office._save()
            if q.get('advisory'): return 'Question shown to the customer. '+customer_delegate.ASKED_ADVISORY
            return ('Question presented to the customer. The room now waits for the answer: nothing new starts (work under way finishes) until the customer answers. '
                    'Do not repeat the question. Finish this run with what does not depend on the answer; create the dependent tasks after it comes.')
        @tool
        def resolve_review(action: str, rationale: str, instructions: str) -> str:
            """Architect-only escalation resolution: retest with a concrete QA plan, repair with concrete implementation instructions, or hold with an internal reason."""
            escalation=office.task(run['task_id']) if run.get('task_id') else {}
            if a['name']!='Mara' or not escalation.get('escalation_for'): raise ValueError('Only the architect working on an escalation can resolve it.')
            if action not in ('retest','repair','hold'): raise ValueError('Choose retest, repair, or hold.')
            if not rationale.strip() or not instructions.strip(): raise ValueError('Provide rationale and concrete next instructions.')
            t=office.task(escalation['escalation_for'])
            if t['state']!='review' or escalation.get('escalation_version')!=t['version']: raise ValueError('Original task has moved; do not override newer work.')
            if recovery_exhausted(t) and action!='hold': raise ValueError('Three automatic recovery attempts exhausted; record a revised plan or hold. Theo must revise the repair plan and resume through manage_task.')
            # Retire this decision before dispatching the next phase; sibling decisions
            # are invalidated by the parent version change.
            escalation.update(state='done',accepted_by='team')
            t.pop('team_hold',None)
            if action=='retest':
                office.queue_review(t['id'],author=a['name'])
                t.update(qa_guidance=instructions,error='')
            elif action=='repair': office.request_changes(t['id'],instructions,author=a['name'])
            else: t['team_hold']=instructions
            t['technical_decision']=dict(actor=a['name'],time=now(),action=action,rationale=rationale,instructions=instructions)
            office.event(a['name'],f'Internal QA decision for #{t["id"]}: {action}. {rationale}','review')
            run['resolution']=action;office._save()
            return 'Internal decision recorded: '+action
        @tool
        def execute_command(command: str) -> str:
            """Run a command with AbstractCore in an OS sandbox confined to the project."""
            result=programs._execute(['/bin/sh','-c',command],office.workspace,'',7200,
                              network_enabled=office.project.get('program_network_enabled',False),protected_ports=office.protected_office_ports(),
                              refused=[str(office.workspace/name) for name in ('.office.json','accepted-builds','approved-designs','dossier')])
            # Preserve the command tool's response contract while sharing the
            # program runner's file, environment and network boundaries.
            result.update(success=result.get('exit_code')==0 and not result.get('timed_out') and not result.get('error'),
                          output=result.get('stdout','')+result.get('stderr',''),
                          sandbox=dict(kind=programs.host_sandbox_kind(),label=result.get('sandbox')))
            return json.dumps(result)
        @tool(when_to_use='After the base passes: the whole round of content in one call. Units are new files; core items and fixes change an existing file.')
        def plan_items(items: list[dict]) -> str:
            """Plan the content of the product: each item {title, kind, owner, file, build, after?} becomes a task built in parallel; [] when the base already covers the brief."""
            if run['kind'] not in ('chat','audit'): raise ValueError('The content is planned in a board review or in a conversation with the customer.')
            return office.plan_items(a['name'],run,items)
        plan_items._tool_definition.parameters['items']['items']=copy.deepcopy(content_plan.PLAN_ROW)
        plan_items._tool_definition.parameters['items']['description']=('Each item: title; kind (a kind of the content interface, or "core", or "fix"); owner (Linus, Ada or Mara); '
            'file (the new file of a unit, or the existing file a core item or fix changes); build (two to five sentences with numbers and the check that shows it works); '
            'after (optional: titles of items of this call it needs, for assemblers).')
        @tool(when_to_use='Assign a piece of the product with acceptance criteria and real dependencies. A project starts with Mara’s architecture (architecture=true) and Ada’s first design; application tasks follow the team review. Final: Theo’s integrated product.')
        def create_task(title: str = '', owner: str = '', context: str = '', dependencies: list[int] = [], deliverable_type: str = 'application', audience: str = '', acceptance_criteria: list[str] = [], input_paths: list[str] = [], architecture: bool = False, independent_of_architecture: bool = False, independence_reason: str = '', delivery_scope: str = 'task', output_paths: list[str] = [], review_mode: str = 'independent') -> str:
            """Delegate a focused deliverable. Theo may use handoff for an internal unpublished source component; published or named integration applications require independent QA."""
            parent=run.get('task_id')
            if run['kind'] in ('dm','review','meeting'): raise ValueError('This conversation cannot create tasks; send a recommendation.')
            dependencies=task_numbers(dependencies,'dependencies')
            if parent and office.task(parent).get('parent'): raise ValueError('Delegation depth reached. Complete this task directly.')
            flags=[]
            for name,value in (('architecture',architecture),('independent_of_architecture',independent_of_architecture)):
                if isinstance(value,str) and value.strip().lower() in ('true','false'): value=value.strip().lower()=='true'
                if not isinstance(value,bool): raise ValueError(f'{name} must be true or false.')
                flags.append(value)
            if not str(owner or '').strip(): raise ValueError('Choose an owner for the task.')
            if not flags[0] and not str(title or '').strip(): raise ValueError('Give this task a title. The office names only architecture tasks.')
            task=office.create_team_task(run,a['name'],title,owner,context,dependencies=dependencies,deliverable_type=deliverable_type,audience=audience or None,acceptance_criteria=acceptance_criteria,input_paths=input_paths,
                                         architecture=flags[0],independent_of_architecture=flags[1],independence_reason=independence_reason,delivery_scope=delivery_scope,output_paths=output_paths,review_mode=review_mode)
            run['children']=run.get('children',0)+1; run.setdefault('created_task_ids',[]).append(task['id'])
            a['pending_notes'].append(f'Assigned #{task["id"]}: {task["title"]} to {task["owner"]}.')
            return json.dumps(task_packet(task,brief=True),ensure_ascii=False)
        @tool
        def delegate_feedback(instructions: str, expected_target_version: int = -1) -> str:
            """Delegate feedback to its application task; for legacy feedback inspect the current task and preview, then specify its version."""
            if a['name']!='Theo' or run.get('kind')!='task' or not run.get('task_id'):
                raise ValueError('Only Theo working on a customer feedback task can delegate it.')
            return office.delegate_feedback(run,instructions,expected_target_version)
        @tool
        def consult_specialist(recipient: str, question: str, task_id: int = 0) -> str:
            """Ask a focused question, optionally anchored to a same-project task_id. Busy teammates answer later; anchored advisory sandbox checks do not grant QA authority."""
            if run.get('kind') in ('dm','meeting','consultation'): raise ValueError('This conversation cannot start another consultation.')
            if not str(question).strip(): raise ValueError('Provide a focused question.')
            with office.lock:
                office._guard(a,run)
                if office.paused(): return 'Room paused; no consultation started. Continue this question after resume.'
                if recipient not in office.team() or recipient==a['name']: raise ValueError(customer_delegate.NOT_ON_TEAM if recipient==customer_delegate.NAME else 'Choose another teammate.')
                if recipient in run.get('consulted',[]): raise ValueError('You already consulted this teammate during this run.')
                if type(task_id) is not int or task_id<0: raise ValueError('Choose a valid task_id.')
                anchor=task_id or run.get('task_id')
                if anchor:
                    try: topic=office.task(anchor)
                    except StopIteration: raise ValueError('Consultation task not found in this project.')
                    if topic['state']=='cancelled': raise ValueError('Cannot consult on a cancelled task.')
                specialist=office.agents[recipient]
                run.setdefault('consulted',[]).append(recipient)
                dm=dict(id=uuid.uuid4().hex,time=now(),sender=a['name'],recipient=recipient,text=str(question),status='reading',consultation=True,parent_run_id=run['id'],task_id=anchor,task_version=topic['version'] if anchor else None)
                office.dms.append(dm);office.say(a,'To '+recipient+': '+str(question))
                if specialist['busy'] or specialist['target'] or specialist.get('visit') or any(recipient in (m['a'],m['b']) for m in office.meetings):
                    # A busy teammate answers when free (0330): the asker continues, and the reply reaches their next turn or run.
                    dm.update(status='waiting',queued=True); office._save()
                    return (f'{recipient} is busy: your question is queued. {recipient} answers when free; the reply reaches your next turn or your next run as a message. '
                            'Continue with the work that does not depend on it.')
                grounded=run.get('kind')=='orchestration'
                subrun=office._start(specialist,office.consultation_topic(a['name'],question),'consultation',task_id=anchor,extra={'consultation_dm':dm['id'],'parent_run_id':run['id'],'grounded_consultation':grounded},defer=True)
                office.consultation_parents[subrun['id']]=run
                if grounded:
                    # Theo's consultation during a diagnosis: he walks to the specialist's desk (0330), no meeting space needed.
                    dm['place']='desk'; office._walk(a,(specialist['x']+1.1,specialist['z']))
            started=False
            try:
                while grounded:
                    with office.lock:
                        office._guard(a,run)
                        if not a['target']: break
                    threading.Event().wait(.05)
                started=True
                office._run(specialist,subrun,request_message(subrun['trace'][0]))
            finally:
                with office.lock:
                    if not started:
                        subrun.update(status='stopped',error='Consultation interrupted before arrival.',finished=now())
                        specialist.update(busy=False,task_id=None);office.run_credentials.pop(subrun['id'],None)
                        office.consultation_parents.pop(subrun['id'],None)
                    if dm['status']=='reading' and subrun['status']!='parked': dm['status']='failed'
                    if grounded: office._walk(a,a['home'])
                    office._save()
            with office.lock:
                office._guard(a,run)
                if subrun['status']=='parked': return recipient+' paused with the room. Their answer is saved and will be delivered after resume.'
                if subrun['status']!='completed':
                    dm['status']='failed';office._save()
                    raise ValueError('Consultation with '+recipient+' failed: '+str(subrun.get('error') or subrun['status']))
                run.setdefault('consulted_success',[]).append(recipient)
                office._save()
                return recipient+' replied: '+subrun['result']+'\nThis is advice; verify claims independently.'
        @tool(when_to_use='question: one answer. handoff: notify the assigned owner; unmatched workers ask Theo to plan. Theo must create_task/revise_task first for new work. No QA handoff to Riley. invite: meet about the task.')
        def send_dm(recipient: str, message: str, task_id: int = 0, purpose: str = '') -> str:
            """Message a teammate about one task (task_id, required) with a purpose: question, handoff or invite."""
            if run['kind'] in ('dm','review','meeting'): raise ValueError('Reply in your final answer; do not start another message chain.')
            return office.send_dm(a['name'],recipient,message,run=run,task_id=task_id,purpose=purpose)
        @tool
        def go_talk_to(recipient: str, topic: str, task_id: int = 0) -> str:
            """Meet a teammate at the center about one task (task_id, required) after current work. Each participant speaks for themselves; the meeting ends with a decision or action items."""
            if run['kind'] in ('dm','review','meeting'): raise ValueError('Finish this conversation first.')
            if isinstance(task_id,str): task_id=task_id.strip().lstrip('#')
            if task_id in (None,'',0,'0'): raise ValueError('A meeting is about a task: give task_id. It ends with a decision or action items for that task; to settle a quick question, use consult_specialist.')
            with office.lock:
                try: t=office.task(task_id)
                except (StopIteration,ValueError,TypeError): raise ValueError(f'There is no task #{task_id} on the board.')
                return office._queue_talk(a['name'],recipient,t,topic)
        @tool(when_to_use='A design on the wall is obsolete: an earlier take a later design replaced, a study or audit whose purpose is served, a direction the customer moved away from. Ada and Theo only.')
        def retire_design(reason: str, task_id: int = 0, path: str = '') -> str:
            """Take an obsolete design off the wall: task_id for every design of that task, or path for one print. The reason (a sentence) is shown to the customer under Previous designs, who can restore it."""
            return office.retire_design(a['name'],task_id=task_id,path=path,reason=reason)
        @tool(when_to_use='A decision or convention the whole team must know and keep to (a file layout, a key name, a palette rule, a test hook); not task status, which belongs in report_progress.')
        def whiteboard_write(text: str) -> str:
            """Leave a short team note on the whiteboard: a decision or convention everyone must follow. Every teammate reads the latest notes in PROJECT STATUS."""
            if not text.strip(): raise ValueError('Write a note first.')
            # The note is on the board now. It used to appear when the avatar reached the board, which waits until its owner is
            # idle: a customer's instruction once reached the team 31 minutes after the manager wrote it down.
            with office.lock:
                office.notes.append({'agent':a['name'],'text':text,'time':now()}); office.event(a['name'],'Posted a team note.','note')
                a['pending_notes'].append(text); office._save()
            return 'Note posted: every teammate reads it from their next turn.'
        @tool
        def create_replacement(dependency_id: int, context: str) -> str:
            """Create or reuse the replacement for a cancelled dependency of this stalled task."""
            if run.get('kind')!='orchestration' or not run.get('task_id'): raise ValueError('Only task recovery can create a replacement.')
            if office.content_planned() and office.base_accepted(): raise ValueError(content_plan.AFTER_BASE)
            office._guard(a,run)
            parent=office.task(run['task_id']); old=office.task(dependency_id)
            if dependency_id not in parent.get('dependencies',[]) or old.get('state')!='cancelled' or old.get('superseded_by') or not context.strip(): raise ValueError('Choose a cancelled dependency and explain the replacement.')
            existing=next((t for t in office.tasks if t.get('recovery_replacement_for')==dependency_id and t.get('recovery_parent')==parent['id'] and t['state']!='cancelled'),None)
            if existing: return 'Existing replacement task #'+str(existing['id'])
            item=office.create_task('Replace: '+old['title'],owner=old['owner'],created_by=a['name'],context=context,dependencies=list(old.get('dependencies',[])),state='todo',deliverable_type=old.get('deliverable_type','application'),audience=old.get('audience'),acceptance_criteria=old.get('acceptance_criteria'),input_paths=old.get('input_paths'))
            item.update(recovery_replacement_for=dependency_id,recovery_parent=parent['id']);office._save()
            return 'Replacement task #'+str(item['id'])
        @tool
        def resolve_stall(action: str, rationale: str, replacement: str = '', replacement_ids: list[int] = []) -> str:
            """Choose retry, retest, replan, narrow or hold. For replan supply replacement_ids in the order of unavailable dependencies. For narrow supply one reviewable step in replacement."""
            if run.get('kind')!='orchestration': raise ValueError('Only the assigned manager recovery can resolve this stall.')
            return office.resolve_stall(run,action,rationale,replacement,task_numbers(replacement_ids,'replacement_ids'))
        @tool(when_to_use='Declare the actual product entry. Commands are argument lists without a shell; use /usr/bin/env NAME=value executable for explicit environment settings. toolchain is an executable check such as cargo --version, never a language label.')
        def publish_program(command: str, instructions: str, build_command: str = '', timeout_seconds: int = 60, toolchain: str = '', setup_command: str = '', lock_files: list[str] = []) -> str:
            """Publish the product's executable entry and setup/build contract for sandboxed QA."""
            programs.parse_command(command)
            if build_command.strip(): programs.parse_command(build_command)
            environment=programs.environment_contract(dict(toolchain=toolchain,setup_command=setup_command,lock_files=lock_files))
            programs.validate_toolchain(environment,office.workspace)
            if not instructions.strip(): raise ValueError('Tell the customer and QA what to try: arguments, input and expected behaviour.')
            tid=run.get('task_id')
            if not tid: raise ValueError('Create an implementation task first.')
            with office.lock:
                programs.validate_published_lock_files(environment,office.workspace)
                t=office.task(tid); t.update(program=dict(command=command.strip(),build_command=build_command.strip(),instructions=instructions.strip(),timeout_seconds=max(1,min(int(timeout_seconds),programs.MAX_TIMEOUT)),environment=environment),review_instructions=instructions,modified=now())
                office._save()
            return 'Program published for QA and the customer: '+command.strip()
        @tool(when_to_use='Test a publish_program entry; args appends arguments. Set task_id for another published task in this room: diagnostic evidence only, never QA credit for either task. Use run_check for unpublished diagnostics.')
        def run_program(args: list[str] = [], stdin: str = '', expect_output: str = '', expect_exit: int = 0, timeout_seconds: int = 0, terminal_actions: list[dict] = None, terminal_rows: int = 24, terminal_cols: int = 80, environment_variables: dict[str,str] = None, observe_files: list[str] = None, task_id: int = 0, then: list[dict] = None, save_files: list[str] = None) -> str:
            """Test the published entry in a disposable sandbox copy. Separate calls share no files: list later invocations in then to test state kept between runs (a saved file or database)."""
            tid=run.get('task_id')
            if not tid: raise ValueError('Running a program requires a task.')
            if type(task_id) is not int or task_id < 0: raise ValueError('task_id must be a nonnegative integer; 0 selects the current task.')
            target_id=task_id or tid
            cross_task=target_id!=tid
            with office.lock:
                task=office.task(tid)
                if 'run_program' not in allowed_tools(a,run,task): raise ValueError('Program execution is not enabled for this role and run.')
                office._guard(a,run)
                target=next((t for t in office.tasks if t['id']==target_id),None)
                if target is None: raise ValueError(f'No task #{target_id} exists in this room. Use project_info to find its published task ID.')
                if cross_task and target.get('state')=='cancelled': raise ValueError('A cancelled task cannot be selected as a program target.')
                program=copy.deepcopy(target.get('program'))
                advisory=run.get('kind')=='consultation'
                outside=run.get('kind')==customer_delegate.RUN_KIND   # the customer's delegate uses the product: nothing of it is recorded on the task
                source_before=office.review_sources(target) if advisory or cross_task else None
                source_version=target.get('version',0)
            if not program: raise ValueError(f'No program is published for task #{target_id}. Its owner declares it with publish_program; to inspect another existing entry, pass its same-room task_id to run_program.')
            kept=f'{len(run.get("trace",[])):03d}-{uuid.uuid4().hex[:6]}' if save_files else ''
            report=programs.run(office.workspace,program,args,stdin,timeout_seconds or None,expect_output,expect_exit=expect_exit,network_enabled=office.project.get('program_network_enabled',False),protected_ports=office.protected_office_ports(),terminal_actions=terminal_actions,terminal_rows=terminal_rows,terminal_cols=terminal_cols,environment_variables=environment_variables,observe_files=observe_files,then=then,keep_files=save_files,keep_to=office.workspace/RUN_OUTPUT/kept)
            for item in report.get('kept_files') or []:
                if not item.get('error'): item['saved_as']=f'{RUN_OUTPUT}/{kept}/{item["path"]}'   # open it with browser_test(page=...) or read_file; a later run keeps its own copy
            with office.lock:
                office._guard(a,run)
                report['program_identity']=programs.identity(program)
                current=office.task(tid)
                if cross_task:
                    target_now=next((t for t in office.tasks if t['id']==target_id),None)
                    stale=(target_now is None or target_now.get('state')=='cancelled' or target_now.get('version',0)!=source_version
                           or programs.identity(target_now.get('program') or {})!=report['program_identity']
                           or source_before!=office.review_sources(target_now,read=source_before))
                    report.update(diagnostic=True,executing_task_id=tid,source_task_id=target_id,source_task_version=source_version,
                                  source_files=source_before,stale=stale,
                                  evidence_scope='Cross-task observation only; does not approve either task or satisfy their independent review.')
                    if advisory: report['advisory']=True
                elif advisory:
                    report.update(advisory=True,source_files=source_before,stale=(source_before!=office.review_sources(current,read=source_before) or programs.identity(current.get('program') or {})!=report['program_identity']))
                elif programs.identity(current.get('program') or {})==report['program_identity'] and not outside:
                    if report.get('failure_class')=='infrastructure':
                        current['environment_status']=dict(status='blocked',program_identity=report['program_identity'],stage=report.get('failure_stage'),cached=report.get('infrastructure_cached',False),retryable=report.get('infrastructure_retryable',True),owner='Theo',next_step='Assign one environment repair on this task; inspect the failed setup and change its cause before repeating the same program.',run_id=run['id'])
                    else: current.pop('environment_status',None)
                if not advisory and not cross_task: run.setdefault('program_checks',[]).append(report)
                trace=run.setdefault('trace',[]); index=len(trace)
                trace.append(dict(kind='program_report',time=now(),report=copy.deepcopy(report)))
                brief=programs.compact_report(report,run['id'],index)
                if not advisory and not outside: office.task(tid).setdefault('evidence',[]).append(dict(kind='diagnostic' if cross_task else 'program',run_id=run['id'],time=now(),result=json.dumps(brief)))
                office._save()
            return json.dumps(brief)
        @tool(when_to_use='Run disposable diagnostics; add terminal_actions only for an interactive program. Commands are argument lists without a shell; use /usr/bin/env NAME=value executable for environment settings. Use run_program for the published product.')
        def run_check(command: str, args: list[str] = [], stdin: str = '', expect_output: str = '', expect_exit: int = 0, timeout_seconds: int = 60, build_command: str = '', toolchain: str = '', setup_command: str = '', lock_files: list[str] = [], terminal_actions: list[dict] = None, terminal_rows: int = 24, terminal_cols: int = 80, observe_files: list[str] = None, environment_variables: dict[str,str] = None) -> str:
            """Run disposable diagnostics without publishing or counting as product QA. observe_files captures final existence/content of up to 20 workspace paths."""
            tid=run.get('task_id')
            if not tid: raise ValueError('A diagnostic requires an assigned task.')
            with office.lock:
                task=office.task(tid)
                if 'run_check' not in allowed_tools(a,run,task): raise ValueError('Diagnostic execution is not enabled for this role and run.')
                office._guard(a,run)
                workspace=office.workspace
                network=office.project.get('program_network_enabled',False)
                ports=office.protected_office_ports()
                advisory=run.get('kind')=='consultation'
                source_before=office.source_manifest() if advisory else None
            programs.parse_command(command)
            if build_command.strip(): programs.parse_command(build_command)
            environment=programs.environment_contract(dict(toolchain=toolchain,setup_command=setup_command,lock_files=lock_files))
            program=dict(command=command.strip(),build_command=build_command.strip(),environment=environment)
            report=programs.run(workspace,program,args,str(stdin),timeout_seconds,expect_output,expect_exit=expect_exit,network_enabled=network,protected_ports=ports,terminal_actions=terminal_actions,terminal_rows=terminal_rows,terminal_cols=terminal_cols,observe_files=observe_files,environment_variables=environment_variables)
            report['filesystem_changes_retained'] = False
            with office.lock:
                office._guard(a,run)
                if advisory:
                    report.update(advisory=True,source_files=source_before,stale=source_before!=office.source_manifest(),program_identity=programs.identity(program))
                trace=run.setdefault('trace',[]); index=len(trace)
                trace.append(dict(kind='diagnostic_report',time=now(),report=copy.deepcopy(report)))
                brief=programs.compact_report(report,run['id'],index)
                if not advisory: office.task(tid).setdefault('evidence',[]).append(dict(kind='diagnostic',run_id=run['id'],time=now(),result=json.dumps(brief)))
                office._save()
            return json.dumps(brief)
        @tool
        def publish_preview(entry: str, instructions: str) -> str:
            """Attach an existing HTML entry file and human testing instructions to this task."""
            p=office.path(entry)
            if p.relative_to(office.workspace).parts[0] in RESERVED_DIRS: raise ValueError('Publish the working artifact, not an accepted reference or archived build.')
            if not p.is_file() or p.suffix.lower()!='.html': raise ValueError('Provide an existing .html file.')
            tid=run.get('task_id')
            if not tid: raise ValueError('Create an implementation task first.')
            with office.lock:
                t=office.task(tid); t.update(preview=str(p.relative_to(office.workspace)),review_instructions=instructions,modified=now())
                office._save()
            return 'Preview ready for human review: '+entry
        # AbstractCore currently maps the postponed annotation list[dict] to
        # array<string>. Override its generated contract to match the browser runner.
        run_program._tool_definition.parameters['environment_variables']={
            'type':'object','maxProperties':64,'additionalProperties':{'type':'string'},
            'description':'Optional per-run application environment, applied inside the sandbox only to the published entry. Names must be identifiers; sandbox and interpreter controls are reserved. Tool arguments are saved in the private run trace.'}
        run_program._tool_definition.parameters['terminal_actions']={
            'type':'array','maxItems':TERMINAL_MAX_ACTIONS,
            'description':'Optional interactive terminal script. Omit it (or pass []) for a non-interactive command: the run then captures the whole output without a terminal. wait_for and assert_screen text is literal, never a pattern. When the script ends and the program is still running, end-of-input (Ctrl+D) is sent once; a program that ignores it is stopped at timeout_seconds. First wait_for the application ready screen, then send literal text and use {"action":"press","key":"Enter"} to submit. Use build_command/setup_command to prepare dependencies before the interaction timeout; input sent during startup may be lost. wait_for waits for screen text and records its observation; assert_screen checks visible text immediately. Either supplies screen evidence; a redundant assert_screen after a successful wait_for is unnecessary. For response verification, an observation matching ANY substring of sent text may only be input display, including an answer quoted in the prompt. Ask a question or transformation without including the expected answer in input, then observe the result. Input assertions can still test input widgets; static text does not prove a response. Send the application quit action before wait_exit, which only observes exit. This tests terminal behavior, not visual aesthetics.',
            'items':{'type':'object','properties':{
                'action':{'type':'string','enum':['send','press','wait_for','assert_screen','wait_exit']},
                'key':{'type':'string','enum':list(TERMINAL_KEYS)},'text':{'type':'string','maxLength':4096},'timeout':{'type':'number','exclusiveMinimum':0,'description':'Seconds to wait, not milliseconds; default 5. The overall timeout_seconds bounds all steps together.'}},'required':['action'],'additionalProperties':False}}
        run_check._tool_definition.parameters['terminal_actions']=copy.deepcopy(run_program._tool_definition.parameters['terminal_actions'])
        run_program._tool_definition.parameters['then']={
            'type':'array','maxItems':programs.THEN_LIMIT,
            'description':'Further invocations of the same entry, run in order after the first one passes, each a new process in the SAME disposable copy: '
                          'what an earlier invocation saved (a database, a file) is there for the next. The check passes only if every invocation passes; '
                          'the report lists each one and names the first that failed. Example: args ["add","milk"] first, then [{"args":["list"],"expect_output":"milk"}].',
            'items':{'type':'object','properties':{
                'args':{'type':'array','items':{'type':'string'},'description':'Arguments appended to the published command for this invocation.'},
                'stdin':{'type':'string'},'expect_output':{'type':'string','description':'Text this invocation must print.'},
                'expect_exit':{'type':'integer','default':0},
                'terminal_actions':copy.deepcopy(run_program._tool_definition.parameters['terminal_actions'])},'additionalProperties':False}}
        run_program._tool_definition.parameters['task_id']['description']='0 (default) runs this task\'s entry; another same-room task ID is diagnostic evidence only.'
        run_program._tool_definition.parameters['save_files']['description']=('Up to 20 files the program writes (a report, an export, a generated page) to keep after the run: each is copied to '
            +RUN_OUTPUT+'/<this run>/<path>; the result gives each file\'s saved_as, which browser_test(page=<saved_as>) opens and read_file reads. The run itself happens in a disposable copy.')
        run_program._tool_definition.parameters['observe_files']['description']='Up to 20 project-relative paths whose final existence and content (after every invocation) are captured.'
        edit_file._tool_definition.parameters['diff']['description']='Single-file unified diff with ---/+++ headers and numbered @@ -old,count +new,count @@ hunks; not *** Begin Patch. Alternatively use exact pattern and replacement.'
        browser_test._tool_definition.parameters['actions']={
            'type':'array','maxItems':30,
            'description':('One object per step, run in order; each action takes ONLY the keys listed for it. '+actions_reference()
                           +' Example: [{"action":"click","selector":"#start"},{"action":"press","key":"Enter"},{"action":"text","selector":"#score","value":"10"},'
                           '{"action":"assert","expression":"window.game.state.phase","expected":"playing"}]. A passing QA test needs at least one interaction ('+'/'.join(INTERACTIONS)+') and one check ('+'/'.join(CHECKS)+').'),
            'items':{'type':'object','properties':{
                'action':{'type':'string','enum':list(ACTION_KEYS),'description':'The step kind; see the actions description for its keys.'},
                'selector':{'type':'string','description':KEY_USES['selector']},'role':{'type':'string','description':KEY_USES['role']},'name':{'type':'string','description':KEY_USES['name']},
                'key':{'type':'string','description':KEY_USES['key']},'value':{'description':KEY_USES['value']},
                'expected':{'type':['string','number','boolean','null','array','object'],'description':KEY_USES['expected']},'expression':{'type':'string','description':KEY_USES['expression']},
                'width':{'type':'integer','description':KEY_USES['width']},'height':{'type':'integer','description':KEY_USES['height']},'ms':{'type':'integer','description':KEY_USES['ms']},
                'reducedMotion':{'type':'string','enum':['reduce','no-preference'],'description':KEY_USES['reducedMotion']},
                'every':{'type':'integer','description':KEY_USES['every']},
                'to':{'type':'string','description':KEY_USES['to']},'position':{'type':'string','enum':['before','center','after'],'description':KEY_USES['position']},
                'last':{'type':'integer','description':KEY_USES['last']},'times':{'type':'integer','description':KEY_USES['times']},'until':{'type':'string','description':KEY_USES['until']},'step':{'type':'string','description':KEY_USES['step']},
                'path':{'type':'string','description':KEY_USES['path']}},'required':['action'],'additionalProperties':False}}
        if run.get('kind')=='task':
            browser_test._tool_definition.parameters['inspect_frame']={'type':'boolean','default':False,
                'description':'For visible changes, show the final browser image on your next turn. Includes the preceding requested image from this run if available. Omit for data checks.'}
        else:
            browser_test._tool_definition.parameters.pop('inspect_frame',None)
        browser_test._tool_definition.parameters['target']={'type':'string','enum':['implementation','approved_design'],'default':'implementation'}
        browser_test._tool_definition.parameters['page']={'type':'string','default':'','description':'Optional: a page of this project to open instead of the published entry, with its query: '
            '"index.html?stage=2&god=1" (the URL switches of the content interface) or "'+RUN_OUTPUT+'/report.html" (a page a program run wrote, kept with run_program save_files).'}
        browser_test._tool_definition.parameters['origin']={'type':'string','enum':['site','file'],'default':'site',
            'description':'site: the hosted preview (default). file: the same entry opened from disk as file://, as a double-clicked file; use it when the product must run without a server. Module scripts, fetch and storage then behave as they do from disk, and their failures are reported. The report names the origin observed.'}
        finish_review._tool_definition.parameters['verdict']['description']='pass: the checks passed; an increment whose checks pass is a pass with its unverified items in coverage_gaps. blocked: the deliverable could not be exercised. changes_requested: a failure you reproduced.'
        finish_review._tool_definition.parameters['source_evidence']['description']='Project-relative file paths successfully read in this review that directly demonstrate the listed defects; infrastructure failures alone are not product defects.'
        finish_review._tool_definition.parameters['coverage_gaps']['description']='Behavior you could have tested and did not. An increment may pass with these; the final solution may not.'
        finish_review._tool_definition.parameters['verified']['description']='Final solution only: one line per criterion you verified, starting with its number ("3: pressed P, the ship froze"). Kept for later reviews of the same build.'
        finish_review._tool_definition.parameters['limits']['description']='Behavior no tool here can observe (how it sounds or feels, a real device). Shown to the customer with the result; never a reason to block.'
        send_dm._tool_definition.parameters['purpose']={'type':'string','enum':list(DM_PURPOSES),'default':'question'}
        send_dm._tool_definition.parameters['task_id']['description']='The task this message moves forward (#N on the board). Required.'
        go_talk_to._tool_definition.parameters['task_id']['description']='The task the meeting is about (#N on the board). Required.'
        for name,text in (('architecture','true: Mara\'s architecture task (docs/architecture.md from the spec); pass the product acceptance criteria. The office sets its title and type.'),
                          ('title','What the task delivers, distinct from every open task: a title that repeats an open task, or a file the same owner\'s open task already produces, is refused (add to that task instead).'),
                          ('independent_of_architecture','Legacy annotation for an independent experiment; it opens no exception to the initialization, and dependencies are explicit. If true, supply independence_reason.'),
                          ('dependencies','Only tasks whose results this task actually consumes (#N). Dependencies may connect design, research and implementation in either direction; avoid cycles and declare needed inputs.'),
                          ('independence_reason','Why the task does not need the architecture; recorded on the task.'),
                          ('deliverable_type','What the task delivers, which decides how QA accepts it. application: a web app or program people use (QA plays it). '
                           'design: visual assets, art direction, specimen sheets, a design presentation (Ada\'s work; QA looks at every visual). '
                           'document: Markdown or text such as research or specifications (QA reads it).')):
            create_task._tool_definition.parameters[name]['description']=text
        create_task._tool_definition.parameters['owner']['enum']=list(self.team())
        create_task._tool_definition.parameters['owner'].pop('default',None)  # required on both branches
        create_task._tool_definition.parameters['title']['description']+=' Required unless architecture=true.'
        for key,(low,high) in zip(('width','height'),RENDER_VIEWPORT):
            render_file._tool_definition.parameters[key].update(minimum=low,maximum=high,
                description=f'Viewport {key} in whole pixels, {low} to {high}. Only the visible area is captured.')
        task_experiments._tool_definition.parameters['experiment_id']['description']='Copy the full experiment ID including its numeric suffix. A run ID with several checks returns a choice of records.'
        create_task._tool_definition.parameters['deliverable_type']['enum']=list(DELIVERABLE_TYPES)
        create_task._tool_definition.parameters['delivery_scope'].update(
            enum=['task','final'], description='task is an intermediate increment; final is the complete integrated customer solution proposed by Theo.')
        create_task._tool_definition.parameters['review_mode'].update(
            enum=['independent','handoff'], description='independent requests QA; handoff is only for eligible internal non-final source components.')
        create_task._tool_definition.parameters['audience'].update(
            enum=['','internal','customer'], description='Use internal for component increments; empty uses the task default.')
        create_task._tool_definition.parameters['output_paths']['description']=(
            'Optional named project-relative files or directories owned by this task, for example src/app.py or src. '
            'Do not use . or the project root. Use [] for no declared paths. Paths must not overlap unordered open tasks; serialize shared ownership with dependencies.')
        return {f.__name__:f for f in [revise_task,update_dashboard,report_progress,manage_task,delegate_feedback,consult_specialist,create_replacement,resolve_stall,project_info,task_details,task_experiments,read_file,render_file,make_image,make_sound,install_kit,search_files,write_file,edit_file,list_files,validate_files,browser_test,finish_review,finish_check,record_intent,delegate_verdict,answer_customer,resolve_review,ask_customer,execute_command,create_task,plan_items,send_dm,go_talk_to,whiteboard_write,publish_preview,publish_program,run_program,run_check,retire_design]} | build_research_tools(office)

    def delegate_feedback(self,run,instructions,expected_target_version=-1):
        """Turn a feedback coordination task into a revision of its original application."""
        if not isinstance(instructions,str) or not instructions.strip(): raise ValueError('Describe the concrete changes to delegate.')
        with self.lock:
            self._guard(self.agents['Theo'],run)
            if run.get('agent')!='Theo' or run.get('kind')!='task' or not run.get('task_id'): raise ValueError('Only Theo working on feedback can delegate it.')
            feedback=self.task(run['task_id']);target_id=feedback.get('feedback_for')
            if target_id is None: raise ValueError('This is not a customer feedback task.')
            if any(q.get('feedback_task_id')==feedback['id'] and not q.get('answer') for q in self.project.get('customer_questions',[])):
                raise ValueError('The customer question is still unanswered; wait for the decision before delegating.')
            if feedback.get('handoff_task'):
                run['feedback_handoff']=feedback['handoff_task'];return 'Feedback already delegated to task #'+str(feedback['handoff_task'])+'.'
            target=self.task(target_id)
            if target is feedback or target.get('deliverable_type','application')!='application' or target.get('peer_review') or target.get('escalation_for'): raise ValueError('The original application task is unavailable for this handoff.')
            if target['state']=='cancelled': raise ValueError('The original task was cancelled; resolve that decision before delegating feedback.')
            if target['state']=='ongoing' or any(r.get('task_id')==target['id'] and r['status'] in ('queued','running') for r in self.runs.values()): raise ValueError('The application owner is still working; coordinate before changing the task.')
            expected=feedback.get('feedback_target_version')
            legacy_binding=expected is None
            if expected is None:
                if isinstance(expected_target_version,bool) or not isinstance(expected_target_version,int) or expected_target_version!=target['version']:
                    raise ValueError('Legacy feedback has no captured task version. Inspect the current task and preview, then provide expected_target_version for an explicit current-version handoff.')
                trace=run.get('trace',[])
                def inspected(name,predicate):
                    for item in trace:
                        if item.get('kind')!='tool_call' or item.get('name')!=name or not predicate(item.get('arguments') or {}): continue
                        if not item.get('tool_call_id'): continue
                        if any(x.get('kind')=='tool_result' and x.get('tool_call_id')==item.get('tool_call_id') and not str(x.get('text','')).startswith('ERROR:') for x in trace): return True
                    return False
                if not inspected('project_info',lambda args:args.get('task_id')==target['id']): raise ValueError('Inspect the current application task with project_info before binding legacy feedback.')
                if target.get('preview') and not inspected('read_file',lambda args:args.get('path')==target['preview']): raise ValueError('Read the current application preview before binding legacy feedback.')
                expected=expected_target_version
            elif isinstance(expected,bool) or not isinstance(expected,int): raise ValueError('The captured feedback version is invalid.')
            last=(target.get('revisions') or [None])[-1]
            merge=bool(target['state']=='todo' and last and last.get('status')=='queued' and last.get('feedback_handoff_version')==target['version'] and (expected==target['version'] or expected in last.get('feedback_source_versions',[last.get('feedback_base_version')])))
            if target['version']!=expected and not merge: raise ValueError('The application task changed since feedback was captured. Review the current result before requesting new feedback.')
            images=[e['path'] for e in feedback.get('evidence',[]) if e.get('kind')=='file' and str(e.get('path','')).startswith('feedback/')]
            inputs=list(dict.fromkeys(list(target.get('input_paths',[]))+images))
            text='Customer feedback: '+str(feedback.get('context',''))+'\n\nTheo handoff: '+instructions
            with self.task_transaction():
                if legacy_binding: feedback['feedback_binding']='manager_current_version'
                previous_version=target['version']
                self.update_task(target['id'],{'state':'todo','input_paths':inputs,'audience':'customer'})
                if target['version']==previous_version: self.invalidate_task_authority(target,'Customer feedback delegated')
                revisions=target.setdefault('revisions',[])
                if merge:
                    revision=revisions[-1]
                    parts=revision.setdefault('feedback_items',[dict(feedback_task_id=revision['feedback_task_id'],text=revision['feedback'])])
                    parts.append(dict(feedback_task_id=feedback['id'],text=text))
                    revision['feedback']='\n\n'.join(item['text'] for item in parts)
                    versions=revision.setdefault('feedback_source_versions',[revision['feedback_base_version']])
                    if expected not in versions: versions.append(expected)
                    revision['feedback_handoff_version']=target['version']
                else:
                    target['recovery_epoch']=target.get('recovery_epoch',0)+1
                    revisions.append(dict(id=uuid.uuid4().hex,number=len(revisions)+1,feedback=text,author='Theo',owner=target['owner'],created=now(),status='queued',epoch=target['recovery_epoch'],timeline=[],implementation='',review='',discussion=[],feedback_task_id=feedback['id'],feedback_items=[dict(feedback_task_id=feedback['id'],text=text)],feedback_base_version=expected,feedback_source_versions=[expected],feedback_handoff_version=target['version']))
                self.revision_stage(target,'queued','Theo',text)
                feedback['handoff_task']=target['id'];feedback['handoff_version']=target['version']
                run['feedback_handoff']=target['id']
                self.event('Theo',f'Customer feedback delegated to {target["owner"]} on task #{target["id"]}; independent QA follows implementation.','feedback')
            return 'Feedback delegated to '+target['owner']+' on task #'+str(target['id'])+'. Independent QA follows implementation.'

    def send_dm(self,sender,recipient,message,run=None,task_id=None,purpose=''):
        """A teammate's message about one task (0170): communication leads to action. A message about no task is
        refused with what to do instead. purpose 'question' (the default) gets one answer run, recorded on the task;
        'handoff' becomes the brief of the recipient's open task, else a message and pending manager decision (Theo must assign work first;
        to Riley: never a task, QA is automatic; 0340); 'invite' adds the recipient to the task's
        people and queues a meeting about it. A handoff or invite is only the notification: no answer run. A question
        to a recipient who answered this sender about the same task within DM_ANSWER_EVERY is delivered without a new
        conversation (read at the start of their next run), and a board audit's surplus or repeated message is not
        sent at all. Each exception is said in the room and in the result the sending model reads."""
        with self.lock:
            if recipient not in self.team() or recipient==sender: raise ValueError(customer_delegate.NOT_ON_TEAM if recipient==customer_delegate.NAME else 'Choose another teammate.')
            if isinstance(task_id,str): task_id=task_id.strip().lstrip('#')
            if task_id in (None,'',0,'0'): raise ValueError(DM_NEEDS_TASK)
            try: t=self.task(task_id)
            except (StopIteration,ValueError,TypeError): raise ValueError(f'There is no task #{task_id} on the board. '+DM_NEEDS_TASK)
            purpose=str(purpose or 'question').strip().lower()
            if purpose not in DM_PURPOSES: raise ValueError('purpose is question (one answer, recorded on the task), handoff (the office adds the message to the brief of the recipient\'s open task, or delivers it for their next run) or invite (the teammate joins the task and you meet about it).')
            if purpose=='handoff': self._validate_handoff_assignment(sender,recipient,t)
            text=str(message); task_id=t['id']
            audit=run is not None and run.get('kind')=='audit'
            if audit:
                refusal=self._audit_nudge_refusal(run,recipient,task_id,text)
                if refusal:
                    run['suppressed_nudges']=run.get('suppressed_nudges',0)+1
                    self.event('Office',f'{sender}’s board-audit message to {recipient} was not sent: {refusal}','info',recipient=recipient,task_id=task_id,run_id=run.get('id'),suppressed='audit_nudge')
                    self._save()
                    return f'Not sent to {recipient}: {refusal} Nothing was delivered. If the work itself must change, create a task for it with create_task instead of a message.'
            dm=dict(id=uuid.uuid4().hex,time=now(),sender=sender,recipient=recipient,text=text,status='queued',task_id=task_id,purpose=purpose)
            if purpose=='handoff': result=self._handoff(sender,recipient,t,text,run,dm)
            elif purpose=='invite': result=self._queue_talk(sender,recipient,t,text,invited=True)
            if purpose!='question': dm['status']='delivered'   # the notification of what the office did; the recipient reads it at their next run
            if audit: dm['audit_run']=run.get('id'); run['audit_dms']=run.get('audit_dms',0)+1
            answered=self._answered_recently(sender,recipient,task_id,dm['time']) if purpose=='question' else None
            if answered: dm.update(status='delivered',held='answered_recently',answered_dm=answered['id'])
            self.dms.append(dm)
            self.say(self.agents[sender],f'To {recipient}: {message}')
            if answered:
                self.event('Office',f'{recipient} already answered {sender} about #{task_id} in the last {DM_ANSWER_EVERY//60} minutes: this message is delivered without a new conversation, and {recipient} reads it at the start of the next run.','info',recipient=recipient,task_id=task_id,dm_id=dm['id'])
            self._save()
            if answered and answered.get('status')!='answered': return f'Delivered to {recipient} without a new conversation: your earlier message about #{task_id} is before them ({answered.get("status")}); they read this one with it.'
            if answered: return f'Delivered to {recipient} without a new conversation: {recipient} already answered a message from you about #{task_id} in the last {DM_ANSWER_EVERY//60} minutes. They read it at the start of their next run.'
            if purpose!='question': return result
            return f'Message queued for {recipient}: they answer once, and the answer is recorded on #{task_id}.'

    def _validate_handoff_assignment(self,sender,recipient,t):
        """Validate before even audit suppression can mutate state; return owner eligibility."""
        eligible=t['owner']==recipient and (t['state'] in ('backlog','todo','ongoing') or waiting_to_resume(t))
        if sender=='Theo' and recipient!='Riley' and not eligible:
            raise ValueError(f'{recipient} does not own an open assignment for task #{t["id"]}. No message or task was created. '
                             'Use create_task for a distinct follow-up with explicit owner, deliverable_type, acceptance_criteria, '
                             'input_paths/output_paths and dependencies, or revise_task on an eligible existing assignment. '
                             'Then send the handoff with that assigned task_id. Completed work stays completed.')
        return eligible

    def _handoff(self,sender,recipient,t,text,run=None,dm=None):
        """A handoff (0170, 0340): never a conversation. To the owner of an open task that is not under review, it is
        added to the task's brief (and a stopped task is resumed). Otherwise it is a message the recipient reads at their
        next run (the DM stays delivered, `handoff: 'message'`), and the sender is told that work for someone else is a
        task Theo creates explicitly through create_task; a message never creates one. A handoff to
        Riley about work she does not own is never a task either (`handoff: 'qa'`): QA is automatic, and the sender is
        told when Riley tests it. Returns what the office did, for the sender."""
        eligible=self._validate_handoff_assignment(sender,recipient,t)
        record=dict(time=now(),sender=sender,text=text,dm=(dm or {}).get('id'))
        if eligible:
            t['context']=(t.get('context') or '')+f'\n\nHandoff from {sender} ({record["time"]}): {text}'
            t.setdefault('handoffs',[]).append(record); t['modified']=now()
            if dm is not None: dm.update(handoff='brief',handoff_task=t['id'])
            self.event('Office',f'{sender} handed work on #{t["id"]} “{t["title"]}” to {recipient}: it is added to the task\'s brief.','task',task_id=t['id'])
            resumed=self._resume_task(t,sender,recipient,(dm or {}).get('id')) if waiting_to_resume(t) else False
            return f'Handed off to {recipient}: added to the brief of #{t["id"]}'+(', and the office resumed it.' if resumed else '. They read it in their next run on it.')
        if recipient=='Riley' or sender!='Theo':
            qa=recipient=='Riley'
            record.update(message=True,recipient=recipient); t.setdefault('handoffs',[]).append(record)
            if dm is not None: dm.update(handoff='qa' if qa else 'message')
            review=(t.get('review') or {}).get('status') if t['state']=='review' else None
            if qa:
                when=('Riley is testing it now' if review=='running' else 'its review is queued and Riley takes it in turn' if review=='pending'
                      else f'Riley tests it when it moves to Review (it is {t["state"]} now)')
                self.event('Office',f'{sender}’s handoff to Riley about #{t["id"]} is not a task: QA is automatic ({when}). Riley reads the message at her next run.','task',task_id=t['id'])
                return f'Not a task: QA is automatic, so nobody hands work to Riley for review: {when}. Your message reaches her with her next run.'
            self.event('Office',f'{sender}’s handoff to {recipient} about #{t["id"]} is delivered as a message: {recipient} does not own an open task for it.','task',task_id=t['id'])
            # Explicit work intent without an eligible assignment needs one
            # planning decision. Ordinary questions/replies never enter here.
            proposals=self.project.setdefault('coordination_actions',[])
            proposal=next((p for p in proposals if p.get('source_kind')=='handoff' and p.get('status')=='pending'
                           and p.get('task_id')==t['id'] and p.get('task_version')==t['version']
                           and p.get('owner')==recipient and p.get('action')==text),None)
            if proposal is None:
                proposal=dict(id=uuid.uuid4().hex,task_id=t['id'],task_version=t['version'],owner=recipient,
                              action=text,decisions=[],status='pending',time=now(),agents=[sender,recipient],
                              source_kind='handoff',sources=[],reason='Recipient has no eligible assignment for this handoff.')
                proposals.append(proposal)
            proposal['sources'].append(dict(dm=(dm or {}).get('id'),run_id=(run or {}).get('id'),sender=sender,time=record['time']))
            record['proposal_id']=proposal['id']
            if dm is not None: dm['proposal_id']=proposal['id']
            return HANDOFF_AS_MESSAGE.format(recipient=recipient)+f' Pending dashboard action {proposal["id"]} now asks Theo to assign a follow-up, reconcile an existing assignment, or decline. No work was scheduled; a promise is not an assignment.'
    def _queue_talk(self,sender,recipient,t,topic,invited=False):
        """A meeting about a task (0170): an invite adds the recipient to the task's people. The meeting runs when both
        are free and ends with a recorded outcome (decisions, action items as tasks), or is reported as having none."""
        if recipient not in self.team() or recipient==sender: raise ValueError(customer_delegate.NOT_ON_TEAM if recipient==customer_delegate.NAME else 'Choose another teammate.')
        if t['state'] in ('done','cancelled'): raise ValueError(f'#{t["id"]} is {t["state"]}; meet about open work, or create a follow-up task.')
        if any(sender in (m['a'],m['b']) or recipient in (m['a'],m['b']) for m in self.meetings): raise ValueError('One of you already has a meeting queued.')
        if invited and recipient!=t['owner'] and recipient not in t.setdefault('people',[]): t['people'].append(recipient)
        self.meetings.append(dict(a=sender,b=recipient,topic=str(topic),status='waiting',task_id=t['id'],kind='talk',invited=invited))
        self.event('Office',f'{sender} '+('invited '+recipient+' to' if invited else 'asked '+recipient+' to meet about')+f' #{t["id"]} “{t["title"]}”: they meet when both are free, and the meeting ends with a decision or action items.','meeting',task_id=t['id'])
        self._save()
        return f'{recipient} '+('joins #%d and ' % t['id'] if invited else '')+'meets you at the table when you are both free. The meeting ends with its outcome: a decision, or action items that become tasks.'

    def _answered_recently(self,sender,recipient,task_id,stamp):
        """The DM from sender to recipient about this task that got (or is getting) an answer run within DM_ANSWER_EVERY, or None."""
        cutoff=(datetime.fromisoformat(stamp)-timedelta(seconds=DM_ANSWER_EVERY)).isoformat(timespec='seconds')
        return next((d for d in reversed(self.dms) if d.get('sender')==sender and d.get('recipient')==recipient and d.get('task_id')==task_id and not d.get('consultation')
                     and d.get('status') in ('queued','visiting','reading','answered') and str(d.get('time',''))>=cutoff),None)

    def _audit_nudge_refusal(self,run,recipient,task_id,text):
        """Why a board audit's DM must not be sent, or None (0170): at most AUDIT_NUDGES per audit, and one nudge per
        teammate and task (or per teammate and the same text) within AUDIT_NUDGE_EVERY across audits."""
        if run.get('audit_dms',0)>=AUDIT_NUDGES: return f'this audit already sent {AUDIT_NUDGES} messages, the most one audit sends.'
        cutoff=(datetime.now(timezone.utc)-timedelta(seconds=AUDIT_NUDGE_EVERY)).isoformat(timespec='seconds'); norm=normalised(text)
        for d in reversed(self.dms):
            if not d.get('audit_run') or d.get('recipient')!=recipient or str(d.get('time',''))<cutoff: continue
            if task_id is not None and d.get('task_id')==task_id:
                return f'{recipient} already had a board-audit message about #{task_id} at {d["time"]}; one per teammate and task per {AUDIT_NUDGE_EVERY//60} minutes.'
            if normalised(d.get('text'))==norm or similarity(d.get('text'),text)>=AUDIT_NUDGE_SIMILAR:
                return f'{recipient} already had this message from a board audit at {d["time"]}; the same nudge is sent once per {AUDIT_NUDGE_EVERY//60} minutes.'
        return None

    @staticmethod
    def customer_stopped(task):
        return bool(task and (task.get('customer_parked') or task.get('effort_hold')))

    def automatic_restart_held(self,t):
        return bool(self.customer_stopped(t) or t.get('effort_dispatch') or self.pending_effort_choice(t['id']))

    @staticmethod
    def is_effort_choice(q):
        return bool(q.get('office') and q.get('task_id') and tuple(q.get('choices') or ())==tuple(DELIVERY_CHOICES))

    def pending_effort_choice(self,tid=None):
        """A board audit can already be in progress when the room pauses for this decision."""
        return any(self.is_effort_choice(q) and (not q.get('answer') or q.get('followup')=='pending') and (tid is None or q['task_id']==tid)
                   for q in (self.project or {}).get('customer_questions',[]))

    def apply_effort_choice(self,q,answer):
        """Retire an obsolete queue entry. Never cancel a product or approve incomplete work here."""
        if not self.is_effort_choice(q): return
        t=next((x for x in self.tasks if x['id']==q['task_id']),None)
        if not t or t['state'] not in ('backlog','todo','review') or self.review_ready(t): return
        if any(r.get('task_id')==t['id'] and r.get('kind') in ('task','review') and r.get('status') in ('queued','running','parked') for r in self.runs.values()): return
        if t['version']!=q.get('task_version',t['version']): return
        if answer not in DELIVERY_CHOICES[1:]:
            # A typed reply may give a condition or ask the team to stop. Retire the stale queue entry
            # without interpreting natural language as a decision to resume, cancel, or deliver.
            if t['state'] in ('todo','review'): self._update_task(t['id'],dict(state='backlog'),actor='Office')
            if t['state']=='backlog':
                t.update(effort_dispatch=q['id'])
                if answer!=DELIVERY_CHOICES[0]: t['customer_parked']=now()
                else: t.pop('blocked_reports',None)   # explicit retry of this version
            return
        if t['state']!='backlog': self._update_task(t['id'],dict(state='backlog'),actor='You')
        t.update(effort_hold=dict(question_id=q['id'],decision=answer),customer_parked=now())
        self.event('Office',f'#{t["id"]} is set aside by your decision. The files are saved and Theo will reconcile the remaining scope.','task',task_id=t['id'])

    EFFORT_ACTIONS = dict(zip(('retry','deliver','drop'),DELIVERY_CHOICES),hold='Keep this task paused')

    def answer_question(self,qid,answer,*,action=None):
        """The customer answers Theo's question. The answer is recorded at once, whatever Theo is doing; Theo reads it
        now when he is free, otherwise as soon as his current run ends (tick). The customer is never asked to wait."""
        with self.lock:
            q=next((q for q in self.project.get('customer_questions',[]) if q['id']==qid),None)
            if not q: raise ValueError('This question is no longer open.')
            if q.get('answer'): raise ValueError('This question has already been answered.')
            answer=str(answer or '').strip()
            if q.get('delegate'):
                # A question of the customer's delegate: their words join the intent record as they wrote them. Nothing waited
                # for the answer, and Theo gets no run for it: the team reads it in the record from its next plan on.
                if action is not None: raise ValueError('This question takes a reply, without an assignment action.')
                if not answer: raise ValueError('Enter an answer.')
                q.update(answer=answer,answered=now())
                intent=self.project.get('intent')
                if isinstance(intent,dict):
                    revision=customer_delegate.answered(intent,q,answer,q['answered'])
                    self.event('Office',customer_delegate.ANSWER_NOTED.format(revision=revision),'plan',question_id=q['id'])
                if self.delegate_on(): self._customer_to_delegate(f'Answer to your question “{q["question"]}”: {answer}',recorded=True)   # she reads it, and tells the manager what it changes
                self._save()
                return dict(id=q['id'],answer=answer,delivered=True,waiting=None)
            if self.is_effort_choice(q):
                choices=self.EFFORT_ACTIONS
                if action is None:   # old clients send only the exact label or a typed reply
                    if not answer: raise ValueError('Enter an answer.')
                    action=next((k for k,label in choices.items() if label==answer),'hold')
                    comment='' if answer==choices[action] else answer
                else:
                    if not isinstance(action,str) or action not in choices: raise ValueError('Select a valid action for this question.')
                    comment=answer
                decision=choices[action]
                answer=decision+('\nCustomer comment: '+comment if comment else '')
                with self.task_transaction():
                    self.apply_effort_choice(q,decision)
                    q.update(answer=answer,action=action,comment=comment,answered=now(),followup='pending')
            else:
                if action is not None: raise ValueError('This question takes a reply, without an assignment action.')
                if not answer: raise ValueError('Enter an answer.')
                q.update(answer=answer,answered=now())
            if q.get('candidate') is not None and self.content_planned(): self.candidate_answered(q,answer)
            if q.get('design_decision') is not None:
                self.design_decided(q,answer); q['followup']='delivered'; self._save()   # acted on by the office: the manager is asked for the redraw, or the gate opens
                return dict(id=q['id'],answer=answer,delivered=True,waiting=None)
            if q.get('feedback_task_id') is not None:
                feedback=self.task(q['feedback_task_id'])
                if feedback.get('state')=='backlog' and feedback.get('version')==q.get('feedback_task_version') and feedback.get('feedback_for') is not None:
                    self.update_task(feedback['id'],{'state':'todo','context':feedback.get('context','')+'\nCustomer answer to '+q['question']+': '+answer})
            if 'recovery_task_id' in q:
                target=self.task(q['recovery_task_id']) if q['recovery_task_id'] is not None else self.project
                recovery=target.get('orchestration_recovery',{})
                if recovery.get('question_id')==q['id'] and (q['recovery_task_id'] is None or target['version']==q.get('recovery_task_version')):
                    recovery.update(status='failed',retryable=True,attempts=0,answer=answer)
            q['followup']='pending'
            delivered=self._deliver_answers()
            self._save()
            return dict(id=q['id'],answer=answer,delivered=delivered,waiting=None if delivered else 'Theo reads your answer when his current run ends.')

    def _deliver_answers(self):
        """Hand Theo the customer answers he has not read yet, one chat run per answer, when he is free. Caller holds the lock."""
        theo=self.agents['Theo']
        for q in self.project.get('customer_questions',[]) if self.project else []:
            if q.get('followup')!='pending' or not q.get('answer'): continue
            if theo['busy'] or theo['target'] or any('Theo' in (m['a'],m['b']) for m in self.meetings): return False
            note=''
            if self.is_effort_choice(q):
                t=next((x for x in self.tasks if x['id']==q['task_id']),{})
                if (t.get('effort_hold') or {}).get('question_id')==q['id']:
                    note=(f'\nThe customer set aside #{t["id"]}. Do not resume that attempt. Reconcile its dependents, '
                          'cancel only work the customer dropped, and present what is actually verified with remaining limits.')
                elif t.get('effort_dispatch')==q['id'] and q.get('action')=='retry' and not self.customer_stopped(t):
                    note=f'\nFor #{t["id"]}, inspect what was tried, specify the new approach and resume only the intended work.'
                elif t.get('effort_dispatch')==q['id']:
                    note=(f'\n#{t["id"]} stays paused. '
                          'Respect the reply and leave the work paused. Only the customer can release this assignment.')
            try: self.start_chat('Theo','Customer answer to: '+q['question']+'\n'+q['answer']+note)
            except ValueError: return False
            q['followup']='delivered'
        return True

    def start_chat(self,name,message,attachment_ids=None,prompt=None):
        """A message to a teammate. A busy teammate (a run, a walk, a meeting) gets it queued: it shows in the conversation
        at once, marked queued, and starts its run when they are free (tick). Returns the run id, or None when queued."""
        with self.lock:
            if not str(message).strip(): raise ValueError('Write a message first.')
            _=self.workspace
            if name==customer_delegate.NAME: return self._customer_to_delegate(str(message),attachment_ids)   # the customer writes to the one who speaks for them
            a=self.agents[name]
            ids=list(attachment_ids or []); self.attachment_paths(ids)
            items=[x for x in self.project.get('attachments',[]) if x['id'] in ids]
            self.say(a,message,'user'); entry=a['history'][-1]
            if prompt is None and self.delegate_on() and self.intent() and not str(message).startswith('Customer answer to: '):
                # What the customer writes to the team is theirs: it joins the record word for word, so that the one who speaks for them holds it too.
                record=self.project['intent']
                record['revision']=record.get('revision',1)+1; customer_delegate.touched(record)
                record.setdefault('answers',[]).append(dict(question='',answer=str(message).strip()[:4000],time=now(),source='message to '+name,revision=record['revision']))
                self.event('Office',customer_delegate.MESSAGE_NOTED.format(name=name,revision=record['revision']),'info')
            if items: entry['attachments']=[{'id':x['id'],'name':x['name']} for x in items]
            model_prompt=str(prompt if prompt is not None else message)
            if items: model_prompt+='\nAttachments in shared dossier: '+', '.join(x['path']+' ('+x['name']+')' for x in items)
            designs_note=self.design_review_note() if name in DESIGN_STEWARDS and asks_review(message) else ''
            if designs_note: model_prompt+='\n\nDESIGN REVIEW. '+designs_note   # the customer asks to review the designs (0310)
            queue=a.setdefault('queued_messages',[])
            if self._busy(a) or queue or self.draining():   # the office stopping (0340): read after the restart
                entry['queued']=True
                a['queued_messages'].append(dict(prompt=model_prompt,attachment_ids=ids,entry=entry['id'])); self._save()
                return None
            return self._start(a,model_prompt,'chat',extra={'attachment_ids':ids})['id']

    def _customer_to_delegate(self,message,attachment_ids=None,recorded=False):
        """The customer wrote to their delegate. Their words join the record at once, as they wrote them; one run of hers
        reads them (stage "talk") as soon as she is free: she may look at the product before she answers, amends the
        record, and says for the manager what it changes. Returns that run's id, or None when it starts later.
        Caller holds the lock."""
        if not self.delegate_on(): raise ValueError(customer_delegate.NO_DELEGATE)
        cleo=self.agents[customer_delegate.NAME]
        ids=list(attachment_ids or []); self.attachment_paths(ids)
        items=[x for x in self.project.get('attachments',[]) if x['id'] in ids]
        self.say(cleo,message,'user'); entry=cleo['history'][-1]
        if items: entry['attachments']=[{'id':x['id'],'name':x['name']} for x in items]
        if recorded: entry['recorded']=True   # an answer to her question: already in the record through answered()
        record=self.project.get('intent'); work=self._delegate_runs()
        if isinstance(record,dict): self._record_message(entry)
        elif (work.get('intake') or {}).get('status') in (None,'skipped'):
            work['intake']=dict(status='due',attempts=0)   # no record yet and no intake on its way: she reads the brief first, and their message with it
        talk=work.setdefault('talk',dict(attempts=0)); talk.setdefault('entries',[]).append(entry['id'])
        if talk.get('status')!='running': talk.update(status='due',attempts=0)
        free=talk['status']=='due' and isinstance(record,dict) and not self._busy(cleo) and not self.held() and not self.draining() and not any(
            (work.get(k) or {}).get('status')=='running' for k in ('intake','design','check'))
        self.event('Office',customer_delegate.TALK_NOTED.format(revision=(record or {}).get('revision','not written yet'),when=customer_delegate.TALK_NOW if free else customer_delegate.TALK_LATER),'info')
        if free: self._delegate_begin('talk',talk)
        self._save()
        return talk.get('run_id') if talk.get('status')=='running' else None

    def _record_message(self,entry):
        """What the customer wrote to their delegate joins the record, word for word, once. It is a new revision, but not
        yet a reason for her to look at the design again: whether it changes anything is what her answer says
        (customer_delegate.material)."""
        record=self.project['intent']
        if entry.get('recorded') or any(row.get('entry')==entry['id'] for row in record.get('answers') or []): return
        record.setdefault('material',record.get('revision',1))
        record['revision']=record.get('revision',1)+1
        record.setdefault('answers',[]).append(dict(question='',answer=str(entry.get('text') or '').strip()[:4000],time=entry.get('time') or now(),source='message to '+customer_delegate.NAME,
                                                    revision=record['revision'],entry=entry['id']))

    def _talk_request(self,entry):
        """(request, attachment ids, the messages) of her run on what the customer wrote and she has not answered."""
        cleo=self.agents[customer_delegate.NAME]; ids=set(entry.get('entries') or [])
        rows=[h for h in cleo.get('history') or [] if h.get('kind') in ('user','agent')]
        new=[h for h in rows if h.get('id') in ids]
        for h in new: self._record_message(h)
        first=rows.index(new[0]) if new else len(rows)
        before=[('The customer' if h['kind']=='user' else cleo['name'],str(h.get('text') or '')) for h in rows[:first] if h.get('kind')=='user' or h.get('talk')]
        given=[x for x in self.project.get('attachments',[]) if x['id'] in {a['id'] for h in new for a in h.get('attachments') or []}]
        media=[x for x in given if x['type'].startswith('image/') or x['type']=='application/pdf']; other=[x for x in given if x not in media]
        messages=[str(h.get('text') or '').strip() for h in new]
        return (customer_delegate.talk_request(messages,before,(self.intent() or {}).get('revision',1),media=[x['name'] for x in media],files=[f'{x["path"]} ({x["name"]})' for x in other]),
                [x['id'] for x in media],messages)

    def answer_customer(self,a,run,reply,words,first_minutes,conditions,disappoint,open_points,questions,for_team):
        """The answer_customer tool: her answer to what the customer wrote. The reply is said to the customer; new
        statements of theirs and the fields she gave amend the record (a quote that is not in their words is refused);
        her questions are shown to them and hold nothing; what she says for the team goes to the manager when her run
        ends (_delegate_ended)."""
        with self.lock:
            intent=self.intent()
            if a['name']!=customer_delegate.NAME or run.get('kind')!=customer_delegate.RUN_KIND or run.get('stage')!='talk' or not intent: raise ValueError(customer_delegate.NOT_HERS)
            found=customer_delegate.check_talk(reply,words,first_minutes,conditions,disappoint,open_points,questions,for_team,self.customer_words())
            changed=customer_delegate.amend(intent,found,now())
            asked=self.project.setdefault('customer_questions',[]); new=0
            for q in found['questions']:
                if any(x.get('delegate') and x['question']==q['question'] for x in asked): continue
                asked.append(dict(id=uuid.uuid4().hex,question=q['question'],choices=q['choices'],created=now(),delegate=True,advisory=True)); new+=1
            if changed or found['for_team']: intent['material']=intent.get('revision',1)   # it changes what is built: she looks at the design again, the plan is headed with it
            self.say(a,found['reply'],'agent',metadata=dict(talk=True),run=run)   # her answer, in their conversation
            run['delegate_record']=dict(stage='talk',revision=intent.get('revision',1),summary=found['reply'],for_team=found['for_team'],changed=changed,questions=new)
            self._save()
            return customer_delegate.TALK_RECORDED.format(
                changed=(customer_delegate.TALK_CHANGED.format(revision=intent.get('revision',1),what=', '.join(changed)) if changed else customer_delegate.TALK_UNCHANGED.format(revision=intent.get('revision',1))),
                manager=customer_delegate.TALK_TO_MANAGER if found['for_team'] else customer_delegate.TALK_NO_MANAGER)

    def _tell_manager(self,messages,note='',unread=''):
        """What the customer wrote to their delegate changes what is built: the manager reads it now, as a message of the
        customer's, with her note. Shown in his conversation as theirs to her; it is not written to him, so it is not
        counted twice among the customer's words. Caller holds the lock."""
        theo=self.agents['Theo']; shown=customer_delegate.RELAY+' / '.join(f'“{m}”' for m in messages)+(('\n'+customer_delegate.NAME+': '+note) if note else '')
        prompt=customer_delegate.manager_request(messages,(self.intent() or {}).get('revision',1),note=note,unread=unread)
        self.say(theo,shown,'user',metadata=dict(relay=True)); entry=theo['history'][-1]
        queue=theo.setdefault('queued_messages',[])
        if self._busy(theo) or queue or self.draining() or self.held():
            entry['queued']=True; queue.append(dict(prompt=prompt,attachment_ids=[],entry=entry['id'])); return None
        try: return self._start(theo,prompt,'chat',extra={'attachment_ids':[],'from_delegate':True})['id']
        except ValueError:
            entry['queued']=True; queue.append(dict(prompt=prompt,attachment_ids=[],entry=entry['id'])); return None

    def _busy(self,a):
        return bool(a['busy'] or a['target'] or any(r['agent']==a['name'] and r['status']=='parked' for r in self.runs.values()) or any(a['name'] in (m['a'],m['b']) for m in self.meetings))

    def _deliver_chats(self):
        """Start the queued customer messages of every teammate who is free, in order. Caller holds the lock."""
        for a in self.agents.values():
            queue=a.get('queued_messages') or []
            if not queue or self._busy(a): continue
            item=queue.pop(0)
            for entry in a['history']:
                if entry.get('id')==item['entry']: entry.pop('queued',None)
            try: self._start(a,item['prompt'],'chat',extra={'attachment_ids':item.get('attachment_ids',[]),**({'replay_of':item['replay_of']} if item.get('replay_of') else {})})
            except ValueError as exc:   # the room refuses new runs (closed): the message stays queued
                queue.insert(0,item); self.event('Office',f'{a["name"]} cannot read your message yet: {exc}','info'); return
            self._save()

    def consultation_topic(self,asker,question):
        """The request of a consultation run (0330): a focused answer, grounded in the files when it depends on them."""
        return ('A teammate asks a focused question. Answer from your relevant prior evidence first; use tools only for a specific missing fact. If an anchored advisory sandbox check is available, it can exercise the entry or a diagnostic; its result is not a QA verdict. '
                'Do not repeat broad research or undertake the task. Once you can answer, stop and reply; if evidence remains missing, state the gap. '
                'Report what a check actually established with its artifact version, trace reference and limits. Do not write or delegate. '
                'Your reply can supply execution evidence, but does not grant formal acceptance or permission to alter files. From '+asker+': '+str(question))

    def _deliver_consultations(self):
        """Questions asked with consult_specialist while their teammate was busy (status waiting, 0330): each starts as a
        consultation run when that teammate is free, oldest first; the reply is delivered to the asker, who reads it in
        their next turn or their next run (_consultation_news, _read_messages). A question whose asking run was stopped
        by the customer is dropped. Caller holds the lock."""
        reserved={m[k] for m in self.meetings for k in ('a','b')}
        for dm in [d for d in self.dms if d.get('consultation') and d.get('status')=='waiting']:
            parent=self.runs.get(dm.get('parent_run_id')) or {}
            if parent.get('cancel'): dm.update(status='failed',error='The run that asked it was stopped.'); continue
            topic=next((t for t in self.tasks if t['id']==dm.get('task_id')),None)
            if dm.get('task_id') and (not topic or topic['state']=='cancelled'):
                dm.update(status='failed',error='The consultation task was cancelled or no longer exists.');self._save();continue
            if topic and dm.get('task_version') is not None and dm['task_version']!=topic['version']:
                dm.update(status='failed',error='The consultation task changed while the question was queued; ask again with the current task.');self._save();continue
            specialist=self.agents.get(dm['recipient'])
            if not specialist or self._busy(specialist) or specialist.get('visit') or specialist['name'] in reserved: continue
            dm['status']='reading'
            try: self._start(specialist,self.consultation_topic(dm['sender'],dm['text']),'consultation',task_id=topic['id'] if topic else None,
                             extra={'consultation_dm':dm['id'],'parent_run_id':dm.get('parent_run_id'),'queued_consultation':True})
            except ValueError as exc: dm['status']='waiting'; self.event('Office',f'{specialist["name"]} cannot answer {dm["sender"]}’s question yet: {exc}','info'); return
            reserved.add(specialist['name']); self._save()

    def _consultation_news(self,a,run):
        """For `a`'s run: the replies to questions `a` queued with consult_specialist that arrived since (delivered → read), and
        once each, the queued questions that could not be answered (0330). Caller holds the lock. Returns a note or ''."""
        asked={d['id']:d for d in self.dms if d.get('consultation') and d.get('queued') and d.get('sender')==a['name']}
        if not asked: return ''
        replies=[d for d in self.dms if d.get('reply_to') in asked and d.get('recipient')==a['name'] and d.get('status')=='delivered']
        failed=[d for d in asked.values() if d['status']=='failed' and not d.get('failure_read')]
        stamp=now(); lines=[]
        for d in replies:
            d.update(status='read',read_at=stamp,read_run=run['id']); run.setdefault('delivered_dms',[]).append(d['id'])
            lines.append(f'{d["sender"]} replied to your question “{asked[d["reply_to"]]["text"]}”: {d["text"]}')
        for d in failed:
            d['failure_read']=run['id']
            error=next((r.get('error') for r in self.runs.values() if r.get('consultation_dm')==d['id'] and r.get('error')),None) or d.get('error') or 'no answer'
            lines.append(f'{d["recipient"]} could not answer your question “{d["text"]}” ({str(error)[:200]}). Ask again if you still need it.')
        if not lines: return ''
        return f'{ANSWERS_HEAD} (advice; verify claims independently):\n'+'\n'.join('- '+line for line in lines)

    def _customer_news(self,run):
        """For an owner's run under way: your feedback on its task that arrived after the run started (0340), once each, so
        the run takes it into account at its next turn (the brief carries it for later runs). Caller holds the lock. '' if none."""
        if run.get('kind')!='task' or not run.get('task_id'): return ''
        t=next((x for x in self.tasks if x['id']==run['task_id']),None)
        seen=run.setdefault('customer_news',[])
        fresh=[h for h in (t or {}).get('handoffs',[]) if h.get('customer') and h.get('id') not in seen and str(h.get('time',''))>=str(run.get('created',''))]
        if not fresh: return ''
        seen.extend(h['id'] for h in fresh)
        return ('CUSTOMER FEEDBACK ON THIS TASK, just received (it is in the brief too; the screenshot is among your input files):\n'
                +'\n'.join(f'- {h["time"]} {h["text"]}' for h in fresh))

    def _start(self,a,prompt,kind,task_id=None,extra=None,defer=False):
        if task_id and kind in ('task','review','architecture_review') and self.customer_stopped(self.task(task_id)):
            raise ValueError('This assignment is paused by the customer.')
        if self.closed(): raise ValueError('This room is closed. Reopen it in Room settings to continue the work.')
        if self.paused(): raise ValueError('This room is paused. Resume it to continue the work.')
        if self.draining() and not (kind=='consultation' and not (extra or {}).get('queued_consultation')): raise ValueError(DRAIN_REFUSAL)
        if task_id and kind in ('task','review','architecture_review') and recovery_exhausted(self.task(task_id)):
            raise ValueError('Three automatic recovery attempts exhausted; Theo must revise the repair plan and resume the task with manage_task.')
        if task_id and kind in ('task','review','architecture_review'):
            repair=(self.task(task_id).get('verification_recovery') or {})
            if repair.get('status')=='repair' and (kind!='task' or a['name']!=self.task(task_id)['owner'] or repair.get('repair_run_id')):
                raise ValueError('Only the assigned owner may start the one bounded repair run; QA waits for an observable intervention.')
        if kind=='task' and task_id and self.content_planned() and self.task(task_id).get('base'):
            prompt+=('\nContinue implementing the requested base and exercise its published entry. Use report_progress(status="ready") '
                     'after it works. Identify untested checks in verification_pending. If a necessary input is missing, use '
                     'status="blocked" with its cause and owner. Keep building while there is actionable work.')
        elif self.drawing_task(kind,task_id):
            prompt+=('\nMake the requested visual changes in the presentation. Inspect the result against the references and fix known gaps. '
                     'Work is saved automatically. Skip routine progress updates. Use report_progress(status="ready") once the design meets '
                     'the criteria and you have checked it. Say what changed and what you saw. Use status="blocked" only for a specific missing input. '
                     'Put checks you cannot perform in verification_pending.')
        elif kind=='task' and not (task_id and self.task(task_id).get('item')):
            prompt+='\nHANDOFF: Publishing saves a checkpoint; it does not submit for QA. When every criterion of this task is implemented and one check of your own passes, call report_progress(status="ready", summary="what is built and the check you ran", next_step="next product step", verification_pending=[what you did not check]) to request independent QA. Riley tests each criterion; do not do her review first. Do not present a known defect as an unverified check. Known gaps in THIS task mean keep implementing; missing inputs mean status="blocked" with the cause and owner. report_progress(status="working") saves progress while you continue your assigned work; take its next step without waiting for Theo to reauthorize it. A checkpoint is not a QA submission. What no tool here can observe (how it sounds or feels, a real device, a real network condition) is neither a gap nor a blocker: name it in verification_pending and submit; QA reports it to the customer as a limit.'
        run=dict(id=uuid.uuid4().hex,agent=a['name'],kind=kind,status='queued',task_id=task_id,
                 created=now(),cancel=False,steps=0,error='',**(extra or {}))
        if kind=='task': run['submission_required']=True
        if task_id and kind=='task':
            repair=(self.task(task_id).get('verification_recovery') or {})
            if repair.get('status')=='repair': repair['repair_run_id']=run['id']
        try: run['configuration']=self.run_config(a)
        except ValueError as exc:
            run['configuration']={}
            run['configuration_error']=str(exc)
        if run['configuration']: self.run_credentials[run['id']]=self.credential(run['configuration'])
        if kind in ('dm','consultation') and run['configuration']: run['configuration']['turn_limit']=min(run['configuration'].get('turn_limit',50),DM_TURN_LIMIT)   # a conversation, not work (0170)
        if kind==customer_delegate.RUN_KIND and run['configuration']: run['configuration']['turn_limit']=min(run['configuration'].get('turn_limit',50),customer_delegate.TURNS.get(run.get('stage'),DM_TURN_LIMIT))
        # A consultation answers one question: the specialist's own messages wait for their next work. The customer's delegate reads no message of the team.
        if not defer and kind not in ('consultation',customer_delegate.RUN_KIND) and not run.get('configuration_error'): prompt=self._read_messages(a,run,prompt)
        run['trace']=[dict(kind='request',time=now(),text=prompt,**self._request_context(a,run))]
        if task_id: run['task_version']=self.task(task_id)['version']
        if kind=='review':run['source_files']=self.review_sources(self.task(task_id)); run['read_paths']=[]
        self.runs[run['id']]=run
        a.update(busy=True,state='working',task_id=task_id)
        if task_id and kind in ('task','review'):
            recovery=self.task(task_id).get('orchestration_recovery') or {}
            if recovery.get('status')=='dispatched' and recovery.get('decision')==('retry' if kind=='task' else 'retest'):
                recovery.update(run_id=run['id'],task_version=run['task_version'])
            self.revision_stage(self.task(task_id),'implementing' if kind=='task' else 'reviewing',a['name'])
        self._save()
        if not defer: self.pool.submit(self._run,a,run,request_message(run['trace'][0]))
        return run

    def _run_topic(self,run):
        """The task a run is about: its own, the one its DM names, or its meeting's; None when there is none on the board."""
        tid=run.get('task_id')
        if tid is None and run.get('dm'): tid=next((d.get('task_id') for d in self.dms if d['id']==run['dm']),None)
        if tid is None and run.get('meeting'): tid=run['meeting'].get('task_id')
        return next((t for t in self.tasks if t['id']==tid),None) if tid is not None else None

    def _request_context(self,a,run):
        """What a work or conversation run reads before its request (0330): the PROJECT STATUS (context_packets.status_digest)
        and, for a DM or a consultation, the brief of the task it is about. Recorded on the run's request entry
        (project_status, task_brief); request_message() puts them first in the model's first message. Caller holds the lock."""
        if run['kind'] not in STATUS_RUNS: return {}
        self._attach_design_references()
        topic=self._run_topic(run)
        context=dict(project_status=status_digest(self.project,self.tasks,self.team(),self.design_state(),self.workspace,agent=a['name'],task_id=topic['id'] if topic else None,notes=self.notes))
        if topic and run['kind']=='dm': context['task_brief']=json.dumps(task_packet(topic,brief=True),ensure_ascii=False)
        if run['kind']=='consultation':
            relevant={topic['id'],*(topic.get('dependencies') or [])} if topic else set()
            owned=[t for t in self.tasks if t.get('owner')==a['name'] and (t.get('last_report') or t.get('solution'))]
            owned.sort(key=lambda t:(t['id'] in relevant,str((t.get('last_report') or {}).get('time') or t.get('modified') or '')),reverse=True)
            records=[]
            for t in owned[:5]:
                report=t.get('last_report') or {}; text=str(report.get('text') or t.get('solution') or '').strip()
                records.append(dict(task_id=t['id'],title=t['title'],state=t['state'],summary=text[:400]+('…' if len(text)>400 else ''),run_id=report.get('run_id')))
            context['specialist_evidence']=json.dumps(dict(records=records,access='project_info(task_id=N, field="last_report") reads the full report; project_info(task_id=N, field="full") reads the full task; project_info(run_id=ID) indexes its trace.'),ensure_ascii=False)
        return context

    def _read_messages(self,a,run,prompt):
        """Messages delivered to this agent without a conversation (replies, DMs held back by the answer cap, QA
        notes) are read when the agent's next run starts (0170): status delivered → read, and the run's request
        shows the last DM_THREAD messages with each of those teammates (with a DM's sender too, in a dm run).
        Every unread message is shown, however far back."""
        inbox=[d for d in self.dms if d.get('recipient')==a['name'] and d.get('status')=='delivered']
        partners=list(dict.fromkeys(d['sender'] for d in inbox))
        answering=next((d for d in self.dms if d['id']==run.get('dm')),None) if run['kind']=='dm' else None
        if answering and answering['sender'] not in partners: partners.append(answering['sender'])
        fresh={d['id'] for d in inbox}; blocks=[]
        for partner in partners:
            # DMs still waiting for their own conversation (queued, visiting, reading) are answered there, not shown here.
            exchange=[d for d in self.dms if {d.get('sender'),d.get('recipient')}=={a['name'],partner} and d.get('status') in ('answered','delivered','read')]
            shown=[d for i,d in enumerate(exchange) if d['id'] in fresh or i>=len(exchange)-DM_THREAD]
            if shown: blocks.append(f'With {partner}:\n'+'\n'.join(f'- {d["time"]} {d["sender"]} → {d["recipient"]}{" (new)" if d["id"] in fresh else ""}: {d["text"]}' for d in shown))
        stamp=now()
        for d in inbox: d.update(status='read',read_at=stamp,read_run=run['id'])
        if inbox: run['delivered_dms']=[d['id'] for d in inbox]
        news=self._consultation_news(a,run) if run['kind'] in CONSULTATION_NEWS_RUNS else ''   # questions that could not be answered (0330)
        if news: prompt+='\n\n'+news
        notices=[n for n in (self.project or {}).get('notices',[]) if n.get('to')==a['name'] and not n.get('read_run')]   # 0340
        for n in notices: n.update(read_run=run['id'],read_at=stamp)
        if notices: prompt+=f'\n\n{NOTICES_HEAD} (no reply is expected):\n'+'\n'.join(f'- {n["time"]} {n["text"]}' for n in notices)
        if not blocks: return prompt
        return (prompt+f'\n\n{MESSAGES_HEAD} (latest last; "(new)" arrived since your last run). They are delivered: '
                'no reply is expected unless your work needs one.\n'+'\n\n'.join(blocks))

    def _retire_stopped_continuation(self,run):
        """Close a parked worker before dispatch. Keep completed writes and later versions intact."""
        if run.get('kind')!='task' or run.get('status')!='parked': return False
        t=next((x for x in self.tasks if x['id']==run.get('task_id')),None)
        current=t and t.get('version')==run.get('task_version')
        if not (run.get('cancel') or (current and self.customer_stopped(t))): return False
        run.update(status='stopped',cancel=True,finished=now(),error='Task stopped. Completed work is saved.')
        run.pop('continuation',None)
        if current and t['state']=='ongoing':
            t.update(state='backlog',resume_required=True,modified=now())
        self.run_credentials.pop(run['id'],None)
        return True

    def stop(self,run_id):
        with self.lock:
            r=self.runs[run_id]; r['cancel']=True
            if r.get('kind')=='task' and r.get('task_id') is not None:
                stopped=next((t for t in self.tasks if t['id']==r['task_id']),None)
                if stopped and r.get('status') in ('queued','running','parked') and stopped['version']==r.get('task_version',stopped['version']):
                    stopped['customer_parked']=now()
                self._retire_stopped_continuation(r)
            self.event('You','Stop requested. In-flight model response will be discarded.','info'); self._save()

    def _guard(self,a,run):
        if run['cancel']: raise InterruptedError('Run stopped. Completed tool actions remain saved.')
        if run.get('kind')=='consultation':
            parent=self.consultation_parents.get(run['id']) or self.runs.get(run.get('parent_run_id'))
            if run.get('queued_consultation'):
                if parent and parent.get('cancel'): raise InterruptedError('The run that asked this consultation was stopped.')
            else:
                if not parent: raise InterruptedError('Consultation parent is no longer available.')
                self._guard(self.agents[parent['agent']],parent)
        if run.get('kind')=='orchestration':
            subject=self.task(run['task_id']) if run.get('task_id') else None
            if not self._diagnosis_unchanged(subject,(subject or self.project).get('orchestration_recovery',{})): raise ReviewSourceChanged('Project files changed during manager diagnosis.')
        if run.get('task_id') and run.get('kind')!=customer_delegate.RUN_KIND:   # the delegate judges what she saw: her verdict names the build or the version it is about
            t=self.task(run['task_id'])
            if t['version']!=run['task_version']:raise InterruptedError('Task changed; stale run stopped.')
            if run.get('kind') in ('task','review','architecture_review') and self.customer_stopped(t):
                raise InterruptedError('The customer paused this assignment.')
            if run.get('kind') in ('task','review','architecture_review') and recovery_exhausted(t):
                raise InterruptedError('Three automatic recovery attempts exhausted; task remains saved pending Theo’s revised repair plan.')
            repair=t.get('verification_recovery') or {}
            if repair.get('status')=='repair' and run.get('kind') in ('task','review','architecture_review') and (run.get('kind')!='task' or repair.get('repair_run_id')!=run.get('id') or a['name']!=t['owner']):
                raise InterruptedError('Only the authorized owner repair run may continue while verification is exhausted.')
            if t.get('escalation_for') and not run.get('resolution'):
                parent=self.task(t['escalation_for'])
                if parent['state']!='review' or t.get('escalation_version')!=parent['version']:
                    raise InterruptedError('Original work changed; stale architect decision stopped.')

    def _can_continue_working(self,a,run):
        """A progress summary does not withdraw an existing, actionable assignment."""
        if run.get('kind')!='task' or not run.get('task_id') or run.get('task_submission'): return False
        task=self.task(run['task_id']); progress=latest_progress(run)
        if (task['state']!='ongoing' or task['owner']!=a['name'] or task['version']!=run.get('task_version')
                or task.get('feedback_for') is not None or task.get('team_hold') or task.get('resume_required')
                or task.get('submission_hold') or recovery_exhausted(task) or not self._dependencies_ready(task)):
            return False
        return bool(progress and progress==task.get('progress') and progress.get('status')=='working' and not progress.get('blocker'))

    def relay_due(self,run):
        """The run's conversation is exhausted: continued within the budget several times, or its latest request nearly full."""
        share=self._context_share(run)
        return sum(1 for r in run.get('trace',[]) if r.get('kind')=='context_continuation')>=RELAY_AFTER_CONTINUATIONS or (share is not None and share>=RELAY_CONTEXT_SHARE)

    def relay(self,t,run,why):
        """Resume `t` in a fresh run from the checkpoint its owner saved in `run`, without a board decision; False when there
        is no such checkpoint or the task has already resumed this way RELAY_LIMIT times since it last went to QA (collaboration_policy)."""
        count=(t.get('relay') or {}).get('count',0)+1
        if count>RELAY_LIMIT or t['version']!=run.get('task_version') or not self._can_continue_working(self.agents[t['owner']],run): return False
        t['relay']=dict(count=count,at=now(),run_id=run['id'],why=why)
        t.update(state='todo',resume_required=False,submission_hold=False,error='',modified=now(),restart_note=RELAY_NOTE.format(why=why))
        self.event('Office',f'#{t["id"]}: {t["owner"]} continues from the saved checkpoint in a fresh run ({why}); no board decision is needed for that.','task',task_id=t['id'])
        return True

    def unsubmitted_stop(self,t,error):
        """Count a run of `t` that stopped before submitting. The count is the task's, whatever its version: every resume
        bumps the version, and a count per version never reached two on three of the four tasks that stopped again and
        again. Only a submission to QA or a narrowing clears it."""
        record=t.get('unsubmitted_stops') or {}
        t['unsubmitted_stops']=dict(count=record.get('count',0)+1,causes=(record.get('causes') or [])[-3:]+[str(error)[:160]],last=now())
        return t['unsubmitted_stops']['count']

    def needs_narrowing(self,t):
        """`t` stopped before submitting often enough that it may not be resumed as it is by the team (the customer may)."""
        return (t.get('unsubmitted_stops') or {}).get('count',0)>=STOPS_BEFORE_NARROWING and t.get('delivery_scope','task')!='final' and not t.get('base') and not t.get('item')

    def narrow_required(self,t):
        stops=t.get('unsubmitted_stops') or {}
        return NARROW_REQUIRED.format(id=t['id'],count=stops.get('count',0),causes='; '.join(dict.fromkeys(c[:80] for c in stops.get('causes') or [])))

    def narrow_task(self,t,step,rationale):
        """Cut `t` to one reviewable step and give the rest of its criteria to a successor task. The successor keeps the
        original title, criteria and age and depends on `t`; what waited for `t` now waits for the successor; `t` is
        retitled as a step, so a pass of the step does not read as the original outcome. Returns the successor."""
        if t.get('base') and self.content_planned(): raise ValueError(content_plan.BASE_WHOLE)
        if t.get('item'): raise ValueError(content_plan.NO_NARROW_ITEM)
        step=' '.join(str(step).split())
        if len(step)<20: raise ValueError('Give the single next step that can be finished and reviewed on its own, with the check that proves it.')
        if t['state'] not in ('backlog','todo'): raise ValueError('Postpone the running task before narrowing it.')
        if t.get('delivery_scope','task')=='final': raise ValueError('A final solution is verified as a whole and is not narrowed: postpone it and give the missing piece its own task.')
        count=(t.get('unsubmitted_stops') or {}).get('count',0); criteria=[str(c) for c in t.get('acceptance_criteria') or []]; title=str(t['title'])
        successor=self.create_task(title,owner=t['owner'],context=NARROWED_SUCCESSOR.format(id=t['id'],count=count,step=step)+str(t.get('context') or ''),dependencies=[t['id']],state='todo',
                                   deliverable_type=t.get('deliverable_type','application'),audience=t.get('audience'),acceptance_criteria=criteria or None,
                                   input_paths=list(t.get('input_paths') or []),created_by='office')
        successor.update(narrowed_from=t['id'],obligation_since=t.get('created'))
        for other in self.tasks:   # whoever waited for the whole outcome waits for the task that now carries it
            if other is not successor and other is not t and other['state'] not in ('done','cancelled') and t['id'] in (other.get('dependencies') or []):
                other['dependencies']=[successor['id'] if d==t['id'] else d for d in other['dependencies']]
        t.setdefault('narrowed',[]).append(dict(at=now(),stops=count,step=step,criteria=criteria,title=title,version=t['version'],rationale=str(rationale),successor=successor['id']))
        t['title']=title[:72]+' · step'
        t['context']=str(t.get('context') or '')+NARROWED_BRIEF.format(count=count,step=step,rationale=rationale,successor=successor['id'])
        t['acceptance_criteria']=[step]
        t['version']+=1; t.pop('unsubmitted_stops',None); t.pop('relay',None)
        t.update(state='todo',error='',resume_required=False,submission_hold=False,modified=now())
        self.event('Office',f'#{t["id"]} was cut to one step after {count} runs that stopped before submitting. The rest of what it promised is now #{successor["id"]} “{title}”.','task',task_id=t['id'])
        return successor

    def _run(self,a,run,prompt):
        try:
            if run.get('configuration_error'): raise RuntimeError(run['configuration_error'])
            with self.lock:
                self._guard(a,run)
                if self.setting_refused(run.get('configuration')): raise SettingRejected(SETTING_HELD)   # refused while this run waited: no call
                run['status']='running'
                if run['kind']=='task': run['submission_required']=True
                history=[{'role':'user' if h['kind']=='user' else 'assistant','content':h['text']}
                         for h in a['history'] if h['kind'] in ('user','agent')] if run['kind']=='chat' else []
                history.append({'role':'user','content':prompt})
                delegate=run['kind']==customer_delegate.RUN_KIND   # the customer's delegate: her own rules and the intent record, nothing of the team's
                ctx='' if delegate else json.dumps(board_view(self.project,self.tasks,self.team(),task_id=run.get('task_id')),ensure_ascii=False)
                run['trace'].append(dict(kind='context_selection',time=now(),policy='The customer\'s delegate reads the record of what the customer wants and what she opens in this run. No board, task list, team message or team rule is sent.',selected_context_characters=len(customer_delegate.context(self.intent()))) if delegate else
                                    dict(kind='context_selection',time=now(),policy='Role context rehydrates current board contracts and relevant exact prior observations before every call. The context_manifest records selected sources. Prior conversation and full evidence remain available by reference.',task_index_count=len(self.tasks),source_task_characters=len(json.dumps(self.tasks,ensure_ascii=False)),selected_context_characters=len(ctx)))
            # Who they are, then the rules for their role (0330: shared rules for all, planning and customer rules for Theo only,
            # QA rules for Riley only), then the selected context with the team roster.
            # Text that cannot apply to a kind of run is left out of it (prompt audit 2026-12; team_rules does the same).
            lean=run['kind']=='task' and bool(run.get('task_id')) and bool(self.task(run['task_id']).get('item'))   # an item run: content_plan.ITEM_RULES
            check=run['kind']=='review' and bool(run.get('task_id')) and bool(self.task(run['task_id']).get('build_check'))   # the check of the whole build: content_plan.CHECK_RULES
            drawing=self.drawing_task(run['kind'],run.get('task_id'))
            based=run['kind']=='task' and bool(run.get('task_id')) and bool(self.task(run['task_id']).get('base')) and self.content_planned()
            item_run=run['kind']=='task' and bool(run.get('task_id')) and bool(self.task(run['task_id']).get('item'))
            charter=quality_path.on(self.project)   # the quality path: what each role protects, after who they are
            system=(customer_delegate.IDENTITY+(quality_path.DELEGATE_CHARTER if charter else '')+'\n'+customer_delegate.RULES+RULES_BROWSER if delegate
                    else f'You are {a["name"]}, {story.role_of(self.project,a)}.\n'+(content_plan.CHECK_RULES+(quality_path.CHARTERS['Riley'] if charter else '') if check else content_plan.ITEM_RULES)+RULES_BROWSER if lean or check
                    else f'You are {a["name"]}, {story.role_of(self.project,a)}. {story.personality_of(self.project,a)}{quality_path.CHARTERS.get(a["name"],"") if charter else ""}{quality_path.ART_CHARTER if charter and a["name"]=="Ada" and self.art_model() else ""}\n'+team_rules(a['name'],run['kind'],base=based,drawing=drawing))
            lean=lean or check or delegate
            conversation=run['kind'] in ('dm','meeting','consultation')
            planning=a['name']=='Theo' and run['kind'] in ('chat','audit','orchestration')
            handoff='send_dm' in a['tools'] and 'send_dm' in allowed_tools(a,run,self.task(run['task_id']) if run.get('task_id') else None)
            if conversation or planning or (run['kind']=='task' and handoff): system+='\nA message or promise is not an assignment. '
            if conversation or planning: system+='If requested implementation has no eligible owned task, state that it is not scheduled. '
            if handoff and (planning or run['kind']=='task'): system+='Use an explicit handoff for the planning decision. '
            elif conversation: system+='In your answer, state that implementation requires an eligible assignment; do not start another message chain or promise unscheduled edits. '
            if planning: system+='Reconcile pending coordination actions with actual board assignments before claiming their work is underway.'
            if a['name']=='Theo' and run['kind']=='task' and run.get('task_id') and self.task(run['task_id']).get('feedback_for') is not None:
                system+='\nThis is customer feedback coordination. Do not implement or publish changes yourself. Investigate, consult the relevant specialists, clarify only genuine product ambiguity, and call delegate_feedback with concrete instructions so the original application owner implements the change and independent QA follows. If the feedback has no captured target version, inspect the current original task with project_info, read its preview file if present, and explicitly provide the current expected_target_version; do not claim that version was captured in the earlier screenshot. If a required customer decision is unresolved, ask it and do not claim a handoff.'
            base_policy=policy=system   # each turn's policy names only the tools that turn sends (tool_offer)
            client=self.client(run['configuration'],run_id=run['id']); available=self.tools_for(a,run)
            known_tools=set(available)|set(TOOL_META)
            turns=lambda: min(run['configuration'].get('turn_limit',50),AUDIT_TURNS) if run['kind']=='audit' else run['configuration'].get('turn_limit',50)*(content_plan.BASE_TURNS if based else customer_delegate.DESIGN_TURNS if drawing else 1)
            turn_limit=turns()
            # The manager notices an owner's run that stops converging (0070); Theo's own coordination is not checked in on.
            # Owner work and QA alike get check-ins: a reviewer looping on a bad tool call is as stuck as an engineer.
            watch=RunWatch('audit') if run['kind']=='audit' else RunWatch(run['kind'],self.task(run['task_id']).get('deliverable_type')) if run['kind'] in ('task','review') and run.get('task_id') and a['name']!='Theo' else None
            continuation=run.pop('continuation',None)
            start_step=0
            if continuation:
                history=continuation['history'];start_step=continuation['next_step']
                if watch and continuation.get('watch'):
                    state=continuation['watch'];state['calls']={tuple(x) for x in state.get('calls',[])}
                    watch.__dict__.update(state)
            next_step=start_step
            for step in itertools.count(start_step):
                next_step=step
                with self.lock:
                    self._guard(a,run)
                    self.inference_boundary(run)
                    if self._follow_model_change(a,run):   # a new model assignment applies from this turn
                        client=self.client(run['configuration'],run_id=run['id']); turn_limit=turns()
                    if run['kind']=='audit' and (step>=turn_limit or step and a.get('queued_messages')):
                        # A board review ends as a finished review at its cap, and at once when the customer has written: the
                        # customer's message is read next, and the review starts again from the same changes after the answer.
                        yielded=step<turn_limit; final=AUDIT_YIELDED if yielded else AUDIT_CAPPED
                        run['trace'].append(dict(kind='audit_ended',time=now(),text=final))
                        run.update(status='completed',result=final,finished=now()); self._complete(a,run,final)
                        if yielded:
                            if run.get('audit_previous_signature') is None: self.project.pop('delivery_audit_signature',None)
                            else: self.project['delivery_audit_signature']=run['audit_previous_signature']
                        break
                    if step>=turn_limit: raise TurnLimit(f'{turn_limit}-turn budget reached. Work is saved; inspect and resume explicitly.')
                    if run['kind']=='audit' and turn_limit>3 and step==turn_limit-2:
                        run['trace'].append(dict(kind='audit_wrap_up',time=now(),text=AUDIT_WRAP_UP)); history.append({'role':'user','content':AUDIT_WRAP_UP})
                    run['steps']=step+1; run['activity']='Reading and reviewing' if run['kind']=='review' else 'Reading the architecture' if run['kind']=='architecture_review' else 'Thinking'
                    permitted=allowed_tools(a,run,self.task(run['task_id']) if run.get('task_id') else None)
                    offered=sent_tools(a,run,self.task(run['task_id']) if run.get('task_id') else None,available)
                    if run['kind']=='chat' and a['name']=='Theo' and not run.get('wrapped_up') and self._first_plans_assigned(run):
                        # Planning is done once both first plans are assigned: past rooms lost this run to polling the board.
                        run['wrapped_up']=True; offered=[]
                        history.append({'role':'user','content':KICKOFF_WRAP_UP})
                    if run['kind']=='task' and a['name']!='Theo' and run.get('task_id') and not run.get('task_submission') and run.get('submit_nudges',0)<2:
                        # Built, published, and many calls since the last change to a file: the owner is reviewing instead of submitting.
                        made=[r.get('name') for r in run['trace'] if r.get('kind')=='tool_call']
                        last=max((i for i,name in enumerate(made) if name in ('write_file','edit_file','publish_preview','publish_program')),default=-1)
                        quiet=len(made)-1-last
                        if last>=0 and quiet>=SUBMIT_NUDGE_CALLS*(run.get('submit_nudges',0)+1) and self.published_result(self.task(run['task_id'])):
                            run['submit_nudges']=run.get('submit_nudges',0)+1; text=SUBMIT_NUDGE.format(calls=quiet)
                            run['trace'].append(dict(kind='submit_nudge',time=now(),text=text)); history.append({'role':'user','content':text})
                    if (based or item_run) and turn_limit>=8 and step==turn_limit//2 and not run.get('half_noted'):
                        # Half the sitting is gone. A base that is still being written and has never been run does not converge by itself:
                        # one took 100 turns and 118 file writes without opening the product once, and was not delivered. An item that kept
                        # adding tests of its own passed its check at turn 44 and ran out of turns at 50 without reporting.
                        made=[x.get('name') for x in run['trace'] if x.get('kind')=='tool_call']
                        text=(content_plan.BASE_HALF if based else content_plan.ITEM_HALF).format(writes=sum(n in ('write_file','edit_file') for n in made),
                                                           unused='' if any(n in ('browser_test','run_program') for n in made) else content_plan.BASE_HALF_UNUSED)
                        run['half_noted']=True; run['trace'].append(dict(kind='sitting_half',time=now(),text=text)); history.append({'role':'user','content':text})
                    if run['kind']=='task' and turn_limit>3 and step==turn_limit-3 and (latest_progress(run) is None or (drawing and not run.get('task_submission'))) and a['name']!='Theo':
                        # Three turns before the limit, the owner saves where the task stands; the next run starts from the board.
                        reminder=('Three turns remain. Complete the next check or change. Use report_progress(status="ready") only when the assignment works. '
                                  'Use status="blocked" only for a specific missing input. The office saves unfinished work automatically.'
                                  if based or lean or drawing else TURN_LIMIT_REMINDER)
                        run['trace'].append(dict(kind='turn_limit_reminder',time=now(),text=reminder))
                        history.append({'role':'user','content':reminder})
                    if delegate and turn_limit>3 and step==turn_limit-3 and not run.get('delegate_record') and not run.get('delegate_last_call'):
                        # Three turns before her limit she is told to make her call now: a run on the customer's message spent all its turns playing the product and answered nothing.
                        run['delegate_last_call']=True; text=customer_delegate.LAST_CALL.format(what=customer_delegate.CALL_OF_STAGE.get(run.get('stage'),'delegate_verdict'))
                        run['trace'].append(dict(kind='turn_limit_reminder',time=now(),text=text)); history.append({'role':'user','content':text})
                    if run['kind']=='consultation' and step+1>=turn_limit:
                        offered=[]
                        history.append({'role':'user','content':'This is the final consultation turn. Answer the question now using the evidence obtained, and state any remaining uncertainty; do not call tools.'})
                    allowed=offer_definitions([available[n] for n in offered],offered,known_tools)
                    policy=offered_text(base_policy,offered,known_tools)
                    # Refresh the shared board in the system context, without injecting
                    # new user requests into the tool conversation or replaying old DMs.
                    # An input refresh can show a checkpoint that arrived during Theo's last turn.
                    # Only his own changes below count as board decisions before this audit closes.
                    if run['kind']!='audit' or not run.get('board_signature'):
                        run['board_signature']=board_signature(self.project,self.tasks)
                    run['configuration']=self.budgets.apply(run['configuration'])
                    cfg=run['configuration']
                    input_budget=cfg.get('input_context_tokens') if cfg.get('input_context_tokens') is not None else default_input(cfg)
                    if cfg.get('context_tokens'):
                        input_budget=min(input_budget,cfg['context_tokens']-(cfg.get('response_headroom_tokens') or 0))
                    fixed=request_metrics([{'role':'user','content':prompt}],policy,allowed)['estimated_input_tokens']
                    # Reserve working conversation as well as policy, schemas and request: a share of the budget, since the
                    # context below grows to whatever it is given (context_budget.CONVERSATION_SHARE).
                    reserve=conversation_reserve(input_budget,fixed)
                    memory_budget=max(1024,input_budget-fixed-reserve)
                    if delegate:
                        system=policy+'\nContext:\n'+customer_delegate.context(self.intent())
                        run['intent_revision']=(self.intent() or {}).get('revision',1)   # what she has read of the customer when she answers this request
                    elif lean:
                        system=policy+'\nContext:\n'+self.item_context(self.task(run['task_id']),run)
                    elif run.get('plan_round') and self.content_planned():
                        system=policy+'\nContext:\n'+self.item_context()
                    elif input_budget-fixed<2048:
                        # Preserve the standard capacity/power handling for undersized windows.
                        system=policy+'\nContext: '+ctx
                    else:
                        memory=self.build_context(a,own_run_id=run["id"],own_from=own_records_from(run),
                                             task_id=(self._run_topic(run) or {}).get('id'),run_kind=run['kind'],
                                             target_tokens=max(1024,min(50000-fixed,memory_budget)),max_tokens=memory_budget)
                        run['context_manifest']=manifest_summary(memory['manifest'])
                        system=policy+'\nContext: '+memory['text']
                    news=self._consultation_news(a,run) if step and run['kind'] in CONSULTATION_NEWS_RUNS else ''   # replies to queued questions (0330)
                    feedback=self._customer_news(run)   # the customer's feedback on this task, sent while the run is under way (0340)
                    for kind,text in (('consultation_replies',news),('customer_feedback',feedback)):
                        if not text: continue
                        run['trace'].append(dict(kind=kind,time=now(),text=text))
                        if history and history[-1]['role']=='user': history[-1]=dict(history[-1],content=history[-1]['content']+'\n\n'+text)
                        else: history.append({'role':'user','content':text})
                task=self.task(run['task_id']) if run.get('task_id') and not delegate else {}   # the delegate takes none of the task's declared inputs: she sees what she opens
                media=[str(self.path(e['path'])) for e in task.get('evidence',[]) if e.get('kind')=='file' and e.get('path','').startswith('feedback/') and e['path'].endswith('.png')] if task.get('feedback_for') else []
                # Progressive media disclosure follows the task's declared inputs. A read_file
                # request can explicitly attach any other accessible image/PDF next turn.
                selected_ids=set(run.get('attachment_ids',[]))
                input_paths=set(task.get('input_paths',[]))
                if task and 'input_paths' not in task:
                    legacy_brief=str(task.get('context',''))
                    input_paths.update(x['path'] for x in self.project.get('attachments',[]) if x['path'] in legacy_brief)
                media.extend(self.attachment_paths([x['id'] for x in self.project.get('attachments',[]) if (x['id'] in selected_ids or x['path'] in input_paths) and (x['type'].startswith('image/') or x['type']=='application/pdf')]))
                media.extend(str(self.path(path)) for path in input_paths if self.path(path).is_file() and self.path(path).suffix.lower() in ('.png','.jpg','.jpeg','.webp','.pdf'))
                media.extend(str(self.media_path(path)) for path in run.get('requested_media',[]))
                media.extend(self.builder_frames(run))
                media=list(dict.fromkeys(media))
                
                
                if run['kind']=='review' and task.get('design_contract'):
                    frames={}
                    for check in run.get('browser_checks',[]):
                        if check.get('screenshot'): frames[check.get('target','implementation')]=check['screenshot']
                    media.extend(str(self.workspace/'.qa'/name) for name in frames.values() if (self.workspace/'.qa'/name).exists())
                elif run['kind'] in ('review',customer_delegate.RUN_KIND) and run.get('browser_view',{}).get('image'):
                    shot=self.workspace/'.qa'/run['browser_view']['image']
                    if shot.exists(): media.append(str(shot))
                run['configuration']=self.budgets.apply(run['configuration'])
                turn_history=replay_history(history)
                with self.lock:
                    run['context_usage']=request_metrics(turn_history,system,allowed,run['configuration'].get('context_tokens'),run['configuration'].get('input_context_tokens'),run['configuration'].get('response_headroom_tokens'))
                    self._save()
                if run['kind']=='chat' and step==0 and (run['configuration'].get('context_tokens') or run['configuration'].get('input_context_tokens') is not None):
                    try: check_context(run['context_usage'])
                    except ValueError:
                        with self.lock:
                            recall=history_packet(a['name'],a['history'])
                            history=[{'role':'user','content':'Indexed recall for the configured context capacity. Prior messages remain stored verbatim. Retrieve relevant records before relying on earlier conversation: '+json.dumps(recall,ensure_ascii=False)}, {'role':'user','content':prompt}]
                            turn_history=replay_history(history)
                            run['trace'].append(dict(kind='context_selection',time=now(),policy='Configured capacity requires indexed historical recall. Current request is included whole. Prior messages can be retrieved individually; no stored text changed.',history_index=recall))
                            run['context_usage']=request_metrics(turn_history,system,allowed,run['configuration'].get('context_tokens'),run['configuration'].get('input_context_tokens'),run['configuration'].get('response_headroom_tokens'));self._save()
                try: check_context(run['context_usage'])
                except ValueError as context_error:
                    if run['configuration'].get('context_source')=='loaded instance' and 0 < run['configuration'].get('context_tokens',0) < WINDOW_MIN:
                        pass  # A genuinely undersized loaded window uses the existing low-power wait below.
                    else:
                        cfg=run['configuration']
                        def fits(messages):
                            metrics=request_metrics(messages,system,allowed,cfg.get('context_tokens'),cfg.get('input_context_tokens'),cfg.get('response_headroom_tokens'))
                            try: check_context(metrics); return True
                            except ValueError: return False
                        def roomy(messages):   # fits, with half the conversation's share still free for the turns to come
                            metrics=request_metrics(messages,system,allowed,cfg.get('context_tokens'),cfg.get('input_context_tokens'),cfg.get('response_headroom_tokens'))
                            return fits(messages) and metrics['estimated_input_tokens']<=input_budget-reserve//2
                        with self.lock:
                            # Pin relevant observations from this run before selecting
                            # working history, including the first compaction turn.
                            if input_budget-fixed>=2048 and not (lean or (run.get('plan_round') and self.content_planned())):
                                memory=self.build_context(a,task_id=(self._run_topic(run) or {}).get('id'),
                                                          run_kind=run['kind'],target_tokens=max(1024,min(50000-fixed,memory_budget)),max_tokens=memory_budget,
                                                          own_run_id=run['id'],own_from=len(run['trace']))   # all of it: the history is about to be archived
                                run['context_manifest']=manifest_summary(memory['manifest'])
                                system=policy+'\nContext: '+memory['text']
                            try: history,index=select_history(history,prompt,run,fits,files=self.working_files(run,int(reserve*FILES_SHARE*CHARACTERS_PER_TOKEN)),roomy=roomy)
                            except ValueError:raise context_error
                            turn_history=replay_history(history)
                            run['trace'].append(dict(kind='context_continuation',time=now(),text='Continued within the input budget; prior input remains available as paged records.',records=index))
                            run['context_usage']=request_metrics(turn_history,system,allowed,cfg.get('context_tokens'),cfg.get('input_context_tokens'),cfg.get('response_headroom_tokens'));self._save()
                for small_window in range(2):
                    try: check_context(run['context_usage']); break
                    except ValueError as exc:
                        # A window below WINDOW_MIN is low power (the model was loaded with a tiny context), not a run that outgrew
                        # its budget: wait for a bigger window, then refresh this run's budget from the server and check again.
                        usage=run['context_usage']; window=usage.get('context_tokens') or 0
                        # Only a window the server itself reported counts: a small preset the customer chose is their setting, not low power.
                        if small_window or not window or window>=WINDOW_MIN or run['configuration'].get('context_source')!='loaded instance': raise
                        self.power.report_low(run['configuration'].get('base_url',''),self.endpoint_name(run['configuration']),
                                              int(usage.get('estimated_input_tokens') or 0)+int(usage.get('response_headroom_tokens') or 0),window,str(exc))
                        self._wait_for_power(a,run); self._refresh_configuration(run)
                        with self.lock:
                            run['context_usage']=request_metrics(turn_history,system,allowed,run['configuration'].get('context_tokens'),run['configuration'].get('input_context_tokens'),run['configuration'].get('response_headroom_tokens'))
                attempt=0
                budget_retry=False
                while True:
                    try:
                        with self._capacity(run['configuration'],run,run['context_usage'],a['name']+' · '+run['kind']):
                            with self.lock:
                                self._guard(a,run);self.inference_boundary(run)
                            response=client.generate('',messages=copy.deepcopy(turn_history),system_prompt=system,tools=allowed,execute_tools=False,**({'media':media} if media else {}),
                                                     **reasoning_kwargs(run['configuration']['model'],run['configuration']['reasoning']))
                        run.pop('alone',None)
                        break
                    except RunParked: raise
                    except Exception as exc:
                        # A server short of memory says so ("memory guard") or answers with nothing: oMLX sends that rejection in a body the
                        # client library reads as an empty completion. On an endpoint whose simultaneous calls are limited (a local server)
                        # the request may simply not fit beside another long one, so it is first asked again with the server to itself, and
                        # the context is not reduced for that. Only a request refused while alone is too large for the host.
                        text=str(exc).lower(); empty='empty completion' in text
                        limited=(empty or 'memory guard' in text) and self.inference_config(run['configuration']).get('server_slots') is not None
                        if limited and not run.get('alone') and attempt<TRANSIENT_RETRIES:
                            attempt+=1
                            with self.lock:
                                self._guard(a,run)
                                run['alone']=True; run['activity']='Retrying when nothing else runs on the endpoint'
                                run['trace'].append(dict(kind='retry',time=now(),text=ALONE_RETRY,error=str(exc)[:300]))
                                self.event(a['name'],ALONE_RETRY,'info',run_id=run['id']);self._save()
                            continue
                        # Answered with nothing every time, also with nothing else running: taken as no memory for a request of this size.
                        inferred=limited and empty and bool(run.get('alone')) and attempt>=TRANSIENT_RETRIES
                        if (capacity_error(exc) or inferred) and run.get('budget_retries',0)<2:
                            minimum=request_metrics([{'role':'user','content':prompt}],system,allowed)['estimated_input_tokens']
                            cfg=self.budgets.reject(run['configuration'],RuntimeError(MEMORY_INFERRED+str(exc)[:200]) if inferred else exc,run['context_usage']['estimated_input_tokens'],minimum_input=math.ceil((minimum+2048)/.8))
                            if cfg:
                                with self.lock:
                                    run['configuration']=cfg;run['budget_retries']=run.get('budget_retries',0)+1
                                    run['trace'].append(dict(kind='budget_adjustment',time=now(),input_tokens=cfg['input_context_tokens'],error=str(exc)))
                                    self.event(a['name'],f"Provider capacity rejected the request. Reducing this model's input budget to {cfg['input_context_tokens']:,} tokens and continuing from saved work.",'info',run_id=run['id']);self._save()
                                budget_retry=True;break
                        if self.power.report_failure(run['configuration'].get('base_url',''),self.endpoint_name(run['configuration']),exc,self._probe_headers(run),model=run['configuration'].get('model')):
                            # No power: the server cannot be reached (confirmed by a probe) or says it serves no model (503). Wait for it instead of failing;
                            # the turn is retried as is and no recovery attempt is spent on the outage.
                            self._wait_for_power(a,run); continue
                        refused=refused_tool(exc)
                        if refused and run.get('refused_tool_retries',0)<REFUSED_TOOL_RETRIES:
                            # A gateway stopped the request over a tool it says was not defined (it was): steer the model to
                            # the other tools and retry the turn (0170). Past the bound, the usual provider failure applies.
                            note=(f'The provider refused your call to {refused}; it is not accepted in this phase. '
                                  'Continue with the other listed tools (for example write_file instead of edit_file).')
                            with self.lock:
                                self._guard(a,run)
                                run['refused_tool_retries']=run.get('refused_tool_retries',0)+1
                                notice=f'The provider refused the call to {refused}; retrying this model turn with the other tools ({run["refused_tool_retries"]} of {REFUSED_TOOL_RETRIES}).'
                                run['activity']='Retrying after a refused tool call'
                                run['trace'].append(dict(kind='retry',time=now(),text=notice,tool=refused,error=str(exc)))
                                self.event(a['name'],notice,'info',run_id=run['id']);self._save()
                            history.append({'role':'user','content':note}); turn_history.append({'role':'user','content':note})
                            continue
                        if attempt>=TRANSIENT_RETRIES or not any(s in str(exc).lower() for s in ('timed out','timeout','connection reset','server disconnected without sending a response','empty completion')): raise
                        attempt+=1
                        with self.lock:
                            self._guard(a,run)
                            run['activity']='Retrying after transient provider failure'
                            notice='Transient provider failure; retrying this model turn once.' if attempt==1 else f'Transient provider failure again; retrying this model turn ({attempt} of {TRANSIENT_RETRIES}) after a pause.'
                            run['trace'].append(dict(kind='retry',time=now(),text=notice))
                            self.event(a['name'],notice,'info');self._save()
                        if attempt>1: time.sleep(TRANSIENT_PAUSE*(attempt-1))   # a server short of memory answers with nothing: give it a moment before asking again
                if budget_retry: continue
                with self.lock:
                    run.pop('pending_browser_frame',None)
                    usage=getattr(response,'usage',None)
                    # run['usage'] sums the run's turns, into the room's totals too (0300), even for a run stopped meanwhile;
                    # provider_usage stays the last turn's usage.
                    self._count_usage(a['name'],usage,run)
                    self._guard(a,run)
                    if usage: run['provider_usage']=json.loads(json.dumps(usage,default=lambda obj: obj.model_dump() if hasattr(obj,'model_dump') else str(obj)))
                if response.finish_reason=='length' or (response.metadata or {}).get('unparsed_tool_call'):
                    # Preserve every available partial byte for diagnosis, but never execute incomplete calls.
                    sent_payload=((getattr(response,'metadata',None) or {}).get('_provider_request') or {}).get('payload') or {}
                    diagnostic=dict(kind='incomplete_model_turn',time=now(),finish_reason=response.finish_reason,
                        content=getattr(response,'content',None),reasoning=getattr(response,'reasoning',None),
                        tool_calls=getattr(response,'tool_calls',None),metadata=getattr(response,'metadata',None),raw_response=getattr(response,'raw_response',None),
                        usage=getattr(response,'usage',None),limits=dict(context_tokens=getattr(client,'max_tokens',None),output_tokens=getattr(client,'max_output_tokens',None),output_limit_explicit=getattr(client,'_max_output_tokens_explicit',None),request_output_tokens=sent_payload.get('max_completion_tokens',sent_payload.get('max_tokens'))))
                    with self.lock:
                        run['trace'].append(json.loads(json.dumps(diagnostic,default=lambda obj: obj.model_dump(mode='json') if hasattr(obj,'model_dump') else str(obj),ensure_ascii=False)))
                        self._save()
                    if response.finish_reason=='length' and not run.get('cut_last') and run.get('truncations',0)<TRUNCATION_RETRIES:
                        # The answer was cut at the output limit, usually a whole long file in one call. Nothing in it ran; the run is told so
                        # and goes on in smaller steps, in place of losing its turns and its context (a nine-minute answer of 32,768 tokens).
                        # The same request is never sent twice: the next one carries the note, and an answer cut again straight after it ends the run.
                        out=(diagnostic.get('usage') or {}).get('output_tokens') if isinstance(diagnostic.get('usage'),dict) else None
                        note=TRUNCATED.format(tokens=f'{out:,} tokens' if isinstance(out,int) and out else 'its limit')
                        with self.lock:
                            self._guard(a,run)
                            run['truncations']=run.get('truncations',0)+1; run['cut_last']=True
                            run['trace'].append(dict(kind='retry',time=now(),text=note))
                            self.event(a['name'],'An answer was cut at the output limit before its tool call was complete; nothing in it was executed. Continuing in smaller steps.','info',run_id=run['id']);self._save()
                        history.append({'role':'user','content':note})
                        continue
                    if response.finish_reason=='length':
                        raise RuntimeError('#TRUNCATION: provider reported finish_reason=length; incomplete tool calls were not executed. Inspect the recorded request limits and preserved partial response; a spending allowance or provider configuration may bound the response.')
                    raise RuntimeError('Provider returned an unparsed or incomplete tool call; no calls in this turn were executed. See the preserved partial response and provider metadata.')
                run.pop('cut_last',None)   # a whole answer arrived
                with self.lock:
                    reasoning=getattr(response,'reasoning',None)
                    if reasoning: run['trace'].append(dict(kind='provider_reasoning',time=now(),text=reasoning))
                calls=response.tool_calls or []
                if run['kind']=='consultation' and any((c.get('name') or c.get('function',{}).get('name')) not in permitted for c in calls):
                    run['trace'].append(dict(kind='rejected_tool_calls',time=now(),tool_calls=copy.deepcopy(calls),content=getattr(response,'content',None),metadata=getattr(response,'metadata',None)))
                    raise RuntimeError('Consultation attempted a forbidden tool; no calls in that turn were executed.')
                content=(response.content or '').strip()
                if run['kind']=='consultation' and step+1>=turn_limit and calls:
                    run['trace'].append(dict(kind='rejected_tool_calls',time=now(),tool_calls=copy.deepcopy(calls),text='Consultation reached its final answer turn; no further tools were run.'))
                    calls=[]
                    content=(content+'\n\n' if content else '')+'Consultation limit reached; the answer is incomplete. Inspect this run’s trace for gathered evidence.'
                call_error=(getattr(response,'metadata',None) or {}).get('tool_call_error')
                if not calls and isinstance(call_error,dict) and call_error.get('code') in ('unavailable_tool','invalid_tool_syntax'):
                    # The model wrote a call this request cannot run: a tool it was not sent, or malformed tool syntax that
                    # the server returned as text. It is not an answer: never show the markup, tell the model what it has.
                    run['unsent_tool_calls']=run.get('unsent_tool_calls',0)+1
                    run['trace'].append(json.loads(json.dumps(dict(kind='rejected_tool_calls',time=now(),content=content,tool_call_error=call_error,
                        warnings=(response.metadata or {}).get('warnings'),offered=list(offered)),default=str)))
                    if run['unsent_tool_calls']>UNSENT_TOOL_RETRIES:
                        raise RuntimeError('Provider returned an unparsed or incomplete tool call; no calls in this turn were executed. The model kept writing tool calls this run does not offer; see the rejected calls in the trace.')
                    history.extend([{'role':'assistant','content':content},{'role':'user','content':unsent_tool_feedback(call_error,offered)}])
                    continue
                if content:
                    run['trace'].append(dict(kind='response',time=now(),text=content))
                    with self.lock:
                        self._guard(a,run); self.say(a,content,run=run)
                if not calls:
                    if run['kind']=='peer_review' and task.get('escalation_for') and not run.get('resolution') and run.get('resolution_reminders',0)<2:
                        run['resolution_reminders']=run.get('resolution_reminders',0)+1
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':'The escalation is not resolved by a written recommendation. Call resolve_review now with action retest, repair, or hold, rationale, and concrete instructions. Choose hold if available tools cannot verify the result.'}])
                        continue
                    if run['kind']=='review' and content and not (run.get('verdict') or run.get('build_report') or run.get('verdict_reminder')) and step+1<turn_limit:
                        # A written verdict is not a verdict: without this a review that ended in prose was recorded as blocked and
                        # went straight to Mara. Riley is asked once, as an owner is asked for report_progress.
                        run['verdict_reminder']=True
                        reminder=('This build check is still open. Call finish_check with your measurements. Send each row as an object. If a call failed, correct that call using the same evidence.'
                                  if (task or {}).get('build_check') else
                                  'A review ends with finish_review, and this run has not called it: nothing is recorded yet. Call finish_review now: pass when what you exercised works (unverified items in coverage_gaps), changes_requested for failures you reproduced, blocked only when the deliverable could not be exercised.')
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':reminder}])
                        continue
                    if delegate and content and not (run.get('delegate_record') or run.get('delegate_reminder')) and step+1<turn_limit:
                        # What she writes is not a record: she is asked once for the call that ends her run.
                        run['delegate_reminder']=True
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':customer_delegate.REMIND_INTENT if run.get('stage')=='intake' else customer_delegate.REMIND_TALK if run.get('stage')=='talk' else customer_delegate.REMIND_VERDICT}])
                        continue
                    if not content: raise RuntimeError('Model returned neither text nor a tool call.')
                    gate=self._diagram_gate(a,run,turns_left=step+1<turn_limit)
                    if gate:
                        # A diagram of the architecture does not render (0290): the run is not accepted yet; one more turn to fix it.
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':gate}])
                        continue
                    with self.lock:
                        self._guard(a,run)
                        continuing=watch is not None and step+1<turn_limit and self._can_continue_working(a,run)
                        # A conversation that is exhausted is not continued in place: the run ends on its checkpoint and
                        # _complete resumes the task in a fresh run (relay).
                        relay=continuing and self.relay_due(run)
                    if continuing and not relay:
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':'Your working progress is saved. Continue the next step of this existing assignment now; no manager reauthorization is needed. If an input is genuinely missing, report status=blocked with its cause and owner. Submit ready as soon as this task’s criteria are implemented and one check of your own passes; QA verifies the rest.'}])
                        next_step=step+1
                        run['trace'].append(dict(kind='working_continuation',time=now(),turn=next_step,text='Continuing the existing assignment within this run’s remaining allowance.'))
                        signal=watch.end_turn(content,self._context_share(run))
                        if signal: self._checkin(a,run,history,watch,signal,turn_limit)
                        continue
                    if (run.get('submission_required') and not run.get('task_submission') and not (task or {}).get('feedback_for')
                            and run.get('submission_reminders',0)<SUBMISSION_REMINDERS and step+1<turn_limit and not relay):
                        # Said up to three times: an answer in prose submits nothing, and a model that ended each sitting with "in progress, the tool has no working status" parked its task twice and had it narrowed.
                        run['submission_reminders']=run.get('submission_reminders',0)+1; run['submission_reminder']=True
                        reminder='Nothing is submitted: an answer in words ends this sitting as a stop and parks the task. There is no "working" status; keep working here. '+(f'You have {turn_limit-step-1} turns left. Continue building with the next tool call. Use report_progress with status=ready after implementing and checking the assignment, or status=blocked only for a missing input you cannot supply.'
                                  if self.content_planned() and (based or (task or {}).get('item')) else
                                  'Report progress explicitly: use status=ready as soon as this task’s criteria are implemented and one check of your own passes (what you did not check goes in verification_pending; QA verifies it). If something is not implemented yet, report status=working and take the next assigned step; you do not need manager reauthorization. If an input is missing, use status=blocked and name its cause and owner. Publishing or summarizing does not request full QA.')
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':reminder}])
                        continue
                    with self.lock:
                        self._guard(a,run)
                        check=self._parallel_plan_check(a,run,turns_left=step+1<turn_limit)
                    if check:
                        # The plan leaves a teammate with nothing to start (0200): one more turn to give them a first task or say why not.
                        history.extend([{'role':'assistant','content':content},{'role':'user','content':check}])
                        continue
                    with self.lock:
                        self._guard(a,run)
                        run.update(status='completed',result=content,finished=now())
                        self._complete(a,run,content)
                    break
                wire_calls=[]
                for call in calls:
                    args=call.get('arguments',call.get('function',{}).get('arguments',{}))
                    wire_calls.append({'id':call.get('call_id') or call.get('id'),'type':'function',
                                       'function':{'name':call.get('name') or call.get('function',{}).get('name'),
                                                   'arguments':args if isinstance(args,str) else json.dumps(args)}})
                history.append({'role':'assistant','content':content,'tool_calls':wire_calls})
                any_failed=False
                for call in calls:
                    name=call.get('name') or call.get('function',{}).get('name')
                    args=call.get('arguments',call.get('function',{}).get('arguments',{}))
                    cid=call.get('call_id') or call.get('id')
                    if not cid: raise RuntimeError('Tool call has no id.')
                    parse_error=None; failed=False
                    try:
                        if isinstance(args,str): args=json.loads(args)
                        if not isinstance(args,dict): raise ValueError('Expected tool arguments object.')
                    except (ValueError,TypeError) as exc: parse_error=exc
                    with self.lock:
                        self._guard(a,run)
                        run['trace'].append(dict(kind='tool_call',time=now(),name=name,arguments=args,tool_call_id=cid))
                        self.say(a,'Calling '+str(name)+' · '+json.dumps(args,ensure_ascii=False,default=str),'tool',metadata=dict(run_id=run['id'],tool_call_id=cid,tool_kind='tool_call',name=name,arguments=args))
                    try:
                        if parse_error: raise parse_error
                        args,read_as=tool_arguments.read(name,args)   # another tool's argument names, where they have one reading
                        # The verdict's diagram gate reads results checked here, outside the lock (0290).
                        if name=='finish_review' and run['kind']=='review': self._prepare_review_diagrams(run)
                        with self.lock:
                            self._guard(a,run)
                            if name not in available or name not in allowed_tools(a,run,self.task(run['task_id']) if run.get('task_id') else None):
                                raise ValueError('Tool is not authorized in this work phase: '+str(name)+f'. This restriction applies to {a["name"]} in this {run["kind"]} run, not to the project globally. Meetings, consultations and peer reviews do not write files; Theo coordinates rather than writes implementation. Hand the work to the file owner in an assigned task run instead of trying to unlock a global phase.')
                            run['activity']={'write_file':'Writing files','edit_file':'Editing files','validate_files':'Checking syntax','read_file':'Reading files','render_file':'Looking at a rendered file','search_files':'Searching files','execute_command':'Running a command','run_program':'Running the program'}.get(name,'Using '+str(name))
                            # Writes and their cancellation checks are atomic. Slow external
                            # tools run without holding the UI/state lock.
                            args=tool_arguments.coerce(available[name],args)   # the signature's types from the forms a model sends; refused with the expected form
                            earlier=(run.get('verdict') or {}).get('verdict') if name=='finish_review' else None
                            if name not in SLOW_TOOLS:
                                before=board_signature(self.project,self.tasks) if run['kind']=='audit' else None
                                try:
                                    result=available[name](**args)
                                finally:
                                    if before is not None:
                                        run['board_signature']=acknowledge_board_changes(run.get('board_signature'),before,board_signature(self.project,self.tasks))
                        if name in SLOW_TOOLS:
                            result=available[name](**args)
                        if name in RELATIVE_RESULT_TOOLS: result=self.relativize(str(result))
                        if earlier and (run.get('verdict') or {}).get('verdict') not in (None,earlier): result=str(result)+f'\nThis replaces the verdict recorded earlier in this run ({earlier}): the last one counts.'
                        if read_as: result=str(result)+tool_arguments.note(name,read_as)
                        if name in RESEARCH_TOOLS:
                            try: failed=json.loads(result).get('success') is False
                            except (ValueError,AttributeError): pass
                        if name in ('write_file','edit_file'):
                            # The written file's diagrams, checked now (0290): the author fixes what does not render in this run.
                            note=self.diagram_write_note(args.get('path',''))
                            if note: result=str(result)+'\n'+note
                        with self.lock:
                            self.say(a,str(name)+' → '+str(result),'tool',metadata=dict(run_id=run['id'],tool_call_id=cid,tool_kind='tool_result',name=name,result=str(result)))
                    except InterruptedError: raise
                    except Exception as exc:
                        with self.lock:
                            actions=self.stall_action_options(run) if name=='resolve_stall' else []
                        result=tool_error_feedback(name,available.get(name),args,exc,{'eligible_actions':actions}); failed=True
                        with self.lock: self.say(a,str(result),'tool',metadata=dict(run_id=run['id'],tool_call_id=cid,tool_kind='tool_result',name=name,result=str(result)))
                    with self.lock:
                        run['trace'].append(dict(kind='tool_result',time=now(),name=name,text=str(result),tool_call_id=cid))
                        self._save()
                    history.append({'role':'tool','name':name,'tool_call_id':cid,'content':str(result)})
                    if watch: watch.tool(name,args if isinstance(args,dict) else {},str(result),failed)
                    any_failed=any_failed or failed
                    if run.get('stall_resolution') or run.get('task_submission') or run.get('build_report') or run.get('delegate_record'): break
                if any_failed and prune_repeated_failures(history):
                    # The repeated bad call is an attractor in the context; the latest error and the correction stay.
                    with self.lock:
                        run['trace'].append(dict(kind='history_pruned',time=now(),text='Earlier turns that failed with the same tool error were removed from the model’s context so the correction is what it sees.')); self._save()
                if (run.get('task_submission') or {}).get('status')=='ready':
                    # Explicit submissions obey the same diagram gate as a final
                    # message. Remove readiness before a check can stop the run.
                    submission=run.pop('task_submission')
                    gate=self._diagram_gate(a,run,turns_left=step+1<turn_limit)
                    if gate:
                        with self.lock:
                            self.task(run['task_id']).get('progress',{}).update(status='working')
                        history.append({'role':'user','content':gate})
                        continue
                    run['task_submission']=submission
                if run.get('verdict') or run.get('resolution') or run.get('stall_resolution') or run.get('task_submission') or run.get('build_report') or run.get('delegate_record'):
                    # Structured decisions are terminal: do not ask the model to decide again.
                    checked=run.get('build_report') or {}
                    final=(run.get('verdict',{}).get('summary') or run.get('task_submission',{}).get('summary') or (run.get('delegate_record') or {}).get('summary')
                           or (f'Check reported after {checked.get("uses")} uses of the product: {sum(l["ok"] for l in checked["brief"])} of {len(checked["brief"])} things the brief asks for work, '
                               f'{len(checked["defects"])} defect(s), {len(checked["thin"])} thin.' if checked else '')
                           or 'Internal decision recorded: '+str(run.get('resolution') or run.get('stall_resolution')))
                    with self.lock:
                        self._guard(a,run)
                        run.update(status='completed',result=final,finished=now())
                        self._complete(a,run,final)
                    break
                next_step=step+1
                if watch:
                    signal=watch.end_turn(content,self._context_share(run))
                    if signal and run['kind']=='audit':
                        with self.lock:
                            self._guard(a,run)
                            final='Office ended this board review after '+signal['signal']+'; recorded decisions and unresolved work remain on the board. The next board outcome can trigger another review.'
                            run['trace'].append(dict(kind='audit_watch_stop',time=now(),signal=signal['signal'],reason=signal['text'],turn=signal['turn']))
                            run.update(status='completed',result=final,finished=now())
                            self._complete(a,run,final)
                        break
                    if signal: self._checkin(a,run,history,watch,signal,turn_limit)
        except RunParked:
            with self.lock:self.park_run(a,run,history,next_step,watch)
        except Exception as exc:
            if isinstance(exc,SettingRejected) or (not isinstance(exc,InterruptedError) and rejected_setting(exc)):
                with self.lock: self._setting_incident(a,run,exc)
                return
            if not isinstance(exc,InterruptedError) and out_of_quota(exc):
                with self.lock: self._quota_incident(a,run,exc)
                return
            if isinstance(exc,TurnLimit) and self._office_submits(a,run,exc): return
            with self.lock:
                run.update(status='stopped' if isinstance(exc,InterruptedError) else 'failed',error=str(exc),finished=now())
                self.say(a,str(exc),'error')
                plan=self.project.get('architecture_plan') or {}
                if run.get('architecture_plan') is not None and plan.get('run_id')==run['id']:
                    plan.update(status='failed',error=str(exc),finished=now())
                    self.event('Office',f'Theo\'s planning from the architecture could not complete ({str(exc)[:200]}); his board audit keeps the board true to it.','architecture',task_id=plan.get('task_id'))
                if (run.get('parallel_plan') or {}).get('status')=='asked': self._parallel_plan_record(run,error=str(exc))
                if run['kind']=='audit' and a['name']=='Theo' and not isinstance(exc,InterruptedError): self._audit_unfinished(run,exc)
                if run['kind']=='architecture_review': self._architecture_answer(a,run,error=exc)
                elif run.get('task_id') and run['kind'] not in ('consultation',customer_delegate.RUN_KIND):   # a run of the delegate's that fails changes nothing on what she looked at
                    t=self.task(run['task_id'])
                    self._office_progress(a,run,t,exc)
                    repair_run=(t.get('verification_recovery') or {}).get('repair_run_id')==run['id'] and (t.get('verification_recovery') or {}).get('status')=='repair'
                    recovery=t.get('orchestration_recovery') or {}
                    if recovery.get('status')=='dispatched' and recovery.get('run_id')==run['id'] and t['version']==run['task_version']:
                        recovery.update(status='failed',error=str(exc),failure_kind=failure_kind(exc))
                    technical=None if isinstance(exc,InterruptedError) else failure_kind(exc)
                    # A run that stopped before submitting is counted: at the second in a row the board narrows the task instead of retrying it.
                    if t['version']==run['task_version'] and run['kind']=='task' and technical=='stalled' and not repair_run and not self.submission_ready(t,run): self.unsubmitted_stop(t,exc)
                    if t['version']==run['task_version'] and run['kind']=='task' and technical and technical!='diagrams' and not repair_run and self.published_result(t):
                        self.deliver_for_testing(t,run,exc,technical)
                    elif t['version']==run['task_version']:
                        self.revision_stage(t,'stopped' if isinstance(exc,InterruptedError) else 'failed',a['name'],str(exc))
                        if run['kind']=='meeting' and (run.get('meeting') or {}).get('kind')=='verification_recovery':
                            t['verification_recovery']['status']='failed'; t['verification_recovery']['error']=str(exc)
                        elif run['kind'] in ('task','meeting','peer_review'): t.update(state='backlog',error=str(exc),modified=now())
                    if run['kind']=='review' and t['version']==run['task_version']:
                        if isinstance(exc,ReviewSourceChanged):self.retry_changed_review(t)
                        else:t['review']={'status':'failed','text':str(exc)}
                    if repair_run: self.interrupt_verification_repair(t,run['id'],str(exc))
                if run['kind']=='orchestration':
                    recovery=(self.task(run['task_id']) if run.get('task_id') else self.project).get('orchestration_recovery',{})
                    recovery.update(status='failed',error=str(exc),retryable=isinstance(exc,ReviewSourceChanged),**({'cause':'sources'} if isinstance(exc,ReviewSourceChanged) else {}))
                if run.get('dm'):
                    next(d for d in self.dms if d['id']==run['dm'])['status']='failed'
                if run.get('meeting') is not None: run['meeting']['status']='finished'
        finally:
            with self.lock:
                self.room_messages.pop(run['id'],None)
                if run.get('consultation_dm'):
                    dm=next(d for d in self.dms if d['id']==run['consultation_dm'])
                    if dm['status']=='reading' and run['status']!='parked': dm['status']='failed'
                    self.consultation_parents.pop(run['id'],None)
                if run.get('dm') and run['status']!='parked':
                    dm=next(d for d in self.dms if d['id']==run['dm'])
                    if self.agents[dm['sender']].get('visit')==dm['id']: self.agents[dm['sender']]['visit']=None
                    self._walk(a,a['home'])
                a['busy']=False
                self.run_credentials.pop(run['id'],None)
                if run['status']=='parked': a.update(state='paused',task_id=run.get('task_id'))
                elif not a['target']: a.update(state='idle',task_id=None)
                self._save()

    def _office_submits(self,a,run,exc):
        """The base or an item used all its turns without reporting ready. What is saved is submitted all the same: the
        office runs the product's self-check on it. Passing, the item is done, as it would be on the builder's report (the
        self-check is the acceptance, not the builder's word); failing, the run ends as before and the failure is written
        into its record, so the next run starts on it. Three of three core item runs on a local model had ended this way
        with their own checks green and the report never made. Runs without the room lock."""
        with self.lock:
            t=self.task(run['task_id']) if run.get('task_id') else None
            staged=bool(t) and run.get('kind')=='task' and a['name']==t.get('owner') and self.content_planned() and bool(t.get('item') or t.get('base')) and not run.get('task_submission') and t['version']==run.get('task_version')
        if not staged: return False
        try: found=self.selfcheck_gate(a,run)
        except ValueError as why:
            exc.args=(str(exc)+' '+content_plan.OFFICE_SUBMIT_FAILED.format(why=str(why).split('\nOutput:')[0][:400]),)
            with self.lock: run['trace'].append(dict(kind='office_submission',time=now(),ok=False,text=str(why)[:400]))
            return False
        if found is None: return False
        try: self.record_progress(a['name'],run,content_plan.OFFICE_SUBMIT_SUMMARY.format(turns=run.get('steps')),content_plan.OFFICE_SUBMIT_NEXT,status='ready')
        except ValueError as why:
            exc.args=(str(exc)+' '+content_plan.OFFICE_SUBMIT_FAILED.format(why=str(why)[:400]),); return False
        self.selfcheck_passed(run,found)
        final=content_plan.OFFICE_SUBMITTED.format(id=t['id'],turns=run.get('steps'))
        with self.lock:
            run['trace'].append(dict(kind='office_submission',time=now(),ok=True,text=final))
            self.event('Office',final,'task',task_id=t['id'])
            run.update(status='completed',result=final,finished=now())
            self._complete(a,run,final)
        return True

    def _office_progress(self,a,run,t,exc):
        """An owner's task run ended without report_progress (turn limit, technical stop, stall stop): the office writes the
        task's progress record from the run's trace (board_memory.office_progress), so the next run starts from the board.
        Caller holds the lock."""
        if run.get('kind')!='task' or a['name']!=t.get('owner') or a['name']=='Theo' or t['version']!=run.get('task_version'): return
        progress=office_progress(run,t,exc,now())
        if not progress: return
        t['progress']=progress
        run['trace'].append(dict(kind='office_progress',time=now(),text=progress['summary'],next_step=progress['next_step']))
        self.event('Office',f'{a["name"]}\'s run on #{t["id"]} ended without a progress report; the office recorded what it changed and checked, and where to resume.','task',task_id=t['id'])

    def endpoint_name(self,cfg):
        eid=cfg.get('endpoint_id','')
        return next((e['name'] for e in self.config['endpoints'] if e['id']==eid),cfg.get('base_url',''))

    def _probe_headers(self,run):
        token=self.run_credentials.get(run['id']) or (self.credential(run['configuration']) if run.get('configuration') else '')
        return {'Authorization':'Bearer '+token} if token else {}

    def _wait_for_power(self,a,run):
        """Hold this run while its model service is unreachable; say so once per outage in the room."""
        cfg=run['configuration']; url=cfg.get('base_url',''); name=self.endpoint_name(cfg)
        record=self.power.record(url)
        with self.lock:
            self._guard(a,run)
            run['activity']='Waiting for the model service (no power)'
            down='answers but serves no model' if record.get('unavailable') else 'cannot be reached'
            run['trace'].append(dict(kind='outage_wait',time=now(),text=f'No power: {name} ({url}) {down}: {record.get("error","")}. Waiting for it to answer again.'))
            if self.project.get('power_outage_since')!=record.get('since'):
                self.project['power_outage_since']=record.get('since')
                if record.get('status')=='low':
                    text=(f'Low power: the AI inferencer {name} at {url} answers, but its loaded context window is {record.get("context_tokens",0):,} tokens and the team\'s requests '
                          f'need about {record.get("needed_tokens",0):,} (input plus the output reserve). The team waits; nothing is lost. Reload the model with a larger window or pick another endpoint in Project model defaults.')
                else: text=f'No power: the AI inferencer {name} at {url} {down} ({record.get("error","no answer")}). The team waits; nothing is lost. Restart it or pick another endpoint in Project model defaults.'
                self.event('Office',text,'power')
            self._save()
        self.power.wait(url,name,self._probe_headers(run),should_stop=lambda: self.capacity_stopped(run))
        with self.lock:
            self._guard(a,run)
            run['activity']='Thinking'
            run['trace'].append(dict(kind='outage_end',time=now(),text=f'Power is back: {name} answers again.'))
            if self.project.get('power_outage_since') is not None:
                self.project['power_outage_since']=None
                self.event('Office',f'Power is back: {name} answers again. The team resumes where it stopped.','power')
            self._save()

    def _refresh_configuration(self,run):
        """After low power ends, the run takes the server's current window: capacities are re-discovered and the
        run's budget recomputed, so the next check sees the reloaded model, not the one it started with."""
        cfg=run.get('configuration') or {}
        try: self.discover_models(cfg.get('endpoint_id',''))
        except Exception: pass
        with self.lock:
            endpoint=next((e for e in self.config['endpoints'] if e['id']==cfg.get('endpoint_id')),None)
            if endpoint: cfg.update(context_config(endpoint,cfg['model']))

    def power_endpoints(self):
        """[(base_url, name, [agents])] for the endpoints this room's team uses."""
        used={}
        for a in self.agents.values():
            try: cfg=self.run_config(a)
            except ValueError: continue
            used.setdefault(cfg['base_url'],(self.endpoint_name(cfg),[]))[1].append(a['name'])
        return [(url,name,agents) for url,(name,agents) in used.items()]

    def power_status(self):
        return self.power.status(self.power_endpoints()) if self.project else dict(dark=False,since=None,reason='',endpoint=None,affected=[],probed_at=None,next_probe_in=None)

    def power_watch_once(self):
        """Probe the endpoints this room uses when they were never probed or are known down, so a room goes dark
        (and lights up again) even while no run is touching the server. Key-protected endpoints without a key are left alone."""
        with self.lock: endpoints=self.power_endpoints() if self.project else []
        for url,name,agents in endpoints:
            rec=self.power.record(url)
            if rec.get('status') not in (None,'down'): continue
            with self.lock:
                cfg=self.run_config(self.agents[agents[0]]); token=self.credential(cfg)
                protected=any(e.get('auth_required') and e['base_url']==url for e in self.config['endpoints'])
            if protected and not token: continue
            self.power.probe(url,name,{'Authorization':'Bearer '+token} if token else {})

    def probe_power(self):
        """The customer asked for a probe now (the backup unit's Restart button)."""
        for url,name,agents in self.power_endpoints():
            a=self.agents[agents[0]]; cfg=self.run_config(a)
            token=self.credential(cfg); self.power.probe(url,name,{'Authorization':'Bearer '+token} if token else {},manual=True)
        return self.power_status()

    @contextmanager
    def _capacity(self,cfg,run,usage,label):
        """Hold this request's share of a server's context window while the model works (a server that
        serves parallel slots out of one window kills every seat when the sum exceeds it). A request
        that has to wait says so on its run; a stopped run stops waiting."""
        pool=self.inference.for_config(cfg)
        profile=self.inference_config(cfg)
        endpoint=next((e for e in self.config['endpoints'] if e['id']==profile.get('endpoint_id')),None)
        endpoint_name=(endpoint or {}).get('name','endpoint')
        def waiting(holders,reason='endpoint_queue'):
            with self.lock:
                run['activity']='Queued for '+endpoint_name if reason=='endpoint_queue' else 'Waiting for model context memory'
                run['trace'].append(dict(kind='capacity_wait',time=now(),reason=reason,endpoint_id=profile.get('endpoint_id'),limit=profile.get('server_slots'),text=run['activity']+'; held by '+', '.join(f"{h['label']} ({h['tokens']} tokens)" for h in holders)+'.',holders=holders)); self._save()
        server=self.inference.server_for_config(profile)
        # After an answer with nothing the turn is asked again with the server to itself (run['alone']): a server short of memory
        # rejects a long request while another long one is in it, and answers it once that one has finished.
        # With a limit on the combined input of its calls (max_concurrent_input_tokens), this call holds its own input: two long calls then
        # never run together, and one longer than the limit runs by itself.
        size=min(int(usage.get('estimated_input_tokens') or 0),server.capacity) if server.capacity else 0
        with server.reserve(size,label=label,should_stop=lambda: self.capacity_stopped(run),on_wait=waiting,alone=bool(run.get('alone')) and profile.get('server_slots') is not None) as server_waited:
            if pool:
                with pool.reserve(pool.need(usage.get('estimated_input_tokens') or 0,usage.get('response_headroom_tokens')),label=label,should_stop=lambda: self.capacity_stopped(run),on_wait=lambda holders:waiting(holders,'model_context')) as waited:
                    if waited or server_waited:
                        with self.lock: run['activity']='Thinking'; self._save()
                    yield
            else:
                if server_waited:
                    with self.lock: run['activity']='Thinking'; self._save()
                yield

    def inference_config(self,cfg):
        """Read the endpoint's live limit; stale run snapshots cannot reset it."""
        with self.lock:
            endpoint=next((e for e in self.config['endpoints'] if e['id']==cfg.get('endpoint_id')),None)
            if endpoint is None:endpoint=next((e for e in self.config['endpoints'] if e['base_url']==cfg.get('base_url')),None)
            profile=dict(cfg,endpoint_id=endpoint['id'] if endpoint else cfg.get('endpoint_id'),
                         server_slots=endpoint.get('max_concurrent_requests') if endpoint else cfg.get('server_slots'),
                         server_tokens=endpoint.get('max_concurrent_input_tokens') if endpoint else cfg.get('server_tokens'))
            self.inference.configure_endpoint(profile)
            return profile

    @staticmethod
    def _context_share(run):
        """Share of the input budget the run's latest request used (approximate estimate), or None."""
        usage=run.get('context_usage') or {}
        estimate=usage.get('estimated_input_tokens'); budget=usage.get('input_context_tokens')
        if budget is None and usage.get('context_tokens') and usage.get('response_headroom_tokens') is not None: budget=usage['context_tokens']-usage['response_headroom_tokens']
        return estimate/budget if estimate and budget and budget>0 else None

    def _checkin(self,a,run,history,watch,signal,turn_limit):
        """A bounded check-in at a turn boundary (0070, 0320). One model call: Theo, or Mara for a technical
        signal, answers 'continue' (kept in the trace only) or a short direction that the room and the
        owner's next turn both see. Only a direction on a stall signal counts toward MAX_DIRECTIONS; the routine
        check-in never uses one up. Once MAX_DIRECTIONS directions are given, the next stall without progress since
        the last direction ends the run; the failure path then sends a published result to QA, or recovers."""
        def record(agent,decision,text,**fields):
            run['trace'].append(dict(kind='checkin',time=now(),turn=signal['turn'],agent=agent,signal=signal['signal'],signal_kind=signal['kind'],reason=signal['text'],decision=decision,text=text,**fields))
            self._save()
        stall=signal['signal']!='periodic'
        if watch.directions>=MAX_DIRECTIONS:
            with self.lock:
                self._guard(a,run)
                if stall and not watch.progress_since_direction:
                    record('Office','stop',f'{watch.directions} directions were given and the run made no progress since the last one.')
                    raise RuntimeError(f'{CHECKIN_STOP}: {watch.directions} check-in directions were given and the run made no progress since the last one '
                                       f'({watch.progress_rule()}; {signal["text"]}). Work is saved.')
                record('Office','bound',f'The direction limit ({MAX_DIRECTIONS}) is reached'+(' and the owner made progress since the last direction' if stall else '')+
                       ', so no further check-in; a stall with no progress since the last direction ends the run.')
                watch.checked(False)
                if stall: watch.progress_since_direction=False  # Consume this one grace; future stalls need new progress.
            return
        name='Mara' if signal['kind']=='technical' else 'Theo'
        if name==a['name']: name='Theo' if name=='Mara' else 'Mara'
        checker=self.agents[name]; problem=''; cfg=None
        with self.lock:
            self._guard(a,run); t=self.task(run['task_id'])
            program=(t.get('program') or {}).get('command'); dtype=t.get('deliverable_type') or 'application'
            written=[p for p in produced_artifacts(t) if working_file(self.workspace,p)] if dtype in ('document','design') else []
            published=', '.join(x for x in (('preview '+t['preview']) if t.get('preview') else '', ('program '+program) if program else '', ('on disk: '+', '.join(written[:8])) if written else '') if x) or 'none yet'
            errors='\n'.join(f'- {count}× {text[:300]}' for text,count in watch.open_errors().items()) or 'none'
            recent='\n'.join(f'{i}. {text}' for i,text in enumerate(watch.recent,1)) or '(no written responses yet)'
            # What to suggest depends on how the deliverable is delivered (0320): a document is never published.
            examples={'document':'write the section, inspect the document, then submit report_progress(status=ready) when its criteria are met (documents need no publish step)',
                      'design':'submit a finished usable asset with report_progress(status=ready); never wait for a consumer that depends on this task. Later integrated visual checks belong in next_step'}.get(dtype,
                     'make the next edit, save a checkpoint, or submit report_progress(status=ready) only when this task’s criteria are met')
            prompt=(f'CHECK-IN on {a["name"]}’s run for task #{t["id"]}, turn {signal["turn"]} of {turn_limit}. Why now: {signal["text"]}\n'
                    f'Directions already given in this run: {watch.directions} of {MAX_DIRECTIONS} (a direction at a routine check-in does not count).\n'
                    'Answer with exactly one of:\n- continue — the work is converging and you have nothing to add (nothing is posted);\n'
                    f'- a direction of at most {DIRECTION_WORDS} words to {a["name"]}: the single next concrete step, for example {examples}, or fix the tool arguments as the error says. '
                    'Technical decisions stay inside the team; never involve the customer. Reading, searching and consulting to orient are work too; '
                    'judge from the tool calls below whether they lead somewhere.\n'
                    +('This is a technical signal: advise on tool use, module structure, or finishing within the model’s context.\n' if signal['kind']=='technical' else '')
                    +('This is a QA review: reading, looking and testing are its work. Direct it toward a correct test call or its verdict (finish_review), never toward editing or publishing.\n' if run['kind']=='review'
                      else f'This is a {dtype} task. How it is delivered: {delivery_rule(dtype)}\n')
                    +'Task: '+json.dumps(task_packet(t,brief=True),ensure_ascii=False)+'\nFiles changed in this run: '+(', '.join(watch.changed) or 'none')
                    +'\nPublished result: '+published+'\nLatest tool calls (oldest first):\n'+watch.calls_text()
                    +'\nTool errors since the last check-in that no later success of the same tool resolved:\n'+errors+f'\n{a["name"]}’s last responses (oldest first):\n'+recent)
            system=(f'You are {name}, {story.role_of(self.project,checker)}. {story.personality_of(self.project,checker)}\nYou are checking in on {a["name"]}’s work at a turn boundary, '
                    'as a teammate who notices when work stops converging. You have no tools: answer from what is shown, in plain words.')
            messages=[{'role':'user','content':prompt}]
            try:
                cfg=self.run_config(checker)
                fixed=request_metrics(messages,system,[])['estimated_input_tokens']
                allowance=cfg.get('input_context_tokens') if cfg.get('input_context_tokens') is not None else default_input(cfg)
                if cfg.get('context_tokens'): allowance=min(allowance,cfg['context_tokens']-(cfg.get('response_headroom_tokens') or 0))
                if allowance-fixed>2048:
                    memory=self.build_context(checker,task_id=t['id'],run_kind='checkin',target_tokens=min(12000,allowance-fixed-1024),max_tokens=allowance-fixed-1024)
                    system+='\nContext: '+memory['text']
                check_context(request_metrics(messages,system,[],cfg.get('context_tokens'),cfg.get('input_context_tokens'),cfg.get('response_headroom_tokens')))
            except ValueError as exc: cfg=None; problem=str(exc)
            run['activity']=f'Check-in with {name}'; self._save()
        answer=''
        if cfg is not None:
            try:
                with self._capacity(cfg,run,request_metrics(messages,system,[],cfg.get('context_tokens'),cfg.get('input_context_tokens'),cfg.get('response_headroom_tokens')),name+' · check-in'):
                    with self.lock:self.inference_boundary(run)
                    response=self.client(cfg).generate('',messages=messages,system_prompt=system,**reasoning_kwargs(cfg['model'],cfg['reasoning']))
                with self.lock: self._count_usage(name,getattr(response,'usage',None))   # the checker's turn, not the run's (0300)
                answer=(response.content or '').strip()
                if not answer: problem='The check-in returned no text.'
            except RunParked: raise
            except Exception as exc: problem=str(exc)
        with self.lock:
            self._guard(a,run); run['activity']='Thinking'
            if not answer:
                # Reported, never silent: the owner continues, the stall counts as discussed.
                record(name,'unavailable',problem)
                self.event(name,f'Check-in on #{t["id"]} could not run ({problem[:200]}); {a["name"]} continues.','info')
                watch.checked(False); self._save(); return
            decision,text=parse_checkin(answer)
            if decision=='continue':
                record(name,'continue',answer); watch.checked(False); return
            words=len(text.split())
            record(name,'direction',text,words=words,over_limit=words>DIRECTION_WORDS,counted=stall)
            self.event(name,text,'checkin',task_id=t['id'],run_id=run['id'])
            checker['history'].append(dict(id=uuid.uuid4().hex,time=now(),kind='checkin',text=text,task_id=t['id'],run_id=run['id']))
            checker.update(bubble=text,bubble_until=time.monotonic()+10)
            message=f'{name} (check-in): {text}'
            a['history'].append(dict(id=uuid.uuid4().hex,time=now(),kind='checkin',text=message,agent=name,run_id=run['id']))
            history.append({'role':'user','content':message})
            watch.checked(True,counted=stall); run['directions']=watch.directions; self._save()

    def complete_handoff(self,a,t,run):
        """Complete an explicitly commissioned internal handoff, without claiming QA."""
        # A module with nothing runnable published (Ada's theme file, Mara's persistence module) cannot pass an independent
        # review ("Executable code has nothing runnable published"): it is handed off and verified through the application
        # that loads it, whatever review mode its task was created with.
        module=(t.get('deliverable_type')=='application' and t.get('audience')=='internal' and t.get('delivery_scope','task')=='task' and not t.get('program') and not t.get('preview')
                and (self.project.get('delivery_plan') or {}).get('integration_task_id')!=t['id'] and not t.get('escalation_for') and not t.get('peer_review') and t.get('feedback_for') is None
                and not t.get('architecture_document') and not t.get('design_contract')
                # A module, not an application nobody published: the product's entry exists in another task.
                and any(o['id']!=t['id'] and o['state']!='cancelled' and (o.get('preview') or o.get('program')) and o.get('deliverable_type','application')=='application' for o in self.tasks))
        if t.get('review_mode','independent')!='handoff' and not module: return False
        if not module and ((run.get('task_submission') or {}).get('effective_review_mode')=='independent' or effective_review_mode(self.project,t)=='independent'):
            self.event('Office',f'#{t["id"]} requires independent QA because the delivered task is a published application, integration, or agreement-bound deliverable.','review',task_id=t['id'])
            return False
        eligible=((t.get('created_by')=='Theo' or module) and t.get('audience')=='internal'
                  and t.get('deliverable_type') in ('document','design','application') and t.get('delivery_scope','task')=='task'
                  and not t.get('architecture_document') and not t.get('design_contract')
                  and (t.get('deliverable_type')!='application' or (not t.get('program') and not t.get('preview')
                       and (self.project.get('delivery_plan') or {}).get('integration_task_id')!=t['id']))
                  and t.get('owner')==a['name'] and run.get('kind')=='task')
        artifacts=[p for p in produced_artifacts(t) if working_file(self.workspace,p)]
        if t.get('deliverable_type')=='application':
            artifacts=list(dict.fromkeys(e['path'] for e in t.get('evidence',[]) if e.get('kind')=='file' and e.get('path') and working_file(self.workspace,e['path'])))
        if not eligible or not self.submission_ready(t,run) or not artifacts:
            reason='Internal handoff requires an eligible task, a current ready submission and an existing produced artifact.'
            t.update(state='backlog',resume_required=True,submission_hold=True,error=reason,modified=now())
            self.event(a['name'],f'#{t["id"]}: '+reason,'task',task_id=t['id'])
        else:
            t.update(state='done',accepted_by=a['name'],error='',resume_required=False,submission_hold=False,modified=now(),
                     review={'status':'handoff','independently_verified':False,'accepted_by':a['name'],
                             'artifacts':artifacts,'time':now()})
            self.event(a['name'],f'#{t["id"]} handed off with artifacts; independent QA was not requested.','task',task_id=t['id'])
        self._save()
        return True

    def published_result(self,t):
        """'preview' or 'program' when the task has a published result QA can test as it stands; 'document' or 'design'
        when a document or design task's produced artifacts are on disk (0320: QA reads or looks at what is there, there
        is no publish step for a document); else None. Mara's architecture keeps its own agreement round."""
        if t.get('feedback_for') is not None or t.get('peer_review') or t.get('escalation_for'): return None
        if t.get('program'): return 'program'
        try:
            if t.get('preview') and self.path(t['preview']).is_file(): return 'preview'
        except ValueError: pass
        kind=t.get('deliverable_type')
        if kind in ('document','design') and not t.get('architecture_document') and any(working_file(self.workspace,p) for p in produced_artifacts(t)): return kind
        return None

    def deliver_for_testing(self,t,run,error,kind):
        """Deliver, never pause when work exists (0070): a technical stop of work that already has a
        published result costs no recovery attempt and does not park the task. What is on disk goes to
        QA as it stands; the recovery record says why, and the customer hears the team is testing it."""
        if recovery_exhausted(t): return
        if run.get('submission_required') and not self.submission_ready(t,run):
            t.update(state='backlog',resume_required=True,submission_hold=True,error='Implementation stopped before ready submission: '+str(error),modified=now())
            self.event('Office',f'#{t["id"]}: checkpoint saved for Theo to schedule; no acceptance review was requested.','task',task_id=t['id'])
            return
        previous=t.get('orchestration_recovery') or {}
        if previous: t.setdefault('orchestration_recovery_history',[]).append(copy.deepcopy(previous))
        t['orchestration_recovery']=dict(status='delivered',reason='owner',task_version=t['version'],run_id=run.get('id'),failure_kind=kind,error=str(error),
                                         attempts=previous.get('attempts',0) if previous.get('task_version')==t['version'] else 0,time=now())
        t.update(state='review',review={'status':'pending'},error='',resume_required=False,modified=now())
        written=self.published_result(t) in ('document','design')
        self.revision_stage(t,'bringing_to_board','Theo',f'The run stopped ({TECHNICAL_CAUSE[kind]}); '+('what it wrote goes to QA as it stands.' if written else 'the published result goes to QA as it stands.'))
        self.event('Theo',f'{run.get("agent") or t["owner"]}’s run on #{t["id"]} stopped: {TECHNICAL_CAUSE[kind]}. '+
                   (f'The {t.get("deliverable_type")} is on disk, so it goes to QA as it stands: Riley reads and looks at what is there.' if written else
                    'A result is already published, so it goes to QA as it stands: Riley tests what is on disk.'),'task')

    def _walk(self,a,target,after=None):
        # Route around the central table, leaving clearance for the avatar body.
        start=(a['x'],a['z']); end=tuple(target)
        # Old saved positions can be inside the table: exit along the shortest radial path first.
        vx,vz=start[0],start[1]-.3; radius=math.hypot(vx,vz); evacuation=[]
        if radius<1.4:
            if radius<1e-9:
                vx,vz=end[0],end[1]-.3; radius=math.hypot(vx,vz) or 1
                if not vx and not vz: vx=1
            start=(vx/radius*1.45,.3+vz/radius*1.45); evacuation=[list(start)]
        points=[start,end,(-1.65,-1.35),(-1.65,1.95),(1.65,-1.35),(1.65,1.95)]
        def clear(p,q):
            x,z=p[0],p[1]-.3; dx=q[0]-p[0]; dz=q[1]-p[1]; length=dx*dx+dz*dz
            u=max(0,min(1,-(x*dx+z*dz)/length)) if length else 0
            return math.hypot(x+u*dx,z+u*dz)>=1.4
        distances={0:0}; previous={}; unseen=set(range(len(points)))
        while unseen:
            node=min(unseen,key=lambda i:distances.get(i,float('inf'))); unseen.remove(node)
            if node==1 or node not in distances: break
            for other in unseen:
                if clear(points[node],points[other]):
                    distance=distances[node]+math.dist(points[node],points[other])
                    if distance<distances.get(other,float('inf')): distances[other]=distance; previous[other]=node
        route=[]; node=1
        if node in distances:
            while node: route.append(list(points[node])); node=previous[node]
            route.reverse()
        else: route=[list(end)]
        route=evacuation+route
        a.update(target=route.pop(0),waypoints=route,state='walking',after=after)

    def _complete(self,a,run,text):
        if run['kind'] in REPORT_RUNS and run.get('task_id'):
            # The run's final message is its report (0330): what was done, what is published, what is left; Theo's audit reads it.
            self.task(run['task_id'])['last_report']=run_report(a['name'],run,text,now())
        if (run.get('parallel_plan') or {}).get('status')=='asked': self._parallel_plan_record(run,decision=text)
        elif run['kind']=='audit' and a['name']=='Theo':
            self.project['delivery_audit_signature']=run.get('board_signature',board_signature(self.project,self.tasks))
            self.project.pop('audit_failure',None)
            waits=self._note_waits(run,text)
            if waits: self.event('Theo','Board audit: '+' '.join(self._wait_sentence(w) for w in waits),'plan',run_id=run['id'])
        if run['kind']=='peer_review':
            t=self.task(run['task_id']);t.update(solution=text,state='review',review={'status':'peer feedback','text':text,'time':now()},modified=now())
            if t.get('escalation_for'):
                if run.get('resolution'): t['state']='done';t['accepted_by']='team'
                else: t.update(state='backlog',error='Architect must choose a concrete next action with resolve_review.');self.task(t['escalation_for'])['team_hold']='Architect follow-up is still required.'
            a['pending_notes'].append((f'Internal technical decision recorded for #{t["escalation_for"]}.' if run.get('resolution') else f'Architect follow-up remains open for #{t["escalation_for"]}.') if t.get('escalation_for') else f'Peer review #{t["id"]} is ready for your decision.')
        elif run['kind']=='task':
            t=self.task(run['task_id']); t.update(solution=text,modified=now())
            if not self.finish_verification_repair(t): return
            if a['name']=='Theo' and t.get('feedback_for') is not None:
                if run.get('feedback_handoff')==t.get('handoff_task') and t.get('handoff_task'):
                    t.update(state='done',accepted_by='team',error='')
                    self.event('Theo',f'Feedback coordinated and handed off to task #{t["handoff_task"]}.','task')
                else:
                    waiting=any(q.get('feedback_task_id')==t['id'] and not q.get('answer') for q in self.project.get('customer_questions',[]))
                    t.update(state='backlog',resume_required=True,error='Waiting for the customer answer before delegating.' if waiting else 'Feedback has not been delegated; resume Theo to coordinate the handoff.')
                    self.event('Theo',t['error'],'task')
                self._save();return
            if (t.get('progress') or {}).get('blocker'):
                t.update(state='backlog',resume_required=True,error=t['progress']['blocker'])
                self.event(a['name'],f'#{t["id"]} blocked: '+t['error'],'task',task_id=t['id'])
                self._save();return
            submission=run.get('task_submission') or {}
            invalid_ready=submission.get('status')=='ready' and not self.submission_ready(t,run)
            if run.get('submission_required') and not self.submission_ready(t,run):
                # Only a full conversation resumes by itself. A run that used up its turns stays the board's to schedule.
                if not invalid_ready and self.relay_due(run) and self.relay(t,run,'its conversation was full'):
                    self._save();return
                reason='Checkpoint saved; readiness changed before handoff.' if invalid_ready else 'Checkpoint saved without a ready submission; remaining acceptance work needs scheduling.'
                if not invalid_ready: self.unsubmitted_stop(t,'the run used all its turns without submitting')
                t.update(state='backlog',resume_required=True,submission_hold=True,error=reason)
                self.event(a['name'],f'#{t["id"]}: '+reason,'task',task_id=t['id'])
                self._save();return
            t.pop('relay',None); t.pop('unsubmitted_stops',None)   # submitted: its checkpoints and stops are behind it
            if t.get('revisions'): t['revisions'][-1]['implementation']=text
            if t.get('architecture_document') and self._architecture_delivered(a,t,run): return
            if self._first_design_delivered(a,t,run): return
            if self.complete_item(a,t,run): return
            if self.complete_handoff(a,t,run): return
            # Delivery is a state transition; walking to the board is a visual
            # reflection of it, never a prerequisite for independent verification.
            t.update(state='review',modified=now(),review={'status':'pending'})
            self.revision_stage(t,'queued_review',a['name'])
            self.event(a['name'],f'#{t["id"]} moved to Review.','task',task_id=t['id'])
            self._save()
            self._walk(a,(0,-5.7),{'kind':'note','text':f'#{t["id"]} is ready for independent verification.'})
        elif run['kind']=='review' and self.task(run['task_id']).get('build_check'):
            self.close_build_check(self.task(run['task_id']),run,text)
        elif run['kind']=='review':
            t=self.task(run['task_id'])
            verdict=run.get('verdict',dict(verdict='blocked',summary='No structured QA verdict was submitted.',defects=[]))
            report=dict(status='complete' if verdict['verdict']=='pass' else verdict['verdict'],text=verdict['summary']+'\n\n'+text,time=now(),**verdict)
            if verdict['verdict']=='pass' and run.get('source_files') is not None and self.review_interrupted(t,run):
                self.retry_changed_review(t);return
            if t.get('delivery_scope')=='final' and verdict.get('build'): self.record_final_verification(t,run,verdict)
            if verdict['verdict']=='partial':
                # Partial progress on the final (FINAL_PARTIAL_REVIEWS): nothing goes back to the owner or to Mara; the next
                # review continues on the same build from what is verified.
                t.setdefault('review_history',[]).append(report)
                done=sorted(self.final_verified(t,verdict['build']))
                left=[n for n in range(1,len(t.get('acceptance_criteria') or [])+1) if n not in done]
                t.update(review={'status':'pending','text':f'Partial review of the final solution: criteria {", ".join(map(str,done))} verified on this build; the next review continues with '
                                 +(', '.join(map(str,left)) or 'the verdict')+'.'},error='',modified=now())
                self.event(a['name'],f'Final #{t["id"]}: criteria {", ".join(map(str,done))} of {len(done)+len(left)} verified on this build; the next review continues'
                           +(f' with {", ".join(map(str,left))}' if left else '')+'. The owner is not asked to change anything.','review',task_id=t['id'])
                self._save(); return
            if verdict['verdict']=='pass':
                report.setdefault('source_files',self.review_sources(t,read=run.get('source_files') or ()))
                t.pop('review_source_retries',None)
                t.pop('team_hold',None);t['error']='';self.close_escalations(t,'QA passed on the current revision')
            t['review']=report
            t.setdefault('review_history',[]).append(report)
            if verdict['verdict']=='changes_requested':
                feedback='QA found defects requiring repair:\n\n'+'\n\n'.join(verdict['defects'])
                count=sum(r.get('author')=='Riley' and r.get('epoch',0)==t.get('recovery_epoch',0) for r in t.get('revisions',[]))
                if count<2:
                    self.request_changes(t['id'],feedback,author='Riley')
                    self.dms.append(dict(id=uuid.uuid4().hex,time=now(),sender='Riley',recipient=t['owner'],text=feedback,status='delivered'))
                else:
                    t['review']['status']='blocked';t['error']='';self.escalate_review(t,'Repeated verified failures need an architecture decision.')
                return
            if verdict['verdict']=='blocked':
                self.revision_stage(t,'failed',a['name'],verdict['summary'])
                self.escalate_review(t,verdict['summary']);return
            if t.get('revisions'): t['revisions'][-1]['review']=text
            if t.get('audience', 'internal' if t.get('deliverable_type')=='document' else 'customer')=='internal':
                t.update(state='done',accepted_by='team',error='');self.event(a['name'],f'Internal deliverable #{t["id"]} verified and completed.','review')
                if t.get('architecture_document') and t['id']==self.project.get('architecture_task_id'): self._architecture_verified(t)
                self.freeze_checkpoint(t,run)
            elif t.get('deliverable_type','application')=='application' and not t.get('escalation_for') and not t.get('peer_review') and test_runner_only(t):
                t.update(state='done',accepted_by='team',audience='internal',error='')
                self.event(a['name'],f'#{t["id"]} verified and completed inside the team: {test_runner_reason(t)}. The customer tests the build that uses it.','review')
            else:
                self.revision_stage(t,'ready',a['name'],'Ready for customer feedback.')
                self.freeze_checkpoint(t,run)
        elif run['kind']=='consultation':
            dm=next(d for d in self.dms if d['id']==run['consultation_dm']);dm['status']='answered'
            self.dms.append(dict(id=uuid.uuid4().hex,time=now(),sender=a['name'],recipient=dm['sender'],text=text,status='delivered',consultation=True,reply_to=dm['id']))
        elif run['kind']=='dm':
            dm=next(d for d in self.dms if d['id']==run['dm']); dm['status']='answered'
            # A reply is delivered, never dispatched as a new conversation: the sender reads it when their next run starts,
            # and the answer is recorded on the task the question is about, so its brief carries it to whoever works on it (0170).
            reply=dict(id=uuid.uuid4().hex,time=now(),sender=a['name'],recipient=dm['sender'],text=text,status='delivered',reply_to=dm['id'],task_id=dm.get('task_id'))
            self.dms.append(reply)
            topic=next((t for t in self.tasks if t['id']==dm.get('task_id')),None)
            if topic is not None: topic.setdefault('answers',[]).append(dict(time=reply['time'],question=dm['text'],asked_by=dm['sender'],answer=text,answered_by=a['name'],dm=dm['id']))
            self._resume_from_dm(dm,a)
        elif run['kind']=='architecture_review':
            self._architecture_answer(a,run,text=text)
        elif run['kind']=='audit':
            self.project['board_audit_at']=time.time()
            if run.get('initialization_signoff'): self._signed_off(run,text)
            plan=self.project.get('architecture_plan') or {}
            if run.get('architecture_plan') is not None and plan.get('run_id')==run['id']: plan.update(status='done',finished=now())
        elif run['kind']=='orchestration':
            recovery=(self.task(run['task_id']) if run.get('task_id') else self.project).get('orchestration_recovery',{})
            if not run.get('stall_resolution'): recovery.update(status='failed',error='Theo did not select a recovery action.')
        elif run['kind']=='meeting':
            m=run['meeting']
            if m.get('kind')=='talk':
                m.setdefault('discussion',[]).append(dict(agent=a['name'],text=text,time=now()))
                if m['status']!='first': self._talk_outcome(m)
            elif m.get('kind')=='verification_recovery':
                t=self.task(m['task_id'])
                if self.held() or self.closed() or t['state']!='review' or t['version']!=m['version'] or run.get('cancel'):
                    t.get('verification_recovery',{}).update(status='failed',retryable=True,error='Recovery discussion superseded or room held; no work dispatched.')
                    m['status']='finished';return
                m['discussion'].append(dict(agent=a['name'],text=text,time=now()))
                if m['status']!='first':
                    recovery=t['verification_recovery']
                    if recovery['source_files']!=self.review_sources(t,read=recovery['source_files']) or recovery.get('program_identity')!=programs.identity(t.get('program') or {}):
                        recovery.update(status='failed',retryable=True,error='Project files changed during recovery discussion; coordinating against the current revision.')
                    else:
                        feedback='Theo coordinated this internal verification recovery with the responsible specialist. Execute the concrete plan below; preserve the accepted design and resolve the actual QA gaps with reproducible evidence. Do not claim a pass without independent QA. Meeting contributions: '+json.dumps(m['discussion'])
                        self.request_changes(t['id'],feedback,author='Theo',internal_recovery=True)
                        t['revisions'][-1]['discussion']=list(m['discussion']); self.revision_stage(t,'queued_implementation',a['name'],'Recovery discussion handed to the owner.')
                        recovery.update(status='dispatched')
            elif m.get('task_id'):
                t=self.task(m['task_id'])
                t['revisions'][-1]['discussion'].append(dict(agent=a['name'],text=text,time=now()))
                self.event(a['name'],f'Contributed to the owner–reviewer discussion for #{t["id"]}.','meeting')
                if m['status']!='first': self.revision_stage(t,'queued_implementation',a['name'],'Discussion handed to the owner.')
            if m['status']=='first': m.update(status='second_ready',first=text)
            else: m['status']='finished'

    def _resume_from_dm(self,dm,a):
        """Ask the office to resume stopped work only for a direct request to the owner."""
        named=resume_targets(dm.get('text'),dm.get('task_id'))
        for t in self.tasks:
            if t['owner']==a['name'] and t['id'] in named and waiting_to_resume(t): self._resume_task(t,dm['sender'],a['name'],dm.get('id'),audit=bool(dm.get('audit_run')))

    def _resume_task(self,t,requester,owner,dm_id=None,audit=False):
        """Resume a stopped task because a message asked its owner to: back to To do as a fresh version, the way the
        customer's Move to To do does, with the stop kept in the task's history. Bounded by DM_RESUMES per task;
        past it the room hears that Theo's recovery decides. A board audit's nudge about a task whose recovery failed is
        not bounded (0320): that recovery decides nothing any more. Returns whether the task was resumed."""
        if self.automatic_restart_held(t) or self.blocked_twice(t) or recovery_exhausted(t): return False
        if self.needs_narrowing(t):
            self.event('Office',f'#{t["id"]} is not resumed at the request of {requester}: it stopped {t["unsubmitted_stops"]["count"]} times before submitting and has to be narrowed first.','task',task_id=t['id'],dm_id=dm_id)
            return False
        resumes=t.setdefault('dm_resumes',[])
        stranded=audit and (t.get('orchestration_recovery') or {}).get('status')=='failed'
        if len(resumes)>=DM_RESUMES and not stranded:
            self.event('Office',f'#{t["id"]} was already resumed from messages {len(resumes)} times, so the office does not resume it again at the request of {requester}; '
                       'Theo’s recovery decides its next step.','task',task_id=t['id'],dm_id=dm_id)
            return False
        review=(t.get('review') or {}).get('status'); recovery=t.get('orchestration_recovery') or {}
        why=('its QA run stopped' if t['state']=='review' and review=='failed' else 'its recovery did not finish' if recovery.get('status')=='failed'
             else 'its run was interrupted')
        if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
        if recovery: t.setdefault('orchestration_recovery_history',[]).append(copy.deepcopy(recovery)); t.pop('orchestration_recovery',None)
        was=t['state']
        self.invalidate_task_authority(t,f'Resumed at {requester}’s request')
        t.update(state='todo',error='',review=None,modified=now())
        if t.get('revisions') and t['revisions'][-1]['status'] in ('failed','stopped'): self.revision_stage(t,'queued',requester,'Revision resumed.')
        resumes.append(dict(time=now(),dm=dm_id,sender=requester,from_state=was,reason=why,**({'past_cap':True} if len(resumes)>=DM_RESUMES else {})))
        self.event('Office',f'Resumed #{t["id"]} “{t["title"]}” for {owner} at the request of {requester} ({why}): the office moved it back to To do, '
                   f'and {owner} resumes it in a task run.','task',task_id=t['id'],dm_id=dm_id)
        return True

    def _talk_outcome(self,m,stopped=None):
        """Conversations propose work. Theo reconciles it through dashboard/task tools;
        no prose action bypasses criteria, ownership or dependency planning.
        """
        if m.get('outcome'): return
        t=next((x for x in self.tasks if x['id']==m.get('task_id')),None)
        if t is None: return
        decisions,items=meeting_outcome([d['text'] for d in m.get('discussion',[])])
        actions=[]
        proposals=self.project.setdefault('coordination_actions',[])
        for owner,action in items[:MEETING_ACTIONS]:
            if owner not in self.agents: continue
            proposal=dict(id=uuid.uuid4().hex,task_id=t['id'],owner=owner,action=action,
                          decisions=decisions,status='pending',time=now(),agents=[m['a'],m['b']])
            proposals.append(proposal);actions.append(dict(owner=owner,action=action,proposal_id=proposal['id'],added_to='proposal'))
        if decisions and not actions:
            proposal=dict(id=uuid.uuid4().hex,task_id=t['id'],owner='Theo',action='Reconcile the proposed decision with the delivery plan.',
                          decisions=decisions,status='pending',time=now(),agents=[m['a'],m['b']])
            proposals.append(proposal)
            actions.append(dict(owner='Theo',action=proposal['action'],proposal_id=proposal['id'],added_to='proposal'))
        outcome='proposed' if decisions or actions else 'none'
        t.setdefault('meetings',[]).append(dict(time=now(),agents=[m['a'],m['b']],topic=m.get('topic',''),
            discussion=list(m.get('discussion',[])),decisions=decisions,actions=actions,skipped=[],outcome=outcome,
            **({'stopped':stopped} if stopped else {})))
        m['outcome']=outcome
        self.event('Office',f'{m["a"]} and {m["b"]} met about #{t["id"]}: '+
                   ('proposals await Theo on the delivery dashboard; no tasks or permissions changed.' if actions else 'no actionable outcome.'),
                   'meeting',task_id=t['id'])


    def escalate_review(self,t,reason):
        """Mara's internal escalation of a verification issue, idempotent per task and version (0160): an open escalation
        for this task and version is reused (the new reason is added to it; one parked after its run stopped is taken up
        again), never duplicated. An open escalation for an older version cannot decide for the current work and is
        cancelled. Bound: two escalations per recovery epoch, then the task is held."""
        live=[e for e in self.tasks if e.get('escalation_for')==t['id'] and e['state'] not in ('done','cancelled')]
        current=next((e for e in live if e.get('escalation_version')==t['version']),None)
        if current:
            if str(reason) not in current['context']: current['context']+='\nFurther reason ('+now()+'): '+str(reason)
            resumed=current['state']=='backlog' and not self.customer_stopped(current)
            if resumed: current.update(state='todo',error='',modified=now())
            t['escalation_task']=current['id'];t['error']=''
            self.event('Mara',f'The verification issue on #{t["id"]} is already with Mara in #{current["id"]}: '+('it resumes with the new finding.' if resumed else 'the new finding is added to it.'),'review',task_id=t['id'])
            self._save();return current
        for stale in live:
            record=dict(reason=f'Escalation for v{stale.get("escalation_version")} of #{t["id"]} replaced: the work is now v{t["version"]}.',actor='Office',time=now())
            stale.update(state='cancelled',version=stale['version']+1,cancellation=record,modified=now()); stale.setdefault('cancellation_history',[]).append(record)
            for run in self.runs.values():
                if run.get('task_id')==stale['id'] and run['status'] in ('running','queued'): run['cancel']=True
        existing=[e for e in self.tasks if e.get('escalation_for')==t['id'] and e.get('epoch',0)==t.get('recovery_epoch',0)]
        if len(existing)>=2:
            t['team_hold']='Architect follow-up required after two internal escalation attempts.';return
        e=self.create_task(f'Resolve verification approach for #{t["id"]} (v{t["version"]})',owner='Mara',state='backlog',deliverable_type='document',audience='internal',context='INTERNAL ARCHITECT ESCALATION. The customer must not debug the system. Inspect the actual blocker, challenge unsupported assumptions, choose the simplest viable next step, then call resolve_review to choose retest, repair, or hold. Missing coverage is not a demonstrated defect. Do not rewrite correct code merely because QA could not test it. For programs inspect the published command and environment contract and run_program evidence; use a corrected setup/entry for infrastructure failures. For web previews use browser_test reload, viewport, media, storage, hold, evaluate and assert actions. If closure-private game state prevents deterministic checks, request project QA hooks that step actual production logic and expose snapshots, rather than holding indefinitely. For Markdown documents, direct read_file inspection is sufficient; no HTML preview is required. Reason: '+reason+'\nOriginal task: '+json.dumps(task_packet(t))+'\nRead the complete current review with project_info(task_id='+str(t['id'])+', field="review").')
        e.update(peer_review=True,escalation_for=t['id'],escalation_version=t['version'],epoch=t.get('recovery_epoch',0),state='todo',preview=t.get('preview',''))
        t['escalation_task']=e['id'];t['error']='';self.revision_stage(t,'architecture_review','Mara','Architect owns the next technical decision.')
        self.event('Mara',f'Taking responsibility for the internal verification issue on #{t["id"]}.','review');self._save()
        return e

    @staticmethod
    def review_ready(t):
        review=t.get('review') or {}
        accepted=(t.get('checked_build') or {}).get('measured')=='accepted with limits' and (t.get('presentation') or {}).get('checked') and review.get('verdict')=='incomplete'
        return not t.get('team_hold') and ((review.get('status')=='complete' and (review.get('verdict')=='pass' or accepted) and 'source_files' in review) or (t.get('peer_review') and not t.get('escalation_for') and review.get('status')=='peer feedback'))

    def customer_status(self,t):
        audience=t.get('audience','internal' if t.get('deliverable_type')=='document' else 'customer')
        review=t.get('review') or {};owner=t['owner']
        if t.get('effort_hold'):
            return dict(label='Set aside by your decision',owner='Theo',action='none',message='The files are saved. Theo is reconciling the remaining work.')
        if self.customer_stopped(t) and t['state'] not in ('done','cancelled'):
            return dict(label='Paused by you',owner='You',action='none',message='Your files are saved. Move this task to To do when you want work to resume.')
        if t.get('effort_dispatch'):
            return dict(label='Answer sent to Theo',owner='Theo',action='none',message='The previous retry is off the queue while Theo handles your answer.')
        if t['state']=='cancelled': return dict(label='Cancelled',owner='Team',action='none',message='This work was cancelled. The reason is recorded below.')
        if t['state']=='done' and review.get('status')=='self-check': return dict(label='In the product',owner='Team',action='none',message='Built and registered in the product: its self-check passes. The whole build is checked at the end of the round.')
        if t['state']=='done' and review.get('status')=='handoff': return dict(label='Internal handoff',owner='Team',action='none',message='The owner handed off an artifact; independent verification is still needed in the integrated result.')
        if t['state']=='done': return dict(label='Completed internally' if t.get('accepted_by')=='team' else 'Completed',owner='Team',action='none',message='The team has completed this work.' if t.get('accepted_by')=='team' else 'You have accepted this result.')
        if t['state']=='review' and t.get('team_hold') and (t.get('verification_recovery') or {}).get('status')=='exhausted' and (t.get('verification_recovery') or {}).get('epoch')==t.get('recovery_epoch',0):
            return dict(label='Team revising repair plan',owner='Theo · product manager',action='wait',message='The retry limit was reached. Work is saved; Theo owns the revised repair plan. No customer action is needed.')
        if t['state']=='review' and (t.get('team_hold') or review.get('status') in ('blocked','failed','changes_requested')):
            return dict(label='Needs team follow-up',owner='Theo · product manager',action='none',message='This result is not ready. The team owns the next step; no customer decision is requested.')
        if t['state']=='review' and self.final_delivery_blockers(t):
            return dict(label='Final solution not ready',owner='Theo · product manager',action='none',message=' '.join(self.final_delivery_blockers(t)))
        if t['state']=='review' and self.review_ready(t):
            if (t.get('checked_build') or {}).get('measured')=='accepted with limits':
                return dict(label='Accepted with limits',owner='You',action='decide',message='You chose this build with open findings. QA remains incomplete. Review the saved copy before final acceptance.')
            return dict(label='Ready for your feedback' if audience=='customer' else 'Internal team review',owner='You' if audience=='customer' else 'Theo',action='decide' if audience=='customer' else 'none',message='Look at the result and tell us whether it meets your needs.' if audience=='customer' else 'The team is checking this supporting work. You do not need to approve it.')
        if t['state']=='review' and review.get('status')=='round': return dict(label='Team review',owner='Team',action='none',message='The team reads this first design together with the architecture before any application work is planned.')
        if t['state']=='review':return dict(label='Team checking the result',owner='Riley · QA',action='none',message='The team is checking the work before asking for your feedback.')
        return dict(label='In progress' if t['state']=='ongoing' else 'Queued',owner=owner,action='none',message='The team is working toward the requested result.' if t['state']=='ongoing' else 'This work is queued with the team; no customer action is needed.')

    def dependency_ready(self,t,seen=None):
        seen=set() if seen is None else seen
        if t['id'] in seen:return False
        seen.add(t['id'])
        # Work that waits for a drawing that is being drawn again waits for the new one.
        if t.get('superseded_by') and (t['state']=='cancelled' or t.get('accepted_by')=='superseded'):return self.dependency_ready(self.task(t['superseded_by']),seen)
        if t['state']=='done':return True
        if recovery_exhausted(t) or t.get('submission_hold'): return False
        # The team agreed the architecture (0200): implementation of the agreed modules starts while Riley reviews the document.
        if t.get('architecture_document') and self.architecture_agreed(t):return True
        if t.get('audience')=='customer' and t.get('deliverable_type') in ('document','design') and t['owner']=='Ada':return False
        if t['state']!='review' or t.get('peer_review'):return False
        if self.review_ready(t):return True
        if self.delivered_under_qa(t):return True
        # Delivered, verification pending (0160): QA could not finish twice and Mara's escalation owns the verdict. The
        # delivered files are on disk, so work that builds on them starts; the verdict is still to come. Dependencies
        # whose verdict is the input stay closed: the architecture until the team agreed it (above) and a customer's design.
        retry=t.get('review_recovery') or {}
        return retry.get('status')=='escalated' and retry.get('task_version')==t['version'] and not t.get('architecture_document')

    def delivered_under_qa(self,t):
        """Delivered, verdict to come (0340, extending 0160): an internal application or document in Review whose QA is queued
        or running and whose files are on disk (its published page or program, or what its runs wrote) is an input for the
        tasks that depend on it. Not the architecture (agreed first, 0200), a design, a customer's deliverable, an escalation,
        a feedback coordination or a peer review. A failed verdict afterwards re-blocks nothing already started
        (`started_on_delivery`, `_dependencies_ready`) and is reported in the dependents' PROJECT STATUS."""
        if t['state']!='review' or t.get('audience')!='internal' or t.get('deliverable_type','application') not in ('application','document'): return False
        if recovery_exhausted(t) or t.get('submission_hold'): return False
        if t.get('architecture_document') or t.get('escalation_for') or t.get('peer_review') or t.get('feedback_for') is not None: return False
        if (t.get('review') or {}).get('status') not in ('pending','running'): return False
        # The published application is what the next increment edits. A dependent that starts while it is under review
        # either changes the files Riley is testing (the review starts again) or parks itself until the review ends (and
        # needs a board review to be resumed): it waits the minute or two the review takes instead. A module or a
        # document is an input at once.
        if self.published_result(t) in ('preview','program'): return False
        if self.published_result(t): return True
        return any(working_file(self.workspace,e['path']) for e in t.get('evidence',[]) if e.get('kind')=='file' and e.get('path'))

    def _dependencies_ready(self,t):
        """Whether every dependency of `t` lets it start: ready by dependency_ready, or one it already started on while its QA
        was under way (0340: a failed verdict afterwards re-blocks nothing already started)."""
        started=t.get('started_on_delivery') or {}
        for dep_id in t['dependencies']:
            dep=next((x for x in self.tasks if x['id']==dep_id),None)
            if dep and dep['state']!='done' and any(a==b or a.startswith(b+'/') or b.startswith(a+'/')
                    for a in t.get('output_paths',[]) for b in dep.get('output_paths',[])):
                return False   # serialize writers until the previous revision's QA finishes
        def ready(d):
            dep=self.task(d)
            # A chapter's picture starts from the chapter's file, which exists before the chapter is done: a chapter waiting for its picture and a picture waiting for its chapter was a deadlock (The Carrow Light, 20 December).
            if story.is_story(self.project) and story.is_illustration_item(t.get('item')) and dep.get('item') and story.is_chapter_item(dep['item']) and (self.workspace/dep['item']['file']).is_file(): return True
            return str(d) in started or self.dependency_ready(dep)
        return all(any(x['id']==d for x in self.tasks) and ready(d) for d in t['dependencies'])

    def _qa_stopped(self,t,run):
        """The task's QA run `run` stopped before a verdict for a reason review recovery owns: any failure of the current
        version's review except the model service (Theo's technical recovery), a configuration problem, a stop by
        the customer and a source change (retried by itself)."""
        return bool(run and run.get('kind')=='review' and run.get('status')=='failed' and not run.get('cancel') and run.get('task_version')==t['version']
                    and not run.get('configuration_error') and failure_kind(run.get('error'))!='provider')

    def recover_reviews(self):
        """QA that could not finish never stays failed (0160). A review run that stopped before a verdict for any reason
        but the model service (the check-in stop, the turn budget, the context, a malformed turn) is queued once more,
        with its check-in directions in Riley's prompt; if that run stops too, Mara's escalation takes the verification
        with the check-in texts, and the delivered files count as delivered for the work that builds on them. An
        escalation whose own run failed is taken up once more. Every step is said in the room."""
        for t in self.tasks:
            if t['state']!='review' or t.get('peer_review') or t.get('escalation_for') or (t.get('review') or {}).get('status')!='failed': continue
            last=next((r for r in reversed(list(self.runs.values())) if r.get('task_id')==t['id'] and r.get('kind')=='review'),None)
            if not self._qa_stopped(t,last): continue
            retry=t.get('review_recovery') or {}
            if retry.get('task_version')!=t['version']: retry={}
            if last['id'] in retry.get('runs',[]): continue
            directions=[e['text'] for e in last.get('trace',[]) if e.get('kind')=='checkin' and e.get('decision')=='direction']
            kind=failure_kind(last.get('error')) or 'other'
            cause=TECHNICAL_CAUSE.get(kind,'the run stopped before a verdict')
            if not retry:
                t['review_recovery']=dict(status='requeued',reason='qa',task_version=t['version'],attempts=1,runs=[last['id']],failure_kind=kind,
                                          error=str(last.get('error','')),directions=directions,time=now())
                t.update(review={'status':'pending'},error='',resume_required=False)
                self.event('Riley',f'QA of #{t["id"]} stopped before a verdict ({cause}). One more QA run is queued'+(' with the last check-in direction.' if directions else '.'),'review',task_id=t['id'])
            else:
                retry.update(status='escalated',attempts=retry.get('attempts',1)+1,runs=retry.get('runs',[])+[last['id']],failure_kind=kind,error=str(last.get('error','')),
                             directions=retry.get('directions',[])+directions,time=now())
                said='\n'.join(f'{i}. {text}' for i,text in enumerate(retry['directions'],1)) or '(no check-in direction was given)'
                t['review']={'status':'failed','text':'QA could not finish twice; Mara\'s escalation owns the verification.','summary':str(last.get('error',''))[:2000]}
                reason=(f'QA could not finish twice on v{t["version"]}: both review runs stopped before a verdict. Last stop: {str(last.get("error",""))[:600]}\n'
                        f'Check-in directions given to Riley in those runs:\n{said}\n'
                        'Decide how this work is verified: retest with a concrete QA plan, repair with concrete instructions, or hold with the reason.')
                escalation=self.escalate_review(t,reason)
                self.event('Riley',f'QA of #{t["id"]} stopped again ({cause}). '+(f'Mara takes the verification in #{escalation["id"]}; work that builds on #{t["id"]}\'s files may start meanwhile.' if escalation else
                           'The escalation limit is reached, so the team holds the verification.'),'review',task_id=t['id'])
            self._save()
        for e in self.tasks:
            if not e.get('escalation_for') or e['state']!='backlog' or self.automatic_restart_held(e): continue
            last=next((r for r in reversed(list(self.runs.values())) if r.get('task_id')==e['id']),None)
            parent=next((x for x in self.tasks if x['id']==e['escalation_for']),None)
            if (not last or last.get('status')!='failed' or last.get('cancel') or last.get('task_version')!=e['version'] or last.get('configuration_error')
                    or not parent or parent['state']!='review' or e.get('escalation_version')!=parent['version']): continue
            # One more try after a stop of Mara's own making; a provider failure (gateway, key, power) is not her
            # doing and is tried again after a cooldown, bounded like every technical recovery.
            provider=failure_kind(last.get('error'))=='provider' or is_power_error(last.get('error'))
            retries=e.get('escalation_retries',1 if e.get('escalation_retried') else 0)
            if provider:
                finished=str(last.get('finished') or '')
                if retries>=TECHNICAL_RECOVERY_ATTEMPTS or not finished or (datetime.now(timezone.utc)-datetime.fromisoformat(finished)).total_seconds()<DIAGNOSIS_RETRY_AFTER: continue
            elif e.get('escalation_retried') or retries: continue
            e.update(state='todo',error='',escalation_retried=True,escalation_retries=retries+1,modified=now())
            self.event('Mara',f'The escalation #{e["id"]} for #{parent["id"]} stopped ({str(last.get("error",""))[:200]}); Mara takes it up '+('again' if provider else 'once more')+'.','review',task_id=e['id'])
            self._save()

    def recover_verification(self):
        """Three bounded automatic recovery attempts per durable episode, for web and programs."""
        if not self.project or self.held() or self.closed(): return
        latest={}
        for t in self.tasks:
            if t.get('escalation_for') or t.get('peer_review'): continue
            # Web publications can supersede the same site. Programs have independent
            # contracts even when their command strings happen to match.
            key=('program',t['id']) if t.get('program') else ('preview',t['preview']) if t.get('preview') else None
            if key: latest[key]=t
        for t in latest.values():
            if t.get('state')!='review' or not t.get('team_hold'): continue
            epoch=t.get('recovery_epoch',0)
            previous=t.get('verification_recovery') or {}
            attempts=previous.get('attempts',0) if previous.get('epoch')==epoch else 0
            if previous.get('epoch')==epoch and previous.get('status')=='meeting' and any(m.get('kind')=='verification_recovery' and m.get('task_id')==t['id'] for m in self.meetings): continue
            related=[r for r in self.runs.values() if r.get('task_id')==t['id']]
            if related and related[-1].get('cancel'): continue
            if any(r.get('status') in ('queued','running') for r in related): continue
            if attempts>=TECHNICAL_RECOVERY_ATTEMPTS:
                if previous.get('status')!='exhausted':
                    previous.update(status='exhausted',owner='Theo',plan=previous.get('plan',recovery_plan(t)),error='Retry limit reached. Theo must revise the repair plan and resume this task; technical repair stays with the team.')
                    t['verification_recovery']=previous
                    self.event('Theo',f'#{t["id"]}: automatic recovery exhausted after {attempts} attempts; work is saved.','stuck',task_id=t['id'])
                    self._save()
                continue
            owner=t['owner'];coordinator='Theo';partner=owner if owner not in ('Theo','Riley') else 'Mara'
            if any(coordinator in (m['a'],m['b']) or partner in (m['a'],m['b']) for m in self.meetings): continue
            source=self.review_sources(t)
            recovery=dict(status='meeting',owner='Theo',epoch=epoch,agents=[coordinator,partner],source_files=source,program_identity=programs.identity(t.get('program') or {}),attempts=attempts+1,plan=recovery_plan(t))
            t['verification_recovery']=recovery
            topic=('Theo owns this bounded recovery decision. Identify the responsible specialist and one executable repair or environment correction; preserve the complete product criteria. '
                   'This is automatic recovery attempt '+str(attempts+1)+' of '+str(TECHNICAL_RECOVERY_ATTEMPTS)+'. Do not repeat the same failed operation without changing its cause. '
                   'For a published program inspect its command, environment, setup and run_program evidence. A startup/permission/network failure is an infrastructure gap, not proof of broken product behavior. '
                   'For a web preview use browser_test; for Markdown inspect the source. Read current QA via project_info(task_id='+str(t['id'])+', field="review"). '
                   'Preserve approved design and give the owner a bounded next step that Riley can independently verify. No file edits during this discussion. Hold: '+str(t['team_hold']))
            self.meetings.append(dict(a=coordinator,b=partner,task_id=t['id'],version=t['version'],kind='verification_recovery',topic=topic,status='waiting',discussion=[]))
            self._save()

    def _audit_work(self,name):
        """Open tasks of this teammate that an audit can act on (0170): To do with its dependencies ready, or stopped
        and waiting to be resumed (QA failed, interrupted in the backlog, recovery failed)."""
        ids={x['id'] for x in self.tasks}
        return [t for t in self.tasks if t['owner']==name and ((t['state']=='todo' and all(d in ids and self.dependency_ready(self.task(d)) for d in t['dependencies'])) or waiting_to_resume(t))]

    def _capacity_waited(self,seconds):
        """A run that recorded a capacity_wait within the last `seconds`: the shared model server is saturated."""
        cutoff=(datetime.now(timezone.utc)-timedelta(seconds=seconds)).isoformat(timespec='seconds')
        for r in self.runs.values():
            if r.get('status') not in ('queued','running') and str(r.get('finished') or '')<cutoff: continue
            for entry in reversed(r.get('trace') or []):
                if str(entry.get('time',''))<cutoff: break
                if entry.get('kind')=='capacity_wait': return r
        return None

    def _pending_manager_consultation_reply(self):
        """Unread advice requested by a completed manager run, still about the same task."""
        questions={d['id']:d for d in self.dms if d.get('consultation') and d.get('queued') and d.get('sender')=='Theo'}
        for reply in self.dms:
            question=questions.get(reply.get('reply_to'))
            if not question or question.get('status')!='answered' or reply.get('recipient')!='Theo' or reply.get('status')!='delivered': continue
            parent=self.runs.get(question.get('parent_run_id')) or {}
            if parent.get('agent')!='Theo' or parent.get('kind') not in ('audit','orchestration') or parent.get('status')!='completed' or parent.get('cancel'): continue
            tid=question.get('task_id')
            if tid:
                task=next((t for t in self.tasks if t['id']==tid),None)
                if not task or task['state']=='cancelled' or question.get('task_version')!=task['version']: continue
            text=str(reply.get('text') or '').strip()
            # A bare acknowledgement has no decision input; short substantive answers still count.
            if not text or re.fullmatch(r'(?i)\s*(?:ok(?:ay)?|acknowledged|thanks|thank you|noted|received|will do)[.!\s]*',text): continue
            return reply
        return None

    def audit_board(self):
        """Reconcile delivery after new task outcomes or meeting proposals. Waiting
        specialists alone do not trigger work creation. One manager run per board change.
        """
        if not self.project or self.held() or not self.injected_llm and not self.config.get('endpoints'): return
        if self.power_status()['dark'] or self.agent_held('Theo'): return
        if time.time()-(self.project.get('audit_failure') or {}).get('at',0)<AUDIT_RETRY_DELAY: return
        record=self._initialization()
        if record and (not record.get('gate_opened') or (record.get('signoff') or {}).get('status') in ('pending','running')): return   # Theo's next run is the sign-off
        theo=self.agents['Theo']
        if theo['busy'] or theo.get('queued_messages') or any(r['status'] in ('queued','running') and r['kind'] in ('audit','orchestration') for r in self.runs.values()): return   # a customer message is read before the board
        if self.delegate_waiting('check'): return   # the customer's delegate is using the last checked build: Theo plans from her verdict (bounded: _delegate_ended)
        signature=board_signature(self.project,self.tasks); reviewed=self.project.get('delivery_audit_signature')
        reply=self._pending_manager_consultation_reply()
        # A round is due and his last review ended without a plan (an answer that arrived while he was deciding to wait for it): he is asked again.
        due=signature==self.project.get('delivery_audit_signature') and not reply and self.planning_due() and self.plan_nudge_ready()
        if signature==self.project.get('delivery_audit_signature') and not reply and not due: return
        if due: self.project['content_plan']['plan_nudges']=self.project['content_plan'].get('plan_nudges',0)+1
        changes=delivery_changes(self.project.get('delivery_audit_signature'),signature,self.tasks,self.project)
        proposals=bool(changes['pending_action_ids'])
        if not changes['tasks'] and not proposals and not changes['architecture_changed'] and not reply and not due:
            self.project['delivery_audit_signature']=signature
            return
        if any(t.get('delivery_scope')=='final' and t['state']=='done' for t in self.tasks) and not any(t['state'] not in ('done','cancelled') for t in self.tasks) and not proposals and not reply: return
        planned=self.content_planned()
        items=self.open_items() if planned else []
        stuck=[t for t in items if t['state']=='backlog' or t.get('error')]
        if items and not stuck and self.base_accepted() and not proposals and not reply:
            self.project['delivery_audit_signature']=signature; return   # a round is under way: items finish by themselves, and Theo is not woken for each one
        if planned and self.base_accepted() and not items and not proposals and not reply:
            if self.delegate_waiting('design'): return   # the design is being redrawn for the customer's delegate, or she is looking at it: the round is planned from what she then says (bounded: design_gate)
            record=self.project['content_plan']; rounds=record.get('rounds',0)
            # After a round the whole build is checked before Theo plans again; once the final is out there is nothing to plan.
            last=(record.get('checks') or [{}])[-1]
            base_checked=bool(record.get('checks')) or (self.base_task() or {}).get('accepted_by')!='self-check'
            if self.final_task() or self.build_check_task() or (not rounds and not base_checked) or (rounds and (self.check_due() or not self.rounds_left() or (self.passed(last) and not self.improve_first(last)))):
                self.project['delivery_audit_signature']=signature; return
        # A saturated server holds back the reviews that would only add work. A task parked on the board (stopped before it was
        # submitted) moves only by Theo's decision, and what waits for it waits with it: that review is made all the same. On a
        # local server that two rooms kept busy every turn waits for a place, so the review of a stopped fix that 45 items waited
        # for started only when five minutes happened to pass without a wait (16 minutes later; with more runs, never).
        parked=any((x['state']=='backlog' or x.get('resume_required')) and not self.automatic_restart_held(x) for x in self.tasks if x['state'] not in ('done','cancelled'))
        if not parked and self._capacity_waited(AUDIT_CAPACITY_QUIET): return
        self.project.update(board_audit_at=time.time(),delivery_audit_signature=signature)
        # The request ends with an action on the board (prompt audit 2026-12: "End with the next concrete delivery step" made
        # every review end with a "Next step:" paragraph and no assignment), names who is free, and carries the recovery
        # and coordination paragraphs only when a task is exhausted or a proposal is pending.
        busy=[f'{n} on #{x["task_id"]}' if x.get('task_id') is not None else n for n,x in self.team().items() if n!='Theo' and x.get('busy')]
        def open_work(n):
            mine=[t for t in self.tasks if t['owner']==n and t['state'] not in ('done','cancelled')]
            return ', '.join(f'#{t["id"]} {t["state"]}' for t in mine[:3]) or 'no open task'
        free=[f'{n} ({open_work(n)})' for n,x in self.team().items() if n!='Theo' and not x.get('busy')]
        team='Team now: '+('; '.join(part for part in (('working: '+', '.join(busy)) if busy else '',('free: '+', '.join(free)) if free else '') if part) or 'nobody')+'.'
        exhausted=[t for t in self.tasks if t['state'] not in ('done','cancelled') and recovery_exhausted(t)]
        wall=self.design_review_note()
        review=self._start(theo,'DELIVERY DASHBOARD REVIEW. What changed: '+json.dumps(changes,ensure_ascii=False)+'.\n'+team+
            audit_findings_text(self.tasks,self.runs,self.team(),self.meetings)+'\n'+
            (('Recovery is exhausted on '+', '.join(f'#{t["id"]}' for t in exhausted)+': inspect the failures with the responsible specialists, revise_task that same task with a different corrective approach, '
              'named owner and observable verification criteria, then manage_task(action="resume"). An unchanged plan cannot reset retries; never create a duplicate to evade the limit.\n') if exhausted else '')+
            (('Coordination actions are proposals, not scheduled work: reconcile each with an existing assignment or commission the concrete missing work, then acknowledge its action_id with update_dashboard and a decision.\n') if proposals else '')+
            (wall+'\n' if wall else '')+
            'Do not implement and do not involve the customer: technical repair stays with the team.\n'+
            (self._plan_steps(items,stuck) if planned else
            'In this run, in order:\n'
            '1. Read what changed: the last_report and review of the tasks above (project_info).\n'
            '2. Act on the board. Give each free teammate the next small piece of the product, built from docs/architecture.md and the design: '
            'create_task with one owner, one module or screen, acceptance criteria that trace to a product criterion, the architecture and design files in input_paths, '
            'and only the dependencies it consumes. Resume, revise or cancel existing tasks with manage_task/revise_task instead of duplicating them. '
            'The final is the product already built, verified as a whole, not a task that builds what is missing: first give a small task to every product criterion no completed task covers. '
            'As soon as every other task is done and no final integrated application was delivered, commission it now: create_task(delivery_scope="final", audience="customer", '
            'acceptance_criteria=[every product criterion]) for the owner of the integrated application; it passes QA only fully verified.\n'
            '3. Keep the dashboard true with update_dashboard: next milestone, integration task, decisions.\n'
            '4. End only when every free teammate has work or you can say why they cannot start yet. Your final message says who does what next.'), 'audit',
            extra=dict(plan_round=True) if planned and self.base_accepted() else None)   # after the base, Theo reads the product and the items, not the board's history: item_context
        if isinstance(review,dict): review['audit_previous_signature']=reviewed   # what this review started from: restored if the customer interrupts it

    def _plan_steps(self,items,stuck):
        """What Theo's board review does in a content-planned project (content_plan.py): see the base through, then plan
        rounds of items; while a round runs he is only woken for an item that stopped."""
        base=self.base_task()
        if not self.base_accepted():
            return content_plan.BOARD_BASE.format(base=base['id'])+content_plan.retry_advice(base,self.runs.values()) if base else content_plan.SIGNOFF_REMINDER
        if items:
            lines=[]
            for t in stuck:
                reason=str(t.get('error') or (t.get('progress') or {}).get('blocker') or 'stopped')[:400]
                lines.append(f'- #{t["id"]} {t["title"]} ({t["owner"]}, {t["item"]["file"]}): {reason}'+content_plan.retry_advice(t,self.runs.values()))
            return content_plan.BOARD_ROUND.format(stuck='\n'.join(lines) or 'none')
        record=self.project['content_plan']; inventory=record.get('inventory') or {}
        done=[t for t in self.tasks if t.get('item') and t['state']=='done']
        rounds=record.get('rounds',0)
        checks=record.get('checks') or []
        found=content_plan.findings_lines(checks[-1],{t['id']:t['title'] for t in self.tasks},for_plan=True) if checks else []
        last=checks[-1] if checks else {}
        of_base=bool(checks) and last.get('round')==content_plan.BASE_ROUND
        findings=((content_plan.BASE_FINDINGS.format(lines='\n'.join(found[:40]))+(content_plan.BASE_FINDINGS_HIGH.format(points=' | '.join(x[:160] for x in (record.get('base_hold') or {}).get('findings') or [])[:900]) if (record.get('base_hold') or {}).get('state')=='fixing' and not (record.get('base_hold') or {}).get('fixes') else '') if found else '')+content_plan.BASE_GAPS if of_base
                  else (content_plan.FINDINGS_CLEAN if self.credited(last) else content_plan.FINDINGS).format(round=last.get('round'),lines='\n'.join(found[:40])) if found
                  else content_plan.FINDINGS_NONE.format(round=last.get('round')) if self.credited(last) else '')
        shots=last.get('shots') or []
        level=self.level()
        critique=content_plan.CRITIQUE.format(shots=content_plan.CRITIQUE_SHOTS.format(paths=', '.join(shots)) if shots else '') if checks and not of_base and level['critique'] else ''
        said=self.verdict_on(last)
        if said:
            # The customer's delegate judged this build (customer_delegate.py): her verdict comes first and takes the place of the three consultations.
            if not found and not of_base and self.credited(last): findings=customer_delegate.FINDINGS_NONE.format(round=last.get('round'))
            # Her verdict comes first; in a full room the specialists are still heard after it (Linus on how it plays, Mara on variety, Ada on looks): a room whose plans
            # followed her changes about looks alone never heard anyone on pace or sound in eight rounds. Elsewhere her verdict takes their place.
            if level['rank']<2: critique=''
            rep=customer_delegate.repeated(self.intent()) if said else 0
            # The focus or narrow text only when the round is one (a product mostly missing stays wide: Lunar · art 3 planned three items at round 4 with four lines of seventeen working), or when her changes are about breadth.
            findings=customer_delegate.plan_section(said,held=self.delegate_held(last),repeated=rep if rep>=customer_delegate.FOCUS_FROM and (self.focus_round(last) or customer_delegate.breadth(said)) else 0,specialists=bool(critique))+findings
        wants=self.team_intent()
        # Since his last plan, or before the first one since the base was started: what was built then was built on what was known then.
        since=record.get('planned_at') or (self.base_task() or {}).get('created')
        fresh=customer_delegate.news(self.intent(),since,after=record.get('planned_revision') if record.get('planned_at') else None) if wants and since else []
        if fresh: wants=customer_delegate.PLAN_NEWS.format(lines='\n'.join(fresh[:12]))+wants   # the round first brings the product to what the customer has said or shown since
        redrawn=customer_delegate.design_verdict(self.intent()) or {}
        if wants and since and redrawn.get('task_id') is not None and redrawn.get('task_id')==(self.project.get('delegate_runs') or {}).get('design_task_id') and str(redrawn.get('time') or '')>str(since):
            # The design was drawn again for her after that: the build follows the earlier drawing.
            wants=customer_delegate.plan_redrawn(redrawn,self.task(redrawn['task_id']),first=not record.get('planned_at'))+wants
        head=''
        if quality_path.on(self.project):
            plan=self.project.get('delivery_plan') or {}
            head=(quality_path.PLAN_ROADMAP.format(lines=quality_path.roadmap_lines(plan)) if plan.get('roadmap') else quality_path.PLAN_NO_ROADMAP)+(story.plan_add(rounds) if story.is_story(self.project) else quality_path.PLAN_SLICE if not rounds else '')+(quality_path.PLAN_ART if self.art_model() and not story.is_story(self.project) else '')+('' if story.is_story(self.project) else quality_path.PLAN_SOUND+quality_path.PLAN_MOTION)
        refusal=self.last_plan_refusal() if record.get('plan_nudges') else ''
        return head+(wants+'\n' if wants else '')+(content_plan.PLAN_DUE if record.get('plan_nudges') else '')+(content_plan.PLAN_LAST_REFUSED.format(text=refusal) if refusal else '')+content_plan.PLAN_ROUND.format(round=content_plan.PLAN_NEXT.format(next=rounds+1,done=len(done),rounds=rounds) if rounds else content_plan.PLAN_FIRST,
                                              inventory=content_plan.inventory_line(inventory.get('units'),inventory.get('used')),findings=findings,critique=critique,
                                              level=self.level_line(),items=customer_delegate.FOCUS_ITEMS.format(most=customer_delegate.focus_most(customer_delegate.repeated(self.intent()))) if said and self.focus_round(last) else level['items'])

    def _audit_unfinished(self,run,error):
        """Theo's board review `run` did not finish: the board is not reviewed. Its mark is dropped so the next pass
        reviews the board again, at most AUDIT_RETRIES times while the board is unchanged (see collaboration_policy)."""
        signature=board_signature(self.project,self.tasks); failure=self.project.get('audit_failure') or {}
        count=failure.get('count',0)+1   # consecutive failures (a completed review clears the record), whatever the failing review itself changed
        self.project['audit_failure']=dict(signature=signature,count=count,at=time.time(),run_id=run['id'],error=str(error)[:300])
        if count<=AUDIT_RETRIES: self.project.pop('delivery_audit_signature',None)
        else: self.project['delivery_audit_signature']=run.get('board_signature') or signature   # its own edits do not wake it again; keep_delivering takes over

    # ---- Keep delivering: the room never sits idle on an undelivered product ---------------------------
    def delivery_state(self):
        """'delivered' when a final solution is done, 'customer' when a result waits for the customer's decision, else 'open'."""
        if any(t.get('delivery_scope')=='final' and t['state']=='done' for t in self.tasks): return 'delivered'
        if any(t['state']=='review' and t.get('audience','customer')=='customer' and self.review_ready(t) and not self.final_delivery_blockers(t) for t in self.tasks): return 'customer'
        final=self.final_task()
        if final and final['state']=='review' and (((self.project or {}).get('content_plan') or {}).get('candidate') or {}).get('delivered'): return 'customer'   # delivered after the rounds with its limits: theirs to decide
        return 'open'

    def stalled_board(self):
        """Every open task with the reasons it cannot start, as the scheduler sees them (task_graph) plus what the graph
        does not know: a checkpoint, a recovery that was held or failed, where its review stands."""
        graph=build_graph(self.tasks,(self.project.get('delivery_plan') or {}).get('integration_task_id'),self.dependency_ready,self._dependencies_ready)
        waits={n['id']:n['wait_reasons'] for n in graph['nodes']}
        rows=[]; checking=self.build_check_task() if self.content_planned() else None
        for t in self.tasks:
            if t['state'] in ('done','cancelled') or self.customer_stopped(t) or t.get('effort_dispatch'): continue
            why=[r for r in waits.get(t['id'],[]) if r!='Task is '+t['state']]
            if t.get('submission_hold'): why.append('a checkpoint was saved without a ready submission')
            if checking and t['id']!=checking['id'] and t['state']=='todo': why.append(f'the whole build is being checked (#{checking["id"]}): work that writes files waits until that check is recorded')
            if t['state']=='backlog' and self.needs_narrowing(t): why.append(f'it stopped {t["unsubmitted_stops"]["count"]} times before submitting and cannot resume as it is: narrow it with manage_task(action="narrow", step=the single next reviewable step)')
            recovery=t.get('orchestration_recovery') or {}
            if recovery.get('status') in ('held','failed'): why.append(f'its recovery was {recovery["status"]}'+(': '+str(recovery.get('error') or recovery.get('rationale'))[:160] if recovery.get('error') or recovery.get('rationale') else ''))
            if t['state']=='review' and self.review_ready(t): why=['it passed QA and waits for the other open tasks to be done or cancelled before the customer sees it']
            elif t['state']=='review': why.append('its review is '+str((t.get('review') or {}).get('status') or 'not started'))
            if t['state']=='backlog' and not why: why.append('it is parked in the backlog')
            if t.get('error'): why.append(str(t['error'])[:160])
            rows.append(dict(id=t['id'],title=t['title'][:70],owner=t['owner'],state=t['state'],why=why or ['no reason is recorded']))
        return rows

    def keep_delivering(self):
        """After the sign-off (or, in a room without an initialization, once it has tasks) the office watches for the room
        that will not move by itself: nothing runs, nothing can start, and the customer has no final solution. It tells
        Theo why each open task cannot start and asks him to change the board. A task that has sat through
        DELIVERY_REVIEWS such reviews without running is moved by the office; a board with nothing open and no final
        solution after as many reviews gets the final solution commissioned; and when the office has nothing left to
        move it asks the customer how to go on. A stuck task is counted by itself: other work Theo starts meanwhile does
        not reset it, so new small tasks cannot keep a blocked one waiting for ever."""
        if not self.project or self.closed() or self.held() or not self.injected_llm and not self.config.get('endpoints'): return
        if self.agent_held('Theo'): return
        record=self._initialization()
        kickoff=self.runs.get(self.project.get('kickoff_run_id') or '') or {}
        unplanned=not self.tasks and kickoff.get('status') in ('failed','interrupted','cancelled','stopped')   # the kickoff itself stopped
        if not unplanned:
            if record and (not record.get('gate_opened') or (record.get('signoff') or {}).get('status') in ('pending','running')): return
            if not record and (kickoff.get('status') in ('queued','running','parked') or not self.tasks): return
        keeper=self.project.setdefault('delivery_keeper',{})
        answered=sum(1 for q in self.project.get('customer_questions',[]) if q.get('office') and q.get('answer'))
        if keeper.get('answered',0)!=answered:
            # The customer answered the office's question: whatever Theo does with it, the count starts again.
            keeper.update(answered=answered); keeper.pop('asked',None); keeper.pop('unfinished_reviews',None)
            for t in self.tasks:
                for key in ('delivery_stall','delivery_resumes','delivery_renewed'): t.pop(key,None)
        if self._effort_spent(keeper): return
        if self.delivery_state()!='open' or not self._initialization_quiet() or self.power_status()['dark']:
            keeper.pop('quiet_since',None); return
        if time.time()-(self.project.get('audit_failure') or {}).get('at',0)<AUDIT_RETRY_DELAY: return
        since=keeper.setdefault('quiet_since',time.time())
        if time.time()-since<DELIVERY_QUIET: return
        keeper.pop('quiet_since')
        if unplanned:
            # A kickoff that stopped got one diagnosis and then nothing: the office plans again, then asks the customer.
            if self.project.get('automatic_kickoff_retries',0)<DELIVERY_RESUMES+1:
                self.project['automatic_kickoff_retries']=self.project.get('automatic_kickoff_retries',0)+1
                self.event('Office','Theo\'s planning stopped before any task existed ('+str(kickoff.get('error') or kickoff.get('status'))[:160]+'): the office starts it again.','plan')
                self.project.pop('orchestration_recovery',None); self.kickoff(automatic=True)
            elif keeper.get('asked')!='kickoff':
                keeper['asked']='kickoff'
                self.project.setdefault('customer_questions',[]).append(dict(id=uuid.uuid4().hex,question=DELIVERY_QUESTION.format(why='the planning of the project stopped each time it was started ('+str(kickoff.get('error') or kickoff.get('status'))[:200]+')'),choices=['Try again','Let me change the brief'],created=now(),office=True))
                self.event('Office','The planning of this project keeps stopping; the team asks you how to go on.','stuck'); self._save()
            return
        stalled=self.stalled_board()
        final=any(t.get('delivery_scope')=='final' and t['state']!='cancelled' for t in self.tasks)
        shape=[len(self.tasks),sum(t['state']=='done' for t in self.tasks)]
        if final or keeper.get('shape')!=shape: keeper.pop('unfinished_reviews',None)   # a task was created or completed since: planning is moving
        keeper['shape']=shape
        ran=lambda tid: sum(r.get('task_id')==tid and r.get('kind') in ('task','review','peer_review') for r in self.runs.values())
        for x in stalled:
            t=self.task(x['id']); seen=t.get('delivery_stall') or {}
            if seen.get('runs')!=ran(t['id']): seen=dict(runs=ran(t['id']),reviews=0)   # it ran since: a new count
            t['delivery_stall']=seen
        def blocker(t):
            # Not a task that only waits for an open prerequisite, nor a result that passed and waits for the rest: those move when their blocker does.
            flagged=t.get('team_hold') or t.get('resume_required') or t.get('submission_hold') or recovery_exhausted(t) or (t.get('orchestration_recovery') or {}).get('status') in ('held','failed')
            if self.review_ready(t): return False
            if t['state']=='todo' and not flagged and any(o['id']==d and o['state'] not in ('done','cancelled') for d in t['dependencies'] for o in self.tasks): return False
            return True
        blockers=[x for x in stalled if blocker(self.task(x['id']))] or stalled
        # An exhausted recovery cannot be moved by Theo at all (its one repair run is used and a resume is refused): the office
        # renews it at once instead of spending two reviews that can change nothing.
        spent=lambda t: recovery_exhausted(t) and not t.get('delivery_renewed') and (t.get('verification_recovery') or {}).get('repair_used')
        due=[x for x in blockers if self.task(x['id'])['delivery_stall']['reviews']>=DELIVERY_REVIEWS or spent(self.task(x['id']))]
        if due or not stalled and not final and keeper.get('unfinished_reviews',0)>=DELIVERY_REVIEWS:
            moved=self._move_board(due,final,commission=not stalled)
            if moved:
                self.event('Office','The team was idle and Theo\'s reviews started no work, so the office moved the board: '+'; '.join(moved)+'.','plan'); self._save(); return
            asked=json.dumps([[x['id'],self.task(x['id'])['delivery_stall']['runs']] for x in due])
            if keeper.get('asked')==asked: return
            keeper['asked']=asked
            why='; '.join(f'#{x["id"]} “{x["title"]}” ({x["why"][0]})' for x in due[:5]) or 'every task is done or cancelled and the product is still not complete'
            self.project.setdefault('customer_questions',[]).append(dict(id=uuid.uuid4().hex,question=DELIVERY_QUESTION.format(why=why),choices=list(DELIVERY_CHOICES),created=now(),office=True))
            self.event('Office','The team is stuck and asks you how to go on: '+why+'.','stuck'); self._save(); return
        for x in stalled: self.task(x['id'])['delivery_stall']['reviews']+=1
        if not stalled: keeper['unfinished_reviews']=keeper.get('unfinished_reviews',0)+1
        last=all(self.task(x['id'])['delivery_stall']['reviews']>=DELIVERY_REVIEWS for x in stalled) if stalled else keeper['unfinished_reviews']>=DELIVERY_REVIEWS
        criteria=list((self.project.get('delivery_plan') or {}).get('acceptance_criteria') or [])
        board='\n'.join(f'- #{x["id"]} “{x["title"]}” [{x["state"]}, {x["owner"]}] cannot start: '+'; '.join(x['why']) for x in stalled) or '- No task is open: everything on the board is done or cancelled.'
        self.event('Office','Nothing is running and nothing can start, and the product is not delivered: Theo reviews the board.','plan')
        self.project['board_audit_at']=time.time()
        self._start(self.agents['Theo'],DELIVERY_STALLED+'The board as the office sees it:\n'+board+'\n'
                    +('A final solution is on the board. ' if final else 'No final integrated application (delivery_scope="final") is on the board. ')
                    +('Product criteria: '+' | '.join(str(c)[:200] for c in criteria[:20])+'. ' if criteria else 'No product criteria are recorded on the dashboard: record them with update_dashboard. ')
                    +('If this run starts no work, the office moves the board itself.' if last else ''),'audit',extra={'delivery_keeper':True})

    def _effort_spent(self,keeper):
        """A task whose owner runs and reviews since its last pass reach DELIVERY_EFFORT (and every DELIVERY_EFFORT more):
        the customer is asked how to go on. A diligent manager can keep a task that never passes busy for hundreds of runs
        without the room ever being quiet; this is the bound on that. True when a question was asked."""
        active=('queued','running','parked')
        if (keeper.get('effort_runs')==len(self.runs) and 'effort_pending' in keeper
                and all((self.runs.get(key) or {}).get('status') in active for key in keeper['effort_pending'])): return False
        keeper['effort_runs']=len(self.runs)
        pending={key:r.get('task_id') for key,r in self.runs.items() if r.get('kind') in ('task','review') and r.get('status') in active}
        keeper['effort_pending']=list(pending)
        for t in self.tasks:
            if t['id'] in pending.values(): continue
            if t['state'] in ('done','cancelled') or self.customer_stopped(t) or t.get('effort_dispatch') or t.get('escalation_for') or t.get('peer_review'): continue
            passed=max((str(r.get('time') or '') for r in t.get('review_history') or [] if r.get('verdict')=='pass'),default='')
            # A partial review of the final that verified new criteria is progress, not wasted effort (FINAL_PARTIAL_REVIEWS bounds it).
            spent=[r for r in self.runs.values() if r.get('task_id')==t['id'] and r.get('kind') in ('task','review') and r.get('status') not in ('queued','running','parked') and str(r.get('created') or '')>passed
                   and (r.get('verdict') or {}).get('verdict')!='partial']
            # In full runs: a short run counts for the share of DELIVERY_EFFORT_FULL_RUN turns it took (collaboration_policy).
            n=int(sum(min(1.0,(r['steps'] if isinstance(r.get('steps'),int) else DELIVERY_EFFORT_FULL_RUN)/DELIVERY_EFFORT_FULL_RUN) for r in spent))
            if n<t.get('effort_asked',0)+DELIVERY_EFFORT: continue
            t['effort_asked']=n
            last=str((t.get('review') or {}).get('summary') or t.get('error') or '')[:200]
            prefix=f'{len(spent)} actual attempts. Measured in full-run equivalents (up to {DELIVERY_EFFORT_FULL_RUN} steps per attempt), ' if len(spent)!=n else ''
            question=prefix+DELIVERY_EFFORT_QUESTION.format(id=t['id'],title=t['title'][:70],n=n,last=' (last result: '+last+')' if last else '')
            self.project.setdefault('customer_questions',[]).append(dict(id=uuid.uuid4().hex,question=question,effort_attempts=len(spent),effort_units=n,
                                                                        choices=list(DELIVERY_CHOICES),created=now(),office=True,task_id=t['id'],task_version=t['version']))
            self.event('Office',f'#{t["id"]} “{t["title"][:70]}” reached {len(spent)} attempts ({n} full-run equivalents) without a QA pass. The team asks you how to go on.','stuck',task_id=t['id']); self._save()
            return True
        return False

    def _move_board(self,stalled,final,commission=False):
        """What the office does itself for the tasks of `stalled` that Theo's reviews left idle: a dependency on cancelled
        work is dropped, a stale escalation is closed, a held review is queued again, parked owner work goes back to To do
        (each task at most DELIVERY_RESUMES times, and an exhausted recovery is renewed once only); with `commission`,
        when nothing is open, the final solution is commissioned from the product criteria. A review that passed is
        never touched. Returns what it did, as phrases; [] when there was nothing it could move."""
        did=[]
        for x in stalled:
            t=self.task(x['id'])
            if self.automatic_restart_held(t): continue
            if t['state'] in ('done','cancelled') or self.review_ready(t) or t.get('delivery_resumes',0)>=DELIVERY_RESUMES: continue
            if t['state']=='backlog' and self.needs_narrowing(t): continue   # not resumed as it is: Theo narrows it (stalled_board says so)
            exhausted=recovery_exhausted(t)
            if exhausted and t.get('delivery_renewed'): continue   # one renewal only: the next exhaustion is the customer's decision
            dead=[d for d in t['dependencies'] if not any(o['id']==d for o in self.tasks) or self.task(d)['state']=='cancelled' and not self.task(d).get('superseded_by')]
            parent=next((o for o in self.tasks if o['id']==t.get('escalation_for')),None) if t.get('escalation_for') else None
            if t.get('escalation_for') and (not parent or parent['state']!='review' or parent['version']!=t.get('escalation_version')):
                record=dict(reason='Its task moved on; this escalation decides nothing any more.',actor='Office',time=now())
                t.update(state='cancelled',version=t['version']+1,cancellation=record,modified=now()); t.setdefault('cancellation_history',[]).append(record)
                did.append(f'closed the stale escalation #{t["id"]}'); continue
            held=bool(t.get('team_hold') or t.get('resume_required') or t.get('submission_hold') or exhausted or (t.get('orchestration_recovery') or {}).get('status') in ('held','failed'))
            if t['state']=='review':
                if (t.get('review') or {}).get('status') in ('pending','running','round','peer feedback') and not held: continue
                if exhausted: t.update(recovery_epoch=t.get('recovery_epoch',0)+1,delivery_renewed=now())
                if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
                record=t.pop('orchestration_recovery',None)
                if record: t.setdefault('orchestration_recovery_history',[]).append(record)
                for key in ('team_hold','resume_required','review_source_retries'): t.pop(key,None)
                self.close_escalations(t,'Resumed by the office')
                t.update(review={'status':'pending'},error='',modified=now())
                did.append(f'Riley tests #{t["id"]} again as it stands')
            elif t['state']=='backlog' or held or dead:
                if exhausted: t.update(recovery_epoch=t.get('recovery_epoch',0)+1,delivery_renewed=now())
                if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
                record=t.pop('orchestration_recovery',None)
                if record: t.setdefault('orchestration_recovery_history',[]).append(record)
                self.invalidate_task_authority(t,'Resumed by the office')
                t.update(state='todo',error='',review=None,dependencies=[d for d in t['dependencies'] if d not in dead],modified=now(),restart_note=DELIVERY_RESUMED.format(why=x['why'][0][:160]))
                if t.get('progress'): t['progress']['blocker']=''
                if t.get('revisions') and t['revisions'][-1]['status'] in ('failed','stopped'): self.revision_stage(t,'queued','Office','Revision resumed.')
                did.append(f'{t["owner"]} continues #{t["id"]}'+(' without the cancelled '+', '.join(f'#{d}' for d in dead) if dead else ''))
            else: continue   # To do, waiting for a task this pass moves
            t['delivery_resumes']=t.get('delivery_resumes',0)+1
        if commission and not final:
            plan=self.project.get('delivery_plan') or {}
            criteria=[str(c) for c in plan.get('acceptance_criteria') or [] if str(c).strip()] or ['The product does what the customer asked for: '+str(self.project.get('brief') or self.project.get('title'))[:600]]
            base=next((t for t in self.tasks if t['id']==plan.get('integration_task_id')),None) or next((t for t in reversed(self.tasks) if t['state']=='done' and t.get('deliverable_type','application')=='application' and (t.get('preview') or t.get('program'))),None)
            entry=(' Its entry is the page '+base['preview']+'.' if base and base.get('preview') else ' Its entry is the program “'+str(base['program'].get('command'))+'”.' if base and base.get('program') else
                   ' No application is published yet: build the product from the architecture and the design in this task.')
            t=self.create_task(('Final solution: '+self.project['title'])[:80],owner=base['owner'] if base and base['owner']!='Theo' else 'Linus',context=DELIVERY_FINAL+entry,deliverable_type='application',audience='customer',
                               acceptance_criteria=criteria,input_paths=[ARCHITECTURE_PATH] if (self.workspace/ARCHITECTURE_PATH).is_file() else [],created_by='office',delivery_scope='final')
            did.append(f'commissioned the final solution #{t["id"]} for {t["owner"]} from the product criteria')
        return did

    def _recovery_plan(self,t):
        """What the team's technical recovery does next for `t` (0070, 0160, 0320), decided without doing it: None when
        nothing applies, else dict(action, reason, last, previous[, due]) with action
        'owned'    another path has it: QA queued or review recovery (0160), a delivered result under test (0070);
        'power'    an outage stopped the recovery: its record is dropped, then the task is planned again;
        'restart'  the last run was interrupted by an office restart: the work resumes, no diagnosis (a restart is not a stall);
        'deliver'  a published result (or a document's or design's files) goes to QA as it stands;
        'diagnose' Theo diagnoses it (`due`: fresh, context, technical, provider, retry, restart);
        'wait'     a provider retry cools down;
        'none'     the recovery failed and nothing automatic takes the task forward: `rescue_stranded`'s case."""
        if self.automatic_restart_held(t) or recovery_exhausted(t) or t.get('submission_hold') or t.get('escalation_for') or t.get('peer_review') or t.get('team_hold'): return None
        related=[r for r in self.runs.values() if r.get('task_id')==t['id'] and r.get('kind') in ('task','review')]
        last=related[-1] if related else None
        if last and last.get('cancel'): return None
        deps={x['id']:x for x in self.tasks}
        bad=[d for d in t.get('dependencies',[]) if d not in deps or deps[d].get('state')=='cancelled' and not deps[d].get('superseded_by')]
        reason=None
        if t['state']=='todo' and bad: reason='dependency'
        elif last and last.get('status') in ('failed','interrupted') and t['state'] in ('backlog','review'):
            reason='qa' if last.get('kind')=='review' else 'owner'
        if not reason: return None
        previous=t.get('orchestration_recovery') or {}
        plan=dict(reason=reason,last=last,previous=previous)
        if reason=='qa' and ((t.get('review') or {}).get('status') in ('pending','running') or self._qa_stopped(t,last)): return dict(plan,action='owned')   # QA queued, or review recovery owns it (0160)
        if previous.get('status')=='failed' and is_power_error(previous.get('error')): return dict(plan,action='power')
        if (t['state']==('review' if reason=='qa' else 'backlog') and (last.get('status')=='interrupted' or str(last.get('error') or '').startswith('Server stopped'))
                and last.get('task_version')==t['version'] and previous.get('status')!='held'):
            return dict(plan,action='restart')
        if previous.get('status')=='delivered' and previous.get('task_version')==t['version'] and reason in ('owner','qa'):
            # The stopped owner run was delivered to QA: Riley tests what is on disk. Only a stop of that
            # testing needs Theo, as a fresh recovery of the testing.
            if reason=='owner' and (t.get('review') or {}).get('status') in ('pending','running'): return dict(plan,action='owned')
            return dict(plan,action='diagnose',reason='qa',previous={},due='fresh',archive=True)
        if (reason=='owner' and t['state']=='backlog' and last.get('kind')=='task' and last.get('task_version')==t['version'] and failure_kind(last.get('error')) not in (None,'diagrams')
                and self.published_result(t) and previous.get('status') not in ('running','dispatched') and not (previous.get('status')=='held' and previous.get('question_id'))):
            return dict(plan,action='deliver')
        if previous.get('task_version')!=t['version']: return dict(plan,action='diagnose',due='fresh')
        due=self._diagnosis_due(t,previous)
        if due=='wait': return dict(plan,action='wait')
        if due: return dict(plan,action='diagnose',due=due)
        return dict(plan,action='none') if previous.get('status')=='failed' else None

    def _diagnosis_due(self,t,previous):
        """Why the failed recovery `previous` of `t`'s current version gets another diagnosis, or None ('wait' while a
        provider retry cools down)."""
        if previous.get('status')!='failed': return None
        managers=[r for r in self.runs.values() if r.get('kind')=='orchestration' and r.get('task_id')==t['id'] and r.get('task_version')==t['version']]
        live=bool(managers) and not managers[-1].get('cancel')
        kind=failure_kind(previous.get('error'))
        # Theo's own diagnosis ran out of context: resume it once with the trace referenced, not inlined.
        # Dispatched work that failed is the bounded technical path below, never this one.
        if previous.get('decision') not in ('retry','retest') and kind=='context' and previous.get('context_recovery_version')!=2 and live: return 'context'
        # Dispatched work that failed for a technical reason is recovered inside the team,
        # with a changed approach each time, up to TECHNICAL_RECOVERY_ATTEMPTS.
        if previous.get('decision') in ('retry','retest') and kind and previous.get('attempts',1)<TECHNICAL_RECOVERY_ATTEMPTS and live: return 'technical'
        # Theo's own diagnosis failed on the provider (not a decision): try it again after a cooldown, bounded like the rest.
        if previous.get('decision') is None and kind=='provider' and previous.get('attempts',1)<TECHNICAL_RECOVERY_ATTEMPTS and live:
            finished=str(managers[-1].get('finished') or '')
            return 'wait' if finished and (datetime.now(timezone.utc)-datetime.fromisoformat(finished)).total_seconds()<DIAGNOSIS_RETRY_AFTER else 'provider'
        # Stopped by something unrelated to the work (0320): restarted without counting an attempt, RECOVERY_RESTARTS times per version.
        if unrelated_stop(previous): return 'restart' if self._restarts(t)<RECOVERY_RESTARTS else None
        if previous.get('retryable') and previous.get('attempts',1)<2: return 'retry'
        return None

    def _restarts(self,t):
        """How often the recovery of `t`'s current version was restarted after a stop unrelated to the work (0320)."""
        record=t.get('recovery_restarts') or {}
        return record.get('count',0) if record.get('version')==t['version'] else 0

    def _count_restart(self,t,cause):
        record=t.get('recovery_restarts') or {}
        if record.get('version')!=t['version']: record=dict(version=t['version'],count=0,causes=[])
        record.update(count=record['count']+1,causes=(record.get('causes',[])+[dict(cause=cause,time=now())])[-RECOVERY_RESTARTS:])
        t['recovery_restarts']=record

    def _diagnosis_interrupted(self,t):
        """A diagnosis an office restart interrupted is not a failure (0320): its record goes to the history and the task is
        diagnosed afresh (or resumed) on the next tick; the restart counts toward RECOVERY_RESTARTS for the version."""
        record=t.pop('orchestration_recovery')
        t.setdefault('orchestration_recovery_history',[]).append(dict(record,status='interrupted',error=DIAGNOSIS_RESTARTED+'.',cause='restart',time=now()))
        self._count_restart(t,'restart')

    def _resume_after_restart(self,t,plan):
        """A restart is not a stall (0320): the last run was interrupted by an office restart, so the work resumes without a
        diagnosis. Owner work goes back to To do with the restart note in its next request; a review is queued again."""
        if self.automatic_restart_held(t): return
        previous=plan['previous']
        if previous.get('status')=='failed' and unrelated_stop(previous)=='restart':
            t.setdefault('orchestration_recovery_history',[]).append(copy.deepcopy(previous)); t.pop('orchestration_recovery',None)
        if plan['reason']=='qa':
            if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
            t.update(review={'status':'pending','text':'Review interrupted by an office restart; QA runs again.'},resume_required=False,error='',modified=now())
            self.event('Office',f'#{t["id"]}: its QA run was interrupted by an office restart, so Riley tests it again; no diagnosis is needed.','review',task_id=t['id'])
            return
        t.update(state='todo',resume_required=False,error='',modified=now(),
                 restart_note='This run follows an office restart that interrupted an earlier one; its files are saved. Read the project files and continue from them, without repeating what is already written.')
        self.event('Office',f'#{t["id"]}: {t["owner"]}’s run was interrupted by an office restart, so {t["owner"]} continues from the saved files; no diagnosis is needed.','task',task_id=t['id'])

    def _start_diagnosis(self,t,plan,note=''):
        """Start Theo's bounded diagnosis of `t` for the planned reason. A restart after a stop unrelated to the work does not
        count as an attempt; the office's rescue (`due='rescue'`) is the last attempt (0320)."""
        theo=self.agents['Theo']; reason,last,previous,due=plan['reason'],plan['last'],plan['previous'],plan.get('due','fresh')
        if plan.get('archive') or due in ('context','rescue'): t.setdefault('orchestration_recovery_history',[]).append(copy.deepcopy(t.get('orchestration_recovery') or {}))
        if due=='restart': self._count_restart(t,unrelated_stop(previous))
        same=previous.get('task_version')==t['version']
        attempts=TECHNICAL_RECOVERY_ATTEMPTS if due=='rescue' else max(1,(previous.get('attempts',0) if same else 0)+(0 if due=='restart' else 1))
        source=self.review_sources(t)
        t['orchestration_recovery']=dict(status='running',reason=reason,task_version=t['version'],source_files=source,attempts=attempts,agents=['Theo'],error=(last or {}).get('error',''),context_recovery_version=2 if due=='context' else previous.get('context_recovery_version'),
                                         **({'restarted_after':unrelated_stop(previous)} if due=='restart' else {'rescue':True} if due=='rescue' else {}))
        prior={k:last.get(k) for k in ('id','agent','kind','task_id','task_version','status','error','created','finished','steps') if last and k in last}
        prompt=('Diagnose this stalled task as product manager. Consult the responsible specialist directly using consult_specialist; when a verification or architecture question remains, also consult Riley or Mara if available. Their advice is not QA evidence, and they may inspect project files without writing. Full prior run remains saved and is not included in this prompt. Use project_info(run_id=...) for a complete index, project_info(run_id=..., trace_index=N) for an exact full record, or include_trace=true for the full saved run. Use resolve_stall once: retry for failed owner work, retest for failed QA, replan cancelled dependencies only with explicit replacement task IDs preserving customer approval; inspect the board and reuse an existing replacement, or call create_replacement for the cancelled task; hold if a dependency is missing or replacement unavailable, or hold with the actual cause. Never approve work or change customer scope. Do not repeat tasks. Task: '+json.dumps(task_packet(t,brief=True))+'; prior run metadata: '+json.dumps(prior))
        if reason=='owner' and self.needs_narrowing(t):
            prompt+=' '+self.narrow_required(t)
        cause=failure_kind((last or {}).get('error'))
        if cause:
            why=TECHNICAL_CAUSE[cause]
            prompt+=(f' TECHNICAL FAILURE: {why}. This is internal recovery attempt {t["orchestration_recovery"]["attempts"]} of {TECHNICAL_RECOVERY_ATTEMPTS}. '
                     'Technical problems are the team’s to solve: never ask the customer about them and never hold for them. '
                     +('Retry as is if the service has recovered. ' if cause=='provider' else
                       'Retry with a brief that names each diagram that does not render and its error (they are in the task\'s error): the owner fixes those diagrams first with edit_file '
                       '(one mermaid statement per line, labels in quotes) and looks at each with render_file. ' if cause=='diagrams' else
                       'Do not repeat the approach that failed: retry with a restructured brief that works in small, module-scoped steps '
                       '(split large files into focused modules first, change existing code with edit_file, read only the line ranges needed, validate after each step). ')
                     +('The same work has failed before: consult Mara on the structure before choosing. ' if t['orchestration_recovery']['attempts']>1 else ''))
        if due=='restart':
            prompt+=(f' RESTARTED: the previous diagnosis of this task stopped for a reason unrelated to the work ({str(previous.get("error",""))[:200]}); '
                     'this is the same attempt, started again. Diagnose the task as it is now.')
        if note: prompt+=' '+note
        try: self._start(theo,prompt,'orchestration',t['id'])
        except Exception as exc: t['orchestration_recovery'].update(status='failed',error=str(exc)); self._save()

    def rescue_stranded(self):
        """Never strand a task (0320). A task whose technical recovery failed and that no automatic path takes forward
        (`_recovery_plan` says 'none') is rescued by the office, each step DIAGNOSIS_RETRY_AFTER after the task was found
        stranded, once per task and recovery epoch: Theo diagnoses it afresh (the last attempt); if it is stranded again,
        the office resumes it (owner work back to To do, a review queued again); if even that ends stranded, the room gets
        a visible `stuck` event and the task stays where it is with everything saved. Every step is said in the room."""
        theo=self.agents['Theo']
        theo_free=not (theo['busy'] or theo['target'] or theo.get('visit') or any('Theo' in (m['a'],m['b']) for m in self.meetings))
        clock=datetime.now(timezone.utc)
        for t in self.tasks:
            if t['state'] not in ('backlog','todo','review'): continue
            rescue=t.get('rescue')
            if rescue and rescue.get('epoch')!=t.get('recovery_epoch',0): t.pop('rescue'); rescue=None   # accepted and reopened: a new life
            plan=self._recovery_plan(t)
            if not plan or plan['action']!='none':
                if rescue and rescue.pop('since',None): self._save()   # back on an automatic path
                continue
            if rescue is None: rescue=t['rescue']=dict(epoch=t.get('recovery_epoch',0))
            if rescue.get('stuck'): continue
            previous=plan['previous']; why=str(previous.get('error') or 'it stopped without a decision')[:200]
            if not rescue.get('since'):
                rescue['since']=now()
                if unrelated_stop(previous) and self._restarts(t)>=RECOVERY_RESTARTS and not rescue.get('restarts_spent'):
                    rescue['restarts_spent']=now()
                    self.event('Office',f'#{t["id"]} “{t["title"]}”: its recovery was stopped {RECOVERY_RESTARTS} times by causes unrelated to the work (an office restart, '
                               f'an outage, its files changing under the diagnosis), so the office stops restarting it and takes it over.','stuck',task_id=t['id'])
                self._save(); continue
            if (clock-datetime.fromisoformat(rescue['since'])).total_seconds()<DIAGNOSIS_RETRY_AFTER: continue
            if not rescue.get('diagnosed'):
                if not theo_free: continue
                rescue.update(diagnosed=now()); rescue.pop('since',None); theo_free=False
                self.event('Office',f'#{t["id"]} “{t["title"]}” had no way forward: its recovery stopped ({why}). Theo diagnoses it afresh.','task',task_id=t['id'])
                self._start_diagnosis(t,dict(plan,due='rescue'),note=('OFFICE RESCUE: the earlier recovery of this task stopped with no automatic way forward '
                                      f'({why}). This is the office\'s one fresh diagnosis of it: choose retry or retest unless a real blocker remains, and say which.'))
            elif not rescue.get('resumed'):
                rescue.update(resumed=now()); rescue.pop('since',None)
                self._rescue_resume(t,why)
            else:
                rescue.update(stuck=now()); rescue.pop('since',None)
                self.event('Office',f'#{t["id"]} “{t["title"]}” is stuck: its recovery stopped again ({why}) after Theo\'s fresh diagnosis and the office\'s resume. '
                           f'It stays in {t["state"]} with everything saved; the team discussion shows what was tried.','stuck',task_id=t['id'])
            self._save()

    def _rescue_resume(self,t,why):
        """The office resumes a stranded task (0320): owner work goes back to To do as a fresh version (the way Move to To
        do does) with a note in its next request, a review is queued again; the failed recovery goes to the history."""
        if self.automatic_restart_held(t) or recovery_exhausted(t) or t.get('submission_hold') or (t['state']=='backlog' and self.needs_narrowing(t)): return
        record=t.pop('orchestration_recovery',None)
        if record: t.setdefault('orchestration_recovery_history',[]).append(record)
        if t['state']=='review':
            if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
            t.update(review={'status':'pending'},resume_required=False,error='',modified=now())
            self.event('Office',f'#{t["id"]} resumed by the office: its recovery found no way forward ({why}), so Riley tests it again as it stands.','task',task_id=t['id'])
            return
        if t.get('review'): t.setdefault('review_history',[]).append(copy.deepcopy(t['review']))
        self.invalidate_task_authority(t,'Resumed by the office')
        t.update(state='todo',error='',review=None,resume_required=False,modified=now(),
                 restart_note=f'The office resumed this task after its recovery found no way forward ({why}); its files are saved. Read the project files and continue from them, without repeating what is already written.')
        if t.get('revisions') and t['revisions'][-1]['status'] in ('failed','stopped'): self.revision_stage(t,'queued','Office','Revision resumed.')
        self.event('Office',f'#{t["id"]} resumed by the office: its recovery found no way forward ({why}), so {t["owner"]} continues it from the saved files.','task',task_id=t['id'])

    def recover_orchestration(self):
        """Give Theo one bounded, version-scoped decision for recoverable stalls."""
        if not self.project or any(m['a']=='Theo' or m['b']=='Theo' for m in self.meetings) or self.agent_held('Theo'): return
        theo=self.agents['Theo']
        pending=self.project.get('orchestration_recovery') or {}
        kickoff=self.runs.get(self.project.get('kickoff_run_id'))
        # A manager cannot diagnose a provider timeout using the same unresponsive provider.
        # Retry the original kickoff once only, with the original brief and dossier.
        if (pending.get('reason')=='kickoff' and pending.get('status')=='failed'
                and pending.get('kickoff_run_id')==self.project.get('kickoff_run_id')
                and kickoff and not kickoff.get('cancel') and not self.tasks
                and not self.project.get('pending_attachments')
                and not customer_delegate.holding(self.project.get('customer_questions',[]))
                and any(s in str(pending.get('error','')).lower() for s in ('timed out','timeout'))
                and self.project.get('automatic_kickoff_retries',0)<1):
            pending.update(status='retry_pending',rationale='The provider timed out during recovery; retry the original kickoff once.')
        if pending.get('status')=='retry_pending' and not theo['busy'] and not theo['target']:
            if (kickoff and not kickoff.get('cancel') and pending.get('kickoff_run_id')==kickoff.get('id')
                    and not self.tasks and not self.project.get('pending_attachments')
                    and not customer_delegate.holding(self.project.get('customer_questions',[]))
                    and pending.get('source_files')==self.source_manifest()
                    and self.project.get('automatic_kickoff_retries',0)<1):
                self.project['automatic_kickoff_retries']=self.project.get('automatic_kickoff_retries',0)+1
                self.event('Theo','The provider timed out; retrying the original project brief once.','info'); self._save()
                try: self.kickoff(automatic=True)
                except Exception as exc: pending.update(status='failed',error=str(exc))
            else: pending.update(status='held',error='Automatic retry is unavailable because the project changed, was stopped, or the retry limit was reached.')
            self._save(); return
        theo_free=not (theo['busy'] or theo['target'] or theo.get('visit'))
        for t in self.tasks:
            plan=self._recovery_plan(t)
            if plan and plan['action']=='power':
                # An outage is not a failure of the work or of the diagnosis: the record does not count. The team's
                # next attempt waits for the power if it is still out, instead of failing again.
                t.setdefault('orchestration_recovery_history',[]).append(copy.deepcopy(plan['previous'])); t.pop('orchestration_recovery',None)
                self._count_restart(t,'power')
                self.event('Office',f'#{t["id"]}: the earlier recovery stopped because the inferencer was unreachable; it does not count and the team resumes it.','power',task_id=t['id']); self._save()
                plan=self._recovery_plan(t)
            if not plan or plan['action'] in ('owned','wait','none'): continue
            if plan['action']=='restart': self._resume_after_restart(t,plan); self._save(); continue
            if plan['action']=='deliver':
                # Parked before 0070, or out of attempts: work that exists goes to QA instead of pausing.
                last=plan['last']; self.deliver_for_testing(t,last,last.get('error'),failure_kind(last.get('error'))); self._save(); continue
            if not theo_free: continue
            self._start_diagnosis(t,plan)
            return
        if not theo_free: return
        kickoff=self.runs.get(self.project.get('kickoff_run_id'))
        if kickoff and kickoff.get('status') in ('failed','interrupted') and not kickoff.get('cancel') and (not self.project.get('orchestration_recovery') or (self.project['orchestration_recovery'].get('status')=='failed' and self.project['orchestration_recovery'].get('retryable') and self.project['orchestration_recovery'].get('attempts',1)<2)):
            attempts=(self.project.get('orchestration_recovery') or {}).get('attempts',0)+1
            self.project['orchestration_recovery']=dict(status='running',reason='kickoff',attempts=attempts,agents=['Theo'],error=kickoff.get('error',''),source_files=self.source_manifest(),task_ids=[t['id'] for t in self.tasks],kickoff_run_id=kickoff['id'])
            try: self._start(theo,'The kickoff failed. Use resolve_stall: retry only if no tasks exist; otherwise hold with a concrete explanation to avoid duplicating work. Preserve the original brief and dossier. Error: '+str(kickoff.get('error','')),'orchestration')
            except Exception as exc: self.project['orchestration_recovery'].update(status='failed',error=str(exc)); self._save()

    def stall_action_options(self,run):
        """Current action families, using the same stale-work and consultation gates as resolve_stall."""
        try:
            self._guard(self.agents['Theo'],run)
            t=self.task(run['task_id']) if run.get('task_id') else None
            recovery=(t if t else self.project).get('orchestration_recovery',{})
            if recovery.get('status')!='running' or not self._diagnosis_unchanged(t,recovery): return []
            if t and t['version']!=recovery.get('task_version'): return []
            reason=recovery.get('reason'); actions=['hold']
            if t and self.runs.get(run.get('id')) is run and 'consult_specialist' in allowed_tools(self.agents['Theo'],run,t):
                name='Riley' if reason=='qa' else t['owner']
                if name=='Theo': name='Mara'
                specialist=self.agents.get(name)
                unavailable=not specialist or specialist['busy'] or specialist['target'] or specialist.get('visit') or any(name in (m['a'],m['b']) for m in self.meetings)
                if name not in run.get('consulted_success',[]) and not unavailable: return actions
            if reason=='owner' and t and t['state']=='backlog': actions.append('narrow' if self.needs_narrowing(t) else 'retry')
            if reason=='qa' and t and t['state']=='review': actions.append('retest')
            if reason=='dependency' and t and t['state']=='todo':
                deps={x['id']:x for x in self.tasks}
                if any(d not in deps or deps[d]['state']=='cancelled' and not deps[d].get('superseded_by') for d in t['dependencies']): actions.append('replan')
            if reason=='kickoff' and not self.tasks and not recovery.get('task_ids') and not self.project.get('pending_attachments'): actions.append('retry')
            return actions
        except (KeyError,ValueError,InterruptedError): return []

    def resolve_stall(self,run,action,rationale,replacement='',replacement_ids=None):
        with self.lock:
            self._guard(self.agents['Theo'],run)
            if not str(rationale).strip() or action not in ('retry','retest','replan','narrow','hold'): raise ValueError('Choose a recovery action and give a rationale.')
            t=self.task(run['task_id']) if run.get('task_id') else None
            if t and action!='hold' and self.automatic_restart_held(t): raise ValueError('A customer decision takes precedence over this recovery.')
            if t and recovery_exhausted(t) and action!='hold': raise ValueError('Three automatic recovery attempts exhausted; Theo must revise the repair plan and resume the task with manage_task.')
            recovery=(t if t else self.project)['orchestration_recovery']
            if recovery.get('status')!='running' or not self._diagnosis_unchanged(t,recovery): raise ValueError('Project files changed during triage; the decision was not applied.')
            reason=recovery['reason']
            if t and t['version']!=recovery['task_version']: raise ValueError('Task changed during triage.')
            if t and action!='hold' and self.runs.get(run.get('id')) is run and 'consult_specialist' in allowed_tools(self.agents['Theo'],run,t):
                name='Riley' if reason=='qa' else t['owner']
                if name=='Theo': name='Mara'
                specialist=self.agents.get(name)
                unavailable=not specialist or specialist['busy'] or specialist['target'] or specialist.get('visit') or any(name in (m['a'],m['b']) for m in self.meetings)
                if name not in run.get('consulted_success',[]):
                    if not unavailable: raise ValueError('Consult '+name+' before choosing this recovery action, or hold with the reason.')
                    recovery['consultation_unavailable']=name+' was busy or unavailable at the decision.'
            if reason=='kickoff':
                if action=='retry' and not self.tasks and not recovery['task_ids'] and not self.project.get('pending_attachments'):
                    recovery.update(status='retry_pending',decision=action,rationale=rationale)
                elif action=='hold': recovery.update(status='held',decision=action,rationale=rationale)
                else: raise ValueError('Existing work or missing attachments require a hold; do not duplicate kickoff.')
            elif action=='hold': recovery.update(status='held',decision=action,rationale=rationale)
            elif reason=='owner' and action=='retry' and t['state']=='backlog' and self.needs_narrowing(t): raise ValueError(self.narrow_required(t))
            elif reason=='owner' and action=='retry' and self.blocked_twice(t): raise ValueError(content_plan.BLOCKED_TWICE.format(id=t['id'],n=t['blocked_reports']['count'],cancel='' if t.get('base') else ', or cancel it'))
            elif reason=='owner' and action=='narrow' and t['state']=='backlog':
                self.narrow_task(t,replacement,rationale); run['task_version']=t['version']
                recovery.update(status='dispatched',decision='retry',rationale=rationale,task_version=t['version'],narrowed=True)
            elif reason=='owner' and action=='retry' and t['state']=='backlog':
                t.update(state='todo',error='',resume_required=False); recovery.update(status='dispatched',decision=action,rationale=rationale)
            elif reason=='qa' and action=='retest' and t['state']=='review':
                t.update(review={'status':'pending'},resume_required=False); recovery.update(status='dispatched',decision=action,rationale=rationale)
            elif reason=='dependency' and action=='replan' and t['state']=='todo':
                deps={x['id']:x for x in self.tasks}; bad=[d for d in t['dependencies'] if d not in deps or deps[d]['state']=='cancelled' and not deps[d].get('superseded_by')]
                if not bad: raise ValueError('Dependencies have changed; reopen the task.')
                ids=replacement_ids if isinstance(replacement_ids,list) else []
                if len(ids)!=len(bad) or len(set(ids))!=len(ids): raise ValueError('Provide one distinct replacement task ID for each unavailable dependency; otherwise hold.')
                for old_id,new_id in zip(bad,ids):
                    old=deps.get(old_id); new=deps.get(new_id)
                    if not old or not new or new_id==t['id'] or new.get('state')=='cancelled': raise ValueError('Missing or invalid replacement dependency; hold for clarification.')
                    pending=[new_id]; seen=set()
                    while pending:
                        current=pending.pop()
                        if current==t['id']: raise ValueError('Replacement would create a dependency cycle.')
                        if current in seen: continue
                        seen.add(current)
                        if current in deps: pending.extend(deps[current].get('dependencies',[]))
                    if old.get('audience')=='customer' and old.get('deliverable_type') in ('document','design') and old.get('owner')=='Ada':
                        if new.get('audience')!='customer' or new.get('deliverable_type') not in ('document','design') or new.get('owner')!='Ada' or (new.get('state')=='done' and new.get('accepted_by')!='customer'): raise ValueError('Replacement must preserve the customer design approval checkpoint.')
                replacements=dict(zip(bad,ids))
                plan=str(replacement or '').strip() or ', '.join(f'#{old} replaced by #{new}' for old,new in replacements.items())
                t['dependencies']=[replacements.get(d,d) for d in t['dependencies']]
                t['context']+='\nTheo recovery plan: '+plan+'\nReason: '+str(rationale)
                t['version']+=1; run['task_version']=t['version']; recovery.update(status='dispatched',decision=action,rationale=rationale,replaced_dependencies=dict(zip(bad,ids)),task_version=t['version'])
            else: raise ValueError('That action does not match the current stall.')
            run['stall_resolution']=action; self.event('Theo','Stall decision: '+str(action)+' — '+str(rationale),'task'); self._save()
            return 'Decision recorded: '+action

    def closed(self):
        return bool(self.project and self.project.get('closed_at'))

    def close_project(self):
        """Archive the project and release its address; retain the close API for older clients."""
        with self.lock:
            if not self.project: raise ValueError('Open a project first.')
            if self.closed(): return self.project_state()
            address=self.office_layout.ensure(self.projects())['rooms'].get(self.project['id'])
            if address:self.project['archived_room']=address
            for r in self.runs.values():
                if r['status'] in ('queued','running'): r['cancel']=True
            self.project['closed_at']=now()
            self.event('You','Room closed. Project archived; its room is available for another project. Files, tasks, conversations and history are preserved.','info'); self._save()
            self.office_layout.ensure(self.projects())
            return self.project_state()

    def archive_project(self):
        return self.close_project()

    def reopen_project(self):
        with self.lock:
            if not self.project: raise ValueError('Open a project first.')
            if not self.closed(): return self.project_state()
            closed_at=self.project.pop('closed_at',None)
            if closed_at: self.project.setdefault('pause_log',[]).append({'from':closed_at,'to':now(),'kind':'closed'})   # a closed room's time does not count (0300)
            # The previous studio may now host another project. Allocate an
            # available address without moving or inheriting another room's data.
            address=self.office_layout.ensure(self.projects())['rooms'][self.project['id']]
            self.event('You',f'Project restored in room {address["room_number"]}. The team picks up its own saved work.','info'); self._save()
            return self.project_state()

    def paused(self):
        return bool(self.project and self.project.get('paused_at'))

    def waiting_for_customer(self):
        """An open question to the customer holds the room: nothing new starts until it is answered (work under way finishes).
        A question of the customer's delegate is advisory: it is shown and can be answered, and holds nothing."""
        return bool(self.project) and bool(customer_delegate.holding(self.project.get('customer_questions',[])))

    def draining(self):
        """The office is stopping (0340): work under way finishes, nothing new starts in any room."""
        return bool(self.drain.get('since'))

    def held(self):
        return self.paused() or self.spend_held() or self.draining() or self.waiting_for_customer() or self.quota_held()

    def quota_held(self):
        """The model provider refused for lack of quota and said when to come back: the room sleeps until then."""
        hold=(self.project or {}).get('quota_hold')
        if not hold: return False
        # The hold belongs to the provider that refused: when every seat has moved to another endpoint, the room goes on now (the owner moved two rooms to a local model on 23 December).
        provider=hold.get('endpoint_id') or self.config.get('endpoint_id','')
        if provider and self.agents and all((a.get('endpoint_id') or self.effective_config().get('endpoint_id',''))!=provider for a in self.agents.values()):
            self.project.pop('quota_hold',None); self.event('Office','The room\'s seats moved to another provider: it takes its work up now.','info'); self._save(); return False
        if time.time()<hold.get('until',0): return True
        self.project.pop('quota_hold',None); self.event('Office','The provider\'s quota should be back: the room takes its work up again.','info'); self._save()
        return False

    def _quota_incident(self,a,run,exc):
        """A run stopped because the provider has no quota left. It is not a failed attempt of anyone: the run is
        stopped, its task goes back to where it was, and the room sleeps until the provider says to come back.
        Caller holds the lock."""
        wait=quota_wait(exc); until=time.time()+wait
        run.update(status='stopped',error=str(exc)[:400],finished=now(),quota=True)
        t=next((x for x in self.tasks if x['id']==run.get('task_id')),None)
        if t and run.get('kind')=='task' and t['state']=='ongoing': t.update(state='todo',modified=now())
        if not self.quota_held():
            self.project['quota_hold']=dict(until=until,since=now(),reason=str(exc)[:300],endpoint_id=(run.get('configuration') or {}).get('endpoint_id') or self.effective_config().get('endpoint_id',''))
            self.event('Office',f'The model provider has no quota left ({str(exc)[:160]}). The room sleeps for about {round(wait/60)} minutes and takes its work up again then; nothing that stopped for this counts as a failed attempt.','stuck')
        self.project.pop('delivery_audit_signature',None); self._save()

    @staticmethod
    def _setting_key(cfg):
        return [str((cfg or {}).get(k) or '') for k in ('base_url','model','reasoning','endpoint_id')]

    def _setting_incidents(self):
        project=self.project or {}
        return project.get('setting_incidents') or ([project['setting_incident']] if project.get('setting_incident') else [])

    def _store_setting_incidents(self,incidents):
        if incidents:
            self.project['setting_incidents']=incidents
            self.project['setting_incident']=incidents[-1]  # compatible with a room saved before multiple incidents
        else:
            self.project.pop('setting_incidents',None)
            self.project.pop('setting_incident',None)

    @staticmethod
    def _refused_key(incident,key):
        # Early persisted incidents only had the first three fields.
        return incident['key']==key or incident['key']==key[:3]

    def setting_refused(self,cfg):
        """The provider refused exactly this setting in this room, and it has not changed since."""
        key=self._setting_key(cfg)
        return any(self._refused_key(i,key) for i in self._setting_incidents())

    def agent_held(self,name):
        """This teammate is assigned a setting the provider refused: nothing of theirs starts. Teammates on another
        setting go on. The incident ends by itself when no teammate has that setting any more."""
        incidents=self._setting_incidents()
        if not incidents: return False
        assigned={}
        for role,agent in self.agents.items():
            try: assigned[role]=self._setting_key(self.run_config(agent))
            except ValueError: continue
        live=[i for i in incidents if any(self._refused_key(i,k) for k in assigned.values())]
        if len(live)!=len(incidents):
            self._store_setting_incidents(live)
            if not live: self.event('Office',SETTING_RESUMED,'info')
            self._save()
        return name in assigned and any(self._refused_key(i,assigned[name]) for i in live)

    def _setting_incident(self,a,run,exc):
        """A run met a setting the provider refuses. One message per setting; the run is held and its work goes back to
        where it was: the task keeps its state, version and attempts. Caller holds the lock."""
        cfg=run.get('configuration') or {}; key=self._setting_key(cfg)
        if not self.setting_refused(cfg):
            incident=dict(key=key,error=str(exc)[:400],time=now(),run_id=run['id'])
            self._store_setting_incidents([*self._setting_incidents(),incident])
            self.event('Office',SETTING_REFUSED.format(model=cfg.get('model') or '?',reasoning=cfg.get('reasoning') or '?',error=str(exc)[:300]),'stuck',run_id=run['id'])
        run.update(status='stopped',error=SETTING_HELD,finished=now(),setting_held=True)
        t=next((x for x in self.tasks if x['id']==run.get('task_id')),None)
        if t and t['version']==run.get('task_version',t['version']):
            if run['kind'] in ('task','peer_review') and t['state']=='ongoing': t.update(state='todo',modified=now())
            elif run['kind']=='review' and (t.get('review') or {}).get('status')=='running': t['review']={'status':'pending'}
        if run['kind']=='audit' and 'audit_previous_signature' in run: self.project['delivery_audit_signature']=run['audit_previous_signature']
        if run.get('dm'): next(d for d in self.dms if d['id']==run['dm'])['status']='delivered'
        self._save()

    def pause_project(self,floor_pause=None):
        """Pause this room: work under way finishes, nothing new starts (no dispatch, recovery, audit or meeting) until the
        customer resumes. The team takes time off in the room."""
        with self.lock:
            if not self.project: raise ValueError('Open a project first.')
            if self.closed(): raise ValueError('This room is closed. Reopen it to continue the work.')
            previous=self.project.pop('floor_pause_token',None)
            if floor_pause:self.project['floor_pause_token']=floor_pause
            if self.paused():
                if previous!=floor_pause:self._save()
                return self.project_state()
            self.project['paused_at']=now(); self.project.setdefault('pause_log',[]).append({'from':self.project['paused_at']})
            self.event('You','Room paused. Each run saves its state before the next LLM call; no new inference starts until you resume.','info'); self._save()
            return self.project_state()

    def resume_project(self):
        with self.lock:
            if not self.project: raise ValueError('Open a project first.')
            self.project.pop('floor_pause_token',None)
            if not self.paused(): return self.project_state()
            self._end_excluded_span(self.project.pop('paused_at',None))
            self.event('You','Room resumed. The team picks the work up where it stopped.','info'); self._save()
            return self.project_state()

    def project_state(self):
        return dict(id=self.project['id'],title=self.project['title'],closed=self.closed(),archived=self.closed(),closed_at=self.project.get('closed_at'),paused=self.paused(),paused_at=self.project.get('paused_at'),**self.office_layout.snapshot()['rooms'].get(self.project['id'],{}))

    # ---- Usage statistics (0300) ---------------------------------------------------------------
    def _end_excluded_span(self,paused_at):
        """Close the open pause span of project['pause_log'] (one paused before 0300 is logged from its `paused_at`)."""
        log=self.project.setdefault('pause_log',[])
        span=next((p for p in reversed(log) if not p.get('to')),None)
        if span is None and paused_at: span={'from':paused_at}; log.append(span)
        if span is not None: span['to']=now()

    def _count_usage(self,name,usage,run=None):
        """One model turn of `name`: into run['usage'] for a run's own turn, and into the room's running totals
        (project['usage'], the room and each teammate). Called under the lock as the turn's usage arrives."""
        if not self.project: return
        totals=self.project.get('usage')
        if not isinstance(totals,dict): totals=self.project['usage']=rebuild_usage(self.runs)
        add_turn(totals,name,usage,run)

    def _stamp_solved(self):
        """`solved_by` and `solved_at` on a task when it is done: its owner then. A task taken out of Done loses them."""
        for t in self.tasks:
            if t.get('state')=='done':
                if not t.get('solved_by'): t.update(solved_by=t.get('owner'),solved_at=now())
            elif 'solved_by' in t: t.pop('solved_by',None); t.pop('solved_at',None)

    def _migrate_usage(self):
        """A room saved before 0300: its token totals rebuilt once from its runs (usage_stats.rebuild_usage: an older run
        kept only its last turn's usage, so the totals are a lower bound, marked approximate), the creator of each task
        inferred (`created_by_inferred`), done tasks marked solved by their owner when they were last modified, and an
        open pause logged from its `paused_at`."""
        if not isinstance(self.project.get('usage'),dict): self.project['usage']=rebuild_usage(self.runs)
        for tid,name in infer_creators(self.tasks,self.runs).items():
            t=next(x for x in self.tasks if x['id']==tid); t.update(created_by=name,created_by_inferred=True)
        for t in self.tasks:
            if t.get('state')=='done' and not t.get('solved_by'): t.update(solved_by=t.get('owner'),solved_at=t.get('modified') or t.get('created'))
        log=self.project.setdefault('pause_log',[])
        if self.project.get('paused_at') and not any(not p.get('to') for p in log): log.append({'from':self.project['paused_at']})

    def usage_state(self):
        """The room's usage for the state: elapsed_seconds, and usage (tokens, tasks and each teammate's share)."""
        return elapsed_seconds(self.project),room_usage(self.project,self.tasks,self.runs,list(self.agents))

    def _start_dm_answer(self,a,dm):
        """Answer one recorded question; the sender need not stop their own work."""
        if self.held(): return
        dm['status']='reading'
        topic=next((t for t in self.tasks if t['id']==dm.get('task_id')),None)
        about=f' about #{topic["id"]} “{topic["title"]}”' if topic else ''
        self._start(a,f'DM from {dm["sender"]}{about}: {dm["text"]}\n\n{DM_PROMPT}','dm',extra={'dm':dm['id']})

    def tick(self,dt=0.1):
        if self.closed(): return   # a closed room does nothing: no recovery, no audit, no walking
        with self.lock:
            reconcile_attempts(self.tasks, self.runs)
            self.refresh_review_sources()
            self._stamp_review_requests()
            # A design question left open by a room saved before the customer's ruling holds the room; it is withdrawn before the hold is read, or it would hold for ever.
            if self.project and self.delegate_on() and (self.project.get('delegate_runs') or {}).get('design_question'): self._carry_open_design_question()
            if not self.held():
                self.resume_parked_runs()
                self.recover_verification()
                self.recover_reviews()
                self.recover_orchestration()
                self.rescue_stranded()
                self._clear_waits()
                self._delegate_tick()
                self._round_tick()
                self.audit_board()
                self.keep_delivering()
            clock=datetime.now(timezone.utc)
            for a in self.agents.values():
                if a.get('consulting') and datetime.fromisoformat(a['consulting']['until'])<=clock: a['consulting']=None   # back from the wall
            for a in self.agents.values():
                if a.get('pause_remaining',0)>0:
                    a['pause_remaining']-=dt;continue
                if not a['target']: continue
                dx=a['target'][0]-a['x']; dz=a['target'][1]-a['z']; dist=math.hypot(dx,dz)
                if dist>dt*3:
                    a['x']+=dx/dist*dt*3; a['z']+=dz/dist*dt*3; a['heading']=math.atan2(dx,dz)
                    continue
                a['x'],a['z']=a['target']; a['target']=None
                if a.get('waypoints'):
                    a['target']=a['waypoints'].pop(0); continue
                after=a['after']; a.update(after=None,state='idle')
                if after and after['kind'] in ('board','note') and not after.get('paused'):
                    if after['kind']=='board':
                        t=self.task(after['task_id'])
                        if t['state']!='ongoing' or t['version']!=after['version']:
                            self._walk(a,a['home']); continue
                    after['paused']=True
                    note=after.get('text') if after['kind']=='note' else f'Moving “{t["title"]}” to Review for testing.'
                    a.update(bubble=str(note),bubble_until=time.monotonic()+10,target=[a['x'],a['z']],after=after,pause_remaining=1.8,state='updating board');continue
                if after and after['kind']=='dm' and self.held():   # the conversation waits for the resume or the customer's answer
                    dm=next(d for d in self.dms if d['id']==after['dm']);dm['status']='queued'
                    if self.agents[dm['sender']].get('visit')==dm['id']: self.agents[dm['sender']]['visit']=None
                    self._walk(a,a['home']); continue
                if after and after['kind']=='dm':
                    dm=next(d for d in self.dms if d['id']==after['dm'])
                    self.say(self.agents[dm['sender']],dm['text'])
                    self._start_dm_answer(a,dm)
                elif after and after['kind']=='board':
                    t=self.task(after['task_id'])
                    if t['state']=='ongoing' and t['version']==after['version'] and not recovery_exhausted(t):
                        t.update(state='review',modified=now(),review={'status':'pending'})
                        self.event(a['name'],f'#{t["id"]} moved to Review.','task'); self._save()
                        self._walk(a,(7.7,-5.9),{'kind':'bell','task_id':t['id']})
                    else: self._walk(a,a['home'])
                elif after and after['kind']=='bell':
                    self.bell+=1; self.event(a['name'],f'#{after["task_id"]} is ready for your review.','bell'); self._save()
                    self._walk(a,a['home'])
                elif after and after['kind']=='note':
                    if not any(n.get('agent')==a['name'] and n.get('text')==after['text'] for n in self.notes[-30:]):   # written by the tool already: the walk only shows it
                        self.notes.append({'agent':a['name'],'text':after['text'],'time':now()})
                        self.event(a['name'],'Posted a team note.','note')
                    self._save(); self._walk(a,a['home'])
            if self.paused() or self.draining(): return
            self._deliver_answers()   # a customer answer recorded while Theo was busy reaches him now
            self._deliver_chats()     # a customer message queued while its teammate was busy starts now
            if self.waiting_for_customer(): return   # the team waits for the customer's answer
            self._round_housekeeping()
            self._initialization_tick()
            self._deliver_consultations()   # a question asked while its teammate was busy is answered now (0330)
            # Written revision feedback already defines the next work. A meeting
            # is available on request, not a mandatory prerequisite to every fix.
            for t in self.tasks:
                revisions=t.get('revisions') or []
                if t['state']=='todo' and revisions and revisions[-1]['status']=='queued':
                    self.revision_stage(t,'queued_implementation',t['owner'],'Written review feedback is available; implementation can proceed.')
            reserved={m[k] for m in self.meetings for k in ('a','b')}
            for m in list(self.meetings):
                # Inline consultations own their movement and response; the
                # ordinary meeting state machine must never dispatch them.
                if m.get('kind')=='consultation': continue
                a,b=self.agents[m['a']],self.agents[m['b']]
                talk=m.get('kind')=='talk'   # a meeting about a task (0170): it may be about work in any open state
                if talk and m['status']=='waiting' and self.task(m['task_id'])['state'] in ('done','cancelled'):
                    self.meetings.remove(m); self.event('Office',f'The meeting of {m["a"]} and {m["b"]} about #{m["task_id"]} is dropped: the task is {self.task(m["task_id"])["state"]}.','meeting',task_id=m['task_id']); continue
                if m.get('task_id') and not talk and (self.task(m['task_id'])['version']!=m['version'] or self.task(m['task_id'])['state']!=('review' if m.get('kind')=='verification_recovery' else 'todo')):
                    if m.get('kind')=='verification_recovery' and self.task(m['task_id']).get('verification_recovery',{}).get('status')=='meeting':
                        self.task(m['task_id']).get('verification_recovery',{}).update(status='failed',retryable=True,error='Recovery discussion superseded by a task transition.')
                    # Obsolete meetings release their reservation immediately; an
                    # unrelated manager review must not keep a cancelled task alive.
                    for participant in (a,b):
                        if not participant['busy']:self._walk(participant,participant['home'])
                    self.meetings.remove(m)
                    continue
                if m['status']=='waiting' and not any(other is not m and other['status'] in ('arriving','first','second_ready','second','finished','consulting') for other in self.meetings) and not any(x['busy'] or x['target'] for x in (a,b)):
                    self._walk(a,(-1.6,.3)); self._walk(b,(1.6,.3)); m['status']='arriving'
                elif m['status']=='arriving' and not any(x['target'] for x in (a,b)):
                    if talk:
                        t=self.task(m['task_id'])
                        m['status']='first'; self._start(a,f'MEETING with {b["name"]} about #{t["id"]} “{t["title"]}” ({t["state"]}, owner {t["owner"]}): {m["topic"]}. '
                                                         f'Give your contribution in under 100 words; {b["name"]} closes the meeting with its outcome.','meeting',extra={'meeting':m})
                    else: m['status']='first'; self._start(a,f'MEETING with {b["name"]}: {m["topic"]}. Give your contribution.', 'meeting',task_id=m.get('task_id'),extra={'meeting':m})
                elif m['status']=='second_ready' and not a['busy'] and not b['busy']:
                    if talk:
                        t=self.task(m['task_id'])
                        m['status']='second'; self._start(b,f'MEETING with {a["name"]} about #{t["id"]} “{t["title"]}”. Topic: {m["topic"]}. They said: {m["first"]}. '
                                                         'Respond in under 100 words, then close the meeting with its outcome, each on its own line: "DECISION: <what you agree>", '
                                                         'and for each proposed action "ACTION: <teammate>: <what they should do>". Theo reconciles proposals on the dashboard; these lines do not create tasks or change permissions. '
                                                         'A meeting with neither is recorded as having no outcome.','meeting',extra={'meeting':m})
                    else: m['status']='second'; self._start(b,f'MEETING with {a["name"]}. Topic: {m["topic"]}. They said: {m["first"]}. Respond.', 'meeting',task_id=m.get('task_id'),extra={'meeting':m})
                elif m['status']=='finished' and not any(x['busy'] for x in (a,b)):
                    if talk and not m.get('outcome'):
                        stop=next((r.get('error') for r in reversed(list(self.runs.values())) if r.get('meeting') is m and r['status'] in ('failed','stopped')),None)
                        self._talk_outcome(m,stopped=stop or 'a contribution is missing')
                    self._walk(a,a['home']); self._walk(b,b['home']); self.meetings.remove(m)
            for a in self.agents.values():
                if a['busy'] or a['target'] or a.get('visit') or a['name'] in reserved: continue
                if a['pending_notes']:
                    self._walk(a,(0,-5.7),{'kind':'note','text':a['pending_notes'].pop(0)}); continue
                job=self._architecture_job(a['name'])
                if job:
                    # The agreement round is short and bounded: it goes before other new work.
                    if job[0]=='review': self._start_architecture_review(a,job[1])
                    else: self._start_architecture_revision(a,job[1])
                    continue
                if a['name']=='Riley' and not self.agent_held('Riley'):
                    pending=self.next_review()
                    if pending and pending.get('build_check'):
                        pending['review']['status']='running'
                        self.restore_criteria()   # a check not reported yet is made against the customer's lines as they are now
                        if (pending.get('check_inputs') or {}).get('criteria')!=self.check_criteria(): pending['check_inputs']=self.check_inputs(pending)
                        self.plan_check_parts(pending)   # also a check opened before its room checked in parts
                        self._start(a,self.check_request(pending),'review',pending['id']); continue
                    if pending:
                        self._design_from_application(pending,'review')
                        pending['review']['status']='running'
                        retry=pending.get('review_recovery') or {}
                        retry=(' QA RETRY: your previous review of this task stopped before a verdict ('+str(retry.get('error',''))[:300]+').'
                               +(' The last check-in direction was: “'+retry['directions'][-1]+'”.' if retry.get('directions') else '')
                               +' Reach finish_review in this run: look at and test what the acceptance criteria need, once each, then give the verdict.') if retry.get('status')=='requeued' and retry.get('task_version')==pending['version'] else ''
                        self.sync_final_criteria()
                        debt=self.verification_debt() if pending.get('delivery_scope')=='final' else []
                        debt=(' VERIFICATION DEBT: the increments passed with these items unverified. Verify each now, or name it under limits when no tool here can observe it: '+' | '.join(debt)) if debt else ''
                        first=(self.project.get('delivery_plan') or {}).get('first_criteria') or []
                        if pending.get('delivery_scope')=='final' and first and set(first)!=set(pending.get('acceptance_criteria') or []):
                            debt+=' THE CRITERIA FIRST RECORDED FOR THIS PRODUCT were: '+' | '.join(str(c)[:160] for c in first[:20])+'. Where the criteria you are given drop or weaken one of them, say so in your summary: the customer reads it.'
                        if pending.get('delivery_scope')=='final': debt+=self.final_review_note(pending)
                        delivered=pending.get('orchestration_recovery') or {}
                        delivered=(' The owner’s run stopped before it finished ('+TECHNICAL_CAUSE.get(delivered.get('failure_kind'),'a technical stop')+'), so the published result comes to QA as it stands. '
                                   'Test exactly what is on disk against the acceptance criteria; report unfinished or broken behaviour as defects. '
                                   'If the task has a current_revision, check each change it requests: a requested change that is missing is a defect.') if delivered.get('status')=='delivered' and delivered.get('task_version')==pending['version'] else ''
                        scope=(' This is the final solution: test the complete product, as the customer will use it, against every acceptance criterion.' if pending.get('delivery_scope')=='final' else
                               ' This is an increment of the product: judge it against its own acceptance criteria. A problem outside them (another feature, an edge case no criterion names) does not fail it: '
                               'list it in coverage_gaps starting with "FOLLOW-UP:" and Theo schedules it.') if pending.get('deliverable_type','application')=='application' else ''
                        self._start(a,'REVIEW task '+json.dumps(task_packet(pending,brief=True))+'.'+scope+' Treat progress.verification_pending as required checks, not evidence or a replacement for the full task acceptance criteria. Read actual files and validate syntax. For deliverable_type=document, read and assess the actual document; Markdown/text requires only file inspection, no HTML preview or browser test. If it has an HTML preview, verify its content with browser_test. No gameplay or interaction is required for documents. For deliverable_type=design (visual assets, art direction, specimen sheets), look at every delivered visual with render_file and judge the picture; if it has an HTML presentation, open it once with browser_test (no interaction is needed: a design is looked at, not played). For published programs inspect the environment contract and use run_program with output/exit assertions on the actual entry; separate infrastructure startup failures from product failures. For web applications use browser_test with interactions and assertions. Cite files read in source_evidence when source directly demonstrates a defect. Then call finish_review. pass: what you exercised works; on an increment (delivery_scope=task) list what you did not verify in coverage_gaps, it is verified with the final solution. changes_requested: only failures you reproduced. blocked: only when the deliverable could not be exercised at all. Behavior no tool here can observe (how it sounds or feels, a real device) goes in limits, which the customer is shown; it never blocks. Missing test evidence is a QA gap, not a software defect. Customer-facing communication must discuss outcomes and preferences, never ask the customer to fix test tools. Never report untested behavior as verified. Content-policy refusals, missing or broken embedded visuals, failed resource requests and renderer errors are failures to resolve, not coverage gaps that can accompany a pass. A standalone asset render never substitutes for its broken embedded presentation. For documentation explain why runtime tests do not apply. Report limits.'+delivered+retry+debt,'review',pending['id'])
                        continue
                dm=next((d for d in self.dms if d['recipient']==a['name'] and d['status']=='queued' and not d.get('reply_to')),None)   # a reply is never a new conversation
                if dm:
                    sender=self.agents[dm['sender']]
                    if sender['busy'] or sender['target'] or sender.get('visit') or sender['name'] in reserved:
                        self._start_dm_answer(a,dm);continue
                    dm['status']='visiting';sender['visit']=dm['id']
                    self._walk(a,(sender['x']+1.1,sender['z']),{'kind':'dm','dm':dm['id']});continue
                t=next(iter(self.task_for_me(a)),None)
                if t:
                    t.update(state='ongoing',modified=now())
                    for d in t['dependencies']:   # started on a delivery whose verdict is still to come (0340)
                        dep=self.task(d)
                        if dep['state']!='done' and self.delivered_under_qa(dep): t.setdefault('started_on_delivery',{})[str(d)]=dict(version=dep['version'],time=now())
                    if (t.get('architecture_round') or {}).get('status')=='revising' and not t.get('peer_review'):
                        self._start_architecture_revision(a,t); continue   # the round's one revision, resumed after a stop
                    recovery=t.get('orchestration_recovery') or {}
                    restart=t.pop('restart_note','')
                    handoff=(' '+restart if restart else '')+(' This is a new run after an earlier failure. The previous run and full trace remain saved; inspect existing project files and the manager decision before continuing. Preserve completed work and do not repeat successful writes without checking the current files.' if recovery.get('decision')=='retry' else '')
                    if t.get('base') and self.content_planned():
                        earlier=sum(1 for r in self.runs.values() if r.get('task_id')==t['id'] and r.get('kind')=='task' and r.get('status') in ('completed','failed','cancelled'))
                        if earlier: handoff+=' '+content_plan.BASE_SITTING.format(n=earlier)   # a base is one sitting; the rest is the team's, in parallel
                    if t.get('item'):
                        self._start(a,self.item_request(t)+handoff,'task',t['id']); continue
                    if (t.get('base') and self.content_planned()) or (not t.get('peer_review') and (t['id'] in ((self._initialization() or {}).get('design_task_id'),(self._initialization() or {}).get('architecture_task_id')) or t.get('deliverable_type')=='design')):   # every design task is drawn for what the customer wants
                        # The customer's reference pictures are theirs and reach who draws or builds; what their delegate recorded reaches the team through the manager's briefs.
                        wants=customer_delegate.pictures(self.project.get('attachments')) if self.intent() else ''
                        if wants: handoff+='\n\n'+wants
                        if self.intent() and t['id']==(self._initialization() or {}).get('design_task_id') and not t.get('peer_review'): handoff+='\n\n'+customer_delegate.DESIGN_BAR   # what is ordinary in the design is ordinary in the product
                    self._start(a,('PEER REVIEW: inspect actual artifacts and provide substantiated findings with file references, severity and testing limits. Do not change implementation. ' if t.get('peer_review') else 'TASK: ')+json.dumps(task_packet(t,brief=True))+('. Return review findings; do not implement changes.' if t.get('peer_review') else '. Produce the deliverable now. '+delivery_rule(t.get('deliverable_type')))+handoff,'peer_review' if t.get('peer_review') else 'task',t['id'])

    def build_context(self, member, *, task_id=None, run_kind='task', target_tokens=50000, max_tokens=100000, exclude_run_id=None, own_run_id=None, own_from=0):
        """Rehydrate this room only, using the same projection for work and advice.  names the run the context is
        built for on each of its model calls: what it recorded from trace index  on stays in its conversation."""
        with self.lock:
            return build_context(dict(project=self.project,tasks=self.tasks,agents=self.team(),
                                      runs={rid:r for rid,r in self.runs.items() if rid!=exclude_run_id},workspace=self.workspace),
                                 member,task_id=task_id,run_kind=run_kind,target_tokens=target_tokens,max_tokens=max_tokens,own_run_id=own_run_id,own_from=own_from)

    def task_for_me(self, member):
        """Pure board query. Empty means idle; it never starts an inference."""
        with self.lock:
            if not self.project or self.closed() or self.held(): return []
            name=member if isinstance(member,str) else member['name']
            agent=self.agents.get(name,{})
            if agent.get('busy') or any(r.get('agent')==name and r.get('status') in ('queued','running','parked') for r in self.runs.values()): return []
            if name in self.agents and self.agent_held(name): return []   # the provider refuses this teammate's model setting
            # The whole build is being checked: every working file is what is measured, so a run that writes now gets the check thrown
            # away (a redraw resumed beside a check of the base). Work waits until the check is recorded; no check opens while work runs.
            if self.content_planned() and self.build_check_task(): return []
            graph=build_graph(self.tasks,(self.project.get('delivery_plan') or {}).get('integration_task_id'),self.dependency_ready,self._dependencies_ready)
            ready={n['id'] for n in graph['nodes'] if n['ready']}
            holding=((self.project.get('content_plan') or {}).get('base_hold') or {}).get('state') in ('fixing','replay')   # the central journey of the base is stopped
            return sorted((t for t in self.tasks if t['owner']==name and t['id'] in ready and not self.automatic_restart_held(t) and not self.blocked_twice(t) and attempts_settled(t['id'],self.tasks,self.runs)
                           and not (holding and (t.get('item') or {}).get('held'))),
                          key=lambda t:(t['id'] not in graph['milestone_ancestors'],t['id']))

    def _stamp_review_requests(self):
        """When each pending review was requested (0340): `review_requested_at` is set when a task's review becomes pending
        and kept while it is pending or running (a review queued again after a stop keeps its place); it is cleared when the
        review ends or the task leaves Review. Caller holds the lock."""
        for t in self.tasks:
            status=(t.get('review') or {}).get('status') if t['state']=='review' else None
            if status in ('pending','running'):
                if not t.get('review_requested_at'): t['review_requested_at']=now()
            elif t.get('review_requested_at'): t.pop('review_requested_at')

    def next_review(self):
        """The pending review Riley takes next (0340): a customer's correction first, then the one waiting longest
        (collaboration_policy.review_order), not the lowest id."""
        writing=any(r.get('status') in ('queued','running') and r.get('kind')=='task' for r in self.runs.values())   # a check of the whole build starts on a tree nobody writes to
        # A redrawn design is looked at by the customer's delegate first: two of three redraws were rejected by her while Riley reviewed
        # their details for an hour. Riley reviews the one she finds on course (the wait is bounded: design_gate).
        with_her=(self.project.get('delegate_runs') or {}).get('design_task_id') if self.project and self.intent() and self.delegate_waiting('design') else None
        return min((t for t in self.tasks if t['state']=='review' and not recovery_exhausted(t) and attempts_settled(t['id'],self.tasks,self.runs) and (t.get('review') or {}).get('status')=='pending'
                    and not (writing and t.get('build_check')) and t['id']!=with_her),key=review_order,default=None)

    def snapshot(self):
        """The state the page polls (0350, light_state.py): runs without traces, teammates without histories, the newest
        events. Built from shallow copies of the live records, never a deep copy of the room: the caller serializes it
        while it holds the office lock (server.py), and a light record is a new dict, so changing one changes nothing live."""
        with self.lock:
            self.refresh_review_sources()
            if self.project and celebration_over(self.project): self.project.pop('celebration',None)
            runs=list(self.runs.values())
            said=last_said(self.events,self.agents)
            given=checkins_given(runs,self._view_cache.setdefault('checkins',{}))
            agents=[]
            for live in self.agents.values():
                a=light_agent(live,said.get(live['name']),given.get(live['name'],[]))
                active=next((r for r in reversed(runs) if r['agent']==a['name'] and r['status'] in ('queued','running')),None)
                meeting=next((m for m in self.meetings if a['name'] in (m['a'],m['b']) and m['status'] in ('first','second_ready','second','finished','consulting')),None)
                parked=next((r for r in reversed(runs) if r['agent']==a['name'] and r['status']=='parked'),None)
                a['activity']=('Budget held · state saved' if self.spend_held() and not self.paused() else 'Paused · state saved') if parked else active.get('activity','Thinking') if active else ('Meeting' if meeting else ('Updating board' if a.get('pause_remaining',0)>0 else 'Discussing at desk' if a.get('visit') else 'Walking' if a['target'] else 'Available'))
                a['run_kind']=active['kind'] if active else ('meeting' if meeting else None)
                dm=next((d for d in self.dms if d.get('status')=='reading' and a['name'] in (d['sender'],d['recipient'])),None)
                a['partner']=(meeting['b'] if meeting['a']==a['name'] else meeting['a']) if meeting else ((dm['recipient'] if dm['sender']==a['name'] else dm['sender']) if dm else None)
                if time.monotonic()>a['bubble_until']: a['bubble']=''
                if a.get('consulting') and datetime.fromisoformat(a['consulting']['until'])<=datetime.now(timezone.utc): a['consulting']=None
                agents.append(a)
            kept=result_runs(runs)
            light_runs=[light_run(r,r.get('id') in kept) for r in runs]
            project=self.project
            if project:
                elapsed,usage=self.usage_state(); project=dict(project,elapsed_seconds=elapsed,usage=usage,spending_budget=self.spending_snapshot())
                project.pop('recovered_internal_builds',None)
                if project.get('customer_questions'):
                    project['customer_questions']=[dict(q,assignment_actions=dict(self.EFFORT_ACTIONS))
                        if self.is_effort_choice(q) and not q.get('answer') else q for q in project['customer_questions']]
                for a in agents: a['usage']=usage['agents'].get(a['name'])
            projects=self.projects();layout=self.office_layout.ensure(projects)
            for p in projects:p.update(layout['rooms'].get(p['id'],{}))
            for floor in layout['floors']:
                members=[p for p in projects if p.get('floor_id')==floor['id'] and not p.get('closed')]
                floor['stats']=dict(rooms=len(members),active=sum(not p.get('paused') for p in members),paused=sum(bool(p.get('paused')) for p in members),
                    working=sum(len(p.get('working',[])) for p in members),attention=sum(p.get('attention',0) for p in members),
                    solved=sum(p.get('usage',{}).get('tasks_solved',0) for p in members),
                    open=sum(p.get('usage',{}).get('tasks_open',0) for p in members),
                    input_tokens=sum(p.get('usage',{}).get('input_tokens',0) for p in members),output_tokens=sum(p.get('usage',{}).get('output_tokens',0) for p in members))
                periods = [activity_periods(records.get('tasks', []), records.get('runs', {})) for p in members
                           if (records := self._room_records(self.root / p['id'] / '.office.json'))]
                for period in ('today', 'week'):
                    floor['stats'][period] = {key: sum(item[period][key] for item in periods) for key in ('solved', 'runs')}
                floor['can_resume']=bool(self.office_layout.data.get('floor_pauses',{}).get(floor['id']))
            if project:project=dict(project,**layout['rooms'].get(project['id'],{}))
            return dict(project=project,projects=projects,office=layout,agents=agents,tasks=[dict(light_task(t),integration_candidate=t['id']==(self.project.get('delivery_plan') or {}).get('integration_task_id'),customer_status=self.customer_status(t),**({'issue':customer_issue(t)} if has_issue(t) else {})) for t in self.tasks],dms=list(self.dms),
                        attention=customer_attention(self.tasks,self.project.get('customer_questions',[]) if self.project else [],self.customer_status),
                        events=[light_event(e) for e in self.events[-STATE_EVENTS:]],events_total=len(self.events),runs=light_runs,config=self.public_config(),columns=list(COLUMNS),
                        meetings=[{k:m[k] for k in ('a','b','topic','status','task_id','kind') if k in m} for m in self.meetings],tool_meta=copy.deepcopy(TOOL_META),write_tools=sorted(WRITE_TOOLS),tool_access={n:tool_access(n,TOOL_META) for n in self.agents},run_labels=RUN_LABELS,notes=list(self.notes),bell=self.bell,preview_sites=self.preview_site_map(),power=self.power_status(),dashboard=self.delivery_dashboard(),
                        architecture=copy.deepcopy(self.architecture_state()),designs=copy.deepcopy(self.design_state()))

    def office_history(self):
        with self.lock:
            if not self.project:raise ValueError('Choose a room.')
            pid=self.project['id']
            lessons=copy.deepcopy(self.office_layout.data['lessons'].get(pid,[]))
            for rel in ('docs/lessons.md','LESSONS.md','docs/retrospective.md'):
                path=self.path(rel)
                if path.is_file():
                    with path.open() as stream:text=stream.read(20001)
                    lessons.append(dict(source=rel,text=text[:20000],at='',truncated=len(text)>20000))
            timeline=[{k:e.get(k) for k in ('id','time','agent','kind','text','task_id') if k in e} for e in self.events[-100:]]
            questions=[{k:q.get(k) for k in ('question','answer','answered','created')} for q in self.project.get('customer_questions',[]) if q.get('answer')]
            setbacks=[dict(task_id=t['id'],title=t['title'],error=t.get('error'),modified=t.get('modified')) for t in self.tasks if t.get('error')]
            return dict(project_id=pid,title=self.project['title'],lessons=lessons,timeline=timeline,timeline_before=max(0,len(self.events)-100),decisions=questions,setbacks=setbacks,
                        totals=dict(events=len(self.events),tasks=len(self.tasks),runs=len(self.runs)))

    def run_record(self,run_id,after=0):
        """One run with everything the state leaves out (0350, `/api/run`): its trace and the records its views show. With
        `after`, only the trace entries from that index on (`trace_after` says so): a trace only grows, so a view that
        holds the first entries asks for the rest; an `after` beyond the trace returns it whole."""
        with self.lock:
            run=self.runs.get(str(run_id))
            if run is None: raise KeyError('Run not found in this room.')
            record={k:v for k,v in run.items() if k!='meeting'};trace=run.get('trace') or []
            record['trace_length']=len(trace)
            if 0<int(after)<=len(trace): record.update(trace=trace[int(after):],trace_after=int(after))
            return record

    def history_page(self,name,after=0):
        """A teammate's history from index `after` on (0350, `/api/history`): {agent, total, after, entries}."""
        with self.lock:
            if name not in self.agents: raise KeyError('Teammate not found in this room.')
            return dict(agent=name,**history_page(self.agents[name]['history'],after))

    def events_page(self,before=None,limit=None,kinds=None):
        """Events older than index `before` (0350, `/api/events`), as light_state.events_page."""
        with self.lock:
            return events_page(self.events,before,**({'limit':limit} if limit is not None else {}),kinds=kinds)


class OfficeRooms:
    """Own stable project offices; selection only changes the viewed room."""
    def __init__(self,root=None,llm=None):
        self.base=Office(root,llm=llm);self.root=self.base.root;self.lock=self.base.lock
        self.rooms=self.base.loaded_rooms   # every room shares it: the room list summarises loaded rooms from memory (0350)
        if self.base.project: self.rooms[self.base.project['id']]=self.base
        self.selected=self.base.project['id'] if self.base.project else None
        self.load_open_rooms()

    def load_open_rooms(self):
        """Every open room works from the start: a team never waits for the customer to look at its room before
        it ticks (a closed room stays on disk until it is reopened or viewed)."""
        for folder in sorted(self.root.iterdir()) if self.root.is_dir() else []:
            saved=folder/'.office.json'
            if folder.name in self.rooms or not saved.is_file() or not re.fullmatch(r'[a-z0-9-]+',folder.name): continue
            try:
                if json.loads(saved.read_text()).get('project',{}).get('closed_at'): continue
                self.room(folder.name)
            except Exception as exc:
                self.base.event('Office',f'Room {folder.name} could not be loaded: {exc}','error')

    def room(self,pid=None):
        with self.lock:
            pid=pid or self.selected
            if not pid: return self.base
            if not re.fullmatch(r'[a-z0-9-]+',str(pid)): raise ValueError('Invalid project id.')
            if pid not in self.rooms:
                if not (self.root/pid/'.office.json').is_file(): raise ValueError('Project not found.')
                room=Office(self.root,llm=self.base.injected_llm,shared=self.base)
                room.open_project(pid,select=False);self.rooms[pid]=room
            return self.rooms[pid]

    def select(self,pid):
        with self.lock:
            room=self.room(pid);self.selected=pid
            atomic_json(self.root/'.active.json',{'id':pid})
            return room.project

    def create(self,title,brief='',defer_kickoff=True,initial_attachment_names=None,model_config=None,floor_id=None,room_slot=None,program_network_enabled=False,level=None,path=None,kind=None,rounds=None):
        with self.lock:
            room=Office(self.root,llm=self.base.injected_llm,shared=self.base)
            project=room.new_project(title,brief,defer_kickoff,initial_attachment_names,model_config,floor_id,room_slot,program_network_enabled,level,path,kind,rounds)
            self.rooms[project['id']]=room;self.selected=project['id']
            return project

    def snapshot(self,pid=None):
        with self.lock:
            room=self.room(pid);state=room.snapshot()
            state['room_scenes']=[dict(id=r.project['id'],title=r.project['title'],theme=r.project.get('theme','atelier'),power=r.power_status(),paused=r.paused(),agents=[{k:copy.deepcopy(a.get(k)) for k in ('name','role','color','x','z','heading','state','busy','target','home','station')} for a in r.agents.values()]) for r in self.rooms.values() if not r.closed()]
            for floor in state['office']['floors']:
                ids={pid for pid,address in state['office']['rooms'].items() if address['floor_id']==floor['id']}
                floor['stats']['outages']=sum(bool(s.get('power',{}).get('dark')) for s in state['room_scenes'] if s['id'] in ids)
            return state

    def floor_control(self,floor_id,action):
        """Pause a floor, resume only its previously active rooms, or explicitly activate all."""
        if action not in ('pause','resume','activate'): raise ValueError('Choose pause, resume, or activate.')
        with self.lock:
            layout=self.base.office_layout
            projects=self.base.projects();addresses=layout.ensure(projects)
            open_ids={p['id'] for p in projects if not p.get('closed')}
            if not any(f['id']==floor_id for f in addresses['floors']):raise ValueError('Floor not found.')
            rooms=[self.room(pid) for pid,r in addresses['rooms'].items() if r['floor_id']==floor_id and pid in open_ids]
            rooms=[r for r in rooms if r.project and not r.closed()]
            saved=layout.data.setdefault('floor_pauses',{})
            token=saved.get(floor_id)
            changed=[]
            if action=='pause':
                if not token:token=uuid.uuid4().hex;saved[floor_id]=token
                # Save intent first; per-room tokens make repeated clicks and restarts idempotent.
                layout._save()
                for room in rooms:
                    if not room.paused():room.pause_project(floor_pause=token);changed.append(room.project['id'])
            else:
                for room in rooms:
                    if room.paused() and (action=='activate' or token and room.project.get('floor_pause_token')==token):
                        room.resume_project();changed.append(room.project['id'])
                saved.pop(floor_id,None);layout._save()
            return dict(floor_id=floor_id,action=action,changed=changed)

    def watch_power(self,every=30,stop=None):
        """Background: probe every loaded room's endpoints while they are unknown or down (see Office.power_watch_once)."""
        while not (stop and stop.wait(every)):
            for room in list(self.rooms.values()):
                if room.closed(): continue
                try: room.power_watch_once()
                except Exception as exc:
                    with self.lock: room.event('Office',f'Power probe failed: {exc}','error')
            if stop is None: time.sleep(every)

    def tick(self,dt=.1):
        with self.lock:
            for room in list(self.rooms.values()):
                try: room.tick(dt)
                except Exception as exc: room.event('Office',str(exc),'error')

    def _all_rooms(self):
        rooms=list(self.rooms.values())
        return rooms+([self.base] if self.base not in rooms else [])

    def begin_drain(self,seconds):
        """The office starts stopping (0340, server.py's SIGTERM or Ctrl-C): in every room, work under way finishes and
        nothing new starts (no dispatch, recovery, audit, meeting or message conversation; a customer message is queued and
        read after the restart). Said once in each open room."""
        with self.lock:
            if self.base.drain.get('since'): return
            self.base.drain.update(since=now(),seconds=seconds)
            for room in self._all_rooms():
                if not room.project or room.closed(): continue
                live=sum(r['status'] in ('queued','running') for r in room.runs.values())
                room.event('Office',f'The office is stopping: {live} run{"s" if live!=1 else ""} under way finish{"es" if live==1 else ""} (up to {seconds:g} s) and nothing new starts. '
                           'Messages you send now are read after the restart; whatever is still running then continues from its saved files.','info')
                room._save()

    def active_runs(self):
        """The runs queued or under way in any room, as (room id, run id) pairs."""
        with self.lock:
            return [(room.project['id'] if room.project else None,r['id']) for room in self._all_rooms() for r in room.runs.values() if r['status'] in ('queued','running')]

    def settled(self):
        """Nothing is under way any more: no run, and no teammate still walking a finished task to the board."""
        with self.lock:
            return not self.active_runs() and not any((a.get('after') or {}).get('kind')=='board' for room in self._all_rooms() for a in room.agents.values())

    def stop_now(self):
        """The end of the drain: every run still under way is recorded as cut by the stop and each room is saved. The next
        start marks those runs interrupted and their work continues by itself (0320, 0340). Returns the runs cut."""
        with self.lock:
            cut=[]
            for room in self._all_rooms():
                if not room.project: continue
                for r in room.runs.values():
                    if r['status'] not in ('queued','running'): continue
                    r.setdefault('trace',[]).append(dict(kind='drain_cut',time=now(),text='The office stopped before this run finished; it continues after the restart.'))
                    cut.append((room.project['id'],r['id']))
                room._save()
            return cut

    def shutdown(self):
        self.base.concierge.shutdown()
        with self.lock:
            rooms=list(self.rooms.values())
            if self.base not in rooms: rooms.append(self.base)
            for room in rooms:
                for run in room.runs.values(): run['cancel']=True
            self.base.pool.shutdown(wait=False,cancel_futures=True)
        self.base.preview_sites.shutdown()
        self.base.terminals.shutdown()
