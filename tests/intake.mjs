import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {calculate,business} from '../planner/plan.mjs'
import {intake} from '../supabase/functions/intake/handler.mjs'
import {test} from 'node:test'
const fixture = () => ({id:crypto.randomUUID(),website:'',proof:'',body:{company:'Demo Werke',person:'Lena Beispiel',email:'lena@example.org',city:'Nürnberg',attribution:{source:'demo',medium:'',campaign:'',creative:''},plan:{people:120,bps:4000,cents:300,weeks:4,days:[75,120,105,90,60].map((attendance,i)=>({attendance,selected:i===1,covered:false}))}}})
test('browser and function use identical v1 rules',()=>{
 assert.deepEqual(readFileSync('planner/plan.mjs'),readFileSync('supabase/functions/_shared/plan.mjs'))
 const {plan:p} = fixture().body
 let r = calculate(p)
 assert.deepEqual([r.weekly,r.meals,r.employer,...r.gross,...r.employee],[48,192,57600,151680,199680,94080,142080])
 p.days[2].selected = true
 r = calculate(p)
 assert.deepEqual([r.weekly,r.meals,r.employer,...r.gross],[90,360,108000,284400,374400])
 p.days[1].covered = true
 r = calculate(p)
 assert.deepEqual([r.weekly,r.meals,r.employer],[42,168,50400])
 p.days[2].covered = true
 assert.equal(calculate(p).meals,0)
 p.days.forEach(d=>d.selected=false)
 assert.deepEqual(calculate(p).pilots,[])
})
test('bounds, half up daily and exact subsidy cap',()=>{
 const {plan:p} = fixture().body
 for(const [k,v] of Object.entries({bps:10001,cents:791,people:119,weeks:53,days:[],admin:true}))
   assert.throws(()=>calculate({...p,[k]:v}))
 for(const field of ['bps','cents','people','weeks']) assert.throws(()=>calculate({...p,[field]:-1}))
 assert.equal(calculate({...p,bps:0}).meals,0)
 assert.equal(calculate({...p,bps:10000}).meals,480)
 assert.equal(calculate({...p,cents:790}).employee[0],0)
 p.days[1].attendance = 4
 assert.equal(calculate({...p,bps:1250}).meals,4)
 p.days[1].attendance = 0
 assert.equal(calculate(p).meals,0)
 p.days[1].attendance = -1
 assert.throws(()=>calculate(p))
 for(const email of ['a@example.org.uk','a..b@example.net','a@work.de']) assert.throws(()=>business({...fixture().body,email}))
})
test('Turnstile verification double fails closed, requires fresh token and matching origin, hostname and action',async()=>{
 const origin='https://demo.example.org'
 let used = false
 const handle=intake({origin,local:false,secret:'fixture',save:()=>({receipt:crypto.randomUUID()}),
   verify:async(_url,{body})=>{
     const proof=body.get('response')
     const success=!used && proof!=='expired'
     used=proof==='valid'
     return Response.json({success,hostname:proof==='host'?'fake':new URL(origin).hostname,action:proof==='action'?'fake':'planner'})
   }})
 for(const [proof,expected] of [['',403],['expired',403],['host',403],['action',403],['valid',200],['valid',403]]){
   const req=new Request(origin,{method:'POST',headers:{origin,'content-type':'application/json'},body:JSON.stringify({...fixture(),proof})})
   assert.equal((await handle(req)).status,expected)
 }
})

