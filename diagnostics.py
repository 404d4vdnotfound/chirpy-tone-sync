"""Check installed audio and test a one-shot, offline LaunchAgent."""
import json, plistlib, re, subprocess as sp, sys, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlsplit, unquote

def application(home, system=Path('/Applications')):
    a,b=[d/'Chirpy Tone Sync.app' for d in (system,home/'Applications')]
    if a.exists() and b.exists():
        raise SystemExit('Duplicate helper apps. Resolve before continuing.')
    return a if a.exists() else b

def audio(rules,check):
    seen=set()
    for r in rules:
        u=urlsplit(r.get('audioFileURL',''))
        p=Path(unquote(u.path))
        if u.scheme!='file' or u.netloc not in ('','localhost') or not p.is_absolute() or not p.is_file():
            raise ValueError('Missing or unsupported local audio reference')
        if p not in seen:
            check('/usr/bin/afinfo',str(p))
            seen.add(p)
    return len(seen)

def summary(log):
    counts=re.findall(r'Assignments (\d+) existing triggers (\d+) unresolved/conflicting (\d+) generated rules (\d+)',log)
    checks=re.findall(r'AUDIO_VALIDATED (\d+) RULES (\d+) REPEAT=PASS PREFERENCES=UNCHANGED',log)
    if len(set(counts))!=1 or len(checks)!=1 or counts[0][2]!='0':
        raise ValueError('Incomplete or conflicting plan')
    return counts[0]+checks[0]

class Busy(Exception):
    pass

def retry(action):
    for delay in (1, 3, None):
        try:
            return action()
        except Busy:
            if delay is None:
                raise SystemExit('Sync lock busy after three attempts') from None
            print('Sync lock busy. Retrying in', delay, 'seconds.')
            time.sleep(delay)

def record_failure(output,stage):
    # Never copy raw diagnostics into the repository or print them to stdout.
    root=Path.home()/'Library/Logs/ChirpyToneSync'
    try:
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        dest=root/'last-audit-failure.log'
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
            f.write((stage+'\n'+output[-16384:]).encode())
        Path(f.name).replace(dest)
        print('Private failure log:',dest,file=sys.stderr)
    except OSError:
        print('Unable to save private failure log',file=sys.stderr)

def failure(output,stage,code):
    record_failure(output,stage)
    if 'fcntl.flock(' in output and ('BlockingIOError:' in output or 'Resource temporarily unavailable' in output):
        raise Busy()
    reason='helper failed'
    for marker in ('No Contacts rows visible','Incomplete audio coverage','PermissionError','sqlite3.OperationalError','Contacts changed during planning','afinfo failed'):
        if marker in output:
            reason=marker
            break
    raise SystemExit(f'{stage} check failed ({code}): {reason}')

def foreground(root):
    proc=sp.run([sys.executable,'-I',str(root/'sync.py'),'--offline','--verify'],
                text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
    if proc.returncode:
        failure(proc.stdout,'Foreground',proc.returncode)
    return summary(proc.stdout)

def probe(config,domain):
    return retry(lambda: probe_once(config,domain))

def probe_once(config,domain):
    with tempfile.TemporaryDirectory() as tmp:
        log=Path(tmp)/'check.log'
        job=Path(tmp)/'check.plist'
        config=dict(config,Label=config['Label']+'.probe.'+uuid.uuid4().hex,
                    RunAtLoad=True,StandardOutPath=str(log),StandardErrorPath=str(log))
        config.pop('StartInterval',None)
        if config['ProgramArguments'][-1]!='verify': raise ValueError('Expected verify')
        job.write_bytes(plistlib.dumps(config))
        target=domain+'/'+config['Label']
        sp.run(['launchctl','bootstrap',domain,str(job)],check=True)
        try:
            for _ in range(120):
                time.sleep(1)
                status=sp.check_output(['launchctl','print',target],text=True)
                code=re.search(r'last exit code = (\d+)',status)
                if not code: continue
                output=log.read_text() if log.exists() else ''
                if int(code[1]):
                    failure(output,'Background',code[1])
                try:
                    return summary(output)
                except ValueError:
                    record_failure(output,'Invalid background summary')
                    raise
            record_failure(log.read_text() if log.exists() else '', 'Timeout')
            raise SystemExit('Background check timed out')
        finally:
            sp.run(['launchctl','bootout',target],check=True)

def audit(engine,app,job,label,domain,manifest,status,root,old):
    exe=app/'Contents/MacOS/ChirpyToneSync'
    sp.run(['codesign','--verify','--strict',str(app)],check=True)
    if (app/'Contents/Resources/sync.py').read_bytes()!=(root/'sync.py').read_bytes():
        raise SystemExit('Installed engine differs from checkout')
    settings=plistlib.loads(job.read_bytes())
    if (settings.get('Label')!=label or settings.get('ProgramArguments')!=[str(exe),'apply']
        or settings.get('StartInterval')!=engine.interval or settings.get('RunAtLoad')!=engine.login):
        raise SystemExit('LaunchAgent configuration differs from settings')
    if old.exists() or status(old): raise SystemExit('Legacy job still present')
    active=status(job)
    if str(exe) not in active: raise SystemExit('Expected agent not loaded')
    for line in active.splitlines():
        if line.strip().startswith(('runs =','last exit code =','run interval =')): print(line.strip())
    before=engine.read()
    rules=json.loads(before)
    if len({r['id'] for r in rules})!=len(rules): raise SystemExit('Duplicate IDs')
    print('Audio references:',len(rules),'distinct files:',audio(rules,engine.run),flush=True)
    baseline=retry(lambda: foreground(root))
    result=probe(manifest('verify',None),domain)
    if baseline!=result or int(result[-1])!=len(rules) or engine.read()!=before:
        raise SystemExit('Verification counts differ or preferences changed')
    print('OFFLINE_BACKGROUND=PASS ASSIGNMENTS='+result[0]+' RULES='+result[-1]+' PREFERENCES=UNCHANGED')
