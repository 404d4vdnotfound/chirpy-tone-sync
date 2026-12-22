"""One-way Contacts to Chirpy bridge. Local audio with optional wireless iPhone metadata."""
import json, os, plistlib, sqlite3, subprocess, tempfile, uuid, sys, shutil
from pathlib import Path
from collections import defaultdict
from contextlib import closing
from urllib.parse import unquote

home = Path.home()
state = home/'Library/Application Support/ChirpySync'
originals = home/'Music/NotificationSounds/Originals'
domain = 'chirpy.pro.chirpypro'
key = 'com.chirpypro.saved_rules'
apps = {'text':'com.apple.MobileSMS|Messages','call':'com.apple.mobilephone|Phone'}
prefix = '[ChirpySync] '
config_path=home/'.config/chirpy-tone-sync/settings.ini'
interval,login,wireless,refresh_hours,volume,update_existing=300,True,True,24,50,False
enabled={'text','call'}

def configure(path):
    import configparser
    global interval,login,wireless,refresh_hours,volume,update_existing,originals,enabled
    c=configparser.ConfigParser(interpolation=None)
    with path.open() as f: c.read_file(f)
    interval=c.getint('service','interval_seconds')
    login=c.getboolean('service','run_at_login')
    wireless=c.getboolean('wireless','enabled')
    refresh_hours=c.getint('wireless','refresh_hours')
    volume=c.getint('sync','volume')
    update_existing=c.getboolean('sync','update_existing_audio')
    originals=Path(c['sync']['audio_dir']).expanduser()
    enabled={k for k in apps if c.getboolean('sync',k+'s')}
    if not originals.is_absolute() or not enabled or not 0<=volume<=100 or not 60<=interval<=86400 or not 1<=refresh_hours<=8760:
        raise ValueError('Check audio_dir, channels, volume, interval and refresh_hours')

def bind():
    devices=run('idevice_id','-n').decode().split()
    if len(devices)!=1: raise SystemExit('Exactly one paired wireless iPhone required')
    device=devices[0]
    owner=state/'device'
    if owner.exists() and owner.read_text().strip()!=device: raise SystemExit('Different iPhone already pinned')
    if not run('ideviceinfo','-n','-u',device,'-k','ProductType').startswith(b'iPhone'):
        raise SystemExit('Expected an iPhone')
    save(owner,device.encode())
    print('Wireless iPhone pinned locally')

def run(*args):
    try:
        return subprocess.check_output(args, timeout=45, stderr=subprocess.PIPE)
    except subprocess.SubprocessError:
        raise OSError(f'{args[0]} failed or timed out') from None
def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)

def ids(v):
    if isinstance(v,int):
        return {f'{v % (1<<64):016x}'}
    s=str(v).lower().removeprefix('itunes:')
    return {s} | (ids(int(s)) if s.lstrip('-').isdecimal() else set())

def catalog(tree):
    result=defaultdict(set)
    def walk(obj,label=''):
        if isinstance(obj,dict):
            fields={str(k).lower():v for k,v in obj.items()}
            names={Path(x).stem.casefold() for x in (label,fields.get('filename')) if isinstance(x,str) and x.lower().endswith('.m4r')}
            if isinstance(fields.get('name'),str):
                names.add(fields['name'].casefold())
            for k in ('guid','pid','persistent id','persistentid'):
                if k in fields:
                    for token in ids(fields[k]):
                        result[token].update(names)
            for k,v in obj.items():
                walk(v,k)
        elif isinstance(obj,list):
            for v in obj: walk(v)
    walk(tree)
    return result

def normalize(name):
    import unicodedata
    return ' '.join(unicodedata.normalize('NFC',name).replace('/',':').replace('’',"'").casefold().split())

def metadata(token):
    import re
    if re.fullmatch('[a-f0-9]{16}',token):
        return str(int.from_bytes(bytes.fromhex(token),'big',signed=True))+'.plist'

