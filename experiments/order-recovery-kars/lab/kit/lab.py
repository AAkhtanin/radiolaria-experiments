"""Run only against a private single-node kind control plane."""
import hashlib, json, os, re, subprocess as sp, sys, time, uuid, shutil, tarfile
from pathlib import Path
KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
NODE = 'kindest/node:v1.35.0@sha256:452d707d4862f52530247495d180205e029056831160e22870e37e3f6c1ac31f'
KARS = 'ghcr.io/azure/kars-controller@sha256:0d7dc33c033e72001249cb0ba0775b75c92fc80385255bde9c2cbdf38849e00f'
PYTHON = 'docker.io/library/python@sha256:af1cafd27effb3b1c7c4ad8b459f118371b5d216d4659a3e68a7b5aae65b517f'
SA='system:serviceaccount:kars-system:kars-controller'
def need(ok,msg):
    if not ok: raise RuntimeError(str(msg))
def raw(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':')).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,obj):
    with p.open('xb') as f:
        f.write(json.dumps(obj,sort_keys=True,indent=2).encode()+b'\n');f.flush();os.fsync(f.fileno())
def stamp():return time.time_ns()//1000000
def wait(check,seconds=60):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        result=check()
        if result:return result
        time.sleep(.55)
    raise TimeoutError('No confirmation from '+str(check.__name__))
