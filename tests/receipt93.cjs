// Opt-in operator verification only. Fixed UUID. Never request an unrestricted list or log contacts.
const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
const receipt=process.env.GROWTH_DEMO_RECEIPT||''
delete process.env.GROWTH_DEMO_RECEIPT
if(require('node:crypto').createHash('sha256').update(receipt).digest('hex')!==
   '4b389d1a99b70ea57850a05d06a8870a647efd1bd4d12579d4b2b492545c7e79'){
  throw Error('This check is restricted to the approved demo receipt.')
}
run('check',async(p,c,origin)=>{
 let reads=0
 await p.route('**/api/v1/crm/**',route=>{
   const r=route.request()
   if(r.url()===origin+'/api/v1/crm/search')return route.continue()
   if(r.url()===origin+'/api/v1/crm/hosted'&&r.method()==='POST'&&r.postDataJSON().search===receipt&&reads++===0)return route.continue()
   return route.abort()
 })
 await p.getByRole('link',{name:'CRM & Enquiries'}).click()
 const get=s=>p.locator(s)
 await get('#feedback').filter({hasText:'Local simulation'}).waitFor()
 await p.selectOption('#environment','hosted')
 await p.fill('[name=search]',receipt)
 await p.selectOption('[name=stage]','Pending')
 await p.getByRole('button',{name:'Apply filters'}).click()
 await get('#record h2').waitFor()
 const t=await get('#record').textContent()
 for(const value of [receipt,'Nürnberg','120','17%','20','80','240.00','Pending','Due','Hosted · read only','Task history'])assert.ok(t.includes(value))
 assert.equal(reads,1)
 assert.equal(await get('#record button').count(),0)
 assert.equal(await get('#list button').count(),1)
 console.log('PASS single hosted demo receipt, calculator, read-only status, due date and history. No hosted writes.')
}).catch(()=>{console.error('Receipt check incomplete. No private fields logged.');process.exitCode=1})