def parse(raw,filename):
    tree=plistlib.loads(raw)
    if filename=='Ringtones.plist':
        entries=tree['Ringtones']
        if not isinstance(entries,dict) or not entries: raise ValueError()
        index=catalog(tree)
        for path,entry in entries.items():
            stem=Path(path).stem.lower()
            if stem.startswith('import_') and entry.get('Name'):
                index[stem[7:]].add(entry['Name'])
        if not any(index.values()): raise ValueError()
        return index
    name=tree.get('itemName') or tree.get('title')
    if not isinstance(name,str) or not name.strip(): raise ValueError()
    return name

def phone(rows):
    import time
    cache=state/'wireless'
    cache.mkdir(exist_ok=True,mode=0o700)
    owner=state/'device'
    tokens={s[7:].lower() for _,s,_ in rows if s.startswith('itunes:')}
    registry='Ringtones.plist'
    paths={metadata(t):t for t in tokens if metadata(t)}
    def read_local(name):
        try: return parse((cache/name).read_bytes(),name)
        except Exception: return None
    def load():
        result=read_local(registry) or {}
        for name,token in paths.items():
            title=read_local(name)
            if title: result[token]={title}
        return result
    index=load()
    missing=[t for t in tokens if not index.get(t)]
    refresh='--refresh' in sys.argv
    due=refresh or missing or not (cache/registry).exists() or time.time()-(cache/registry).stat().st_mtime>3600*refresh_hours
    count=0
    if wireless and due and '--offline' not in sys.argv and owner.is_file():
        device=owner.read_text().strip()
        try:
            if device and device in run('idevice_id','-n').decode().split():
                for name in [registry]+sorted(paths):
                    if name!=registry and not refresh and read_local(name): continue
                    with tempfile.TemporaryDirectory() as tmp:
                        p=Path(tmp)/'download'
                        try:
                            run('afcclient','-n','-u',device,'get','/Purchases/'+name,str(p))
                            raw=p.read_bytes()
                            parse(raw,name)
                            save(cache/name,raw)
                            count+=1
                        except (OSError,subprocess.SubprocessError): break
                        except Exception: continue
        except (OSError,subprocess.SubprocessError): pass
        index=load()
    print('Wireless files refreshed:',count)
    print('Custom IDs with metadata:',sum(bool(index.get(t)) for t in tokens),'of',len(tokens))
    return index

def contacts():
    count=0
    for db in (home/'Library/Application Support/AddressBook').rglob('*.abcddb'):
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as con:
            for typ,data,first,last,nick,org in con.execute("""
                SELECT t.ZTYPE,t.ZTONEDATA,c.ZFIRSTNAME,c.ZLASTNAME,c.ZNICKNAME,c.ZORGANIZATION
                FROM ZABCDALERTTONE t JOIN ZABCDRECORD c ON c.Z_PK=t.ZOWNER
                WHERE t.ZTYPE IN ('com.apple.activityalert.call','com.apple.activityalert.text')"""):
                count+=1
                full=' '.join(filter(None,[first,last])) or org
                sound=json.loads(data).get('sound')
                if sound and (full or nick):
                    yield typ.split('.')[-1],sound,set(filter(None,[full,nick]))
    if not count: raise SystemExit('No Contacts rows visible. Check macOS permissions.')

def resolve(sound,index,files):
    if sound.startswith('itunes:'):
        names=index.get(sound.split(':',1)[1].lower(),set())
        files=[p for p in files if p.suffix.lower()=='.m4r' and p.parent==originals]
    else:
        title=sound.split(':')[-1].casefold()
        names={title,title+'-encoreinfinitum'}
        files=[p for p in files if p.parent!=originals]
    names={normalize(n) for n in names}
    hits={p for p in files if normalize(p.stem) in names}
    return next(iter(hits)) if len(hits)==1 else None

