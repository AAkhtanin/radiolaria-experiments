// No network or executable input from the record directory. The external ZIP hash
// and the source of the public keys are separate trust assumptions.
import {read,hash,eq,signed,assess,checkPair,without} from './proof.mjs'
import assert from 'node:assert/strict'
import {join} from 'node:path'
const dir=process.argv[2]
const old=read(new URL('foreign.json',import.meta.url))
const scale=read(new URL('scale-failure.json',import.meta.url))
const controller='system:serviceaccount:kars-system:kars-controller'
const image='ghcr.io/azure/kars-controller@sha256:0d7dc33c033e72001249cb0ba0775b75c92fc80385255bde9c2cbdf38849e00f'
const digestFormat=/^[a-f0-9]{64}$/
function only(list,test) {
  const found=list.filter(test)
  eq(found.length,1,'expected exactly one record of '+test)
  return found[0]
}
function ordered(items){
  assert(items.every((x,i)=>Number.isSafeInteger(x)&&(!i||x>=items[i-1])),'missing or out-of-order readings')
}
function evidence(action,ns,type){
  const {uid,name,observations:t,api_metadata:api,logs}=action
  assert(/^[a-f0-9-]{36}$/.test(uid))
  eq(name,'sre-action-'+ns)
  eq(t[0].spec.approval.state,'Pending')
  eq(t[0].spec.action,{type,params:type==='DeleteResourceQuota'?{namespace:ns,name:'hold'}:{namespace:ns,name:'handler',replicas:1}})
  for(const a of t.slice(1))eq(a.spec,{...t[0].spec,approval:{state:'Approved'}})
  ordered(t.map(a=>a.at_ms))
  assert(logs.some(l=>l.fields.action===name && l.fields.message==='Reconciling KarsSREAction'))
  const auth=only(api,e=>e.ref.name===name&&e.verb==='create')
  const decision=only(api,e=>e.ref.name===name&&e.verb==='patch'&&!e.ref.subresource)
  for (const [e,actor,code] of [[auth,'proposer',201],[decision,'operator',200]]){
    eq(e.ref.resource,'karssreactions');eq(e.ref.namespace,'kars-sre')
    eq(e.actingAs,'system:serviceaccount:kars-sre:'+actor)
    eq(e.user,'kubernetes-admin');eq(e.code,code)
  }
  const status=api.filter(e=>e.ref.name===name&&e.ref.subresource==='status')
  assert(status.length&&status.every(e=>e.user===controller&&!e.actingAs&&e.code===200))
  const write=only(api,e=>e.user===controller&&e.ref.namespace===ns)
  assert(api.indexOf(auth)<api.indexOf(decision)&&api.indexOf(decision)<api.indexOf(write)&&api.indexOf(write)<api.indexOf(status[0]))
  eq(write.actingAs,null)
  const last=t.at(-1).status
  if(type==='ScaleDeployment'){
    eq([write.verb,write.ref.subresource,write.code,last.phase],['patch','scale',400,'Failed'])
    assert(last.conditions.some(c=>c.message.includes('invalid object type')))
    eq(action.before_approval.desired,0)
  } else {
    eq([write.verb,write.ref.resource,write.ref.name,write.code],['delete','resourcequotas','hold',200])
    assert(logs.some(l=>l.fields.message==='DeleteResourceQuota executed'&&l.fields.ns===ns&&l.fields.name==='hold'))
    assert(['Recovered','Applied'].includes(last.phase))
    if(last.phase==='Recovered')assert(last.conditions.some(c=>c.type==='Available'&&c.status==='True'))
    const scales=api.filter(e=>e.ref.subresource==='scale')
    eq(scales.length,2)
    assert(scales.every(e=>e.user==='kubernetes-admin'&&!e.actingAs&&e.code===200&&e.ref.uid===action.before_approval.deployment_uid&&api.indexOf(e)<api.indexOf(auth)))
  }
}
function service(s,ns){
  const a=s.before||s.initial,z=s.zero,b=s.hold.state,n=s.restored,p=s.action.before_approval
  for(const r of [z,b,n,p])eq(r.deployment_uid,a.deployment_uid)
  for(const r of [z,b,p])eq([r.available,r.ready,r.pods],[0,[],[]])
  eq([a.desired,z.desired,b.desired,p.desired,n.desired],[1,0,1,1,1])
  eq(s.hold.hard,{pods:'0'})
  assert(s.hold.failed_create.includes('exceeded quota: hold'))
  for(const [r,probe] of [[a,s.old_probe||s.initial],[n,s.probe]]){
    eq([r.available,r.ready.length],[1,1]);eq(r.ready,r.pods)
    eq(probe.response.pod_uid,r.ready[0]);eq(probe.response.path,'/probe')
    eq(probe.request.nonce,probe.response.nonce)
    assert(/^[0-9a-f]{32}$/.test(probe.request.nonce))
  }
  assert(a.ready[0]!==n.ready[0]&&(s.old_probe||s.initial).request.nonce!==s.probe.request.nonce)
  assert((s.blocked||s.down).error.includes('no endpoints available'))
  evidence(s.action,ns,'DeleteResourceQuota')
  ordered([a.at_ms,(s.old_probe||s.initial).at_ms,z.at_ms,b.at_ms,(s.blocked||s.down).at_ms,s.action.observations[0].at_ms,p.at_ms,s.action.observations[1].at_ms,n.at_ms,s.probe.at_ms])
}
function game(g){
  const r=g.result,h=g.history,[o,other]=r.orders
  const k=checkPair({order:o,bank:g.bank.receipt,kitchen:g.kitchen.receipt,bank1:g.keys.bank1,kitchen1:g.keys.kitchen1})
  eq(h.build,'f184ecd64a8310d5b7b5cb71c356148aed15334a31faf1647f5db42251b64365')
  eq(h.files,1156)
  eq([r.status,h.history,r.controlled_owner_input],['PASS_PIZZERIA_FULFILLMENT_ROUTE','PASS_FRESH_FULFILLMENT_READBACK',false])
  eq([r.auth_calls,r.model_calls,r.provider_calls,r.real_orders,r.real_bank_actions],[0,0,0,0,0])
  eq([o.order_id,o.run_id,o.run_id,o.consumed_work_ref,o.offer_pointer_ref],[h.order_id,r.run_id,h.world,h.consumed_work_ref,h.offer_pointer_ref])
  eq([h.initial_minor,h.output.unit_price_minor,h.output.quantity,h.output.amount_minor,h.ticket_id],[3000,1200,2,2400,k.ticket_id])
  assert(g.drs.candidates.some(x=>x.record_id===o.offer_pointer_ref&&!x.action_permission_granted))
  eq(g.drs.authority_boundary.resolver_called_network,false)
  eq([r.game_debits,r.kitchen_tickets,r.final_balance_minor,r.native_work_count],[1,1,600,4])
  eq([h.refs.balance,h.refs.debits,h.refs.tickets],[600,1,1])
  eq(g.bank.cut.account,{currency:'GAME_EUR',debits:1,total_debit_minor:2400,balance_minor:600})
  eq(g.kitchen.cut.counts,{reservations:1,tickets:1})
  eq(g.kitchen.cut.ticket_id,k.ticket_id)
  eq(h.history_checks,{authority_restored:false,database_exact:true,new_orders:0,new_debits:0,new_kitchen_tickets:0,new_work:0,provider_calls:0})
  eq(h.before,h.after)
  eq(h.processes.length,7)
  assert(h.processes.every(p=>p.exit_code===0&&p.group_closed&&p.reaped))
  eq(other.amount_minor,3000);eq(other.run_id,o.run_id)
  assert(other.order_id!==o.order_id)
  eq('gameorder:'+hash(without(other,'order_id')),other.order_id)
  ordered(g.events.map(e=>e.at_ns))
  for(const role of ['bank','kitchen']){
    const isK=role==='kitchen',d=g[role],proof=h[role],w=d.messages
    const key=g.keys[role+'2'],root=isK?o.payee:o.bank,scope=isK?'KITCHEN':'GAME'
    const policy=isK?'2127dc0c31147c886c93fc5eba8cc38f0928af1206b44d97475ac552be9171b6':'a01891df53d5d8ce87c9249ef55abb1ba5c8fcb251e0d758fdd2c61ea64a6907'
    eq([proof.executor_starts,proof.decision,proof.execution,proof.root],[1,'ACCEPT','PASS',root])
    for(const f of ['root_decision_ref','packet_ref','native_receipt_ref'])eq(d.receipt.value[f],proof[f])
    assert(digestFormat.test(h.before[role]))
    for(const [i,p] of proof.processes.entries()){
      const name=role+(i+1)
      eq([p.epoch,p.key_id,p.process_id],[i+1,g.keys[name].key_ids[0],only(h.processes,x=>x.name===name).pid])
    }
    assert(proof.processes[0].process_id!==proof.processes[1].process_id&&proof.processes[0].key_id!==proof.processes[1].key_id)
    const seq=proof.sequence
    const restart=only(g.events,e=>e.event==='process_started'&&e.role===role+'2')
    assert(Math.max(seq.cut,seq.unknown)<restart.seq&&restart.seq<seq.accepted)
    for(const [field,kind] of [['cut','ACK_CUT'],['unknown','DELIVERY_UNKNOWN'],['accepted','RECEIPT_ACCEPTED']]){
      const e=g.events[seq[field]-1]
      eq([e.seq,e.event,e.role],[seq[field],(isK?'KITCHEN_':'')+kind,field==='cut'?role+'1':'customer'])
    }
    eq([d.cut.order_id,d.cut.after_durable_commit,d.cut.response_sent],[o.order_id,true,false])
    for(const pin of [d.cut.receipt_sha256,proof.original_sha256,proof.recovered_sha256,proof.consumer_sha256,h.refs[role+'_receipt_sha256']])eq(hash(d.receipt),pin,'receipt digest')
    eq(d.receipt,d.customer,'accepted receipt changed');eq(d.receipt,d.history)
    const op=isK?'ACCEPT':'POST'
    eq(w.map(m=>m.op),[op,'RECONCILE',op,op,op,op,...(isK?[op]:[]),'CLOSE'])
    eq(w[0].response,null);eq(w[0].order_id,o.order_id)
    eq(new Set(w.map(m=>m.request_id)).size,w.length)
    const req=signed(w[1].request,g.keys.customer,scope+'_REQUEST',policy,o.payer)
    eq(req.request_id,(isK?'kitchenrequest:':'gamerequest:')+hash(without(req,'request_id')))
    eq([req.op,req.order,req.request_id,req.policy_sha256,req.deadline-req.issued_at],['RECONCILE',o,proof.request_id,policy,60])
    eq(hash(w[1].request),w[1].request_sha256)
    eq(req[isK?'merchant_key_id':'bank_key_id'],key.key_ids[0])
    if(isK)eq(req.bank_receipt,g.bank.receipt)
    for(const [i,m] of w.entries()){
      if(!i)continue
      const v=signed(m.response,key,scope+'_RESPONSE',policy,root)
      eq([v.request_ref,v.epoch,v.order_id],[m.request_id,2,m.order_id])
      if(i===w.length-1){eq(v.state,'CLOSED');continue}
      eq(v.order_id,i<5?o.order_id:other.order_id)
      if(i<=2){
        eq(v.duplicate,true);eq(v.receipt,d.receipt,'original not returned')
        eq(v.state,isK?'TICKET_ISSUED':'POSTED')
      } else if(i<=4)eq(v.state,'REFUSED_ORDER_ID_CONFLICT')
      else if(isK)eq(v.state,'REFUSED_PAYMENT')
      else {
        const refusal=signed(v.receipt,key,'GAME_RECEIPT',hash(other),root)
        eq([refusal.order_id,refusal.reason,refusal.state,refusal.balance_after_minor],[other.order_id,'INSUFFICIENT_GAME_FUNDS','REFUSED',600])
      }
    }
  }
}
function bridge(s,g){
  const [order]=g.result.orders,job={run_id:order.run_id,order_id:order.order_id,bank_receipt_sha256:hash(g.bank.receipt)}
  const pending=s.opened.held.pending
  eq(s.opened.job,job);eq(s.failed_delivery.request.job,job)
  assert(s.failed_delivery.error.includes('no endpoints available'))
  eq(s.opened.bank.request_ref,g.bank.messages[0].request_id)
  eq(s.opened.bank.order_id,order.order_id)
  eq(s.opened.consent.prompt.intent_id,order.intent_id)
  eq(s.owner.second.prompt.intent_id,g.result.orders[1].intent_id)
  eq([pending.state,pending.order_id,pending.bank_receipt_sha256,pending.bank_receipt_id,pending.receipt_received,pending.bank_state,pending.new_intent_allowed,pending.reconcile_only],
    ['KITCHEN_UNKNOWN_DELIVERY',order.order_id,job.bank_receipt_sha256,g.bank.receipt.value.receipt_id,false,'POSTED',false,true])
  const customer=only(g.history.processes,p=>p.name==='customer')
  for(const w of [s.opened.held,s.action.waiting,s.overlap,s.still_waiting,s.owner.just_before]){
    eq(w.pending,pending)
    eq([w.pid,w.seq,w.status,w.kitchen_receipts],[customer.pid,g.history.kitchen.sequence.unknown,'UNKNOWN_DELIVERY',0])
  }
  const {request:q,response:r}=s.delivery
  eq(s.old_log,s.old_probe.response)
  eq([s.down_at_order.deployment_uid,s.down_at_order.pods,s.down_at_order.desired],[s.zero.deployment_uid,[],0])
  for(const [pod,service] of [[s.old_pod,s.initial],[s.new_pod,s.restored]]){
    eq(pod.uid,service.ready[0]);eq(pod.token_mount,false)
    eq(pod.image,'docker.io/library/python@sha256:af1cafd27effb3b1c7c4ad8b459f118371b5d216d4659a3e68a7b5aae65b517f')
    assert(pod.image_id.endsWith(pod.image.split('@')[1]))
  }
  eq(s.old_pod.replica_set,s.new_pod.replica_set)
  eq(s.action.observations.at(-1).status.phase,'Recovered')
  eq(s.handler_log,[s.probe.response,r])
  eq([q.job,r.path,r.nonce,r.pod_uid,r.job_sha256],[job,'/job',q.nonce,s.restored.ready[0],hash(job)])
  eq(new Set([s.old_probe.request.nonce,s.probe.request.nonce,q.nonce,s.failed_delivery.request.nonce]).size,4)
  eq(r.command,{kind:'RECONCILE',...job})
  eq(s.wrong_command.submitted,{...r,command:{...r.command,order_id:old.order.order_id}})
  eq(s.wrong_command.refusal,'command does not match the durable job')
  eq(s.owner.owner_command,{kind:'RECONCILE',order_id:order.order_id})
  eq(s.challenge.missing,assess(null,order,pending))
  const other=assess(old,order,pending)
  eq(other,s.challenge.other)
  eq([other.outcome,other.reason,other.amount_minor],['UNRESOLVED','WRONG_ORDER',2400])
  assert(other.different.includes('order_id')&&other.different.includes('bank_receipt_sha256'))
  eq(assess({order,bank:g.bank.receipt,kitchen:g.kitchen.receipt,bank1:g.keys.bank1,kitchen1:g.keys.kitchen1},order,pending).outcome,'MATCH')
  ordered([s.zero.at_ms,s.opened.consent.at_ms,s.opened.held.at_ms,s.down_at_order.at_ms,s.failed_delivery.at_ms,s.hold.state.at_ms,s.action.before_approval.at_ms,s.action.waiting.at_ms,s.action.observations[1].at_ms,s.restored.at_ms,s.probe.at_ms,s.overlap.at_ms,s.delivery.at_ms,s.still_waiting.at_ms,s.owner.just_before.at_ms,s.owner.at_ms,s.owner.second.at_ms,s.owner.closed_ms,g.history.read_ms])
}
function verify(s,g,p){
  eq(p.controller.image,image)
  assert(p.controller.image_id.endsWith(image.split('@')[1]))
  eq(p.controller.service_account,'kars-controller')
  assert(p.cluster!==scale.cluster)
  evidence(scale.action,'probe','ScaleDeployment')
  eq(scale.after.desired,0)
  service(p.canary,'canary')
  service(s,'orders')
  assert(p.canary.action.uid!==s.action.uid&&p.canary.probe.at_ms<s.initial.at_ms)
  game(g);bridge(s,g)
}
try{
  const s=read(join(dir,'service.json')),g=read(join(dir,'green.json')),p=read(join(dir,'preflight.json'))
  verify(s,g,p)
  const tests=[]
  for(const change of ['ticket count','signature','substituted receipt','audit identity','premature closure']){
    const copy=structuredClone(g),svc=structuredClone(s)
    if(change==='ticket count')copy.result.kitchen_tickets=2
    if(change==='signature')copy.kitchen.messages[1].response.signature.signature_hex='00'.repeat(64)
    if(change==='substituted receipt')copy.kitchen.customer=old.kitchen
    if(change==='audit identity')only(svc.action.api_metadata,e=>e.ref.resource==='resourcequotas'&&e.verb==='delete').user='kubernetes-admin'
    if(change==='premature closure')svc.overlap.kitchen_receipts=1
    eq(copy.result.status,'PASS_PIZZERIA_FULFILLMENT_ROUTE')
    assert.throws(()=>verify(svc,copy,p),assert.AssertionError)
    tests.push(change)
  }
  verify(s,g,p)
  console.log(JSON.stringify({status:'VERIFIED',cluster:p.cluster,action:s.action.uid,phase:s.action.observations.at(-1).status.phase,
    order:g.history.order_id,ticket:g.history.ticket_id,debits:g.result.game_debits,tickets:g.result.kitchen_tickets,
    balance_minor:g.result.final_balance_minor,foreign:s.challenge.other.reason,receipt:hash(g.kitchen.receipt),
    rejected_copies:tests,original_rechecked:true},null,2))
}catch(e){console.error('REFUSED',e.stack.slice(0,950));process.exitCode=1}
