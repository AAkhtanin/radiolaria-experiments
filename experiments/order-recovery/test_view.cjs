'use strict';
// Node 22 or 24. Place beside the reviewed HTML. No packages or network.
// Usage: node portable_test.cjs [optional path to a redacted brief.json]
// Exercises the actual event handlers in a minimal DOM, not browser layout.
// The pinned SHA-256 must come from review. A vm context is not a sandbox.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const {createHash,webcrypto}=require('node:crypto'),vm=require('node:vm');
const pin='3be2c91ed418d20d54dc2813f97b7a5405124e819db1157c36a3db3251d8fa67';
const sha=x=>createHash('sha256').update(x).digest('hex');
const html=fs.readFileSync(path.join(__dirname,'Order_Recovery.html'));
assert.equal(sha(html),pin,'Unrecognized Field Lab. No scripts executed.');
const text=html.toString('utf8');
const scripts=Array.from(text.matchAll(/<script>([\s\S]*?)<\/script>/gi));
assert.equal(scripts.length,1);
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.textContent='';this.attrs={}}
 append(e){this.children.push(e)}
 toggleAttribute(k,v){if(v)this.setAttribute(k,'');else this.removeAttribute(k)}
 appendChild(e){this.children.push(e);return e}
 replaceChildren(...nodes){this.children=nodes}
 setAttribute(k,v){this.attrs[k]=String(v)}
 removeAttribute(k){delete this.attrs[k]}
 querySelectorAll(tag){return this.children.filter(c=>c.tag===tag)}
 click(){if(this.onclick)return this.onclick()}
}
const nodes=new Map([...text.split('<script>')[0].matchAll(/<([a-z0-9]+)\b[^>]*\bid="([^"]+)"/gi)].map(a=>[a[2],new Element(a[1])]));
const id=k=>{assert(nodes.has(k),'Unknown element '+k);return nodes.get(k)};
id('verified').textContent=text.split('<script id="verified" type="application/json">')[1].split('</script>')[0];
const doc={body:new Element('body'),getElementById:id,createElement:tag=>new Element(tag),documentElement:{}};
vm.runInNewContext(scripts[0][1],{document:doc,crypto:webcrypto,atob,structuredClone,TextEncoder,WebAssembly},{filename:'reviewed-field-lab.js',timeout:2000,codeGeneration:{strings:false,wasm:true}});
const state=()=>id('card').dataset.verdict, fire=i=>id('actions').children[i].click();
const step=async function(){
 const deadline=Date.now()+5000;
 while(!id('raw').textContent){
  assert(Date.now()<deadline,'Handler timed out');
  await new Promise(resolve=>setTimeout(resolve,2));
 }
 return JSON.parse(id('raw').textContent);
};
const sample={format:'green-pair-local-v1',evidence:'unsigned_json_consistency',old_request:'signature_invalid',new_debits:0,
 games:['A','B'].map(g=>({result_sha256:sha(g+'result'),closure_sha256:sha(g+'closure'),bank_receipt_sha256:sha(g+'bank'),kitchen_receipt_sha256:sha(g+'kitchen'),debits:1,refused:1,withheld:2,tickets:1,balance:600}))};
async function upload(raw,expected){
 const file={size:Buffer.byteLength(raw),text:async()=>raw};
 await id('picker').onchange({target:{files:[file],value:''}});
 assert.equal(state(),expected,'Unexpected summary verdict');
}
(async()=>{
 await step();
 if(doc.documentElement.lang!=='en'&&nodes.has('lang')){id('lang').click();await step()}
 assert.equal(doc.documentElement.lang,'en');
 for(const k of [0,1,0]){
  fire(k);const a=await step();
  assert.equal(a.game,k?'B':'A');assert.equal(state(),'ok');
  fire(2);const x=await step();
  assert.equal(state(),'bad');assert.equal(x.match,false);assert.equal(x.committed,x.consumed);
  assert.notEqual(x.committed,x.recovered);assert.equal(x.recovered_from,k?'A':'B');
  fire(2);const b=await step();assert.equal(state(),'ok');assert.deepEqual(a,b);
  console.log('PASS  Game',a.game,'swap caught, restore exact');
 }
 id('sale').click();await step();
 for(const [i,expected,n,total] of [[0,'ok',11,11],[2,'bad',11,11],[1,'hold',10,10],[3,'bad',10,11],[0,'ok',11,11]]){
  fire(i);const v=await step();
  assert.equal(state(),expected);assert.equal(v.verification.length,total);assert.equal(v.verification.filter(r=>r.valid).length,n);
  assert.equal(v.source_order.order_id===v.order_under_review.order_id,i!==2);
  assert.equal(v.kitchen===null,i===1);
  assert.equal(v.bank.value.amount_minor,2175);assert.equal(v.settlement.value.fee,44);
  assert.equal(v.settlement.value.net,2131);
  console.log('PASS',n+'/'+total,id('outcome').textContent);
 }
 fire(4);const role=await step();assert.equal(role.accepted_with_seller_key,false);assert.equal(role.seller.root,role.kitchen.root);assert.equal(state(),"bad");console.log("PASS  kitchen signature fails under seller key despite the same root");
 fire(0);await step();assert.equal(state(),"ok");
 id('wasm').click();await step();
 for(const [button,input,out] of [[0,843,4],[1,2050,0],[2,4096,1],[3,2081,6],[0,843,4]]){
  fire(button);const v=await step();assert.equal(v.matches,8000);assert.equal(v.input,input);assert.equal(v.result,out);
 }
 for(const [slot,out] of [[4,0],[1,1]]){id('slots').children[0].children[slot].click();assert.equal((await step()).result,out)}
 console.log('PASS  Wasm presets and two manual edits, outputs 4 -> 0 -> 1');
 if(nodes.has('pair')){
  id('pair').click();assert.equal(state(),'ok');
  await upload(JSON.stringify(sample),'ok');
  fire(1);assert.equal(id('actions').children[1].attrs['aria-pressed'],'true');
  fire(2);assert.equal(state(),'ok');
  for(const invalid of ['{',' '.repeat(8193),JSON.stringify({...sample,games:[sample.games[0],sample.games[0]]}),JSON.stringify({...sample,new_debits:1}),JSON.stringify({...sample,games:[sample.games[0],{...sample.games[1],tickets:2}]})])await upload(invalid,'bad');
  console.log('PASS  Unsigned summary UI with a synthetic fixture and five negative controls');
  if(process.argv[2]){
   assert(fs.statSync(process.argv[2]).size<=8192);
   await upload(fs.readFileSync(process.argv[2],'utf8'),'ok');
   console.log('PASS  Supplied summary parsed. Origin and underlying ledgers not checked.');
  }
 }
 id('sale').click();await step();assert.equal(state(),'ok');
 console.log('PASS  Pinned HTML event handlers in Node. No Mac runtime or browser rendering tested.');
})().catch(e=>{console.error(e.stack);process.exitCode=1});
