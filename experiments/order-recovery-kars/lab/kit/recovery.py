"""Order Recovery. Read r05 output as data, invoke only the pinned isolated entry points."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

KIT = Path(__file__).resolve().parent
BUILD = 'f184ecd64a8310d5b7b5cb71c356148aed15334a31faf1647f5db42251b64365'
APP = Path('Radik Online Pizzeria/Mac_client/candidate')
PASS = 'PASS_PIZZERIA_FULFILLMENT_ROUTE'
DB = {'bank':'bank/game_ledger.sqlite', 'kitchen':'kitchen/kitchen_ledger.sqlite'}
CLOCK = time.monotonic

def require(condition, label):
    if not condition:
        raise ValueError(label)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def read(path):
    require(path.is_file() and not path.is_symlink() and path.resolve()==path, 'invalid file '+path.name)
    return path.read_bytes()

def data(path):
    return json.loads(read(path))

def save(path, contents):
    with path.open('xb') as f:
        f.write(contents)
        f.flush()
        os.fsync(f.fileno())

def inventory(folder):
    pins = data(folder/'MANIFEST.json')
    require(sha(read(folder/'MANIFEST.json'))=='bfbc3690cc00059530604bbf0abcdb8e8d387acac9571b2d99b0e947eea17f4c', 'r05 manifest')
    for name, pin in pins.items():
        raw = read(folder/name)
        require(len(raw)==pin['bytes'] and sha(raw)==pin['sha256'], 'r05 file '+name)
    return len(pins)

def join_owner(folder, role, order, history, events, pids, expected_hash):
    base = folder/role
    kitchen = role=='kitchen'
    prefix = 'KITCHEN_' if kitchen else ''
    old, new = [data(base/f'epoch_{i}_result.json')['snapshot']['orders'][0] for i in (1,2)]
    cut = data(base/'ack_cut.json')
    signed = old['receipt']
    oid = order['order_id']
    receipt = signed['value']
    actual = sha(canonical(signed))
    readback = history['merchant_receipts' if kitchen else 'bank_receipts'][0]
    require(not list((base/'wire_epoch_1').glob('sent_*.json')),role+' unexpected first reply')
    require(cut['after_durable_commit'] is True and cut['response_sent'] is False
            and cut['order_id']==oid and cut['receipt_sha256']==actual==expected_hash, role+' lost response')
    require(old==new and old['order']==order and readback==dict(order_id=oid,receipt=signed),
            role+' original receipt')
    proof = old['native_proof']
    root = proof['root']['result']
    execution = proof['receipt']
    require(proof['executor_starts']==1 and proof['provider_calls']==0 and root['decision']=='ACCEPT'
            and root['decision_id']==receipt['root_decision_ref']
            and proof['packet_id']==receipt['packet_ref'] and execution['artifact_id']==receipt['native_receipt_ref']
            and root['target_root_id']==execution['owner_root_id']==signed['signature']['owner_root_id']
            and execution['payload']['mock_execution_status']=='PASS'
            and execution['payload']['real_world_effects_count']==0, role+' native decision')
    generations = []
    for i in (1,2):
        name = role+str(i)
        grant = data(base/(('merchant' if kitchen else 'game')+f'_grant_{i}.json'))
        hello, = [e['event'] for e in events if e.get('name')==name and e.get('event',{}).get('kind')=='PUBLIC_KEYS']
        require(grant['source_build']==BUILD and grant['epoch']==i and grant['run_id']==order['run_id']
                and grant['process_id']==pids[name]==hello['process_id'] and grant['root']==root['target_root_id']
                and hello['public_keys']['key_ids']==[grant['key_id']] and grant['provider_calls_allowed']==0
                and grant['real_bank_actions_allowed']==0, name+' owner scope')
        generations.append({k:grant[k] for k in ('process_id','epoch','key_id','issued_at','valid_until','capabilities')})
    first, second = generations
    require(first['process_id']!=second['process_id'] and
            signed['signature']['key_id']==first['key_id']!=second['key_id'], role+' key transition')
    req = data(base/'wire_epoch_2/received_001.json')['value']['value']
    response = data(base/'wire_epoch_2/sent_001.json')['value']
    answer = response['value']
    require(req['op']=='RECONCILE' and req['order']==order
            and req['merchant_key_id' if kitchen else 'bank_key_id']==second['key_id']
            and answer['request_ref']==req['request_id'] and answer['epoch']==2
            and response['signature']['key_id']==second['key_id'] and answer['order_id']==oid
            and answer['duplicate'] is True and answer['receipt']==signed, role+' reconciliation')
    def event(name, kind):
        row, = [e for e in events if e.get('name')==name and e.get('event',{}).get('kind')==kind
                and e['event'].get('order_id',e['event'].get('pending',{}).get('order_id'))==oid]
        return row['sequence'],row['event']
    lost, _ = event(role+'1',prefix+'ACK_CUT')
    unknown, pending = event('customer',prefix+'DELIVERY_UNKNOWN')
    accepted, consumption = event('customer',prefix+'RECEIPT_ACCEPTED')
    require(max(lost,unknown)<accepted and pending['pending']['reconcile_only'] is True
            and pending['pending']['new_intent_allowed'] is False
            and consumption['merchant_receipt' if kitchen else 'receipt']==signed, role+' consumption')
    if kitchen:
        require(consumption['ticket_id']==history['ticket_id']==cut['ticket_id']
                and consumption['bank_receipt']==history['bank_receipts'][0]['receipt'], 'kitchen uses original payment')
    return dict(root=root['target_root_id'], decision=root['decision'], root_decision_ref=root['decision_id'],
                packet_ref=proof['packet_id'], native_receipt_ref=execution['artifact_id'],
                execution=execution['payload']['mock_execution_status'], executor_starts=proof['executor_starts'],
                after_durable_commit=cut['after_durable_commit'], response_sent=cut['response_sent'],
                processes=generations, operation=req['op'], request_id=req['request_id'],
                original_receipt_id=receipt['receipt_id'], original_sha256=actual,
                recovered_sha256=sha(canonical(answer['receipt'])), consumer_sha256=sha(canonical(readback['receipt'])),
                sequence=dict(cut=lost,unknown=unknown,accepted=accepted))

def join(folder, row, h, g, before, automatic=True):
    wid = row['world_id']
    r = data(folder/'result.json')
    closure = data(folder/'closure.json')
    require(h['status']=='PASS_FRESH_FULFILLMENT_READBACK' and h['profile']=='green.closed_game_history.v01'
            and h['world_id']==wid==r['run_id'] and h['build_id']==row['build_id']==r['build_id']==BUILD
            and row['state']=='CLOSED' and r['controlled_owner_input'] is automatic and r['status']==PASS
            and h['database_exact'] is True and h['authority_restored'] is False, 'history identity / authority')
    for k in ('result','closure'):
        body = read(folder/(k+'.json'))
        ref = {'sha256':sha(body),'size_bytes':len(body)}
        require(h[k+'_acquisition']==ref and g[k+'_sha256']==ref['sha256']
                and row[k+'_ref']==dict(ref,path=folder.name+'/'+k+'.json'), 'history '+k)
    require(h['game_balance_minor']==g['balance']==600 and h['game_debits']==g['debits']==1
            and h['kitchen_tickets']==g['tickets']==1 and h['native_work']==r['native_work_count']==4
            and all(h[k]==0 for k in ('new_orders','new_debits','new_kitchen_tickets','new_work','provider_calls'))
            and all(r[k]==0 for k in ('auth_calls','model_calls','provider_calls','real_orders','real_bank_actions')),
            'history counts')
    require(closure['all_reaped'] is True and closure['processes']==h['processes']==r['processes']
            and len(h['processes'])==7 and all(x['exit_code']==0 and x['group_closed'] and x['reaped']
            for x in h['processes']), 'process closure')
    pids = {x['name']:x['pid'] for x in h['processes']}
    require(set(pids)==set('bank1 bank2 kitchen1 kitchen2 drs customer pizzeria'.split()),'role roster')
    after = {role:sha(read(folder/file)) for role,file in DB.items()}
    require(before==after=={role:h[role+'_ledger_sha256'] for role in DB},'ledger changed during read')
    work = data(folder/'customer/revision_1/accepted.json')['work']
    producer = data(folder/'pizzeria/revision_1/native_work.json')
    order = r['orders'][0]
    require(order['consumed_work_ref']==work['artifact']['artifact_id'] and
            work['output']['amount_minor']==order['amount_minor']==2400 and
            work['output']['quantity']==order['quantity']==2 and order['item']=='margherita'
            and producer['output']['unit_price_minor']==work['output']['unit_price_minor']==1200
            and [x['state'] for x in h['orders']]==['POSTED','REFUSED'], 'pizzeria offer to customer Work')
    events = [json.loads(s) for s in read(folder/'events.jsonl').splitlines()]
    result = dict(world=wid,order_id=order['order_id'],ticket_id=h['ticket_id'],producer_work=producer['artifact']['artifact_id'],
                  consumed_work_ref=order['consumed_work_ref'],offer_pointer_ref=order['offer_pointer_ref'],output=work['output'],
                  initial_minor=r['initial_balance_minor'],history=h['status'],history_canonical_sha256=sha(canonical(h)),
                  before=before,after=after,history_checks={k:h[k] for k in ('authority_restored','database_exact',
                  'new_orders','new_debits','new_kitchen_tickets','new_work','provider_calls')},processes=h['processes'])
    for role in DB:
        result[role]=join_owner(folder,role,order,h,events,pids,g[role+'_receipt_sha256'])
    require(result['bank']['sequence']['accepted']<result['kitchen']['sequence']['accepted'], 'effect order')
    return result

def folders(store, count):
    rows = data(store/'world_index.json')['worlds']
    names = {p.name:p for p in store.glob('game_*') if p.is_dir() and not p.is_symlink()
             and re.fullmatch('game_[a-f0-9]{32}',p.name)}
    require(len(names)==len(rows)==count and set(names)=={r['folder'] for r in rows}, 'world roster')
    return [(names[r['folder']],r) for r in rows]

def cross(store, h, games):
    (a,_),(b,_) = folders(store,2)
    deny = data(b/'bank/historical_request_refusal.json')
    probe = h['historical_request_probe']
    raw = read(a/'bank/wire_epoch_1/received_001.json')
    require(read(b/'bank/historical_request_probe.json')==canonical(probe)
            and probe['original_request_utf8'].encode()==raw and probe['sha256']==sha(raw)==deny['source_sha256']
            and deny['before']==deny['after'] and deny['new_debits']==0 and deny['reason']=='signature_invalid'
            and deny['observed_process_id']==games[1]['bank']['processes'][0]['process_id']
            and games[0]['bank']['processes'][0]['key_id']!=games[1]['bank']['processes'][0]['key_id'],
            'foreign request binding')
    return dict(request_A_sha256=sha(raw),refusal=deny['reason'],before=deny['before']['account'],
                after=deny['after']['account'],new_orders=deny['new_orders'],new_debits=deny['new_debits'])

def run_code(code, dest, label, args, timings):
    started = CLOCK()
    print(label,flush=True)
    out,err = dest/(label+'.out'),dest/(label+'.err')
    with out.open('xb') as o,err.open('xb') as e:
        rc = subprocess.run([str(code/'.venv-pilot/bin/python'),'-I','-S','-B',*map(str,args)],
                            cwd=code,stdin=subprocess.DEVNULL,stdout=o,stderr=e).returncode
    timings[label] = round(CLOCK()-started,3)
    if rc or err.stat().st_size:
        print(read(err)[-1800:].decode(errors='replace'),flush=True)
        raise ValueError(f'{label} exit={rc}. See {err.name} and {out.name}')
    return read(out)

def field_page(report, brief):
    page = read(KIT/'Field.html').decode()
    marker = '<script id="verified" type="application/json">null</script>'
    require(page.count(marker)==1,'HTML template')
    text = canonical(dict(brief=brief,report=report)).decode().replace('<',r'\u003c')
    return page.replace(marker,marker.replace('>null<','>'+text+'<')).encode()

def automatic(dest,code):
    store = dest/'pair'
    entry = code/'config/world_cli.py'
    times = {}
    print('1/3  Running games A and B with simulated funds.',flush=True)
    controlled = run_code(code,dest,'controlled',[entry,'--controlled',store],times)
    require(json.loads(controlled)==data(store/'lifecycle_result.json'), 'saved lifecycle mismatch')
    rows = folders(store,2)
    before = [{k:sha(read(f/d)) for k,d in DB.items()} for f,_ in rows]
    histories = []
    print('2/3  Reading the two completed games and checking their databases.',flush=True)
    for letter,(f,_) in zip('AB',rows):
        histories.append(json.loads(run_code(code,dest,'history-'+letter,[entry,'--history-read',f],times)))
    print('3/3  Checking the JSON records against receipts and logs.',flush=True)
    body = run_code(code,dest,'checker',[KIT/'check_green_pair.py','--brief',store],times)
    brief = json.loads(body)
    games = [join(f,r,h,g,b) for (f,r),h,g,b in zip(rows,histories,brief['games'],before,strict=True)]
    record = dict(games=games,cross=cross(store,histories[0],games),build=BUILD,
                  checked_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  checker=sha(read(KIT/'check_green_pair.py')),brief_sha256=sha(body),
                  files_verified=inventory(code.parent.parent),seconds=times)
    page = field_page(record,brief)
    save(dest/'verification.json',canonical(record))
    save(dest/'Order Recovery.html',page)
    save(dest/'brief.json',body)
    print('Verified both games. Each closed with one debit and one kitchen ticket.',flush=True)

if __name__=='__main__':
    destination = Path.cwd()
    candidate = destination/'runtime'/APP
    require(sha(read(candidate/'BUILD.json'))==BUILD, 'build pin')
    automatic(destination,candidate)
