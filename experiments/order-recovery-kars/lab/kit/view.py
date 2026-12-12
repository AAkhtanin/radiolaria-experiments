"""Generate a fully local, English two-track view of one specific run."""
from html import escape
import datetime as dt
from lab import *
def utc(ms):
    return dt.datetime.fromtimestamp(ms/1000,dt.timezone.utc).strftime('%H:%M:%S.%f')[:-3]
def short(s):return s.split(':')[-1][:10]
def render(folder,fresh):
    g=read(folder/'green.json')
    s=read(folder/'service.json')
    p=read(folder/'preflight.json')
    h=g['history'];t=read(folder/'timing.json');a=s['action']
    proof=g['kitchen'];messages=proof['messages']; w=s['overlap'];other=s['challenge']['other']
    d=s['delivery']['response'];z=h['kitchen']['sequence']
    cut=proof['cut']['receipt_sha256'];returned=sha(raw(messages[1]['response']['value']['receipt']));accepted=sha(raw(proof['customer']))
    def when(seq):
        x=s['clock_sample']
        return utc(x['at_ms']+(g['events'][seq-1]['at_ns']-x['monotonic_ns'])/1000000)
    def rows(pairs):
        return ''.join('<div class="kv"><span>'+escape(key)+'</span><code>'+escape(str(val))+'</code></div>' for key,val in pairs)
    timeline=[
      ('Lost replies',when(z['unknown']),'No endpoint','0 ready pods','Customer waiting','Bank posted · kitchen unknown'),
      ('New Pod',utc(w['at_ms']),'Service recovered','Fresh probe answered','Order unresolved','No kitchen receipt yet'),
      ('Other receipt',utc(s['still_waiting']['at_ms']),'Job delivered','Reconcile proposed','Still unresolved','Valid signature · wrong order'),
      ('Original receipt',when(z['accepted']),'Handler answered','No signing keys','Original accepted','One debit · one ticket')]
    button=''
    for i,(label,tm,service,st,order,ot) in enumerate(timeline):
        button+=f'<button class="stage" aria-pressed="{str(i==1).lower()}" aria-controls="pane{i}"><span class="cap"><b>0{i+1}</b> {label}<time>{tm}</time></span><span class="cell"><em>Service</em><strong class="{"ok" if i else "warn"}">{service}</strong>{st}</span><span class="cell"><em>Order</em><strong class="{"warn" if i<3 else "ok"}">{order}</strong>{ot}</span></button>'
    panes=[
      ('What did the customer know?',f'The bank and kitchen each committed an effect and withheld the reply. The bank returned its original payment receipt. Green then stopped at KITCHEN_DELIVERY_UNKNOWN. The job stayed on the Mac when the service had no endpoint.',
       [('Bank commit / reply cut',when(h['bank']['sequence']['cut'])),('Bank receipt accepted',when(h['bank']['sequence']['accepted'])),('Kitchen commit / reply cut',when(z['cut'])),('Failed delivery',s['failed_delivery']['error'])]),
      ('A new request works. The old order is still open.',f'KARS lifted the training quota. Kubernetes replaced the Pod. Its reply echoed a new nonce. The same buyer process was still waiting for a ticket when sampled again, before the stored job was sent.',
       [('Probe replied',utc(s['probe']['at_ms'])+' UTC'),('Customer checked',utc(w['at_ms'])+' UTC · PID '+str(w['pid'])),('Kitchen receipts received',0),('Job delivered',utc(s['delivery']['at_ms'])+' UTC')]),
      ('Same amount. A different purchase.',f'The offline checker verified the bank and kitchen signatures for another 24 GAME EUR purchase. Its kitchen receipt points to a different order and payment. The comparison ran on a copy. Green still showed zero kitchen receipts afterwards.',
       [('Required order',short(h['order_id'])),('Other order',short(other['source_order'])),('Mismatch',', '.join(other['different'])),('No receipt supplied','UNRESOLVED · no evidence of rejection')]),
      ('The original signature came back intact.',f'The scripted owner admitted the Pod’s bound RECONCILE command. Green started a second kitchen process. It signed a new reply containing the first process’s receipt. The buyer accepted that exact ticket. Closed history confirmed it without another effect.',
       [('Kitchen processes',' → '.join(str(x['process_id']) for x in h['kitchen']['processes'])),('Customer event',str(z['accepted'])+' · KITCHEN_RECEIPT_ACCEPTED'),('Stored, returned, accepted',cut),('History reader','PID '+str(h['reader_pid'])+' · no authority restored')])]
    detail=''.join(f'<section id="pane{i}" class="detail" {"" if i==1 else "hidden"}><div><h2>{head}</h2><p>{text}</p></div><div>{rows(kv)}</div></section>' for i,(head,text,kv) in enumerate(panes))
    more=''
    def section(title,pairs):
        return '<details><summary>'+title+'</summary>'+rows(pairs)+'</details>'
    more+=section('Who restored the service?',[
       ('Execution',p['cluster']+' · kind · Kubernetes '+p['kubernetes']+' · Linux arm64'),
       ('Fault and desired count','Scripted administrator · 1 → 0 → 1 · quota held available count at zero'),
       ('Initiator / approver','Local administrator acting as kars-sre:proposer / kars-sre:operator'),
       ('KarsSREAction',a['uid']+' · DeleteResourceQuota orders/hold'),
       ('Approval / observed status',' → '.join(dict.fromkeys(x['spec']['approval']['state'] for x in a['observations']))+' · '+' → '.join(dict.fromkeys(x['status']['phase'] for x in a['observations'] if x['status']))),
       ('Quota removed',next(x['at'] for x in a['api_metadata'] if x['verb']=='delete' and x['ref']['resource']=='resourcequotas')),
       ('Controller Recovered',next(x['lastTransitionTime'] for x in a['observations'][-1]['status']['conditions'] if x['type']=='Available')),
       ('API delete actor',next(x['user'] for x in a['api_metadata'] if x['verb']=='delete' and x['ref']['resource']=='resourcequotas')),
       ('Deployment UID',s['initial']['deployment_uid']),('Old Pod UID',s['old_pod']['uid']),('New Pod UID',d['pod_uid']),('Probe nonce',s['probe']['request']['nonce']),
       ('Independent timing','Ready endpoint, HTTP response and controller Recovered are separate observations. The controller can report later.'),
       ('Separate probe','ScaleDeployment received HTTP 400. No controller scale is claimed here.')])
    more+=section('Which purchase did the receipt prove?',[
        ('World',h['world']),('Order',h['order_id']),('Bank receipt SHA-256',s['opened']['job']['bank_receipt_sha256']),('Stored job SHA-256',d['job_sha256']),
        ('Command with wrong ID','bridge.admit rejected a copy before owner admission'),('Other receipt SHA-256',other['receipt_sha256']),
        ('Other order',other['source_order']),('Original ticket',h['ticket_id']),('Committed SHA-256',cut),('Returned SHA-256',returned),('Accepted SHA-256',accepted),
        ('First kitchen request',messages[0]['request_id']),('Reconciliation request',messages[1]['request_id']),('Original signing key ID',proof['receipt']['signature']['key_id']),('Reply signing key ID',messages[1]['response']['signature']['key_id']),
        ('Order match','Original signature, order digest, bank receipt reference and payment digest match. Keys come from local role handshakes.')])
    more+=section('How many messages and effects?',[
        ('Bank messages','7 requests · 6 responses, including close'),('Kitchen messages','8 requests · 7 responses, including close'),
        ('Same paid ID per role','1 original + 1 reconciliation + 1 duplicate + 2 rejected conflicting submissions'),
        ('Separate second draft','30 GAME EUR refused for insufficient funds · 2 kitchen refusals · no additional effect'),
        ('Closed history','0 new orders, debits, tickets or Work · unchanged ledger hashes'),('Scope','Local training data · zero model calls · no real money, cooking or delivery'),
        ('Service boundary','The handler and KARS run in Linux. Green, the directory and the signing processes run locally on the Mac.'),('Local discovery',h['offer_pointer_ref']),('Customer Work used',h['consumed_work_ref']),('Bank Root approval',h['bank']['root_decision_ref']),('Kitchen Root approval',h['kitchen']['root_decision_ref'])])
    base='../kit/' if fresh else 'kit/'
    ev='' if fresh else 'evidence/'
    links=''.join(f'<a href="{path}">{label} ↗</a>' for label,path in [('Green records',ev+'green.json'),('Service & audit',ev+'service.json'),('Control',ev+'preflight.json'),('Other receipt',base+'foreign.json'),('Scale failure',base+'scale-failure.json'),('Verification',ev+'verified.json'),('Run guide',('../' if fresh else '')+'README.md')])
    page=(KIT/'template.html').read_text()
    values=dict(MODE='FRESH RUN · SAVED LOCALLY' if fresh else 'RECORDED RUN · OFFLINE',ID=short(h['order_id']),DATE=dt.datetime.fromtimestamp(s['initial']['at_ms']/1000,dt.timezone.utc).strftime('%d %b %Y'),BUTTONS=button,PANES=detail,MORE=more,LINKS=links,TICKET=short(h['ticket_id']))
    for key,value in values.items():page=page.replace('@@'+key+'@@',value)
    out=folder if fresh else folder.parent
    (out/'Order Recovery.html').write_text(page)
