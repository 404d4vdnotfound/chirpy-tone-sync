"""Report local notification evidence without printing messages or contact names."""
import json
from pathlib import Path

def report(history, rules):
    ids = {r['id'] for r in rules}
    for app in ('Phone', 'Messages'):
        rows = [r for r in history if r.get('appSource') == app]
        hits = sum(any(r.get(k) in ids for k in ('ruleID','ruleId','matchedRuleID','matchedRuleId')) for r in rows)
        errors = sum(bool(r.get('isError')) for r in rows)
        print(f'{app}: events={len(rows)} rule_id_references={hits} errors={errors}')
    print('AUDIBLE_PLAYBACK=UNVERIFIED')

def main():
    import sync
    path = Path.home()/'Library/Application Support/Chirpy/NotificationHistory.json'
    if not path.exists():
        print('No local history available. AUDIBLE_PLAYBACK=UNVERIFIED')
        return
    data=json.loads(path.read_bytes())
    if not isinstance(data,list) or not all(isinstance(r,dict) for r in data):
        raise SystemExit('Unsupported history format')
    report(data,json.loads(sync.read()))
