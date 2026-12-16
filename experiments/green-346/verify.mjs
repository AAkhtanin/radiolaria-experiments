import {readFileSync} from 'node:fs'
import {createHash,createPublicKey,verify,X509Certificate} from 'node:crypto'
import assert from 'node:assert/strict'

function canonical(x) {
  if (x===null || typeof x!=='object') return JSON.stringify(x)
  if (Array.isArray(x)) return '['+x.map(canonical).join(',')+']'
  return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}'
}
const sha=b=>createHash('sha256').update(b).digest('hex')
const digest=x=>sha(canonical(x))
const omit=(x,k)=>Object.fromEntries(Object.entries(x).filter(([field])=>field!==k))
function frame(tag,x) {
  const t=Buffer.from(tag), b=Buffer.from(canonical(x)), n=Buffer.alloc(4), size=Buffer.alloc(8)
  n.writeUInt32BE(t.length)
  size.writeBigUInt64BE(BigInt(b.length))
  return Buffer.concat([Buffer.from('HEDGEHOG_KERNEL_V01\0'),n,t,size,b])
}
function ed(doc,anchor,purpose,policy) {
  const {commitment:c,signature:s,value:v}=doc
  assert.equal(s.algorithm,'Ed25519')
  assert.equal(c.artifact_hash,digest(v))
  assert.equal(c.manifest_hash,digest(policy))
  assert.equal(c.commitment_scope,'gate5:'+purpose+':v01')
  for (const k of ['key_id','commitment_id','owner_root_id','transaction_id']) assert.equal(s[k],c[k])
  assert.deepEqual(anchor.key_ids,[c.key_id])
  assert.deepEqual(anchor.root_ids,[c.owner_root_id])
  const pk=anchor.public_key_hexes[0]
  assert.equal(c.key_id,sha(frame('hedgehog.kernel.root_key_id.v01',
    {algorithm:'Ed25519',root_id:c.owner_root_id,public_key_hex:pk})))
  const h=sha(frame('hedgehog.kernel.root_commitment.v01',c))
  assert.equal(h,s.commitment_hash)
  const key=createPublicKey({key:Buffer.from('302a300506032b6570032100'+pk,'hex'),type:'spki',format:'der'})
  assert(verify(null,Buffer.from(h,'hex'),key,Buffer.from(s.signature_hex,'hex')))
  return v
}
const distinct = new Set()
for (const run of ['run-1','run-2']) {
  const bytes=name=>readFileSync(new URL('./'+run+'/'+name,import.meta.url),'utf8')
  const get=name=>JSON.parse(bytes(name+'.json'))
  const z=get('pause-status'), start=get('pause-start'), reopen=get('pause-reopen')
  const q=ed(z.request,z.anchors.customer,'GAME_REQUEST',z.policy)
  const a=ed(z.reply,z.anchors.bank,'GAME_RESPONSE',z.policy)
  assert.equal(q.op,'RECONCILE')
  assert.equal(q.policy_sha256,digest(z.policy))
  assert.equal(q.bank_key_id,z.anchors.bank.key_ids[0])
  assert.equal(q.request_id,'gamerequest:'+digest(omit(q,'request_id')))
  assert.equal(q.order.order_id,'gameorder:'+digest(omit(q.order,'order_id')))
  assert.equal(a.request_ref,q.request_id)
  assert.equal(a.order_id,q.order.order_id)
  assert.equal(a.bank,z.anchors.bank.root_ids[0])
  assert.equal(a.recipient,z.anchors.customer.root_ids[0])
  assert.equal(q.recipient,a.bank)
  assert.equal(q.payer,a.recipient)
  assert.equal(a.state,'UNKNOWN_NO_RETRY')
  assert.equal(a.reason,'RESERVATION_HAS_NO_FINAL_OUTCOME')
  assert.equal(a.receipt,null)
  assert.equal(z.effect,false)
  assert.equal(z.policy.real_money,false)
  assert.deepEqual(z.bank_scope,['READ_GAME_OUTCOME'])
  assert.deepEqual(start,reopen)
  assert.deepEqual(reopen.snapshot,z.before)
  assert.deepEqual(z.before,z.after)
  assert.equal(z.before.account.debits,0)
  assert.equal(z.before.orders.length,1)
  const row=z.before.orders[0]
  assert.deepEqual(row.order,q.order)
  assert.equal(row.state,'RESERVED')
  assert.equal(row.receipt,null)
  assert.equal(row.reservation,start.entry.reservation)
  assert.equal(start.entry.state,row.state)
  assert.equal(start.entry.receipt,null)
  distinct.add(q.order.order_id)
  console.log(run,'reserved, no debit, signed reply',a.state,a.reason)

  const pub=get('public')
  const trace=bytes('observer.jsonl').trim().split('\n').map(x=>JSON.parse(x))
  const all=e=>trace.filter(r=>r.event===e)
  const event=e=>{const rows=all(e);assert.equal(rows.length,1);return rows[0]}
  function signed(doc,role,kind) {
    const c=new X509Certificate(pub[role].certificate)
    assert.equal(sha(c.raw),pub[role].signer)
    assert.equal(doc.value.issuer,pub[role].signer)
    assert.equal(doc.purpose,kind==='terms'?'estimate.terms':'green.training.print.v01.'+kind)
    assert(verify('sha256',Buffer.from(canonical(omit(doc,'signature'))),c.publicKey,Buffer.from(doc.signature,'hex')))
    return doc.value
  }
  const recorded=event('freeze_both').expected
  assert(trace.indexOf(event('freeze_both')) < trace.indexOf(all('sender_call')[0]))
  assert.deepEqual(all('sender_call').map(x=>x.label),['A','B'])
  assert.deepEqual(all('visibility').map(x=>x.visible),[[],['B'],['A','B']])
  const originals={},bindings={},debits={}
  for (const [i,label] of ['A','B'].entries()) {
    const cmd=get(label),w=signed(cmd,'buyer','command')
    const grant=signed(w.decision,'buyer','decision'),s=grant.scope
    const offer=signed(w.terms,'printer','terms')
    assert(offer.training && grant.approved)
    assert.equal(offer.case,s.case)
    assert.equal(s.offer,digest(w.terms))
    assert.equal(s.amount,40)
    assert.equal(s.print_minor,s.amount)
    assert.equal(offer.total_minor,s.amount)
    assert.equal(s.currency,'EUR')
    assert.equal(s.printer,pub.printer.signer)
    assert.equal(w.kind,'print_debit')
    assert.equal(w.receiver,pub.bank.signer)
    assert.equal(w.operation,s.refs.print_debit)
    const b={operation:w.operation,kind:w.kind,body_sha256:digest(cmd),owner:w.issuer,
      receiver:w.receiver,beneficiary:s.printer,case:s.case,intent:s.intent,estimate:s.estimate,
      currency:s.currency,amount:s.amount,grant:digest(w.decision),offer:s.offer}
    const call=all('sender_call')[i]
    assert.equal(call.op,b.operation)
    assert.equal(call.body,b.body_sha256)
    bindings[label]=b
    assert.deepEqual(b,recorded[i])
    const doc=get(label+'-receipt'),receipt=signed(doc,'bank','receipt')
    assert.deepEqual(receipt.binding,b)
    assert.equal(receipt.effect.state,'POSTED')
    assert.equal(receipt.effect.debit,40)
    const committed=all('receiver_committed')[i]
    assert.equal(committed.label,label)
    assert.equal(committed.receipt,digest(doc))
    originals[label]=doc
    debits[b.operation]=40
    distinct.add(w.operation)
  }
  for (const k of ['operation','grant','case']) assert.notEqual(bindings.A[k],bindings.B[k])
  assert.notEqual(originals.A.value.id,originals.B.value.id)
  for (const k of ['owner','receiver','beneficiary','amount','currency']) assert.equal(bindings.A[k],bindings.B[k])
  const state=event('originals_saved').owner
  assert.equal(state.balance.opening,100)
  assert.deepEqual(state.balance.print_debits,debits)
  assert.deepEqual(Object.fromEntries(state.debits),debits)
  assert.deepEqual(Object.fromEntries(state.originals),Object.fromEntries(Object.keys(debits).map(k=>[k,'print_debit'])))
  assert.equal(state.debits.length,2)
  assert.equal(state.originals.length,2)
  assert.equal(state.posted,20)
  for(const e of ['after_process_restart','none_visible','only_B_visible','both_visible']) assert.deepEqual(event(e).owner,state)
  const names=['B-only','A-both','B-both']
  const reads=all('read_only')
  assert.deepEqual(reads.map(x=>x.label),names)
  const responses={}
  for (const [i,name] of names.entries()) {
    const r=get(name+'-status'), key=name[0]
    const req=signed(r.query,'buyer','lookup'),reply=signed(r.reply,'bank','status')
    assert.equal(reply.query,digest(r.query))
    for(const k of ['operation','body_sha256']) {
      assert.equal(req[k],bindings[key][k])
      assert.equal(reply[k],req[k])
    }
    assert.equal(reply.state,'CONFIRMED')
    assert.equal(reads[i].state,reply.state)
    assert.equal(reads[i].receipt,digest(reply.receipt))
    assert.deepEqual(reply.receipt,originals[key])
    responses[name]=reply
    assert.deepEqual(reply.account.print_debits,debits)
    assert.equal(reply.account.posted,20)
  }
  // Use only the pre-recorded target and the signed replies presented at this stage.
  // This projection is an offline check. It is not a new status returned by Green.
  function evidenceFor(target,visible) {
    const debitLine=visible.some(r=>r.account.print_debits[target.operation]===target.amount)
    const receipts=visible.filter(r=>canonical(r.receipt.value.binding)===canonical(target))
                          .map(r=>digest(r.receipt))
    return {debitLine,receipts}
  }
  const bOnly=[responses['B-only']]
  const both=[responses['A-both'],responses['B-both']]
  for (const k of ['A','B']) {
    const expected=digest(originals[k])
    assert.deepEqual(evidenceFor(bindings[k],[]),{debitLine:false,receipts:[]})
    assert.deepEqual(evidenceFor(bindings[k],bOnly),{debitLine:true,receipts:k==='B'?[expected]:[]})
    for (const pair of [both,[...both].reverse()]) {
      assert.deepEqual(evidenceFor(bindings[k],pair),{debitLine:true,receipts:[expected]})
    }
  }
  console.log(run,'B-only: signed account lists A and B. Matching receipts: B only.')
  const decisions=trace.filter(e=>e.event.startsWith('binding_'))
  assert.deepEqual(decisions.map(e=>e.requested+e.visible),['AB','BB','AB','AA','BB','BA'])
  const visibility=all('visibility')
  const stages=[event('originals_saved'),event('after_process_restart'),visibility[0],
    event('none_visible'),reads[0],visibility[1],...decisions.slice(0,2),event('only_B_visible'),
    reads[1],reads[2],visibility[2],...decisions.slice(2),event('both_visible')]
  for (let i=1;i<stages.length;i++) assert(trace.indexOf(stages[i-1])<trace.indexOf(stages[i]))
  for (const r of decisions) {
    const exact=canonical(bindings[r.requested])===canonical(originals[r.visible].value.binding)
    assert.equal(r.event,exact?'binding_verified':'binding_refused')
    if (!exact) assert.equal(r.reason,'other_original_operation')
    else {
      assert.equal(r.receipt_id,originals[r.requested].value.id)
      assert.equal(r.sha256,digest(originals[r.requested]))
      assert.equal(r.state,'POSTED')
    }
  }
  console.log(run,'same payee and amount, two distinct originals, exact binding only, no extra debit in observed reads')
}
assert.equal(distinct.size,6)
console.log('Verified stored Green training records. No AP2 processor or payment was run.')
