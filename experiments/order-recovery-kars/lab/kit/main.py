"""Isolated rerun. Only publish new evidence after a separate offline reader passes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bridge import *
from records import collect,history

def local_dir(path):
    if not path.exists():path.mkdir(mode=0o700)
    need(path.is_dir() and path==path.resolve() and path.stat().st_uid==os.getuid(),'Need owned local directory')
    return path

def private(work):
    need(work.parent==ROOT/'.private' and work.resolve()==work and work.stat().st_uid==os.getuid(),'not an owned workspace')
    return Lab(work)

def cleanup(work):
    l=private(work)
    if (work/'deleted.json').exists() or not (work/'config.json').exists():return
    kind_tool(l)
    if (work/'node.json').exists():l.cleanup()
    elif (work/'config.json').exists() and l.id in cmd(l.kind,'get','clusters').split():
        # Only a partially created node with this run's exact read-only audit mount.
        obj=json.loads(cmd('docker','inspect',l.node))[0]
        need(any(x['Destination']=='/etc/kubernetes/policies/audit.yaml' and not x['RW'] and
                 x['Source'].endswith(str(KIT/'audit.yaml')) for x in obj['Mounts']),'could not verify owned node')
        save(work/'node.json',l.identity())
        l.cleanup()

def run():
    started=stamp()
    space=local_dir(ROOT/'.private')
    tools=local_dir(space/'tools')
    work=local_dir(space/('orlab-'+uuid.uuid4().hex[:12]))
    l=private(work)
    print('Private log directory',work,flush=True)
    count=game_source(work)
    print('Verified r05 files',count,flush=True)
    try:
        setup(l)
        l.setup('orders')
        g=Green(work)
        try:s=exchange(l,g)
        finally:g.close()
        print('Reading closed history in a new offline process.',flush=True)
        history(work)
        green=collect(work)
        def terminal():
            return l.get('kars-sre','karssreactions/sre-action-orders').get('status',{}).get('phase') in ('Recovered','Failed','Expired')
        wait(terminal,95)
        s['action']=l.inspect('orders',s['action'])
        need(s['action']['observations'][-1]['status']['phase']=='Recovered','KARS observation did not reach Recovered')
        save(work/'service.json',s)
        save(work/'green.json',green)
    except BaseException:
        try:cleanup(work)
        except Exception as err:print('Separate cleanup issue:',err,file=sys.stderr)
        raise
    else:cleanup(work)
    print('Cluster removed. Checking public records and altered copies.',flush=True)
    result=cmd('node',KIT/'verify.mjs',work)
    record=json.loads(result)
    need(record['status']=='VERIFIED','offline check failed')
    folder=local_dir(ROOT/('Run-'+l.id))
    for name in ['preflight','service','green']:
        content=(work/(name+'.json')).read_bytes()
        need(not any(term in content for term in [b'/Users/',b'file://',b'PRIVATE KEY',b'X-Radik-Session',b'127.0.0.1',b'Bearer ']),'private field refused')
        (folder/(name+'.json')).write_bytes(content)
    save(folder/'verified.json',record)
    save(folder/'timing.json',dict(started_ms=started,verified_ms=stamp(),cleanup=read(work/'deleted.json')))
    from view import render
    render(folder,True)
    print(result)
    print('Open',folder/'Order Recovery.html')
    print('Cold command to verification %.2f s'%((stamp()-started)/1000))
if __name__=='__main__':
    os.umask(0o077)
    if sys.argv[1:]==['cleanup']:
        for w in (ROOT/'.private').glob('orlab-*'):cleanup(w)
        print('No active clusters left for this copy. Private game files remain local.')
    elif len(sys.argv)==1:run()
    else:raise SystemExit('Use Run.command or Cleanup.command')