import {connection} from '../supabase/functions/intake/connection.mjs'
import ca from '../supabase/functions/intake/database-ca.mjs'
import {X509Certificate} from 'node:crypto'
test('one self-signed public database root matches the reviewed DER fingerprint',()=>{
 const cert=new X509Certificate(ca)
 assert(cert.ca && cert.verify(cert.publicKey))
 assert.equal(cert.subject,cert.issuer)
 assert.equal(cert.fingerprint256.replaceAll(':','').toLowerCase(),
   '807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa')
 assert(Date.parse(cert.validFrom)<=Date.now() && Date.now()<Date.parse(cert.validTo))
})
test('hosted intake requires project, role, verified TLS and transaction-safe settings',()=>{
 const project='ksfgaolfkfsrhaswmrra'
 const address='postgresql://bb_intake.'+project+':fixture@aws-1-eu-west-1.pooler.supabase.com:6543/postgres'
 const origin='https://bellabona-lunch-planner.pages.dev'
 const deployed=project+'_version'
 const {options,local}=connection(address,origin,undefined,deployed,ca)
 assert.equal(local,false)
 assert.equal(options.prepare,false)
 assert.equal(options.ssl.rejectUnauthorized,true)
 assert.equal(options.ssl.servername,options.host)
 assert.equal(options.ssl.ca,ca)
 assert.deepEqual([options.max,options.connect_timeout,options.idle_timeout],[2,4,10])
 const invalidConfig = {message:'Invalid intake configuration'}
 for(const invalid of [address+'?sslmode=disable',address+'?',address+'#fragment',address+'?options=x',
   address.replace('bb_intake','postgres'),address.replace(project,'other'),address.replace('6543','5432'),
   address.replace('aws-1','aws-2'),address.replace('eu-west-1','eu-west-2'),address.replace('fixture','%zz'),
   address.replace('/postgres','/other')])
   assert.throws(()=>connection(invalid,origin,undefined,deployed,ca),invalidConfig)
 for(const mode of ['compose','', 'false']) assert.throws(()=>connection(address,origin,mode,deployed,ca),invalidConfig)
 for(const id of ['wrong',undefined,project+'_']) assert.throws(()=>connection(address,origin,undefined,id,ca),invalidConfig)
 for(const site of [origin+'/',origin.replace('https','http'),'https://demo.pages.dev'])
   assert.throws(()=>connection(address,site,undefined,deployed,ca),invalidConfig)
 for(const bad of [undefined,null,'','invalid',ca.replace('MIID','MIIE'),ca+ca])
   assert.throws(()=>connection(address,origin,undefined,deployed,bad),invalidConfig)
})
test('only the isolated Compose tuple permits local PostgreSQL',()=>{
 const db='postgresql://bb_intake:fixture@db:5432/postgres'
 const site='http://127.0.0.1:8787'
 const {local,options}=connection(db,site,'compose',undefined)
 assert.equal(local,true)
 assert.equal(options.ssl,false)
 assert.throws(()=>connection(db,site,'compose','hosted'))
 assert.throws(()=>connection(db,site,undefined,undefined))
 assert.throws(()=>connection(db.replace('@db','@localhost'),site,'compose',undefined))
})
test('handler CORS and retry headers under simulated errors',async()=>{
 const origin='https://demo.pages.dev'
 const handle=intake({origin,local:true,save:()=>({limited:true})})
 const request=(headers,method='POST',data=fixture())=>new Request(origin,{method,
   headers:{'content-type':'application/json',...headers},body:method==='POST'?JSON.stringify(data):undefined})
 for(const headers of [{},{origin:'null'},{origin:'https://other.invalid'}]){
   const res=await handle(request(headers))
   assert.equal(res.status,403)
   assert.equal(res.headers.get('access-control-allow-origin'),null)
 }
 for(const [req,status] of [[request({origin},'OPTIONS'),204],[request({origin},'POST',{}),422],[request({origin}),429]]){
   const res=await handle(req)
   assert.equal(res.status,status)
   assert.equal(res.headers.get('access-control-allow-origin'),origin)
   if(status===429) assert.equal(res.headers.get('retry-after'),'60')
 }
 const down=intake({origin,local:true,save:()=>{throw Error('CONNECT_TIMEOUT private fixture')}})
 const response=await down(request({origin}))
 assert.equal(response.status,503)
 assert.equal(response.headers.get('access-control-allow-origin'),origin)
 assert.deepEqual(await response.json(),{status:503})
})
