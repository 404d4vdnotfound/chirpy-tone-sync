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

def probe(config,domain):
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
                    reason='No Contacts rows visible' if 'No Contacts rows visible' in output else 'helper failed'
                    raise SystemExit(f'Background check failed ({code[1]}): {reason}')
                return summary(output)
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
    baseline=summary(sp.check_output([sys.executable,'-I',str(root/'sync.py'),'--offline','--verify'],text=True))
    result=probe(manifest('verify',None),domain)
    if baseline!=result or int(result[-1])!=len(rules) or engine.read()!=before:
        raise SystemExit('Verification counts differ or preferences changed')
    print('OFFLINE_BACKGROUND=PASS ASSIGNMENTS='+result[0]+' RULES='+result[-1]+' PREFERENCES=UNCHANGED')
