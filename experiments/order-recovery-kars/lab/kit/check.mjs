import {read,eq,digest} from './proof.mjs'
import {readdirSync,readFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {join} from 'node:path'
const obj=(name,pin)=>{
  const bytes=readFileSync('kit/oci-'+name+'.json')
  eq('sha256:'+digest(bytes),pin,'OCI '+name)
  return JSON.parse(bytes)
}
const index=obj('index','sha256:5f23f548bcd4e93fee40030b8e743274d4c1000875f81f4df8d7c356b889d6d1')
const child=index.manifests.find(m=>m.platform.architecture==='arm64'&&m.platform.os==='linux')
const manifest=obj('arm64',child.digest),config=obj('config',manifest.config.digest)
eq(config.config.Labels['org.opencontainers.image.version'],'v0.1.28')
eq(config.config.Labels['org.opencontainers.image.source'],'https://github.com/Azure/kars')
const requested=process.argv.slice(2)
const dirs=requested.length?requested:['evidence',...readdirSync('.').filter(x=>/^Run-orlab-[0-9a-f]{12}$/.test(x))]
if(!dirs.length)throw new Error('No records')
for(const dir of dirs){
  console.log('Offline verification of',dir)
  eq(read(join(dir,'preflight.json')).controller.image,'ghcr.io/azure/kars-controller@'+child.digest)
  const result=JSON.parse(execFileSync(process.execPath,['kit/verify.mjs',dir],{encoding:'utf8'}))
  eq(result,read(join(dir,'verified.json')))
  console.log(JSON.stringify(result,null,2))
}
