from lab import *
import sqlite3
# Run against a pinned, real Codex CLI and herdr. Responses are scripted locally.
def ready(p):
    def idle():
        text=screen(p)
        if 'Hooks need review' in text and '1 hook is new or changed' in text:
            print('Trusting the one installed herdr SessionStart hook',flush=True)
            key('down',p);key('enter',p);time.sleep(.7);return False
        return ('Ask Codex to do anything' in text and 'esc to interrupt' not in text and
                call('agent.get',target=p)['agent']['agent_status'] in ('idle','done'))
    try:until(idle,25)
    except TimeoutError:
        print('readiness screen',screen(p).strip()[-1500:],'agents',call('agent.list'),flush=True);raise
def host(cmd):
    path=root/(uuid.uuid4().hex[:9]+'.out')
    cli('pane','run',parent,cmd+' > '+str(path))
    data=until(lambda:json.loads(path.read_text()),30)
    print('$',cmd,'\n',json.dumps(data),flush=True)
    return data
def rpc_prompt(p,cmd):
    ticket=uuid.uuid4().hex
    action('exec_command',dict(cmd=cmd,login=False),ticket=ticket);prompt('Fixture root identity',p)
    def result():
        cid=(root/ticket).read_text()
        for f in sorted(root.glob('*.req'),key=lambda f:f.stat().st_mtime,reverse=True):
            for x in json.loads(f.read_text())['input']:
                if x.get('type')=='function_call_output' and x.get('call_id')==cid:return x['output']
    data=until(result,30)
    print(cmd,data,flush=True)
    return json.loads(data.split('Output:\n')[-1])
def selection(p,child):
    prompt('/subagents',p)
    until(lambda:'Select an agent to watch' in screen(p))
    key('down' if child else 'up',p);key('enter',p)
    until(lambda:'Select an agent to watch' not in screen(p));time.sleep(.5)
def requests():
    seen=[]
    for f in root.glob('*.req'):
        for x in json.loads(f.read_text())['input']:
            if x.get('role')=='user':
                seen.extend(c.get('text','') for c in x['content'] if c.get('type')=='input_text')
    return seen
def messages():
    with sqlite3.connect(next((root/'state/herdr-py').glob('*.db'))) as db:
        return db.execute('select body,state,recipient from messages order by seq').fetchall()
try:
    setup()
    until(lambda:'Trust this folder?' in screen());key('enter');ready(pane)
    parent=call('tab.create',workspace_id='w1',cwd=str(project),focus=False)['root_pane']['pane_id']
    (root/'home/.codex/rules').mkdir(exist_ok=True)
    shutil.copy2(src/'codex/herdr.rules',root/'home/.codex/rules/herdr.rules')
    r=cli('integration','install','codex')
    print('$ herdr integration install codex\n',r.stdout,r.stderr,flush=True);assert r.returncode==0
    p=call('tab.create',workspace_id='w1',cwd=str(project),focus=False)['root_pane']['pane_id']
    time.sleep(.4);cli('agent','start','recipient','--kind','codex','--pane',p,'--timeout','3500','--','--no-daemon')
    ready(p)
    who=rpc_prompt(p,'herdr.py whoami'); rid=who['session_id'];ready(p)
    paste('draft for the queue probe',p);until(lambda:'draft for the queue probe' in screen(p))
    before=host('herdr.py send '+p+' --fyi -m before-manual-resume')
    assert before['state']=='queued'
    key('ctrl+u',p);until(lambda:'Ask Codex to do anything' in screen(p))
    prompt('/quit',p)
    until(lambda:call('pane.process_info',pane_id=p)['process_info']['shell_pid']==call('pane.process_info',pane_id=p)['process_info']['foreground_process_group_id'])
    print('before resume',messages(),flush=True)
    old_pane=p
    p=call('tab.create',workspace_id='w1',cwd=str(project),focus=False)['root_pane']['pane_id']
    print('old pane',old_pane,'fresh pane for manual resume',p,flush=True)
    time.sleep(.5)
    cli('pane','run',p,'codex --no-daemon resume '+rid)
    ready(p)
    if not call('agent.get',target=p)['agent'].get('agent_session'):
        print('fresh pane initially has no session report; running a text-only turn to activate SessionStart, no herdr.py command',flush=True)
        prompt('SessionStart timing check. Reply OK.',p)
        until(lambda:'SessionStart timing check.' in screen(p));time.sleep(2);ready(p)
    try:until(lambda:(call('agent.get',target=p)['agent'].get('agent_session') or {}).get('value')==rid)
    except TimeoutError:
        print('screen',screen(p)[-900:],'agent',call('agent.get',target=p)['agent'],flush=True);raise
    print('$ codex resume',rid,'SessionStart:',call('agent.get',target=p)['agent']['agent_session'],flush=True)
    after=host('herdr.py send '+p+' --fyi -m after-manual-resume')
    result=host('herdr.py wait '+before['id']+' '+after['id']+' --delivered --timeout 20')
    assert all(m['state']=='submitted' for m in result['messages'])
    seen=until(lambda:[x for x in requests() if '\nafter-manual-resume\n' in x])
    assert any('\nbefore-manual-resume\n' in x for x in requests())
    rows=messages();print('both prompts reached Codex / mailbox rows',rows,flush=True)
    assert rows[0][2]==rows[1][2]
    ready(p)
    action('spawn_agent',dict(message='Child display verification. Reply OK.'),namespace='multi_agent_v1',ticket='spawn')
    prompt('Spawn a test child for the view check',p)
    until(lambda:(root/'spawn').exists());time.sleep(3);ready(p);selection(p,True)
    print('child status rows',screen(p).rstrip().splitlines()[-4:],flush=True)
    paste('unsubmitted child input check',p);until(lambda:'› unsubmitted child input check' in screen(p))
    key('ctrl+u',p);until(lambda:'Ask Codex to do anything' in screen(p))
    hold=host('herdr.py send '+p+' --fyi -m only-for-the-main-view')
    assert hold['state']=='queued' and not any('\nonly-for-the-main-view\n' in x for x in requests())
    selection(p,False);print('parent status rows',screen(p).rstrip().splitlines()[-4:],flush=True)
    result=host('herdr.py wait '+hold['id']+' --delivered --timeout 20')
    assert result['messages'][0]['state']=='submitted'
    until(lambda:any('\nonly-for-the-main-view\n' in x for x in requests()))
finally:
    stop()
