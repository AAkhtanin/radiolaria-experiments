"""Reduce private game records to public, independently checkable evidence."""
from prepare import *
def history(work):
    (folder,row),=foundation.folders(work/'world',1)
    code=work/'runtime'/foundation.APP
    need(row['state']=='CLOSED','Open game')
    before={key:sha((folder/f).read_bytes()) for key,f in foundation.DB.items()}
    with (work/'history.json').open('xb') as output,(work/'history.err').open('xb') as err:
        proc=sp.Popen(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)',
           code/'.venv-pilot/bin/python','-I','-S','-B',code/'config/world_cli.py','--history-read',folder],
           stdin=sp.DEVNULL,stdout=output,stderr=err,cwd=code,env=env(work))
        need(proc.wait(timeout=100)==0,'History reader refused. See history.err')
    need(not (work/'history.err').stat().st_size,'Unexpected history diagnostics')
    save(work/'before-history.json',dict(before=before,reader_pid=proc.pid,at_ms=stamp()))
def pick(obj,*fields):return {k:obj[k] for k in fields}
def collect(work):
    (folder,row),=foundation.folders(work/'world',1)
    h=read(work/'history.json');r=read(folder/'result.json')
    check=read(work/'before-history.json')
    refs=dict(result_sha256=row['result_ref']['sha256'],closure_sha256=row['closure_ref']['sha256'],
              balance=r['final_balance_minor'],debits=r['game_debits'],tickets=r['kitchen_tickets'])
    for role in foundation.DB:refs[role+'_receipt_sha256']=read(folder/role/'ack_cut.json')['receipt_sha256']
    proof=foundation.join(folder,row,h,refs,check['before'],automatic=False)
    proof.update(reader_pid=check['reader_pid'],read_ms=check['at_ms'],build=foundation.BUILD,refs=refs,files=foundation.inventory((work/'runtime'/foundation.APP).parent.parent))
    result=pick(r,'run_id','controlled_owner_input','orders','auth_calls','model_calls','provider_calls','real_orders','real_bank_actions','status','elapsed_ns','final_balance_minor','game_debits','kitchen_tickets','native_work_count')
    events=[json.loads(line) for line in (folder/'events.jsonl').read_bytes().splitlines()]
    keys={e['name']:e['event']['public_keys'] for e in events if e.get('event',{}).get('kind')=='PUBLIC_KEYS'}
    start=events[0]['monotonic_ns']
    stream=[]
    for e in events:
        item=e.get('event',{})
        stream.append(dict(seq=e['sequence'],at_ns=e['monotonic_ns'],elapsed_ms=(e['monotonic_ns']-start)//1000000,
            role=e.get('name'),event=item.get('kind',e['label'])))
    evidence=dict(result=result,keys=keys,events=stream,drs=read(folder/'drs/resolutions/1.json'),history=proof)
    for role in foundation.DB:
        base=folder/role
        first=read(base/'epoch_1_result.json')['snapshot']['orders'][0]
        wire=[]
        for i in (1,2):
            d=base/f'wire_epoch_{i}'
            for path in sorted(d.glob('received_*.json')):
                envelope=read(path)['value'];v=envelope['value']
                # Full initial requests contain the source witness absolute path.
                # Only the RECONCILE request is carried in full.
                out=d/path.name.replace('received','sent')
                need((i==2)==out.exists(),'wire count')
                wire.append(dict(epoch=i,op=v['op'],request_id=v['request_id'],order_id=(v['order'] or {}).get('order_id'),
                   request_sha256=sha(raw(envelope)),request=envelope if v['op']=='RECONCILE' else None,
                   response=read(out)['value'] if out.exists() else None))
        accepted,=[e for e in events if e.get('name')=='customer' and e.get('event',{}).get('kind')==('KITCHEN_RECEIPT_ACCEPTED' if role=='kitchen' else 'RECEIPT_ACCEPTED') and e['event']['order_id']==r['orders'][0]['order_id']]
        evidence[role]=dict(cut=read(base/'ack_cut.json'),receipt=first['receipt'],messages=wire,
             customer=accepted['event']['merchant_receipt' if role=='kitchen' else 'receipt'],
             history=h['merchant_receipts' if role=='kitchen' else 'bank_receipts'][0]['receipt'])
    return evidence
