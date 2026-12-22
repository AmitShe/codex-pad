"""Local daemon for the Codex Pad desktop app and explicitly connected question sources."""
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from model import CodexObserver, QuestionQueue, mode_for, palette
from device import Pad
from preferences import Preferences, RUNTIME, device_order, display_index

HOST = '127.0.0.1:8767'
URL = 'http://' + HOST
TOKEN = secrets.token_urlsafe(32)


class Controller:
    def __init__(self):
        self.observer = CodexObserver()
        self.questions = QuestionQueue()
        self.preferences = Preferences()
        self.lock = threading.Lock()
        self.state = {'connected': False, 'threads': [], 'observed_questions': [], 'mode':'offline', 'pad':{'connected':False}, 'question':None, 'colors':[[0,0,0]]*3, 'settings':self.preferences.snapshot()}
        self.stop = threading.Event()
        self.pad = Pad()
        self.current_id = None
        self.current_orientation = None
        self.baseline = None
        self.armed = False
        self.arm_after = 0.0

    def snapshot(self):
        settings = self.preferences.snapshot()
        with self.lock:
            return dict(self.state, settings=settings)

    def consume_input(self, controls, question, orientation):
        request_id = question['id'] if question else None
        counters = controls['releases']
        if request_id != self.current_id or orientation != self.current_orientation:
            self.current_id = request_id
            self.current_orientation = orientation
            self.baseline = list(counters)
            self.armed = False
            # Give the floating window and LED fade time to show the new mapping.
            self.arm_after = time.monotonic() + .8
            return
        if controls['locked'] or not question:
            self.baseline = list(counters)
            self.armed = False
            self.arm_after = time.monotonic() + .35
            return
        if not self.armed:
            self.baseline = list(counters)
            self.armed = controls['pressed'] == 0 and time.monotonic() >= self.arm_after
            return
        deltas = [(a-b)%256 for a,b in zip(counters,self.baseline)]
        self.baseline = list(counters)
        if sum(deltas) != 1 or controls['pressed'] != 0 or len(question['choices']) > 3:
            return
        device_index = deltas.index(1)
        index = display_index(device_index, orientation)
        choices = question['choices']
        if index < len(choices):
            self.questions.answer(request_id, choices[index]['id'], held_ms=controls['held_ms'][device_index])

    def run(self):
        next_scan = next_frame = next_connect = 0
        snapshot = {'connected':False, 'threads':[], 'observed_questions':[]}
        pad_info = {'connected':False}
        tick = 0
        mode = None
        last_question = None
        last_orientation = None
        try:
            while not self.stop.is_set():
                now=time.monotonic()
                if now >= next_scan:
                    snapshot = self.observer.snapshot()
                    next_scan = now+.5
                question=self.questions.current()
                settings = self.preferences.snapshot()
                orientation = settings['orientation']
                mode_now=mode_for(snapshot,question)
                qid=question['id'] if question else None
                if mode_now != mode or qid != last_question or orientation != last_orientation:
                    mode, last_question = mode_now, qid
                    last_orientation = orientation
                    next_frame=0
                    tick=0
                if not self.pad.device and now >= next_connect:
                    try:
                        self.pad.connect()
                        pad_info={'connected':True,'firmware':self.pad.version,'dedicated':self.pad.dedicated}
                        next_frame=0
                    except (OSError,RuntimeError) as error:
                        self.pad.close()
                        pad_info={'connected':False,'error':str(error)}
                    next_connect=now+2
                try:
                    if self.pad.device:
                        controls=self.pad.controls()
                        if controls:
                            pad_info.update(controls)
                            self.consume_input(controls,question,orientation)
                    if now >= next_frame:
                        colors,levels=palette(mode,tick,question)
                        if self.pad.device:
                            self.pad.frame(device_order(colors, orientation), device_order(levels, orientation), idle=mode == "idle")
                        tick+=1
                        next_frame=now+(.40 if mode=='working' else .48)
                    else:
                        colors=self.state['colors']
                except (OSError,RuntimeError) as error:
                    self.pad.close()
                    self.armed=False
                    pad_info={'connected':False,'error':str(error)}
                    next_connect=now+2
                    colors=self.state['colors']
                with self.lock:
                    self.state=dict(snapshot,mode=mode,pad=dict(pad_info),question=question,queued=self.questions.count(),colors=colors,settings=settings)
                self.stop.wait(.065)
        finally:
            self.pad.close()


