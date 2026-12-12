"""Program the owner's decisions through the stock private loopback cockpit."""
import http.client, select, copy
from prepare import *

class Green:
    def __init__(self,work):
        self.work=work
        self.store=work/'world'
        code=work/'runtime'/foundation.APP
        need(not self.store.exists(),'A new world directory is required')
        with (work/'cockpit.err').open('xb') as err:
            self.proc=sp.Popen(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network-outbound)',
               code/'.venv-pilot/bin/python','-I','-S','-B',code/'config/world_cli.py','--browser',self.store],
               stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=err,cwd=code,env=env(work))
        need(select.select([self.proc.stdout],[],[],65)[0],'No cockpit launch line')
        m=re.fullmatch(r'Radik Cockpit · local reopen link http://127[.]0[.]0[.]1:([0-9]+)/#([a-zA-Z0-9_-]{43})',
             self.proc.stdout.readline(500).decode().strip())
        need(m,'Cockpit did not start. See private cockpit.err')
        self.port,self.token=int(m[1]),m[2]
    def api(self,op='state',**obj):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)
        try:
            read_only=op=='state'
            c.request('GET' if read_only else 'POST','/api/'+op,None if read_only else raw(obj),
                {'Content-Type':'application/json','X-Radik-Session':self.token,'Origin':f'http://127.0.0.1:{self.port}'})
            res=c.getresponse()
            data=json.loads(res.read())
            need(res.status==200,(op,res.status,data.get('error')))
            return data
        finally:c.close()
    def close(self):
        if self.proc.poll() is None:
            self.api('quit')
            need(self.proc.wait(timeout=65)==0,'cockpit process did not close cleanly')
    def until(self,status):
        def poll():
            game=self.api()['game']
            need(game['status'] not in ('FAILED_NO_AUTOMATIC_RETRY','CLOSED_BY_OPERATOR_NO_RETRY'),(game['status'],game.get('error_class')))
            return game if game['status']==status else None
        return wait(poll,130)
    def confirm(self,amount):
        prompt=self.until('WAITING_CONFIRM')['prompt']
        need((prompt['amount_minor'],prompt['quantity'],prompt['currency'],prompt['item'])==(amount,2,'GAME_EUR','margherita'),'unexpected draft')
        self.api('game_confirm',intent=prompt)
        return dict(at_ms=stamp(),prompt=prompt)
    def waiting(self):
        g=self.api()['game']
        need(g['status']=='UNKNOWN_DELIVERY' and g['pending']==self.pending and not g['kitchen_receipts'],'buyer no longer pending')
        keys,=[e for e in g['events'] if e.get('name')=='customer' and e.get('event',{}).get('kind')=='PUBLIC_KEYS']
        event,=[e for e in g['events'] if e.get('name')=='customer' and e.get('event',{}).get('kind')=='KITCHEN_DELIVERY_UNKNOWN']
        need(event['event']['pending']==self.pending and not any(e.get('name')=='kitchen2' for e in g['events']),'unexpected kitchen restart')
        pid=keys['event']['process_id']
        os.kill(pid,0)
        return dict(at_ms=stamp(),pid=pid,pending=g['pending'],seq=event['sequence'],status=g['status'],kitchen_receipts=0)
    def begin(self):
        self.api('world_new')
        consent=self.confirm(2400)
        bank=self.until('UNKNOWN_DELIVERY')['pending']
        need(bank['reconcile_only'] and not bank['new_intent_allowed'],'bank delivery state')
        self.api('game_reconcile',order_id=bank['order_id'])
        game=self.until('UNKNOWN_DELIVERY')
        self.pending=p=game['pending']
        need(p['state']=='KITCHEN_UNKNOWN_DELIVERY' and p['bank_state']=='POSTED' and p['order_id']==bank['order_id'] and
          not p['receipt_received'] and p['reconcile_only'] and not p['new_intent_allowed'],'kitchen delivery state')
        (folder,row),=foundation.folders(self.store,1)
        self.order=read(folder/'bank/wire_epoch_1/received_001.json')['value']['value']['order']
        need(self.order['run_id']==row['world_id'] and self.order['order_id']==p['order_id'] and
               sha(raw(game['receipts'][0]['receipt']))==p['bank_receipt_sha256'],'pending order binding')
        self.job=dict(run_id=row['world_id'],order_id=p['order_id'],bank_receipt_sha256=p['bank_receipt_sha256'])
        save(self.work/'job.json',self.job)
        return dict(consent=consent,bank=bank,job=self.job,held=self.waiting())
    def finish(self,reply,uid,nonce):
        job=read(self.work/'job.json')
        need(job==self.job,'changed durable job')
        accepted=admit(reply,job,uid,nonce)
        final=self.waiting()
        need(final['pending']['order_id']==accepted['order_id'],'not the pending order')
        self.api('game_reconcile',order_id=accepted['order_id'])
        sent=stamp()
        second=self.confirm(3000)
        self.until(foundation.PASS)
        self.api('world_close')
        def closed():
            w=self.api()['world']
            need(not w.get('error'),'world close refused')
            return not w['busy'] and w['worlds'][0]['state']=='CLOSED'
        wait(closed)
        return dict(owner_command=accepted,just_before=final,at_ms=sent,second=second,closed_ms=stamp())

