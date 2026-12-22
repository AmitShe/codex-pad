#!/usr/bin/env python3
"""Explicit question bridge for a trusted Codex hook or MCP tool."""
import concurrent.futures
import json
from pathlib import Path
import re
import sys
import threading
import time
import urllib.request

from model import approval_question, compact_title, normal_choices
from preferences import read_settings

TOKEN_FILE = Path.home() / 'Library/Application Support/CodexPad/token'
URL = 'http://127.0.0.1:8767'
QUESTION_TOOL = 'mcp__codex_pad__ask'
INSTALLED_BRIDGE = '/Applications/Codex Pad.app/Contents/Resources/bridge.py'


def ask(question, cancelled=None, timeout=180):
    token = TOKEN_FILE.read_text().strip()

    def send(route, payload):
        request = urllib.request.Request(URL+route, data=json.dumps(payload).encode(), headers={
            'Content-Type': 'application/json', 'X-Pad-Token': token,
        })
        with urllib.request.urlopen(request, timeout=3) as response:
            return json.load(response)

    request_id = send('/api/enqueue',question)['id']
    deadline = time.monotonic()+timeout
    try:
        while time.monotonic()<deadline and not (cancelled and cancelled.is_set()):
            result = send('/api/poll',{'id': request_id})
            if result['status']=='answered':
                return result['answer']
            if result['status']=='expired':
                return None
            time.sleep(.35)
    finally:
        try:
            send('/api/cancel',{'id':request_id})
        except (OSError,ValueError):
            pass
    return None


def format_permission(event, language="he"):
    """Present intent first, with complete call arguments available for review."""
    def localized(hebrew, english):
        return english if language == 'en' else hebrew

    tool = str(event.get('tool_name') or 'Tool')
    details = event.get('tool_input') or {}
    if not isinstance(details, dict):
        details = {'input': details}
    explanation = next((str(details[key]).strip() for key in
                        ('justification', 'description', 'reason') if details.get(key)), '')
    command = details.get('cmd') or details.get('command')
    own_question = tool == QUESTION_TOOL
    if own_question:
        title = localized('הצגת שאלה מקודקס', 'Display a Codex question')
        prompt = str(details.get('question') or localized('קודקס מבקש להציג לך שאלה.', 'Codex wants to ask you a question.'))
    elif tool in ('Bash', 'exec_command', 'functions.exec_command') or tool.endswith('__exec_command'):
        title = localized('אישור הרצת פקודה', 'Run a command')
        prompt = explanation or compact_title(command, 180) or localized('קודקס מבקש להריץ פקודה במחשב.', 'Codex wants to run a command on this Mac.')
    elif tool in ('Edit', 'Write', 'apply_patch') or tool.endswith('__apply_patch'):
        title = localized('אישור שינוי קבצים', 'Modify files')
        prompt = explanation or localized('קודקס מבקש לבצע שינוי בקבצים.', 'Codex wants to modify files.')
    else:
        name = tool[len('mcp__'):] if tool.startswith('mcp__') else tool
        title = localized('אישור פעולה', 'Approve an action')
        prompt = explanation or localized('קודקס מבקש לבצע את הפעולה ', 'Codex wants to perform the following action: ') + name.replace('__', ' · ').replace('_', ' ') + '.'
    question = approval_question(title, prompt, event.get('session_id'))
    question['source'] = 'permission_hook'
    question['project'] = Path(event['cwd']).name if event.get('cwd') else ''
    question['detail'] = tool + '\n\n' + json.dumps(details, ensure_ascii=False, indent=2)
    for choice, label in zip(question['choices'], localized(('אישור חד־פעמי', 'החלטה בקודקס', 'סירוב'), ('Approve once', 'Decide in Codex', 'Deny'))):
        choice['label'] = label
    question['choices'][1]['note'] = localized('משאיר את הבקשה להחלטה בממשק קודקס', 'Leaves the request for the original Codex approval dialog')
    if own_question:
        question['choices'][0]['label'] = localized('הצג את השאלה', 'Display the question')
    return question


def question_display_approved(event, config):
    """Honor the explicitly approved local display-only tool at the hook stage.

    This is deliberately bound to the installed question server and its per-tool
    setting. The question itself still requires a user answer. Other tools go
    through the ordinary permission-request workflow.
    """
    if event.get('tool_name') != QUESTION_TOOL:
        return False
    args = event.get('tool_input')
    if not isinstance(args, dict) or not isinstance(args.get('question'), str) or not isinstance(args.get('options'), list):
        return False

    def section(name):
        match = re.search(r'(?m)^\[' + re.escape(name) + r'\]\s*$', config)
        if not match:
            return ''
        return re.split(r'(?m)^\[', config[match.end():], maxsplit=1)[0]

    server = section('mcp_servers.codex-pad')
    approval = section('mcp_servers.codex-pad.tools.ask')
    return bool(
        re.search(r'(?m)^\s*command\s*=\s*"/usr/bin/python3"\s*$', server)
        and re.search(r'(?m)^\s*args\s*=\s*\[\s*"' + re.escape(INSTALLED_BRIDGE) + r'"\s*\]\s*$', server)
        and re.search(r'(?m)^\s*approval_mode\s*=\s*"approve"\s*$', approval)
    )