def rule(kind,name,path):
    uid=str(uuid.uuid5(uuid.NAMESPACE_URL,prefix+kind+name.casefold())).upper()
    return dict(id=uid,name=prefix+kind+' '+name,matchMode='any',isEnabled=True,
        audioFileURL=path.as_uri(),conditions=[
        dict(type=t,value=v,id=str(uuid.uuid5(uuid.UUID(uid),t)).upper())
        for t,v in [('text',name),('volume',str(volume)),('app',apps[kind])]])

def plan(old,rows,index,files):
    existing=set()
    owned={}
    for r in old:
        if r['name'].startswith(prefix):
            owned[r['id']]=r
            continue
        for k,a in apps.items():
            if any(c['type']=='app' and c['value'].split('|')[0]==a.split('|')[0] for c in r['conditions']):
                existing.update((k,c['value'].casefold()) for c in r['conditions'] if c['type']=='text')
    wanted={}
    seen=defaultdict(set)
    for kind,sound,names in rows:
        for n in names: seen[kind,n.casefold()].add(sound)
    missing=covered=0
    conversions={}
    for kind,sound,names in rows:
        names={n for n in names if len(seen[kind,n.casefold()])==1 and '*' not in n and n.strip()}
        if any((kind,n.casefold()) in existing for n in names):
            covered+=1
            continue
        src=resolve(sound,index,files)
        if not src or not names:
            missing+=1
            continue
        dst=state/(str(uuid.uuid5(uuid.NAMESPACE_URL,str(src)+str(src.stat().st_mtime_ns)))+'.wav')
        conversions[dst]=src
        for n in sorted(names,key=lambda x:(x.casefold(),x)):
            r=rule(kind,n,dst)
            wanted[r['id']]=r
    # Refresh an enabled manual rule only when every literal trigger agrees.
    updated=[]
    for r in old:
        if r['name'].startswith(prefix): continue
        triggers=[c['value'].casefold() for c in r['conditions'] if c['type']=='text']
        targets=[c['value'] for c in r['conditions'] if c['type']=='app']
        if update_existing and r['isEnabled'] and triggers and '*' not in triggers and len(targets)==1 and targets[0] in apps.values():
            kind=next(k for k,v in apps.items() if v==targets[0])
            sounds=[seen[kind,t] for t in triggers]
            if all(len(x)==1 for x in sounds) and len(set.union(*sounds))==1:
                src=resolve(next(iter(sounds[0])),index,files)
                if src:
                    dst=state/(str(uuid.uuid5(uuid.NAMESPACE_URL,str(src)+str(src.stat().st_mtime_ns)))+'.wav')
                    conversions[dst]=src
                    r=dict(r,audioFileURL=dst.as_uri())
        updated.append(r)
    print('Assignments',len(rows),'existing triggers',covered,'unresolved/conflicting',missing,'generated rules',len(wanted))
    if missing or len(enabled)<2:
        for uid,r in owned.items():
            conditions={c['type']:c['value'] for c in r['conditions']}
            if any(conditions.get('app')==app and (k not in enabled or len(seen.get((k,conditions.get('text','').casefold()),()))==1) for k,app in apps.items()):
                wanted.setdefault(uid,r)
    return sorted(wanted.values(),key=lambda r:r['id'])+updated,conversions

def read():
    values=plistlib.loads(run('defaults','export',domain,'-'))
    raw=values.get(key)
    if not isinstance(raw,bytes) or not isinstance(json.loads(raw),list):
        raise SystemExit('Initialize Chirpy by saving a rule first. Unsupported preferences.')
    return raw
def write(raw):
    run('defaults','write',domain,key,'-data',raw.hex())
    if read()!=raw: raise RuntimeError('Preference verification failed')
def active():
    return subprocess.run(['pgrep','-x','Chirpy'],stdout=subprocess.DEVNULL).returncode==0
