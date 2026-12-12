"""Optional local cockpit. No submission or reconciliation API in this controller."""
import json
import os
from pathlib import Path
import re
import runpy
import select
import subprocess
import sys
import time
from html import escape

KIT = Path(__file__).resolve().parent
lib = runpy.run_path(str(KIT/'recovery.py'))
require,read,data,save,sha = (lib[k] for k in ('require','read','data','save','sha'))
dest = Path.cwd()
code = dest/'runtime'/lib['APP']
python = str(code/'.venv-pilot/bin/python')
world = str(code/'config/world_cli.py')
store = dest/'manual'
environment = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',
                   HOME=str(dest/'home'),TMPDIR=str(dest/'temp'))

def cockpit():
    require(not store.exists(),'fresh manual store required')
    args = ['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network-outbound)',
            python,'-I','-S','-B',world,'--browser',str(store)]
    with (dest/'manual.err').open('xb') as errors:
        proc = subprocess.Popen(args,cwd=code,env=environment,stdout=subprocess.PIPE,
                                stdin=subprocess.DEVNULL,stderr=errors)
        line = proc.stdout.readline().decode().strip()
        if not line:
            proc.wait()
            print(read(dest/'manual.err')[-1200:].decode(errors='replace'),flush=True)
            raise ValueError('No local cockpit. See manual.err')
        match = re.fullmatch(r'Radik Cockpit · local reopen link (http://127[.]0[.]0[.]1:[0-9]+/#[a-zA-Z0-9_-]{43})',line)
        require(match is not None, 'unexpected local launch format')
        # Keep the session link out of the report and logs.
        def show():
            status = subprocess.run(['/usr/bin/open','-a','Google Chrome',match[1]],stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL).returncode
            if status:
                with open('/dev/tty','w') as tty:
                    print('Chrome did not open. Open this link on this Mac and keep it private.',match[1],file=tty)
        show()
        sources = [proc.stdout]
        if sys.stdin.isatty():
            sources.append(sys.stdin)
        while proc.poll() is None:
            ready,_,_ = select.select(sources,[],[])
            if proc.stdout in ready and not proc.stdout.readline():
                break
            if sys.stdin in ready:
                if not sys.stdin.readline():
                    sources.remove(sys.stdin)
                elif proc.poll() is None:
                    show()
        rc = proc.wait()
        proc.stdout.close()
        require(rc==0, f'Cockpit exit={rc}. See manual.err')

def verify():
    index = data(store/'world_index.json')
    if not index['worlds']:
        print('No game started. There is no result to verify.',flush=True)
        return
    (folder,row), = lib['folders'](store,1)
    result = data(folder/'result.json')
    if result['status']=='CLOSED_BY_OPERATOR_NO_RETRY':
        print('The operator stopped the game. The original records are saved. Completion remains unconfirmed.',flush=True)
        return
    require(result['status']==lib['PASS'], 'Manual game incomplete. See manual/game_…/result.json')
    require(row['state']=='CLOSED','Game finished but not closed. Close the finished game is required before Quit cockpit.')
    hashes = {k:sha(read(folder/path)) for k,path in lib['DB'].items()}
    started = time.monotonic()
    with (dest/'manual-history.out').open('xb') as out, (dest/'manual-history.err').open('xb') as err:
        rc = subprocess.run(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)',
             python,'-I','-S','-B',world,'--history-read',str(folder)],cwd=code,env=environment,
             stdin=subprocess.DEVNULL,stdout=out,stderr=err).returncode
    require(rc==0 and not read(dest/'manual-history.err'),'Manual read failed. See manual-history.err')
    h = data(dest/'manual-history.out')
    # Single-game joins only. Do not issue an automated pair summary here.
    refs = dict(result_sha256=row['result_ref']['sha256'],closure_sha256=row['closure_ref']['sha256'],
                balance=result['final_balance_minor'],debits=result['game_debits'],tickets=result['kitchen_tickets'])
    for name in lib['DB']:
        refs[name+'_receipt_sha256'] = data(folder/name/'ack_cut.json')['receipt_sha256']
    proof = lib['join'](folder,row,h,refs,hashes,automatic=False)
    proof.update(build=lib['BUILD'],mode='MANUAL_COCKPIT',controlled_owner_input=False,
                 files_verified=lib['inventory'](code.parent.parent),verify_seconds=round(time.monotonic()-started,3))
    raw = json.dumps(proof,indent=2,sort_keys=True)
    save(dest/'manual-verification.json',raw.encode())
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>Manual verification · Order Recovery</title><style>
body{font:17px/1.5 system-ui;background:#0e171d;color:#e3eef0;max-width:830px;margin:6vh auto;padding:0 5vw}
h1{font-size:clamp(26px,5vw,40px);line-height:1.16}b,summary,small{color:#99f3ca}section{padding:1.15em;background:#192931;margin:14px 0;border:1px solid #35505a;border-radius:14px}
code,pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}summary{cursor:pointer}details{margin:1em 0}
</style><small>RADIK  /  MANUAL GAME  /  21.3-r05</small><h1>One debit. One kitchen ticket.</h1>
<p>After both replies were lost, the buyer requested the original records. The restarted bank and kitchen processes each returned their original signed receipt.</p>
<section><b>Bank · Reconcile original order</b><br>The bank debited 24.00 GAME_EUR from a balance of 30.00, leaving 6.00. It declined the second order.<br>Bank receipt ID<br><code>@@BANK@@</code></section>
<section><b>Kitchen · Reconcile kitchen receipt</b><br>The kitchen accepted the first order. The simulation ends before cooking or delivery.<br>Kitchen ticket ID<br><code>@@TICKET@@</code></section>
<p>A separate process checked the signatures and both databases after the game closed. Reading history created no new actions and restored no permissions.</p>
<p><b>r05 history display.</b> The cockpit labels the kitchen receipt ID as “bank payment receipt”. The bank receipt ID appears above. To find the kitchen receipt ID, expand the details and look for <code>original_receipt_id</code> under <code>kitchen</code>. The ticket has its own ID.</p>
<details><summary>Order, processes, decisions and SHA-256 hashes</summary><pre>@@DETAIL@@</pre></details>
<p>This unsigned local report covers one manually controlled game.</p></html>"""
    page = html.replace('@@BANK@@',escape(proof['bank']['original_receipt_id'])).replace('@@TICKET@@',escape(proof['ticket_id'])).replace('@@DETAIL@@',escape(raw))
    save(dest/'Manual.html',page.encode())

if __name__=='__main__':
    require(sha(read(code/'BUILD.json'))==lib['BUILD'], 'build pin')
    cockpit()
    verify()
