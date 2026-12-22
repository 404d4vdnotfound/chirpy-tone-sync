"""Compare live preferences with the offline plan. Never play audio or send events."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import unquote, urlsplit

import sync

HISTORY = Path.home() / 'Library/Application Support/Chirpy/NotificationHistory.json'
APPS = {'Phone': 'call', 'Messages': 'text'}
FIELDS = {'ruleid', 'matchedruleid', 'triggeredruleid', 'appliedruleid'}


def differences(saved, planned):
    def index(rows):
        result = {r['id']: r for r in rows}
        if len(result) != len(rows):
            raise ValueError('Duplicate rule IDs')
        return result
    a, b = index(saved), index(planned)
    common = a.keys() & b.keys()
    return dict(added=len(b.keys()-a.keys()), removed=len(a.keys()-b.keys()),
                changed=sum(a[i] != b[i] for i in common),
                reordered=list(a) != list(b))


def reference_ids(obj):
    if isinstance(obj, list):
        for item in obj:
            yield from reference_ids(item)
    elif isinstance(obj, dict):
        for key, value in obj.items():
            if key.replace('_', '').casefold() in FIELDS and isinstance(value, str):
                yield value.casefold()
            elif isinstance(value, (list, dict)):
                yield from reference_ids(value)


def evidence(events, rules):
    for app, kind in APPS.items():
        target = sync.apps[kind].split('|')[0]
        ids = {r['id'].casefold() for r in rules if r.get('isEnabled') and any(
            c['type']=='app' and c['value'].split('|')[0]==target for c in r['conditions'])}
        rows = [r for r in events if r.get('appSource') in (app,target)]
        refs = [set(reference_ids(row)) & ids for row in rows]
        print(app, 'events', len(rows), 'with_current_rule_reference', sum(map(bool,refs)),
              'multiple_current_references', sum(len(s)>1 for s in refs),
              'errors', sum(bool(r.get('isError')) for r in rows))


def history():
    if not HISTORY.exists():
        return []
    data = json.loads(HISTORY.read_bytes())
    if not isinstance(data,list) or not all(isinstance(r,dict) for r in data):
        raise ValueError('Unexpected notification history format')
    return data


def observe(seconds, rules):
    rows = history()
    print('Retained history')
    evidence(rows,rules)
    if seconds:
        seen = {r.get('id') for r in rows if isinstance(r.get('id'),str)}
        end = time.monotonic()+seconds
        print('Observing new event IDs for', seconds, 'seconds', flush=True)
        while time.monotonic()<end:
            time.sleep(min(2,max(0,end-time.monotonic())))
            try:
                rows = history()
            except json.JSONDecodeError:
                continue
            fresh = []
            for row in rows:
                uid=row.get('id')
                if isinstance(uid,str) and uid and uid not in seen:
                    seen.add(uid)
                    if row.get('appSource') in (*APPS,*[v.split('|')[0] for v in sync.apps.values()]):
                        fresh.append(row)
            if fresh:
                print('New events')
                evidence(fresh,rules)
                sys.stdout.flush()
    print('AUDIBLE_PLAYBACK=UNVERIFIED STOP_ON_ANSWER=UNVERIFIED')


def risks(rules):
    calls=set()
    for kind,app in sync.apps.items():
        wildcard=literal=excluded=0
        for r in rules:
            if not r['isEnabled']:
                continue
            c=r['conditions']
            if not any(x['type']=='app' and x['value'].split('|')[0]==app.split('|')[0] for x in c):
                continue
            texts=[x['value'] for x in c if x['type']=='text']
            wildcard += '*' in texts
            literal += any(t!='*' for t in texts)
            excluded += any(x['type']=='excludeText' and x['value']=='*' for x in c)
            if kind=='call':
                calls.add(unquote(urlsplit(r['audioFileURL']).path))
        print(kind, 'wildcard_rules',wildcard,'literal_rules',literal,
              'wildcard_exclusions',excluded,'possible_overlap',bool(wildcard and literal))
    durations=[]
    for path in calls:
        info=sync.run('/usr/bin/afinfo',path).decode(errors='replace')
        match=re.search(r'estimated duration:\s*([0-9.]+) sec',info)
        if match:
            durations.append(float(match[1]))
    print('Call audio files',len(calls),'durations read',len(durations),
          'longest file seconds',max(durations,default='unknown'))


def compare():
    sync.configure(sync.config_path)
    before=sync.read()
    saved=json.loads(before)
    rows=[row for row in sync.contacts() if row[0] in sync.enabled]
    if not rows:
        raise SystemExit('No enabled assignments visible')
    files=list(sync.originals.glob('*.m4r'))
    for root in ('/System/Library/PrivateFrameworks/ToneLibrary.framework/Versions/A/Resources',
                 '/System/Library/Sounds','/System/Library/Audio','/Library/Ringtones'):
        files.extend(p for p in Path(root).rglob('*') if p.suffix.lower() in ('.caf','.aiff','.m4r'))
    wireless=sync.wireless
    try:
        sync.wireless=False
        catalog=sync.phone(rows)
    finally:
        sync.wireless=wireless
    planned,_=sync.plan(saved,rows,catalog,files)
    diff=differences(saved,planned)
    print('Rule comparison',diff)
    risks(saved)
    if sync.read()!=before:
        raise SystemExit('Rules changed during comparison. Rerun.')
    return saved,any(diff.values())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch',type=int,default=0,metavar='SECONDS')
    args=parser.parse_args()
    if not 0<=args.watch<=3600:
        parser.error('Choose 0–3600 seconds')
    cli=Path(__file__).resolve().with_name('chirpy-tone-sync')
    subprocess.run([sys.executable,str(cli),'audit'],check=True)
    rules,drift=compare()
    observe(args.watch,rules)
    if drift:
        raise SystemExit('Stored rules differ from the plan. No changes applied.')
    print('SAVED_PLAN_MATCH=PASS')


if __name__=='__main__':
    main()
