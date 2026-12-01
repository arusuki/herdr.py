"""Isolated Codex/herdr acceptance lab. No credentials are used by the local endpoint."""
import argparse, contextlib, json, os, re, shutil, socket, subprocess as sp, sys, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

root=Path(os.environ['LAB']).resolve()
project=root/'project'
sock=str(root/'h.sock')
src=Path(os.environ.get('REPO',os.getcwd())).resolve()
theme=os.environ.get('THEME','dark')
pane='w1:p1'
def env():
    e={k:os.environ[k] for k in ('PATH','TMPDIR','LANG') if k in os.environ}
    return {**e,'HOME':str(root/'home'),'CODEX_HOME':str(root/'home/.codex'),'HERDR_SOCKET_PATH':sock,
            'XDG_CONFIG_HOME':str(root/'cfg'),'XDG_STATE_HOME':str(root/'state'),'ZDOTDIR':str(root/'home'),
            'PATH':str(root/'bin')+':'+e['PATH'],'TERM':'xterm-256color','COLORTERM':'truecolor',
            'COLORFGBG':'0;15' if theme=='light' else '15;0','SHELL':shutil.which('bash')}
def call(method, **params):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(18); s.connect(sock)
        s.sendall(json.dumps(dict(id='probe',method=method,params=params)).encode()+b'\n')
        r=json.loads(s.makefile('rb').readline())
    if 'error' in r: raise RuntimeError(r['error'])
    return r['result']
def screen(p=None,ansi=False):
    return call('pane.read',pane_id=p or pane,source='visible',format='ansi' if ansi else 'text',strip_ansi=not ansi)['read']['text']
def key(k,p=None):call('pane.send_keys',pane_id=p or pane,keys=[k])
def paste(t,p=None):call('pane.send_text',pane_id=p or pane,text=t)
def prompt(t,p=None):return call('agent.prompt',target=p or pane,text=t)
def until(fn,sec=15):
    end=time.monotonic()+sec
    while time.monotonic()<end:
        try:
            v=fn()
            if v:return v
        except (OSError,ValueError,RuntimeError):pass
        time.sleep(.1)
    raise TimeoutError(getattr(fn,'__name__','probe'))
def cap(name,p=None):
    a=screen(p,True)
    (root/(name+'.json')).write_text(json.dumps(a.splitlines(),ensure_ascii=False,indent=2)+'\n')
    print(name,repr(a.splitlines()[-4:])[:420],flush=True)
def cli(*args):
    return sp.run(['herdr',*args],env=env(),cwd=project,text=True,capture_output=True)
def tm(*args):
    return sp.run(['tmux','-S',str(root/'tmux.sock'),*args],env=env(),cwd=project,text=True,capture_output=True,check=True)
def setup():
    for d in ['project','cfg/herdr','state','bin','home/.codex']: (root/d).mkdir(parents=True,exist_ok=True)
    sp.run(['git','init','-q',str(project)],check=True)
    shutil.copy2(src/'herdr.py',root/'bin/herdr.py')
    (root/'cfg/herdr/config.toml').write_text(f'onboarding=false\n[terminal]\ndefault_shell="{shutil.which("bash")}"\nshell_mode="non_login"\n[theme]\nname="{("catppuccin-latte" if theme=="light" else "catppuccin")}"\n[update]\nversion_check=false\nmanifest_check=false\n')
    (root/'home/.bashrc').write_text("PS1='probe$ '\n")
    (root/'home/.codex/config.toml').write_text('model="gpt-5.4"\nmodel_provider="fixture"\nmodel_reasoning_effort="xhigh"\nsandbox_mode="workspace-write"\napproval_policy="on-request"\ncheck_for_update_on_startup=false\n[model_providers.fixture]\nname="Fixture"\nbase_url="http://127.0.0.1:'+os.environ['PORT']+'/v1"\nwire_api="responses"\n')
    e=env()
    for command,log,argsenv in [([sys.executable,__file__,'serve'],'endpoint',{**e,'LAB':str(root),'PORT':os.environ['PORT']}),(['herdr','server'],'server',e)]:
        f=(root/(log+'.log')).open('w')
        proc=sp.Popen(command,env=argsenv,cwd=project,stdout=f,stderr=f,start_new_session=True)
        (root/(log+'.pid')).write_text(str(proc.pid)); f.close()
    until(lambda:Path(sock).is_socket())
    p=call('workspace.create',cwd=str(project),label='review')['root_pane']['pane_id']
    conf=root/'tmux.conf'
    bg,fg=('#eeeeee','#222222') if theme=='light' else ('#28282c','#eeeeee')
    conf.write_text(f'set -g default-terminal "tmux-256color"\nset -g default-size 132x44\nset -g window-style "bg={bg},fg={fg}"\nset -g window-active-style "bg={bg},fg={fg}"\n')
    tm('-f',str(conf),'new-session','-d','-x','132','-y','44','-s','review','herdr')
    time.sleep(1)
    print('client',cli('status','client','--json').stdout[:900],flush=True)
    print('pane',p,flush=True)
    print(cli('agent','start','probe','--kind','codex','--pane',p,'--timeout','4000','--','--no-daemon').stdout[:250])
