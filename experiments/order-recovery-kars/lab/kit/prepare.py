"""Acquire immutable inputs only. Nothing here uses a cloud or Git account."""
import platform,zipfile
from lab import *
import recovery as foundation

KIND_SHA='88bf554fe9da6311c9f8c2d082613c002911a476f6b5090e9420b35d84e70c5c'
ARCHIVE='Radik_Online_Pizzeria_21.3-r05_Mac_arm64.tar.gz'
R05='e0951e3b126fc5f8517dcf99bab7cefa35b46f415eab3aa564fdb1dd592055ca'
OLD='ccc4e952e3ec88fbff292c404265cce97b2029c4e715cadda443892765af17fa'
PARENT='python@sha256:82bc3c539b8813ada9d68c63b40158fa002f7f33de9bf3312a3dfdc0620dff56'
def pin(path,expected):
    need(not path.is_symlink() and path.is_file() and sha(path.read_bytes())==expected,'SHA-256 mismatch '+path.name)
def download(path,url,expected):
    temp=path.with_name(uuid.uuid4().hex)
    cmd('/usr/bin/curl','-q','-fsSL','--proto','=https','--proto-redir','=https','--connect-timeout','32','--retry','2','--retry-max-time','115','--max-time','210','--max-filesize','45000000','-o',temp,url,timeout=340)
    pin(temp,expected);temp.rename(path)
def game_source(work):
    store=Path.home()/'Downloads/Radik'
    src=store/ARCHIVE
    previous=store/'RADIK_Order_Recovery_Mac_arm64_20261212.zip'
    if not src.exists():
        src=work.parent/ARCHIVE
        if not src.exists():
            if previous.is_file():
                pin(previous,OLD)
                with zipfile.ZipFile(previous) as f:src.write_bytes(f.read('Order Recovery/Kit/r05.tar.gz'))
            else:download(src,'https://github.com/AAkhtanin/radiolaria-radik/releases/download/online-pizzeria-21.3/'+ARCHIVE,R05)
    pin(src,R05)
    folder=work/'runtime'
    folder.mkdir()
    cmd('/usr/bin/tar','-xzf',src,'-C',folder,timeout=80)
    code=folder/foundation.APP
    count=foundation.inventory(code.parent.parent)
    pin(code/'BUILD.json',foundation.BUILD)
    pin(code/'REVIEW.json','5068ba009ed60e9149fc9f5b86d47fbdc85edcac1c83be3d211eab4570de9d4e')
    pin(code/'support/cpython/bin/python3.14','304026e82f3303e013114524ce054716bce252649d8c2318cc820e22e4f265d0')
    (work/'home').mkdir();(work/'temp').mkdir()
    with (work/'prepare.log').open('xb') as log:
        rc=sp.run(['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)','support/cpython/bin/python3.14','-I','-S','-B','config/pilot_cli.py','--prepare-browser'],cwd=code,stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT,env=env(work),timeout=150).returncode
    need(rc==0,'Offline r05 preparation failed. See prepare.log')
    pin(code/'.venv-pilot/bin/python','304026e82f3303e013114524ce054716bce252649d8c2318cc820e22e4f265d0')
    return count
def env(work):
    return dict(HOME=str(work/'home'),TMPDIR=str(work/'temp'),LANG='en_US.UTF-8',PATH='/usr/bin:/bin:/usr/sbin:/sbin')
def kind_tool(l):
    tool=Path(l.kind)
    tool.parent.mkdir(exist_ok=True)
    if not tool.exists():
        cached=shutil.which('kind')
        if cached and sha(Path(cached).read_bytes())==KIND_SHA:
            shutil.copyfile(cached,tool)
            tool.chmod(0o700)
    if not tool.exists():
        download(tool,'https://github.com/kubernetes-sigs/kind/releases/download/v0.31.0/kind-darwin-arm64',KIND_SHA)
        tool.chmod(0o700)
    pin(tool,KIND_SHA)
def setup(l):
    need((platform.system(),platform.machine())==('Darwin','arm64'),'Native Apple silicon Mac required')
    kind_tool(l)
    print('Checking the local Docker engine and pinned images.',flush=True)
    need(cmd('docker','info','--format','{{.OSType}}/{{.Architecture}}') in ('linux/aarch64','linux/arm64'),'Need Linux arm64 Docker Desktop')
    for image in (NODE,KARS,PARENT):
        info=cmd('docker','image','inspect',image,'--format','{{.Os}}/{{.Architecture}}',allow=True)
        if info.returncode or info.stdout.strip()!=b'linux/arm64':
            cmd('docker','pull','--platform=linux/arm64',image,timeout=540)
    l.create()
    for i,(ref,pinned) in enumerate(((KARS,KARS),(PARENT,PYTHON))):
        path=l.work/('preload-'+str(i)+'.tar')
        cmd('docker','image','save','--platform','linux/arm64','-o',path,ref,timeout=125)
        l.preload(path,pinned)
        path.unlink()
    l.controller()
    l.roles()
    def identify(ns):
        pod,=l.get(ns,'pods')['items']
        return dict(uid=pod['metadata']['uid'],image=pod['spec']['containers'][0]['image'],image_id=pod['status']['containerStatuses'][0]['imageID'],service_account=pod['spec']['serviceAccountName'])
    c=identify('kars-system')
    need(c['image']==KARS and c['image_id'].endswith(KARS.split('@')[1]),'Running controller image mismatch')
    info=json.loads(l.k('version','-o','json'))
    pins=dict(controller=c,kind=cmd(l.kind,'version'),cluster=l.id,node=NODE,handler=PYTHON,
        docker=cmd('docker','version','--format','{{.Server.Version}}'),platform=platform.machine(),
        kubernetes=info['serverVersion']['gitVersion'],kubectl=info['clientVersion']['gitVersion'])
    print('Checking the reconciler and HTTP round trip on an empty test service.',flush=True)
    test=l.test('canary')
    need(any(e['user']==SA and e['verb']=='delete' and e['ref']['resource']=='resourcequotas' and e['code']==200 for e in test['action']['api_metadata']),'Controller deletion not recorded')
    pins['canary']=test
    pins['handler_pod']=identify('canary')
    save(l.work/'preflight.json',pins)
