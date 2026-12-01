from lab import *
import sqlite3, traceback

# All prompts, command arguments and Responses API replies in this lab are synthetic.
errors=[]
def check(label, fn):
    print('\n###',label,flush=True)
    try:return fn()
    except Exception as exc:
        errors.append(label)
        print(type(exc).__name__,str(exc)[:380],flush=True)
        traceback.print_exc(limit=2)

def shell(command, p):
    cli('pane','run',p,command)
def result(path):
    return json.loads(path.read_text()) if path.exists() and path.stat().st_size else None
def host(cmd, wait=30):
    path=root/(uuid.uuid4().hex[:9]+'.out')
    shell(cmd+' > '+str(path), parent)
    data=until(lambda:result(path),wait)
    print('$',cmd,'\n',json.dumps(data,ensure_ascii=False),flush=True)
    return data
def fresh(name, opts=()):
    p=call('tab.create',workspace_id='w1',cwd=str(project),focus=False)['root_pane']['pane_id']
    time.sleep(.4)
    cli('agent','start',name,'--kind','codex','--pane',p,'--','--no-daemon',*opts)
    until(lambda:'Ask Codex to do anything' in screen(p))
    return p
def tool_result(start,cmd):
    for req in sorted(root.glob('*.req'),key=lambda x:x.stat().st_mtime,reverse=True):
        if req.stat().st_mtime < start:break
        inputs=json.loads(req.read_text())['input']
        calls={x.get('call_id') for x in inputs if x.get('type')=='function_call' and json.loads(x['arguments']).get('cmd')==cmd}
        for x in reversed(inputs):
            if x.get('type')=='function_call_output' and x['call_id'] in calls:return x['output']
    return None
def run_tool(cmd, p, text=None):
    until(lambda:'esc to interrupt' not in screen(p) and 'Ask Codex to do anything' in screen(p))
    start=time.time()
    action('exec_command',dict(cmd=cmd,login=False))
    prompt(text or 'Run the fixture command '+uuid.uuid4().hex[:5],p)
    output=until(lambda:tool_result(start,cmd),20)
    until(lambda:'esc to interrupt' not in screen(p))
    print('$',cmd,'\n',output,flush=True)
    return output
def setup_trust():
    until(lambda:'Trust this folder?' in screen());print('trust',call('agent.get',target=pane)['agent']['agent_status'])
    key('enter');until(lambda:'Ask Codex to do anything' in screen())
def sandbox():
    run_tool('herdr.py whoami',pane)
    p=fresh('network',['-c','sandbox_workspace_write.network_access=true'])
    run_tool('herdr.py whoami',p)
    info=call('pane.process_info',pane_id=p)['process_info']
    cmd="python3 -c \"import sys; sys.path.insert(0, '"+str(root/'bin')+"'); import herdr; print('gone',herdr.gone("+str(info['foreground_process_group_id'])+","+str(info['shell_pid'])+"))\""
    run_tool(cmd,p)
def install():
    rules=root/'home/.codex/rules';rules.mkdir()
    shutil.copy2(src/'codex/herdr.rules',rules/'herdr.rules')
    print('installed copy',root/'bin/herdr.py','symlink', (root/'bin/herdr.py').is_symlink())
    return host('herdr.py spawn receiver --profile codex --timeout 20')['pane']
def mailbox():
    out=run_tool('herdr.py whoami',receiver)
    assert '"kind":"codex"' in out
    run_tool('herdr.py send probe --fyi -m hello',receiver)
    data=host('herdr.py send receiver -m multiline -f message.txt') if False else host('herdr.py send receiver -f message.txt')
    assert data['state']=='submitted'
    until(lambda:'line 20 雪' in screen(receiver) or any('line 20 雪' in f.read_text() for f in root.glob('*.req')))
    # The sender blocks in ask while the recipient answers through the installed rule.
    (root/'hold').touch()
    path=root/'ask.out'; shell('herdr.py ask receiver -m ask-fixture --timeout 30 > '+str(path),parent)
    def message():
        with sqlite3.connect(next((root/'state/herdr-py').glob('*.db'))) as db:
            row=db.execute('select id from messages where body=?',('ask-fixture',)).fetchone()
            return row and row[0]
    mid=until(message)
    action('exec_command',dict(cmd='herdr.py reply '+mid+' -f answer.txt',login=False))
    (root/'hold').unlink()
    answer=until(lambda:result(path),34)
    print('$ herdr.py ask receiver -m ask-fixture / herdr.py reply',mid,'-f answer.txt\n',json.dumps(answer,ensure_ascii=False),flush=True)
    assert answer['reply']=='literal reply'
    return mid
def quote_checks(mid):
    for cmd in ["herdr.py reply "+mid+" -f - <<'EOF'\nfixture\nEOF","herdr.py reply "+mid+" -m 'it'\\''s'", "herdr.py show "+mid+" > workspace-output.txt"]:
        policy=sp.run(['codex','execpolicy','check','--rules',str(src/'codex/herdr.rules'),'--','bash','-lc',cmd],capture_output=True,text=True,env=env(),cwd=project)
        print('execpolicy wrapper',repr(cmd),policy.stdout.strip(),flush=True)
        run_tool(cmd,receiver)
    print('workspace redirected output:',(project/'workspace-output.txt').read_text()[:550],flush=True)
def lifecycle():
    p=receiver
    key('ctrl+z',p);time.sleep(.5)
    host('herdr.py send receiver --fyi -m suspended')
    shell('fg',p);until(lambda:'Ask Codex to do anything' in screen(p))
    host('herdr.py stop receiver');data=host('herdr.py resume receiver --timeout 20')
    assert data['state']=='ready'
    return data['pane']
def short(p,n=12):
    tally={}
    for i in range(n):
        d=host('herdr.py send receiver --fyi -m fast-'+str(i),20)
        key=(d['state'],d.get('reason'));tally[key]=tally.get(key,0)+1
        until(lambda:'esc to interrupt' not in screen(p))
    print('instant endpoint turns',n,tally,flush=True)
def untrusted():
    new=root/'new-project';new.mkdir();sp.run(['git','init','-q',str(new)],check=True)
    data=host('herdr.py spawn first --profile codex --timeout 7 --cwd '+str(new)+' -m task')
    assert data['state']=='needs_user' and data['task_state']=='queued'
    key('enter',data['pane']);host('herdr.py wait '+data['task_msg']+' --delivered --timeout 15')
try:
    setup()
    setup_trust()
    parent=call('tab.create',workspace_id='w1',cwd=str(project),focus=False)['root_pane']['pane_id']
    (project/'message.txt').write_text('\n'.join('line '+str(i)+' 雪' for i in range(1,21)))
    (project/'answer.txt').write_text('literal reply')
    check('workspace-write without rules',sandbox)
    receiver=install()
    mid=check('identity, send, ask, reply, multiline',mailbox)
    if mid:check('shell syntax in the project workspace',lambda:quote_checks(mid))
    resumed=check('suspend and resume',lifecycle)
    if resumed:check('short turns',lambda:short(resumed))
    check('untrusted project',untrusted)
finally:
    stop()
print('Unfinished probes:',errors,flush=True)
if errors:sys.exit(1)