def cmd(*a,data=None,timeout=35,stdin=None,allow=False):
    p=sp.run(a,input=data,stdin=stdin,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if p.returncode and not allow: raise RuntimeError(f'{a[0]} {a[1]} failed: '+(p.stderr+p.stdout)[-1800:].decode(errors='replace'))
    return p if allow else p.stdout.decode().strip()
def isolate(work):
    sock=Path.home()/'.docker/run/docker.sock'
    if not sock.is_socket():sock=Path('/var/run/docker.sock')
    need(sock.is_socket(),'Start local Docker Desktop on Apple silicon')
    for key in ('DOCKER_CONTEXT','DOCKER_CERT_PATH','DOCKER_TLS_VERIFY','DOCKER_API_VERSION','KIND_EXPERIMENTAL_PROVIDER','KUBERNETES_SERVICE_HOST'):
        os.environ.pop(key,None)
    os.environ.update(DOCKER_HOST='unix://'+str(sock),DOCKER_CONFIG=str(work/'docker'),
        KUBECONFIG=str(work/'kubeconfig'),KIND_EXPERIMENTAL_PROVIDER='docker',KUBECACHEDIR=str(work/'cache'))
    (work/'docker').mkdir(exist_ok=True)
class Lab:
    def __init__(self,work):
        self.work=work
        self.id=work.name
        need(re.fullmatch('orlab-[a-f0-9]{12}',self.id) and not work.is_symlink(),'invalid workspace')
        self.node=self.id+'-control-plane'
        isolate(work)
        self.kind=str(work.parent/'tools/kind')
    def create(self):
        need(not (self.work/'kubeconfig').exists(),'existing cluster credentials')
        need(self.id not in cmd(self.kind,'get','clusters').split(),'existing cluster')
        config=dict(kind='Cluster',apiVersion='kind.x-k8s.io/v1alpha4',nodes=[dict(role='control-plane',
           extraMounts=[dict(hostPath=str(KIT/'audit.yaml'),containerPath='/etc/kubernetes/policies/audit.yaml',readOnly=True)],
           kubeadmConfigPatches=["""kind: ClusterConfiguration
apiServer:
  extraArgs:
    audit-policy-file: /etc/kubernetes/policies/audit.yaml
    audit-log-path: /var/log/kubernetes/audit/events.log
    audit-log-mode: blocking
  extraVolumes:
  - name: policies
    hostPath: /etc/kubernetes/policies
    mountPath: /etc/kubernetes/policies
    readOnly: true
    pathType: Directory
  - name: audit
    hostPath: /var/log/kubernetes/audit
    mountPath: /var/log/kubernetes/audit
    readOnly: false
    pathType: DirectoryOrCreate
"""])])
        save(self.work/'config.json',config)
        print('Creating private cluster',self.id,flush=True)
        cmd(self.kind,'create','cluster','--name',self.id,'--image',NODE,'--wait','105s','--kubeconfig',os.environ['KUBECONFIG'],'--config',self.work/'config.json',timeout=210)
        save(self.work/'node.json',self.identity())
    def identity(self):
        x=json.loads(cmd('docker','inspect',self.node))[0]
        need(x['Config']['Labels']['io.x-k8s.kind.cluster']==self.id and x['Config']['Image']==NODE,'unexpected node identity')
        return dict(id=x['Id'],name=self.id,image=NODE)
    def cleanup(self):
        if (self.work/'deleted.json').exists():return
        need(read(self.work/'node.json')==self.identity(),'wrong cluster')
        cmd(self.kind,'delete','cluster','--name',self.id,'--kubeconfig',os.environ['KUBECONFIG'],timeout=100)
        need(self.id not in cmd(self.kind,'get','clusters').split(),'cluster still present')
        (self.work/'kubeconfig').unlink(missing_ok=True)
        save(self.work/'deleted.json',dict(at=stamp()))
    def k(self,*args,**kw):
        return cmd('kubectl','--kubeconfig',os.environ['KUBECONFIG'],'--context','kind-'+self.id,'--cache-dir',self.work/'cache','--request-timeout=15s',*args,**kw)
    def get(self,ns,what):
        return json.loads(self.k('-n',ns,'get',what,'-o','json'))
    def put(self,obj,*args):
        return json.loads(self.k(*args,'create','-f','-','-o','json',data=raw(obj)))
    def preload(self,archive,image):
        digest=image.split('@')[1]
        with tarfile.open(archive) as tar:
            ix=json.load(tar.extractfile('index.json'))
            need(ix['manifests'][0]['digest']==digest,'wrong imported platform')
        with archive.open('rb') as f:
            cmd('docker','exec','-i',self.node,'ctr','-n','k8s.io','images','import','--base-name',image.split('@')[0],'--digests','--platform','linux/arm64','-',stdin=f,timeout=95)
        names=cmd('docker','exec',self.node,'ctr','-n','k8s.io','images','ls','-q').split()
        if image not in names:
            ref=next(row.split()[0] for row in cmd('docker','exec',self.node,'ctr','-n','k8s.io','images','ls').splitlines() if len(row.split())>=3 and row.split()[2]==digest)
            cmd('docker','exec',self.node,'ctr','-n','k8s.io','images','tag',ref,image)
    def controller(self):
        self.k('create','-f',KIT/'bootstrap.yaml',timeout=65)
        self.k('wait','--for=condition=Established','crd/karssreactions.kars.azure.com','--timeout=12s')
        self.k('create','-f',KIT/'controller.yaml')
        wait(lambda:self.get('kars-system','deployment/kars-controller').get('status',{}).get('availableReplicas')==1,60)
    def roles(self):
        for name,role in [('proposer','kars-sre-action-author'),('operator','kars:sre-approver')]:
            self.k('-n','kars-sre','create','serviceaccount',name)
            self.k('-n','kars-sre','create','rolebinding',name,'--clusterrole='+role,'--serviceaccount=kars-sre:'+name)
        self.k('create','clusterrole','allow-writer-binding','--verb=bind','--resource=clusterroles.rbac.authorization.k8s.io','--resource-name=kars-sre-writer-quotas')
        self.k('create','clusterrolebinding','allow-writer-binding','--clusterrole=allow-writer-binding','--serviceaccount=kars-system:kars-controller')
    def setup(self,ns):
        self.k('create','namespace',ns)
        self.k('-n',ns,'create','configmap','source','--from-file='+str(KIT/'handler.py'))
        match={'app':'handler'}
        container=dict(name='handler',image=PYTHON,imagePullPolicy='Never',command=['python','-IB','/app/handler.py'],
          volumeMounts=[dict(name='code',mountPath='/app',readOnly=True)],
          readinessProbe=dict(httpGet=dict(path='/health',port=8080),periodSeconds=1),
          env=[dict(name='POD_UID',valueFrom={'fieldRef':{'fieldPath':'metadata.uid'}})],
          securityContext=dict(allowPrivilegeEscalation=False,readOnlyRootFilesystem=True,capabilities=dict(drop=['ALL'])))
        template=dict(metadata={'labels':match},spec=dict(containers=[container],automountServiceAccountToken=False,
           terminationGracePeriodSeconds=1,securityContext=dict(runAsNonRoot=True,runAsUser=65532,seccompProfile=dict(type='RuntimeDefault')),
           volumes=[dict(name='code',configMap={'name':'source'})]))
        self.put(dict(apiVersion='apps/v1',kind='Deployment',metadata=dict(namespace=ns,name='handler'),
          spec=dict(replicas=1,selector=dict(matchLabels=match),template=template)))
        self.put(dict(apiVersion='v1',kind='Service',metadata=dict(namespace=ns,name='handler'),
          spec=dict(selector=match,ports=[dict(name='http',port=80,targetPort=8080)])))
        return self.ready(ns)
    def snapshot(self,ns):
        d=self.get(ns,'deploy/handler')
        pods=self.get(ns,'pods')['items']
        ep=self.get(ns,'endpointslices')['items']
        return dict(at_ms=stamp(),deployment_uid=d['metadata']['uid'],desired=d['spec']['replicas'],
          available=d.get('status',{}).get('availableReplicas',0),pods=[p['metadata']['uid'] for p in pods],
          ready=[e['targetRef']['uid'] for s in ep for e in (s.get('endpoints') or []) if e['conditions'].get('ready')])
    def pod(self,ns):
        pod,=self.get(ns,'pods')['items']
        spec=pod['spec']; status=pod['status']['containerStatuses'][0]
        need(spec['automountServiceAccountToken']==False and status['ready'] and status['imageID'].endswith(PYTHON.split('@')[1]),'handler scope or image')
        return dict(uid=pod['metadata']['uid'],image_id=status['imageID'],image=spec['containers'][0]['image'],token_mount=spec['automountServiceAccountToken'],replica_set=pod['metadata']['ownerReferences'][0]['uid'])
    def ready(self,ns):
        def serving():
            s=self.snapshot(ns)
            return s if s['available']==s['desired']==len(s['pods'])==1 and s['ready']==s['pods'] else None
        return wait(serving,55)
    def call(self,ns,pod=None,job=None):
        path='/job' if job else '/probe'
        query=dict(nonce=uuid.uuid4().hex)
        if job:query['job']=job
        url=f'/api/v1/namespaces/{ns}/services/http:handler:http/proxy'+path
        r=self.k('create','--raw',url,'-f','-',data=raw(query),allow=True)
        if pod is None:
            need(r.returncode and b'no endpoints available' in r.stderr,r.stderr)
            return dict(at_ms=stamp(),request=query,error=r.stderr.decode().strip())
        need(not r.returncode,r.stderr)
        reply=json.loads(r.stdout)
        need(reply['pod_uid']==pod and reply['nonce']==query['nonce'] and reply['path']==path,'incorrect Service response')
        return dict(at_ms=stamp(),request=query,response=reply)
    def fault(self,ns):
        self.k('-n',ns,'scale','deploy/handler','--current-replicas=1','--replicas=0')
        def zero():
            s=self.snapshot(ns)
            return s if not any(s[k] for k in ['available','desired','pods','ready']) else None
        return wait(zero)
    def logs(self):
        s=self.k('logs','-n','kars-system','deployment/kars-controller','--tail=1600')
        return re.sub(r'\x1b\[[0-9;]*m','',s).splitlines()
    def action(self,ns,action,guard=lambda:None):
        name='sre-action-'+ns
        params=dict(name='handler',namespace=ns,replicas=1) if action=='ScaleDeployment' else dict(name='hold',namespace=ns)
        spec=dict(action=dict(type=action,params=params),approval=dict(state='Pending'),diagnosis='No ready handler endpoint',rationale='Restore the training lookup service only',ttlMinutes=10)
        a=self.put(dict(apiVersion='kars.azure.com/v1alpha1',kind='KarsSREAction',metadata=dict(name=name,namespace='kars-sre'),spec=spec),'--as=system:serviceaccount:kars-sre:proposer')
        uid=a['metadata']['uid']
        ref='karssreactions/'+name
        track=[]
        def record(a):
            need(a['metadata']['uid']==uid and a['spec']['action']==spec['action'],'changed action')
            track.append(dict(at_ms=stamp(),rv=a['metadata']['resourceVersion'],spec=a['spec'],status=a.get('status')))
        record(a)
        wait(lambda:any(name in l and 'Reconciling KarsSREAction' in l for l in self.logs()),25)
        pre=self.snapshot(ns)
        need(not pre['ready'] and not pre['available'] and not pre['pods'] and pre['desired']==int(action!='ScaleDeployment'),'wrong initial state')
        check=guard()
        a=self.get('kars-sre',ref)
        need(a['spec']==spec and a['metadata']['uid']==uid,'proposal mismatch')
        patch=[dict(op='test',path='/metadata/uid',value=uid),dict(op='test',path='/spec',value=spec),dict(op='replace',path='/spec/approval/state',value='Approved')]
        a=json.loads(self.k('-n','kars-sre','--as=system:serviceaccount:kars-sre:operator','patch',ref,'--type=json','-p',json.dumps(patch),'-o','json'))
        record(a)
        def observe():
            cur=self.get('kars-sre',ref)
            if cur['metadata']['resourceVersion']!=track[-1]['rv']:record(cur)
            return cur.get('status',{}).get('phase') in ['Applied','Failed','Expired','Rejected','Recovered']
        wait(observe,35)
        act=dict(uid=uid,name=name,observations=track,before_approval=pre,waiting=check)
        save(self.work/(ns+'-action.json'),act)
        return act
    def inspect(self,ns,act):
        cur=self.get('kars-sre','karssreactions/'+act['name'])
        need(cur['metadata']['uid']==act['uid'],'action replaced')
        if cur['metadata']['resourceVersion']!=act['observations'][-1]['rv']:
            act['observations'].append(dict(rv=cur['metadata']['resourceVersion'],at_ms=stamp(),spec=cur['spec'],status=cur['status']))
        act['logs']=[]
        for line in self.logs():
            if act['name'] not in line:continue
            x=json.loads(line)
            if x['target'].endswith('kars_sre_action_reconciler'):
                act['logs'].append(dict(timestamp=x['timestamp'],fields=x['fields']))
        crbs=[r['fields']['crb'] for r in act['logs'] if 'crb' in r['fields']]
        audit=[]
        for l in cmd('docker','exec',self.node,'cat','/var/log/kubernetes/audit/events.log').splitlines():
            e=json.loads(l);ref=e.get('objectRef',{})
            if e['stage']!='ResponseComplete' or not (ref.get('namespace')==ns or ref.get('name') in crbs+[act['name']]):continue
            audit.append(dict(auditID=e['auditID'],at=e['stageTimestamp'],verb=e['verb'],user=e['user']['username'],
               actingAs=e.get('impersonatedUser',{}).get('username'),code=e['responseStatus']['code'],ref=ref))
        act['api_metadata']=audit
        return act
    def block(self,ns):
        q=self.put(dict(apiVersion='v1',kind='ResourceQuota',metadata=dict(namespace=ns,name='hold'),spec=dict(hard={'pods':'0'})))
        wait(lambda:self.get(ns,'quota/hold').get('status',{}).get('hard',{}).get('pods')=='0')
        self.k('-n',ns,'scale','deploy/handler','--current-replicas=0','--replicas=1')
        def denied():
            return next((e for e in self.get(ns,'events')['items'] if e['reason']=='FailedCreate' and 'exceeded quota: hold' in e['message']),None)
        e=wait(denied,25)
        return dict(uid=q['metadata']['uid'],hard=q['spec']['hard'],failed_create=e['message'],state=self.snapshot(ns))
    def test(self,ns):
        a=self.setup(ns)
        initial=self.call(ns,a['ready'][0])
        zero=self.fault(ns)
        hold=self.block(ns)
        down=self.call(ns)
        act=self.action(ns,'DeleteResourceQuota')
        print('Trial action',act['observations'][-1]['status']['phase'],flush=True)
        need(act['observations'][-1]['status']['phase'] in ('Applied','Recovered'),act)
        restored=self.ready(ns)
        probe=self.call(ns,restored['ready'][0])
        return dict(before=a,initial=initial,zero=zero,hold=hold,down=down,action=self.inspect(ns,act),restored=restored,probe=probe)
