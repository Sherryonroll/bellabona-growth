// Opt-in local review of an existing consented case. Save only the structured decision, never audio or transcript.
const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
const dir='private/final-review/restricted/'
require('node:fs').mkdirSync(dir,{recursive:true})
run('check',async(p,c,o)=>{
  const campaign=await (await c.request.get(o+'/api/v1/campaign')).json()
  console.log('Selected campaign',campaign.city,campaign.persona)
  await p.route('**/*',r=>{
    const u=new URL(r.request().url())
    const read=['/api/v1/voice/attempts','/api/v1/voice/resume','/api/v1/voice/finish','/api/v1/booking/status']
    if(u.origin===o&&(r.request().method()==='GET'||read.includes(u.pathname)))return r.continue()
    return r.abort()
  })
  await p.goto(o+'/crm?view=voice&talk=1')
  await p.locator('#attemptStatus').filter({hasText:/of|No interactive/}).waitFor()
  const available=p.getByRole('button',{name:'Open recording & transcript',exact:true})
  if(!await available.count()){console.log('No readable archived case');return}
  await available.first().click()
  await p.locator('#live').filter({hasText:'Verified'}).waitFor({state:'attached'})
  assert(await p.locator('#start').isDisabled())
  const panel=p.locator('#resolution')
  await panel.waitFor()
  await panel.screenshot({path:dir+'Interactive.png'})
  console.log('Verified existing consented local decision. No provider request, audio export or transcript capture.')
}).catch(e=>{console.error(e.name);process.exitCode=1})

