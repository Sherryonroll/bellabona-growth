const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
Object.assign(process.env,{GROWTH_ISOLATED_TEST:'1',GROWTH_TEST_HOTFIX:'1',GROWTH_TEST_REOPEN:require('node:crypto').randomUUID()})
async function exercise(mode){
 process.env.GROWTH_TEST_EXPIRY=mode==='expire'?'1':''
 process.env.GROWTH_TEST_BREAK=mode==='interrupt'?'yes':''
 await run('mock-discovery',async(p,c,o)=>{
  await p.goto(o+'/research#Discover')
  const box=p.locator('#target95')
  const hit=name=>box.getByRole('button',{name,exact:true}).first().click()
  const field=s=>box.getByLabel(s,{exact:true}).first()
  const wait=s=>box.getByText(s,{exact:false}).first().waitFor({timeout:22000})
  const data=async()=>await (await c.request.get(o+'/api/v1/targets')).json()
  if(mode==='expire'){
    await field('Research city').fill('Berlin')
    await field('Companies').selectOption('1')
    assert.equal(await field('Maximum credits').count(),0)
  }else if(mode==='interrupt'){
    await wait('Approval expired')
  }else{
    await wait('Possible charge')
    const previous=await data()
    assert.equal(previous.live.state,'Stopped')
    assert.equal(previous.live.reserved,1)
    assert.equal(previous.live.pending,true)
  }
  await hit('Prepare research order')
  await wait('Verify balance & operator')
  await hit('Verify balance & operator')
  if(mode==='reopen'){
    await wait('Possible charge')
    const stopped=await data()
    assert.equal(stopped.live.state,'Stopped')
    assert.equal(stopped.live.reserved,0)
    assert.equal(stopped.live.spent,0)
    assert(!stopped.order.authorize)
    console.log('PASS new server reads interrupted order, new order blocked with zero dispatch')
    return
  }
  await wait('Research ready')
  if(mode==='expire'){
    const ready=await data()
    await wait('Approval expired')
    const result=await c.request.post(o+'/api/v1/targets',{
     headers:{Origin:o,'X-CSRF-Token':await p.locator('meta[name=csrf]').getAttribute('content')},
     data:{action:'authorize',revision:ready.revision,serial:ready.serial,order:ready.order.id,confirmation:ready.live.token,confirm:true}})
    assert.equal(result.status(),409)
    assert.equal((await data()).live.reserved,0)
    console.log('PASS shortened approval expiry and stale seal denied')
    return
  }
  await box.getByLabel('I authorize up to',{exact:false}).check()
  await hit('Approve & start research')
  await wait('Reservation pending')
  assert.equal((await data()).live.reserved,1)
  console.log('PASS interrupted mock after first durable reservation')
 })
}
;(async()=>{for(const mode of ['expire','interrupt','reopen'])await exercise(mode)})()
 .catch(e=>{console.error(e.stack.slice(0,480));process.exitCode=1})
