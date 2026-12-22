"""State aggregation and question routing for the external Codex Pad."""
import json
import random
import re
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path

GREEN = (0, 255, 40)
RED = (255, 30, 20)
AMBER = (255, 145, 0)
BLUE = (30, 105, 255)
PURPLE = (170, 45, 255)
YELLOW = (255, 220, 0)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


def compact_title(value, limit=90):
    """Build a one-line session preview without attachment boilerplate or URLs."""
    text = str(value or '')
    request = re.search(r'(?im)^\s*(?:#+\s*)?(?:My request|הבקשה שלי):\s*', text)
    if request:
        text = text[request.end():]
    text = re.sub(r'\[([^\]]+)\]\(https?://[^\s)]+\)', r'\1', text)
    text = re.sub(r'https?://[^\s<>\]\)]+', '', text)
    text = re.sub(r'(?m)^\s*# Files mentioned by the user:.*$', '', text)
    text = ' '.join(text.split()).strip(' -:[]()')
    if len(text) <= limit:
        return text
    shortened = text[:limit].rstrip()
    if ' ' in shortened and len(shortened.rsplit(' ', 1)[0]) >= limit * .65:
        shortened = shortened.rsplit(' ', 1)[0]
    return shortened.rstrip(' ,:') + '…'


class CodexObserver:
    """Read the local Desktop catalog and read receipts without writing to Codex."""

    def __init__(self, root=None):
        self.root = Path(root or Path.home() / '.codex')

    def connect(self, name):
        return sqlite3.connect((self.root / name).resolve().as_uri() + '?mode=ro', uri=True, timeout=0.3)

    def snapshot(self):
        try:
            with closing(self.connect('sqlite/codex.db')) as desktop, closing(self.connect('state_5.sqlite')) as state, closing(self.connect('thread_history_1.sqlite')) as history:
                active = {r[0] for r in desktop.execute('SELECT DISTINCT thread_id FROM active_chat_turns')}
                unread = dict(state.execute('SELECT thread_id, first_unread_turn FROM thread_read_receipts WHERE first_unread_turn IS NOT NULL'))
                rows = []
                observed_questions = []
                for thread_id in active | set(unread):
                    thread = state.execute('SELECT title, cwd, archived, rollout_path FROM threads WHERE id = ?', (thread_id,)).fetchone()
                    if thread is None:
                        if thread_id in active:
                            rows.append({'id': thread_id, 'title': 'Codex session', 'project': '', 'state': 'working'})
                        continue
                    title, cwd, archived, rollout = thread
                    if archived:
                        continue
                    row = {'id': thread_id, 'title': compact_title(title), 'project': Path(cwd).name if cwd else ''}
                    if thread_id in active:
                        row['state'] = 'working'
                        observed_questions.extend(self.pending_questions(Path(rollout), row))
                    else:
                        turn = history.execute('SELECT status FROM thread_turns WHERE thread_id = ? AND turn_id = ?', (thread_id, unread[thread_id])).fetchone()
                        if not turn or turn[0] not in ('completed', 'failed', 'interrupted'):
                            continue
                        row['state'] = 'done' if turn[0] == 'completed' else 'error'
                    rows.append(row)
                return {'connected': True, 'threads': sorted(rows,key=lambda row:(row['state']!='working',row['title'])), 'observed_questions': observed_questions}
        except (OSError, sqlite3.Error) as error:
            return {'connected': False, 'threads': [], 'observed_questions': [], 'error': str(error)}

    @staticmethod
    def pending_questions(path, thread):
        # Match structured unanswered tool calls, never arbitrary text containing "approval".
        try:
            with path.open('rb') as file:
                file.seek(max(0, path.stat().st_size - 2_000_000))
                lines = file.read().splitlines()
        except OSError:
            return []
        calls = {}
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            payload = event.get('payload') or {}
            if not isinstance(payload, dict):
                continue
            kind = payload.get('type')
            if kind in ('task_started', 'task_complete', 'turn_aborted'):
                calls.clear()
            if kind in ('function_call', 'custom_tool_call'):
                name = str(payload.get('name', '')).split('.')[-1]
                if name not in ('request_user_input', 'request_user_input_async'):
                    continue
                try:
                    args = payload.get('arguments') or payload.get('input') or '{}'
                    args = json.loads(args) if isinstance(args, str) else args
                    questions = args.get('questions') or []
                    if questions and isinstance(questions, list):
                        calls[payload['call_id']] = questions
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue
            if kind in ('function_call_output', 'custom_tool_call_output'):
                calls.pop(payload.get('call_id'), None)
        return [dict(id=call_id, thread=thread['id'], title=thread['title'], project=thread['project'],
                     questions=questions, actionable=False) for call_id, questions in calls.items()]