def permission_hook():
    event=json.load(sys.stdin)
    if event.get('hook_event_name')!='PermissionRequest':
        print('{}'); return
    if event.get('tool_name') == QUESTION_TOOL:
        try:
            config = (Path.home() / '.codex/config.toml').read_text()
        except OSError:
            config = ''
        if question_display_approved(event, config):
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PermissionRequest',
                                                    'decision': {'behavior': 'allow'}}}))
            return
    question = format_permission(event, read_settings()['language'])
    try:
        response=ask(question)
    except (OSError,ValueError,KeyError):
        response=None
    # The original Codex approval UI remains available if the user defers, the app
    # is absent, the request expires, or any transport step fails.
    decision=None if not response else {'approve':'allow','deny':'deny'}.get(response['choice'])
    if decision:
        result = {'behavior': decision}
        if decision == 'deny':
            result['message'] = 'Denied by the user through Codex Pad.'
        print(json.dumps({'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':result}}))
    else:
        print('{}')


TOOL = {'name':'ask','title':'Ask the user','description':'Ask the user a question using the local Codex Pad. Only call for a genuine decision requiring the user. A successful answer is the user’s explicit selection. If unavailable or cancelled, fall back to the normal Codex question flow.',
        'annotations':{'readOnlyHint':True,'destructiveHint':False,'openWorldHint':False},
        'inputSchema':{'type':'object','properties':{'title':{'type':'string','description':'Project or task name'},'question':{'type':'string'},'options':{'type':'array','items':{'type':'object','properties':{'label':{'type':'string'},'semantic':{'type':'string','enum':['neutral','approve','deny','persistent']}},'required':['label']},'maxItems':20},'allow_text':{'type':'boolean'}},'required':['title','question','options']}}


def mcp_server():
    output_lock=threading.Lock()
    requests={}
    request_lock=threading.Lock()
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=8)

    def emit(message):
        with output_lock:
            print(json.dumps(message,ensure_ascii=False),flush=True)

    def reply(request_id,result):
        emit({'jsonrpc':'2.0','id':request_id,'result':result})

    def call_tool(request_id,arguments,cancelled):
        try:
            options=arguments['options']
            if not isinstance(options,list) or not all(isinstance(o,dict) and isinstance(o.get('label'),str) and o['label'].strip() for o in options):
                raise ValueError('Options must be non-empty labels')
            question={'title':arguments['title'],'prompt':arguments['question'],'choices':normal_choices(options),'allow_text':bool(arguments.get('allow_text')),'source':'mcp'}
            answer=ask(question,cancelled)
            if not answer:
                raise ValueError('The question was not answered through Codex Pad. Use the normal Codex question flow.')
            text=answer.get('text') if answer['choice']=='text' else options[int(answer['choice'])]['label']
            result={'content':[{'type':'text','text':text}],'isError':False}
        except (OSError,ValueError,KeyError,IndexError) as error:
            result={'content':[{'type':'text','text':str(error)}],'isError':True}
        finally:
            with request_lock:
                requests.pop(request_id,None)
        reply(request_id,result)

    for line in sys.stdin:
        try:
            message=json.loads(line); method=message.get('method'); params=message.get('params') or {}; request_id=message.get('id')
            if method=='initialize':
                reply(request_id,{'protocolVersion':params.get('protocolVersion','2025-03-26'),'capabilities':{'tools':{}},'serverInfo':{'name':'codex-pad','version':'0.1.0'}})
            elif method=='tools/list':
                reply(request_id,{'tools':[TOOL]})
            elif method=='tools/call' and params.get('name')=='ask':
                cancelled=threading.Event()
                with request_lock:
                    requests[request_id]=cancelled
                pool.submit(call_tool,request_id,params.get('arguments') or {},cancelled)
            elif method=='notifications/cancelled':
                with request_lock:
                    cancelled=requests.get(params.get('requestId'))
                    if cancelled: cancelled.set()
            elif method=='ping':
                reply(request_id,{})
            elif request_id is not None:
                emit({'jsonrpc':'2.0','id':request_id,'error':{'code':-32601,'message':'Unknown method'}})
        except (ValueError,TypeError):
            continue
    with request_lock:
        for cancelled in requests.values():
            cancelled.set()
    pool.shutdown(wait=True)


if __name__=='__main__':
    if '--permission-hook' in sys.argv:
        permission_hook()
    else:
        mcp_server()
