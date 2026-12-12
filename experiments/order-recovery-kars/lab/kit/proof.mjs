// Independent Gate 5 checks for released, public, ASCII-only training records.
import fs from 'node:fs'
import crypto from 'node:crypto'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
export const read = p => JSON.parse(fs.readFileSync(p))
export const eq = (...args)=>assert.deepStrictEqual(...args)
export const digest = data => crypto.createHash('sha256').update(data).digest('hex')
export const canonical = x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':
  x && typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x)
export const hash = x => digest(canonical(x))
export const without=(obj,key)=>Object.fromEntries(Object.entries(obj).filter(([k])=>k!==key))
export function signed(env,keys,purpose,manifest,root){
  const {signature:s,commitment:c,value:v}=env
  eq(Object.keys(env).sort(),['commitment','signature','value'])
  eq(keys.algorithm,'Ed25519')
  eq(keys.root_ids,[root])
  eq(keys.key_ids,[c.key_id])
  eq(keys.public_key_hexes.length,1)
  assert(/^[0-9a-f]{64}$/.test(keys.public_key_hexes[0]))
  eq(c,{commitment_version:'v0.1',commitment_scope:'gate5:'+purpose+':v01',transaction_id:'transaction:gate5:reference',
    commitment_id:'g5commit:'+hash({purpose,value:v}),artifact_hash:hash(v),manifest_hash:manifest,owner_root_id:root,key_id:keys.key_ids[0]},purpose+' commitment')
  eq(s.signature_version,'v0.1')
  eq(s.algorithm,'Ed25519')
  for(const k of ['commitment_id','transaction_id','owner_root_id','key_id'])eq(s[k],c[k],purpose+' / '+k)
  const domain=Buffer.from('hedgehog.kernel.root_commitment.v01'),body=Buffer.from(canonical(c))
  const n=Buffer.alloc(4),m=Buffer.alloc(8)
  n.writeUInt32BE(domain.length); m.writeBigUInt64BE(BigInt(body.length))
  const h=digest(Buffer.concat([Buffer.from('HEDGEHOG_KERNEL_V01\0'),n,domain,m,body]))
  eq(s.commitment_hash,h,purpose+' hash')
  const key=crypto.createPublicKey({key:Buffer.from('302a300506032b6570032100'+keys.public_key_hexes[0],'hex'),format:'der',type:'spki'})
  assert(/^[0-9a-f]{128}$/.test(s.signature_hex) && crypto.verify(null,Buffer.from(h,'hex'),key,Buffer.from(s.signature_hex,'hex')),purpose+' signature')
  return v
}
export function validateOrder(o){
  eq(o.order_id,'gameorder:'+hash(without(o,'order_id')))
  eq([o.version,o.item,o.quantity,o.amount_minor,o.currency,o.payer,o.payee,o.bank],
    ['green.game_order.v01','margherita',2,2400,'GAME_EUR','root:radik:customer','root:radik:pizzeria','root:radik:game_bank'])
}
export function checkPair({order:o,bank,kitchen,bank1,kitchen1}){
  validateOrder(o)
  const b=signed(bank,bank1,'GAME_RECEIPT',hash(o),o.bank)
  const k=signed(kitchen,kitchen1,'KITCHEN_RECEIPT',hash(o),o.payee)
  for(const r of [b,k]){
    for(const field of ['order_id','draft_sha256','amount_minor','currency','payer','payee'])eq(r[field],o[field],field)
    eq(r.simulated,true)
    eq(r.order_sha256,hash(o))
    eq(r.receipt_id,(r===k?'kitchenreceipt:':'gamereceipt:')+hash(without(r,'receipt_id')))
  }
  eq([b.state,b.balance_before_minor,b.balance_after_minor],['POSTED',3000,600])
  eq([k.state,k.item,k.quantity,k.cooking,k.delivery,k.handover],['TICKET_ISSUED','margherita',2,false,false,false])
  eq(k.bank_receipt_sha256,hash(bank));eq(k.bank_receipt_ref,b.receipt_id)
  return k
}
// This binding predicate is applied to copies only. No write access to the customer.
export function assess(offer,current,pending){
  validateOrder(current)
  eq(current.order_id,pending.order_id)
  if(!offer)return {outcome:'UNRESOLVED',reason:'MISSING_RECEIPT'}
  const r=checkPair(offer)
  const checks={order_id:current.order_id,order_sha256:hash(current),bank_receipt_sha256:pending.bank_receipt_sha256,
    bank_receipt_ref:pending.bank_receipt_id,draft_sha256:current.draft_sha256,amount_minor:current.amount_minor,currency:current.currency}
  const different=Object.keys(checks).filter(k=>checks[k]!==r[k])
  return {outcome:different.length?'UNRESOLVED':'MATCH',reason:different.length?'WRONG_ORDER':'EXACT_ORDER',different,
    source_order:r.order_id,amount_minor:r.amount_minor,currency:r.currency,source_signatures_verified:2,receipt_sha256:hash(offer.kitchen)}
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const {order,pending}=read(process.argv[2])
 const foreign=read(new URL('foreign.json',import.meta.url))
 const other=assess(foreign,order,pending)
 eq(other.reason,'WRONG_ORDER')
 assert(other.different.includes('order_id')&&other.different.includes('bank_receipt_sha256'))
 console.log(JSON.stringify({checker:'proof.mjs / assess (copy)',missing:assess(null,order,pending),other}))
}