def admit(reply,job,uid,nonce):
    need(reply['path']=='/job' and reply['nonce']==nonce and reply['pod_uid']==uid,'incorrect handler')
    need(reply['job_sha256']==sha(raw(job)) and reply['command']==dict(kind='RECONCILE',**job),'command does not match the durable job')
    return dict(kind=reply['command']['kind'],order_id=reply['command']['order_id'])

def exchange(l,green):
    ns='orders'
    s=dict(initial=l.ready(ns),clock_sample=dict(at_ms=stamp(),monotonic_ns=time.monotonic_ns()))
    s['old_pod']=l.pod(ns)
    s['old_probe']=l.call(ns,s['initial']['ready'][0])
    s['old_log']=json.loads(wait(lambda:l.k('-n',ns,'logs','deployment/handler'),12))
    need(s['old_log']==s['old_probe']['response'],'original handler log')
    s['zero']=l.fault(ns)
    print('No handler. Starting Green and reconciling the bank.',flush=True)
    s['opened']=green.begin()
    s['down_at_order']=l.snapshot(ns)
    need(not s['down_at_order']['pods'] and not s['down_at_order']['desired'],'handler returned before fault test')
    s['failed_delivery']=l.call(ns,job=read(l.work/'job.json'))
    print('Pending job persisted. The customer is waiting.',flush=True)
    s['hold']=l.block(ns)
    s['blocked']=l.call(ns)
    a=l.action(ns,'DeleteResourceQuota',green.waiting)
    need(a['observations'][-1]['status']['phase'] in ('Applied','Recovered'),'KARS did not apply')
    s['restored']=l.ready(ns)
    uid=s['restored']['ready'][0]
    need(uid!=s['initial']['ready'][0],'original Pod still present')
    s['new_pod']=l.pod(ns)
    s['probe']=l.call(ns,uid)
    s['overlap']=green.waiting()
    save(l.work/'overlap.json',s)
    print('Service recovered / Order unresolved.',flush=True)
    s['delivery']=l.call(ns,uid,read(l.work/'job.json'))
    reply=s['delivery']['response'];nonce=s['delivery']['request']['nonce']
    def received():
        rows=l.k('logs','-n',ns,'deployment/handler').splitlines()
        return [json.loads(x) for x in rows] if len(rows)>=2 else None
    s['handler_log']=wait(received,12)
    need(s['handler_log']==[s['probe']['response'],reply],'handler log did not confirm the two requests')
    wrong=copy.deepcopy(reply)
    wrong['command']['order_id']=read(KIT/'foreign.json')['order']['order_id']
    try:admit(wrong,green.job,uid,nonce)
    except RuntimeError as error:
        need(str(error)=='command does not match the durable job','incorrect refusal')
        s['wrong_command']=dict(checker='bridge.admit (copy)',submitted=wrong,refusal=str(error))
    else:raise RuntimeError('foreign command accepted')
    save(l.work/'test.json',dict(order=green.order,pending=green.pending))
    s['challenge']=json.loads(cmd('node',KIT/'proof.mjs',l.work/'test.json'))
    s['still_waiting']=green.waiting()
    save(l.work/'before-command.json',s)
    print('Other order authenticated and refused. Admitting the original inquiry.',flush=True)
    s['owner']=green.finish(reply,uid,nonce)
    s['action']=l.inspect(ns,a)
    save(l.work/'exchange.json',s)
    return s
