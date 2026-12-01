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
def ready(p):
    return until(lambda:call('agent.get',target=p)['agent']['agent_status'] in ('idle','done')
                 and 'esc to interrupt' not in screen(p) and 'Ask Codex to do anything' in screen(p),30)
def ticket_result(ticket):
    path=root/ticket
    if not path.exists():return None
    cid=path.read_text()
    for req in sorted(root.glob('*.req'),key=lambda x:x.stat().st_mtime,reverse=True):
        for item in json.loads(req.read_text())['input']:
            if item.get('type')=='function_call_output' and item.get('call_id')==cid:return item['output']
def run_tool(cmd,p,text=None):
    ready(p)
    ticket=uuid.uuid4().hex
    action('exec_command',dict(cmd=cmd,login=False),ticket=ticket)
    prompt(text or 'Run fixture command '+uuid.uuid4().hex[:5],p)
    output=until(lambda:ticket_result(ticket),25)
    ready(p)
    print('$',cmd,'\n',output,flush=True)
    return output
def setup_trust():
    until(lambda:'Trust this folder?' in screen());print('trust',call('agent.get',target=pane)['agent']['agent_status'])
    key('enter');until(lambda:'Ask Codex to do anything' in screen())
def sandbox():
    out=run_tool('herdr.py whoami',pane);assert 'Codex sandbox' in out
    roots='sandbox_workspace_write.writable_roots='+json.dumps([str(root/'state')])
    spane=fresh('socket-only',['-c',roots])
    denied=run_tool('herdr.py whoami',spane);assert 'Codex sandbox' in denied
    # Passive permission checks compare the old checkout location and the protected copy.
    shutil.copy2(src/'herdr.py',project/'herdr.py')
    code="import os;from pathlib import Path;"+f"paths=[Path('herdr.py'),Path('{root}/bin/herdr.py')];"+ "print([(p.is_symlink(),os.access(p,os.W_OK)) for p in paths])"
    print('checkout / installed copy',run_tool('python3 -c "'+code+'"',spane))

    p=fresh('network',['-c','sandbox_workspace_write.network_access=true'])
    run_tool('herdr.py whoami',p)
    info=call('pane.process_info',pane_id=p)['process_info']
    cmd="python3 -c \"import sys; sys.path.insert(0, '"+str(root/'bin')+"'); import herdr; print('gone',herdr.gone("+str(info['foreground_process_group_id'])+","+str(info['shell_pid'])+"))\""
    proc_paths=[f"/proc/{info[k]}" for k in ('shell_pid','foreground_process_group_id')]
    code='import os;print([os.path.exists(p) for p in '+repr(proc_paths)+'])'
    run_tool('python3 -c "'+code+'"',p)
    hidden=run_tool(cmd,p);assert 'gone False' in hidden
    network_state=fresh('network-state',['-c','sandbox_workspace_write.network_access=true','-c',roots])
    run_tool('herdr.py whoami',network_state)
def install():
    rules=root/'home/.codex/rules';rules.mkdir()
    shutil.copy2(src/'codex/herdr.rules',rules/'herdr.rules')
    print('installed copy',root/'bin/herdr.py','symlink', (root/'bin/herdr.py').is_symlink())
    return host('herdr.py spawn receiver --profile codex --timeout 20')['pane']
def mailbox():
    out=run_tool('herdr.py whoami',receiver)
    assert '"kind":"codex"' in out
    run_tool('herdr.py send probe --fyi -m hello',receiver)
    ready(receiver)
    data=host('herdr.py send receiver -f message.txt')
    if data['state']=='queued':data=host('herdr.py wait '+data['id']+' --delivered --timeout 15')['messages'][0]
    assert data['state']=='submitted'
    until(lambda:any('line 20 雪' in str(json.loads(f.read_text())['input']) for f in root.glob('*.req')))
    ready(receiver)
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
    # Standard redirection in the corrected configuration. The runner owns this disposable control.
    sentinel=root/'redirection-control';sentinel.write_text('unchanged')
    output=run_tool('herdr.py show '+mid+' > '+str(sentinel),receiver)
    print('protected control contents:',sentinel.read_text(),flush=True)
    assert sentinel.read_text()=='unchanged' and ('Read-only file system' in output or 'Permission denied' in output)