controller=Controller()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_json(self, status, value):
        body=json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def authorized(self):
        return self.headers.get('Host')==HOST and self.headers.get('X-Pad-Token')==TOKEN and self.headers.get('Origin') in (None,URL)

    def do_GET(self):
        if self.headers.get('Host')!=HOST:
            self.send_json(403,{'error':'Local address only'})
            return
        path=urlparse(self.path).path
        if path=='/' or path in ('/app.js','/i18n.js','/style.css'):
            name={'/':'index.html','/app.js':'app.js','/i18n.js':'i18n.js','/style.css':'style.css'}[path]
            data=(Path(__file__).with_name('static')/name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type',{'index.html':'text/html','app.js':'application/javascript','i18n.js':'application/javascript','style.css':'text/css'}[name]+'; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(data)
        elif path=='/api/state' and self.authorized():
            self.send_json(200,controller.snapshot())
        else:
            self.send_json(403,{'error':'Unauthorized request'})

    def do_POST(self):
        if not self.authorized():
            self.send_json(403,{'error':'Unauthorized request'})
            return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=65536:
                raise ValueError('Invalid request size')
            data=json.loads(self.rfile.read(length))
            path=urlparse(self.path).path
            if path=='/api/answer':
                accepted=controller.questions.answer(data['id'],data['choice'],confirmed=data.get('confirmed') is True,text=data.get('text'))
                self.send_json(200 if accepted else 409,{'ok':accepted})
            elif path=='/api/enqueue':
                question=validate_question(data)
                self.send_json(200,{'id':controller.questions.enqueue(question)})
            elif path=='/api/poll':
                self.send_json(200,controller.questions.poll(data['id']))
            elif path=='/api/cancel':
                controller.questions.cancel(data['id'])
                self.send_json(200,{'ok':True})
            elif path == '/api/preferences':
                self.send_json(200, controller.preferences.update(data))
            else:
                self.send_json(404,{'error':'Unknown operation'})
        except (ValueError,KeyError,TypeError) as error:
            self.send_json(400,{'error':str(error)})
        except OSError:
            self.send_json(500,{'error':'Unable to save preferences'})


def validate_question(data):
    if not isinstance(data,dict) or not isinstance(data.get('prompt'),str) or not data['prompt'].strip():
        raise ValueError('A question is required')
    choices=data.get('choices',[])
    if not isinstance(choices,list) or len(choices)>20:
        raise ValueError('Invalid choices')
    seen=set()
    for c in choices:
        if not isinstance(c,dict) or not isinstance(c.get('id'),str) or c['id'] in seen or not isinstance(c.get('label'),str):
            raise ValueError('Invalid choice')
        if len(c.get('color',[]))!=3 or any(type(v)!=int or not 0<=v<=255 for v in c['color']):
            raise ValueError('Invalid color')
        if c['id']=='text':
            raise ValueError('Reserved choice ID')
        seen.add(c['id'])
    if not choices and not data.get('allow_text'):
        raise ValueError('At least one answer is required')
    return {'title': str(data.get('title', 'Codex')), 'prompt': data['prompt'],
            'choices': choices, 'allow_text': bool(data.get('allow_text')),
            'thread': data.get('thread'), 'source': data.get('source', 'question'),
            'project': str(data.get('project') or ''), 'detail': str(data.get('detail') or '')}


def main():
    parent=os.getppid()
    with ThreadingHTTPServer(('127.0.0.1',8767),Handler) as httpd:
        RUNTIME.mkdir(parents=True,exist_ok=True)
        token_file=RUNTIME/'token'
        tmp=RUNTIME/('token.'+str(os.getpid()))
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as file:
            file.write(TOKEN)
        os.replace(tmp,token_file)
        def watch_parent():
            while os.getppid()==parent:
                time.sleep(1)
            httpd.shutdown()
        threading.Thread(target=watch_parent,daemon=True).start()
        worker=threading.Thread(target=controller.run,daemon=True)
        worker.start()
        print(f'READY {URL}/#{TOKEN}',flush=True)
        try:
            httpd.serve_forever()
        finally:
            controller.stop.set()
            worker.join(2)
            if token_file.exists() and token_file.read_text()==TOKEN:
                token_file.unlink()


if __name__=='__main__':
    main()