class QuestionQueue:
    def __init__(self):
        self.lock = threading.Lock()
        self.pending = []
        self.requests = {}

    def expire(self):
        # Called under the lock. An interrupted or killed requesting process loses its lease.
        now = time.monotonic()
        for request_id, entry in list(self.requests.items()):
            if entry['expires'] <= now:
                self.requests.pop(request_id)
                if request_id in self.pending:
                    self.pending.remove(request_id)

    def enqueue(self, question):
        request_id = str(uuid.uuid4())
        item = dict(question, id=request_id, actionable=True)
        with self.lock:
            self.expire()
            self.requests[request_id] = {'question': item, 'expires': time.monotonic()+8, 'answer': None}
            self.pending.append(request_id)
        return request_id

    def poll(self, request_id):
        with self.lock:
            self.expire()
            entry = self.requests.get(request_id)
            if not entry:
                return {'status': 'expired'}
            if entry['answer'] is not None:
                self.requests.pop(request_id)
                return {'status': 'answered', 'answer': entry['answer']}
            entry['expires'] = time.monotonic()+8
            return {'status': 'waiting'}

    def cancel(self, request_id):
        with self.lock:
            self.requests.pop(request_id, None)
            if request_id in self.pending:
                self.pending.remove(request_id)

    def current(self):
        with self.lock:
            self.expire()
            return dict(self.requests[self.pending[0]]['question']) if self.pending else None

    def count(self):
        with self.lock:
            self.expire()
            return len(self.pending)

    def answer(self, request_id, choice_id, *, held_ms=0, confirmed=False, text=None):
        with self.lock:
            self.expire()
            if not self.pending or self.pending[0] != request_id:
                return False
            entry = self.requests[request_id]
            question = entry['question']
            if choice_id == 'text' and question.get('allow_text') and isinstance(text, str) and text.strip():
                answer = {'choice': 'text', 'text': text.strip()}
            else:
                choice = next((x for x in question['choices'] if x['id'] == choice_id), None)
                if not choice or (choice.get('persistent') and not (confirmed or held_ms >= 1500)):
                    return False
                answer = {'choice': choice_id}
            entry['answer'] = answer
            entry['expires'] = time.monotonic()+8
            self.pending.pop(0)
            return True


def mode_for(snapshot, question):
    if question or snapshot.get('observed_questions'):
        return 'question'
    states = {row['state'] for row in snapshot['threads']}
    if 'working' in states:
        return 'working'
    if 'error' in states:
        return 'error'
    if 'done' in states:
        return 'done'
    return 'idle' if snapshot['connected'] else 'offline'


def palette(mode, tick, question=None, rng=random):
    """Generate RAM-only animation frames. Brightness is separate from the firmware master cap."""
    if mode == 'idle':
        return [GREEN if i == tick % 3 else BLACK for i in range(3)], [205]*3
    if mode == 'working':
        return [tuple(rng.randrange(256) for _ in range(3)) for _ in range(3)], [rng.randint(35, 255) for _ in range(3)]
    if mode == 'question':
        choices = (question or {}).get('choices', [])
        if 1 <= len(choices) <= 3:
            return [tuple(c['color']) for c in choices] + [BLACK]*(3-len(choices)), [255]*3
        return [AMBER, BLUE, AMBER], [180]*3
    if mode in ('done', 'error'):
        return [GREEN if mode == 'done' else RED]*3, [220 if (tick % 4 < 2) else 35]*3
    return [WHITE]*3, [15]*3


def normal_choices(options):
    colors = (BLUE, PURPLE, YELLOW)
    semantic_colors = dict(approve=GREEN, deny=RED, persistent=AMBER)
    choices = []
    for index, option in enumerate(options):
        label = option if isinstance(option, str) else option['label']
        semantic = 'neutral' if isinstance(option, str) else option.get('semantic', 'neutral')
        choices.append({'id': str(index), 'label': label,
                        'color': semantic_colors.get(semantic, colors[index % 3]),
                        'persistent': semantic == 'persistent'})
    return choices


def approval_question(title, prompt, thread_id=None):
    return {'title': title, 'prompt': prompt, 'thread': thread_id, 'choices': [
        {'id': 'approve', 'label': 'Approve this request', 'color': GREEN},
        {'id': 'defer', 'label': 'Review in Codex', 'color': AMBER},
        {'id': 'deny', 'label': 'Deny this request', 'color': RED},
    ]}