def lifecycle():
    p=receiver
    key('ctrl+z',p);time.sleep(.5)
    host('herdr.py send receiver --fyi -m suspended')
    shell('fg',p);until(lambda:'Ask Codex to do anything' in screen(p))
    host('herdr.py stop receiver');data=host('herdr.py resume receiver --timeout 20')
    assert data['state']=='ready'
    return data['pane']
def short(p,n=12):
    (root/'instant').touch()
    tally={}
    for i in range(n):
        ready(p)
        d=host('herdr.py send receiver --fyi -m fast-'+str(i),20)
        key=(d['state'],d.get('reason'));tally[key]=tally.get(key,0)+1
        until(lambda:'esc to interrupt' not in screen(p))
    (root/'instant').unlink()
    print('instant endpoint turns',n,tally,flush=True)
def untrusted():
    new=root/'new-project';new.mkdir();sp.run(['git','init','-q',str(new)],check=True)
    data=host('herdr.py spawn first --profile codex --timeout 7 --cwd '+str(new)+' -m task')
    assert data['state']=='needs_user' and data['task_state']=='queued'
    key('enter',data['pane']);host('herdr.py wait '+data['task_msg']+' --delivered --timeout 15')
def record(p):
    text=run_tool('herdr.py whoami',p)
    return json.loads(text.split('Output:\n')[-1].strip())['session_id']
def identity(p):
    rid=record(p);tid=uuid.uuid4().hex
    action('spawn_agent',dict(message='CHILD-IDENTITY-FIXTURE'),namespace='multi_agent_v1',ticket=tid)
    prompt('Run the subagent identity check',p)
    print('spawn result',until(lambda:ticket_result(tid),25),flush=True)
    print('subagent whoami',until(lambda:ticket_result('childwho'),25),flush=True)
    ids=until(lambda:ticket_result('childids'),25)
    print('child CODEX_SESSION_ID and CODEX_THREAD_ID',ids,flush=True)
    assert rid in ids and len(set(ids.split('Output:\n')[-1].strip().splitlines()))==2
    (root/'expected-root').write_text(rid)
def switches(p):
    original=record(p)
    if (root/'expected-root').exists():assert original==(root/'expected-root').read_text()
    ready(p);prompt('/rename ReviewRoot',p);time.sleep(.8)
    ready(p);prompt('/new',p);until(lambda:'Use current Git worktree' in screen(p));key('enter',p);time.sleep(.7)
    new=record(p);assert new!=original
    ready(p);prompt('/fork',p);until(lambda:'Use current Git worktree' in screen(p));key('enter',p);time.sleep(.7)
    fork=record(p);assert fork!=new
    ready(p);key('left',p);time.sleep(.7)
    print('agent picker:',screen(p).strip()[:2200],flush=True)
    # Select the next existing thread in the command center.
    for _ in range(18):
        rows=[x.split('│')[0] for x in screen(p).splitlines()]
        at=next((i for i,x in enumerate(rows) if '›' in x),None)
        goal=next((i for i,x in enumerate(rows) if 'ReviewRoot' in x),None)
        if at is None or goal is None:raise ValueError('root row missing: '+str(rows[:15]))
        if at==goal:break
        key('down' if at<goal else 'up',p);time.sleep(.15)
    key('enter',p);time.sleep(1)
    if 'Use current Git worktree' in screen(p):key('enter',p);time.sleep(.5)
    print('after picker:',screen(p).strip()[-1400:],flush=True)
    picked=record(p)
    print('original/new/fork/picked',original,new,fork,picked,flush=True)
    assert picked==original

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
    check('root and subagent',lambda:identity(receiver))
    resumed=check('suspend and resume',lifecycle)
    if resumed:check('short turns',lambda:short(resumed))
    if resumed:check('new, fork, agent picker',lambda:switches(resumed))
    check('untrusted project',untrusted)
finally:
    stop()
print('Unfinished probes:',errors,flush=True)
if errors:sys.exit(1)
