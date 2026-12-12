"""Offline destructive tests on two disposable, disjoint copies only."""
from pathlib import Path
import json,sys,hashlib,shutil,subprocess
root=Path(sys.argv[1]).resolve()
src=root/'pair'
checker=Path(sys.argv[2]).resolve()
def sig(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def tree():
    return {str(p.relative_to(src)):sig(p) for p in src.rglob('*') if p.is_file()}
before=tree()
status=json.loads((src/'lifecycle_result.json').read_bytes())
assert status['status']=='PASS_CONTROLLED_WORLD_LIFECYCLE'
def verify(path,expected=None):
    r=subprocess.run([sys.executable,'-I','-S','-B',str(checker),'--brief',str(path)],capture_output=True,timeout=60)
    if expected:
        assert r.returncode==1 and not r.stdout and r.stderr.decode().strip()=='NOT VERIFIED: '+expected,(r.returncode,r.stderr)
        return r.stderr.decode().strip()
    assert not r.returncode and not r.stderr,r.stderr
    return r.stdout
gold=verify(src)
rows=[]
for where,letter,file,err in [('bank','A','bank/ack_cut.json','lost reply and duplicate digest'),('kitchen','B','kitchen/epoch_2_result.json','kitchen restart')]:
    copy=root/('control-'+where)
    shutil.copytree(src,copy)
    folder='game_'+status['world_'+letter].split(':')[1]
    changed=copy/folder/file
    old=sig(changed)
    value=json.loads(changed.read_bytes())
    if where=='bank':
        assert value['response_sent'] is False
        value['response_sent']=True
    else:
        assert value['snapshot']['counts']['tickets']==1
        value['snapshot']['counts']['tickets']=2
    changed.write_text(json.dumps(value,sort_keys=True,separators=(',',':')))
    assert [str(p.relative_to(copy)) for p in copy.rglob('*') if p.is_file() and sig(p)!=before[str(p.relative_to(copy))]]==[folder+'/'+file]
    rows.append(dict(game=letter,file=file,original_sha256=old,changed_sha256=sig(changed),unchanged_status=status['status'],observed=verify(copy,err)))
assert verify(src)==gold and tree()==before
result=dict(controls=rows,original_again='PASS',original_files=len(before),summary_sha256=hashlib.sha256(gold).hexdigest())
print(json.dumps(result,indent=2))
(root/'controls.json').write_text(json.dumps(result,indent=2)+'\n')