def main():
    os.umask(0o077)
    state.mkdir(parents=True,exist_ok=True)
    import fcntl
    with open(state/'lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        execute()

def execute():
    before=read()
    backup=state/'previous.json'
    if '--rollback' in sys.argv:
        after=backup.read_bytes()
        if not isinstance(json.loads(after),list): raise SystemExit('Invalid snapshot')
    else:
        rows=[row for row in contacts() if row[0] in enabled]
        if not rows: raise SystemExit('No enabled assignments visible')
        files=list(originals.glob('*.m4r'))
        for base in ['/System/Library/PrivateFrameworks/ToneLibrary.framework/Versions/A/Resources','/System/Library/Sounds','/System/Library/Audio','/Library/Ringtones']:
            files.extend(p for p in Path(base).rglob('*') if p.suffix.lower() in ('.caf','.aiff','.m4r'))
        old=json.loads(before)
        index=phone(rows)
        unresolved=set()
        for kind in apps:
            sounds=[s for k,s,_ in rows if k==kind and s.startswith('itunes:')]
            for sound in set(sounds):
                if not resolve(sound,index,files): unresolved.add(sound)
            print(kind,'custom assignments resolved',sum(s not in unresolved for s in sounds),'of',len(sounds))
        print('System assignments unresolved:',sum(not s.startswith('itunes:') and not resolve(s,index,files) for _,s,_ in rows))
        new,jobs=plan(old,rows,index,files)
        if unresolved:
            print('Unresolved custom IDs:',len(unresolved))
            if '--apply' in sys.argv: raise SystemExit('Preserving Chirpy rules pending complete custom coverage')
        verify='--verify' in sys.argv
        print('Planned rules:',len(new),'Added:',len({r['id'] for r in new}-{r['id'] for r in old}),'Removed:',len({r['id'] for r in old}-{r['id'] for r in new}))
        if not verify and '--apply' not in sys.argv: return
        if any(not resolve(s,index,files) for _,s,_ in rows):
            raise SystemExit('Incomplete audio coverage. Preferences unchanged.')
        if plan(new,rows,index,files)[0]!=new:
            raise SystemExit('Unstable plan')
        if len({r['id'] for r in old})!=len(old):
            raise SystemExit('Duplicate existing IDs')
        if len({r['id'] for r in new})!=len(new):
            raise SystemExit('Duplicate rule IDs')
        def signature(items):
            return sorted((k,s,sorted(names)) for k,s,names in items if k in enabled)
        if signature(contacts())!=signature(rows):
            raise SystemExit('Contacts changed during planning')
        if any(r['name'].startswith(prefix) and r['id'] not in {x['id'] for x in new} for r in old) and '--allow-removal' not in sys.argv:
            raise SystemExit('Review preview and run sync --allow-removal to prune managed rules')
        for dst,src in jobs.items():
            if not dst.exists():
                with tempfile.TemporaryDirectory(dir=state) as tmp:
                    p=Path(tmp)/'sound.wav'
                    run('afconvert','-f','WAVE','-d','LEI16',str(src),str(p))
                    run('afinfo',str(p))
                    os.replace(p,dst)
            run('afinfo',str(dst))
        if verify:
            if read()!=before: raise SystemExit('Preferences changed during verification')
            print('AUDIO_VALIDATED',len(jobs),'RULES',len(new),'REPEAT=PASS PREFERENCES=UNCHANGED')
            return
        if old==new:
            print('No rule changes')
            return
        after=json.dumps(new,separators=(',',':')).encode()
    running=active()
    if running:
        run('osascript','-e','tell application id "'+domain+'" to quit')
        import time
        for _ in range(50):
            if not active(): break
            time.sleep(.2)
        if active(): raise SystemExit('Chirpy busy, retry later')
    try:
        if read()!=before: raise SystemExit('Concurrent edit, retry later')
        save(backup,before)
        try: write(after)
        except Exception:
            write(before)
            raise
        print('Verified stored rules')
    finally:
        if running: run('open','-b',domain)
if __name__=='__main__':
    configure(config_path)
    main()