def serve():
    class Endpoint(BaseHTTPRequestHandler):
        def do_POST(self):
            body=self.rfile.read(int(self.headers.get('Content-Length',0)))
            if self.headers.get('Content-Encoding')=='zstd':
                body=sp.run(['zstd','-dq','-c'],input=body,capture_output=True,check=True).stdout
            d=json.loads(body)
            rid='r'+uuid.uuid4().hex[:9]
            (root/(rid+'.req')).write_text(json.dumps(d))
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
            def event(typ,**kw):
                self.wfile.write(('event: '+typ+'\ndata: '+json.dumps(dict(type=typ,**kw))+'\n\n').encode()); self.wfile.flush()
            event('response.created',response=dict(id=rid,status='in_progress',object='response',output=[]))
            time.sleep(0.0 if (root/'instant').exists() else .9)
            if (root/'hold').exists():
                for _ in range(200):
                    if not (root/'hold').exists():break
                    time.sleep(.1)
            action=root/'action.json'
            a=None
            inputs=d.get('input',[])
            if any(x.get('role')=='user' and 'CHILD-IDENTITY-FIXTURE' in str(x.get('content')) for x in inputs):
                for token,cmd in [('childwho','herdr.py whoami'),('childids','printenv CODEX_SESSION_ID CODEX_THREAD_ID')]:
                    if not (root/token).exists():
                        a=dict(name='exec_command',args=dict(cmd=cmd,login=False),ticket=token)
                        break
            if a is None and action.exists():
                a=json.loads(action.read_text());action.unlink()
            if a:
                item=dict(type='function_call',id=rid+'i',call_id=rid+'c',name=a['name'],arguments=json.dumps(a['args']))
                if a.get('namespace'):item['namespace']=a['namespace']
                if a.get('ticket'):(root/a['ticket']).write_text(item['call_id'])
            else:
                item=dict(type='message',id=rid+'i',role='assistant',content=[dict(type='output_text',text='OK.')])
            event('response.output_item.added',output_index=0,item=item)
            event('response.output_item.done',output_index=0,item=item)
            event('response.completed',response=dict(id=rid,status='completed',object='response',output=[item]))
    ThreadingHTTPServer(('127.0.0.1',int(os.environ['PORT'])),Endpoint).serve_forever()
def action(name,args,namespace=None,ticket=None):
    d=dict(name=name,args=args,ticket=ticket)
    if namespace:d['namespace']=namespace
    (root/'action.json').write_text(json.dumps(d))
def captures():
    until(lambda:'Trust this folder?' in screen());cap('trust');key('enter')
    until(lambda:'Ask Codex to do anything' in screen());time.sleep(1);cap('idle')
    paste('unfinished draft');until(lambda:'unfinished draft' in screen());cap('draft')
    key('ctrl+u');key('!');until(lambda:'Shell mode' in screen());cap('shell');key('backspace')
    (root/'hold').touch();prompt('Synthetic timing probe')
    until(lambda:'esc to interrupt' in screen());cap('working');(root/'hold').unlink()
    until(lambda:'OK.' in screen() and 'esc to interrupt' not in screen())
    action('exec_command',dict(cmd='herdr.py whoami',sandbox_permissions='require_escalated',justification='Record identity in the isolated acceptance test?'))
    prompt('Display the approval UI');until(lambda:'following command' in screen(),22);cap('approval');key('esc')
    until(lambda:'Ask Codex to do anything' in screen());time.sleep(.5)
    prompt('/plan');until(lambda:'Plan mode' in screen());cap('plan')
def stop():
    with contextlib.suppress(Exception):tm('kill-server')
    cli('server','stop')
    p=root/'endpoint.pid'
    if p.exists():
        with contextlib.suppress(ProcessLookupError):os.kill(int(p.read_text()),15)
if __name__=='__main__':
    globals()[sys.argv[1]]()
