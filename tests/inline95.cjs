const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
process.env.GROWTH_ISOLATED_TEST='1'
run('mock-inline',async(p,c,o)=>{
  let sessions=0,permits=0
  p.on('request',r=>{if(r.url().endsWith('/sessions'))sessions++
    if(r.url().endsWith('/authorize'))permits++})
  await p.goto(o+'/voice?talk=1')
  await p.waitForFunction(()=>!document.getElementById('review').disabled)
  assert.equal(permits,0)
  for(const persona of ['Office Manager','HR Manager']){
    await p.selectOption('#persona',persona)
    await p.fill('#prepaid95','200')
    await p.check('#billing95')
    await p.check('#authorize95')
    await p.click('#review')
    await p.waitForSelector('#consent:visible')
    assert.equal(await p.inputValue('#prepaid95'),'')
    for(const id of ['microphone','recording','hosted']){
      assert(await p.isDisabled('#start'))
      assert(!await p.isChecked('#'+id))
      await p.check('#'+id)
    }
    assert(!(await p.isDisabled('#start')))
  }
  await p.reload()
  await p.waitForFunction(()=>!document.getElementById('review').disabled)
  assert(await p.isDisabled('#start'))
  assert.equal(permits,2)
  assert.equal(sessions,0)
  console.log('PASS mock repeat permits, reset and permissions, no sessions')
}).catch(e=>{console.error(e.message);process.exitCode=1})
