const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
process.env.GROWTH_ISOLATED_TEST='1'
process.env.GROWTH_MOCK_ID=require('node:crypto').randomUUID()
const out='private/final-review/regression/'
require('node:fs').mkdirSync(out,{recursive:true})
async function suite(){
 for(const phase of [1,2,3]){
  await run('mock-history',async(p,c,origin)=>{
    const errors=[]
    p.on('pageerror',e=>{errors.push(e.message);console.log(e.message)})
    p.on('request',r=>{if(!r.url().startsWith(origin+'/')||r.url().endsWith('/sessions'))errors.push('unexpected request')})
    p.on('response',r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname)})
    const get=s=>p.locator(s)
    const button=name=>p.getByRole('button',{name,exact:true})
    const wait=(s,text)=>get(s).filter({hasText:text}).first().waitFor()
    const screenshot=async name=>{
      await p.evaluate(()=>{
        scrollTo(0,0)
        const label=document.createElement('div')
        label.id='fixtureLabel'
        label.textContent='Synthetic test · Mock receipt · Silent audio'
        label.style='position:fixed;bottom:0;right:0;background:#173f34;color:white;padding:6px;z-index:9999;font-size:12px'
        document.body.append(label)
      })
      await p.waitForTimeout(300)
      await p.screenshot({path:out+name+'.png',fullPage:true})
      await p.evaluate(()=>document.querySelector('#fixtureLabel').remove())
    }
    await p.goto(origin+'/voice?talk=1')
    await p.getByRole('link',{name:'Interactive history',exact:true}).click()
    await wait('#attemptStatus','4 of 4')
    const rows=get('#attemptList article')
    assert.equal(await rows.count(),4)
    assert.equal(await rows.filter({hasText:'Expired or deleted'}).locator('button').count(),0)
    assert.equal(await button('Check provider result').count(),0)
    if(phase===1){
      await button('Retry local analysis').click()
      await wait('#attemptStatus','Check completed')
      await p.reload()
      await wait('#attemptList','Awaiting review')
      await screenshot('History-fixtures')
      for(const [filter,count] of [['Interrupted',1],['Expired or deleted',1],['Booked',0],['Awaiting review',1]]){
        await p.selectOption('#attemptFilter',{label:filter})
        assert.equal(await rows.count(),count)
      }
      await p.setViewportSize({width:390,height:844})
      await p.waitForTimeout(400)
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2))
      await screenshot('Mobile-history-fixtures')
      await p.setViewportSize({width:1440,height:900})
    }
    await button(phase===3?'Open recording & transcript':phase===2?'Resume latest review':'Resume review').click()
    await wait('#resolution','Sunday')
    await wait('#resolution','10:00')
    await wait('#resolution','weekday')
    await wait('#facts','55')
    await wait('#turns','January third')
    await get('audio:not([hidden])').waitFor()
    assert.ok(await get('#start').isDisabled())
    assert.equal(await p.getByRole('button',{name:/Book simulated/}).count(),0)
    if(phase!==3)await wait('#caseView','Human review required')
    if(phase===1){
      await screenshot('Review-fixture')
      await c.clearCookies()
      await p.reload()
      await wait('h1','session has ended')
    }
    if(phase===2){
      await get('.agree7 input').check()
      await button('Save without booking').click()
      await wait('.saved','No appointment booked')
    }
    if(phase===3){
      await wait('.saved','No appointment booked')
      await p.getByRole('link',{name:'Interactive history',exact:true}).click()
      await wait('#attemptList','Saved without booking')
      await wait('#caseView','No appointment booked')
      assert.equal(await get('#results [data-id]').count(),1)
      await button('Review and amend').click()
      await get('dialog.amend72').waitFor()
      await p.keyboard.press('Escape')
      await p.goto(origin+'/crm?view=voice&talk=1')
      await wait('#attemptList','Saved without booking')
      const pending=rows.filter({hasText:'Interrupted'})
      await pending.locator('summary').click()
      await pending.getByRole('button',{name:'Withdraw consent…'}).click()
      await button('Keep review').click()
      assert.equal(await pending.count(),1)
      await pending.getByRole('button',{name:'Withdraw consent…'}).click()
      await button('Withdraw consent and delete').click()
      await p.waitForFunction(()=>document.querySelectorAll('#attemptList article').length===4&&
        document.querySelectorAll('#attemptList article details').length===2)
      assert.equal(await rows.filter({hasText:'Expired or deleted'}).count(),2)
      await wait('#attemptList','Saved without booking')
    }
    assert.deepEqual(errors,[])
    console.log('PASS mock attempt history phase',phase)
  })
 }
}
suite().catch(e=>{console.error(e.stack.slice(0,650));process.exitCode=1})

