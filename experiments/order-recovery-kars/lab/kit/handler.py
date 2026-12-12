"""Only propose a read of the original operation. No credentials, ledger or signing keys."""
from http.server import HTTPServer, BaseHTTPRequestHandler
import hashlib,json,os,re,time
uid=os.environ['POD_UID']
def enc(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
class Service(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def answer(self,x):
        b=enc(x)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if self.path.split('?')[0]=='/health':return self.answer({'ready':True})
        self.send_error(404)
    def do_POST(self):
        self.path=self.path.split('?')[0]
        self.connection.settimeout(4)
        b=b''
        if self.headers.get('Transfer-Encoding')=='chunked':
            while True:
                count=int(self.rfile.readline(16).strip(),16)
                if count==0:break
                if count<0 or len(b)+count>=2048:return self.send_error(413)
                b+=self.rfile.read(count)
                if self.rfile.read(2)!=b'\r\n':return self.send_error(400)
        else:
            count=int(self.headers.get('Content-Length','0'))
            if not 0<count<2048:return self.send_error(413)
            b=self.rfile.read(count)
        n=len(b)
        if self.path not in ('/probe','/job') or not 0<n<2048:return self.send_error(400)
        data=json.loads(b)
        if not re.fullmatch('[0-9a-f]{32}',data.get('nonce','')):return self.send_error(400)
        reply=dict(pod_uid=uid,nonce=data['nonce'],path=self.path,at_ms=time.time_ns()//1000000)
        if self.path=='/job':
            job=data['job']
            if set(job)!={'run_id','order_id','bank_receipt_sha256'} or not all(
              isinstance(v,str) and 0<len(v)<220 for v in job.values()) or not re.fullmatch('[a-f0-9]{64}',job['bank_receipt_sha256']):
                return self.send_error(400)
            reply.update(job_sha256=hashlib.sha256(enc(job)).hexdigest(),command=dict(kind='RECONCILE',**job))
        print(enc(reply).decode(),flush=True)
        self.answer(reply)
HTTPServer(('',8080),Service).serve_forever()
