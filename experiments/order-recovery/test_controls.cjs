'use strict';
// Offline contract smoke test for the r05 English cockpit. No browser or game server.
// Run only with trusted, pinned UI files. A Node vm is not a security boundary.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
if(!process.argv[2])throw new Error('Supply the unpacked Radik Online Pizzeria directory');
const ui = path.join(process.argv[2],'Mac_client/candidate/support/browser');
const check = path.join(__dirname,'Checks','manual-first.json');
function readPinned(name,sha) {
  const bytes = fs.readFileSync(path.join(ui,name));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),sha,name+' changed');
  return bytes.toString('utf8');
}
const html = readPinned('index.html','49533aa13cac656ca19844ffeecf1fdab833384ebc0733f84acc3c758c6989b1');
const script = readPinned('cockpit.js','7f1fe0af119277602cfa8f00596445b6b9024352a1a133ec63600813f8d2061f');
const reference = JSON.parse(fs.readFileSync(check,'utf8'));
assert.match(html,/<html lang="en">/);
assert.match(html,/<script src="\/cockpit\.js" defer>/);
const noop = ()=>{};
class Stub {
  constructor(tag,attrs='',text='') {
    this.tag = tag;
    this.hidden = /\shidden\b/.test(attrs);
    this.disabled = /\sdisabled\b/.test(attrs);
    this.textContent = text;
    this.dataset = {};
    this.value = '';
    this.classList = {contains:()=>false,toggle:noop};
    this.clickListeners = [];
  }
  replaceChildren(...children) {
    if (this.tag==='select') this.value = children[0]?.value || '';
  }
  addEventListener(type,callback) {
    if (type==='click') this.clickListeners.push(callback);
  }
  async click() {
    assert.equal(this.tag,'button');
    assert.equal(this.disabled,false,'disabled '+this.textContent);
    const handlers = this.clickListeners.concat(this.onclick || []);
    assert.ok(handlers.length,'no handler for '+this.textContent);
    return Promise.all(handlers.map(fn=>fn()));
  }
  setAttribute() {}
  focus() {}
  dispatchEvent() {}
}
const elements = new Map();
for (const [,tag,attrs,id,label] of html.matchAll(/<(\w+)([^>]*?\sid="([^"]+)"[^>]*)>([^<]*)/g))
  elements.set(id,new Stub(tag,attrs,label.trim()));
const get = id => {assert.ok(elements.has(id),'missing HTML element '+id);return elements.get(id);};
const document = {getElementById:get,querySelectorAll:()=>[],createElement:tag=>new Stub(tag),body:new Stub('body')};
document.body.dataset.space='home';
const world = 'gameshift:fixture-1';
const first = {draft_id:'draft:paid',quantity:1,item:'pizza',amount_minor:1400};
const second = {...first,draft_id:'draft:separate'};
const order = 'order:fixture-1';
const bank = 'gamereceipt:synthetic-bank';
const kitchen = 'merchant:synthetic-kitchen';
const history = {world_id:world,bank_receipt_id:bank,merchant_receipt_id:kitchen,ticket_id:'ticket:synthetic',
                 game_balance_minor:600,game_debits:1,kitchen_tickets:1};
function fixture(status,fields={},life='ACTIVE',record=null) {
  return {phase:'idle',recordings:[],live:{generation:0},game_enabled:true,world_enabled:true,
          world:{current_world:life?world:null,worlds:life?[{world_id:world,state:life}]:[],history:record},
          game:{status,events:[],receipts:[],...fields}};
}
const firstState = fixture('NOT_STARTED',{},null);
const finished = 'PASS_PIZZERIA_FULFILLMENT_ROUTE';
const closed = fixture(finished,{},'CLOSED');
const withHistory = fixture(finished,{},'CLOSED',history);
const rows = [
  ['world-new','world_new',{},fixture('WAITING_CONFIRM',{prompt:first})],
  ['game-bank-confirm','game_confirm',{intent:first},fixture('UNKNOWN_DELIVERY',{pending:{order_id:order,state:'BANK_UNKNOWN_DELIVERY'}})],
  ['game-bank-reconcile','game_reconcile',{order_id:order},fixture('UNKNOWN_DELIVERY',{pending:{order_id:order,state:'KITCHEN_UNKNOWN_DELIVERY'}})],
  ['game-bank-reconcile','game_reconcile',{order_id:order},fixture('WAITING_CONFIRM',{prompt:second})],
  ['game-bank-confirm','game_confirm',{intent:second},fixture(finished,{},'FINISHED')],
  ['world-close','world_close',{},closed],
  ['world-read','world_history',{world_id:world},withHistory],
  ['quit','quit',{},withHistory]
];
const token = 'S'.repeat(43);
const requests = [];
let readCount = 0;
async function recordingSink(url,options) {
  assert.equal(options.headers['X-Radik-Session'],token);
  assert.equal(options.cache,'no-store');
  assert.equal(options.redirect,'error');
  let next;
  if (url==='/api/state' && !options.method) {
    readCount++;
    next = firstState;
  } else {
    assert.equal(options.method,'POST');
    assert.equal(options.headers['Content-Type'],'application/json');
    const idx = requests.length;
    requests.push([url,JSON.parse(options.body)]);
    next = rows[idx][3];
  }
  return {ok:true,json:async()=>structuredClone(next)};
}
const context = {document,Event,location:{hash:'#'+token},sessionStorage:{getItem:()=>null,setItem:noop},
  history:{replaceState:noop},window:{scrollTo:noop,setTimeout:noop},setInterval:noop,fetch:recordingSink};
async function smoke() {
  vm.runInNewContext(script,context,{filename:'cockpit.js',timeout:1500,contextCodeGeneration:{strings:false,wasm:false}});
  await new Promise(done=>setImmediate(done));
  assert.equal(readCount,1);
  const seen=[];
  async function press(id) {
    const button=get(id);
    assert.equal(button.hidden,false,id+' hidden');
    assert.equal(button.textContent,reference.steps[seen.length]);
    seen.push(button.textContent);
    await button.click();
    await new Promise(done=>setImmediate(done));
    assert.equal(get('notice').textContent,'');
  }
  await press('home-task');
  assert.equal(document.body.dataset.space,'task');
  assert.equal(requests.length,0);
  for (const [i,[id,action,body]] of rows.entries()) {
    if (id.startsWith('game-bank')) {
      assert.equal(get('game-bank-panel').hidden,false);
      assert.equal(get(id==='game-bank-confirm'?'game-bank-reconcile':'game-bank-confirm').hidden,true);
    }
    if (id.startsWith('world-')) assert.equal(get('world-panel').hidden,false);
    if (action==='game_confirm') assert.ok(get('game-bank-intent').textContent.includes(body.intent.draft_id));
    if (i===3) assert.match(get('game-bank-status').textContent,/Kitchen outcome is UNKNOWN/);
    if (action==='world_history') assert.equal(get('world-select').value,world);
    await press(id);
    assert.equal(requests.length,i+1);
    assert.deepEqual(requests[i],['/api/'+action,body]);
    console.log('OK',seen.at(-1),'=>',JSON.stringify(requests[i]));
    if (action==='world_history') {
      assert.deepEqual(JSON.parse(get('world-history-json').textContent),history);
      if (get('world-history-summary').textContent.includes('bank payment receipt '+kitchen))
        console.warn('KNOWN UI LABEL ERROR: history prints merchant_receipt_id as bank payment receipt.');
    }
  }
  assert.deepEqual(seen,reference.steps);
  assert.deepEqual(requests.map(([url])=>url),reference.requests.map(([url])=>url));
  assert.equal(get('status').textContent,'Cockpit closed');
  console.log('PASS: 9 English labels and 8 POST paths match manual-first.json. Exact JSON bodies checked against synthetic fixtures.');
  console.log('Scope: unmodified r05 handlers, stub DOM, one fake state read and eight intercepted POSTs. No HTTP, browser, ledger, signature checks or macOS execution.');
}
smoke().catch(error=>{console.error(error);process.exitCode=1;});
