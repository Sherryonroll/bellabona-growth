const {chromium}=require('playwright')
const {resolve}=require('node:path')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs/promises')
const assert=require('node:assert/strict')
const origin='http://127.0.0.1:8778'
const folder=resolve('private/browser')
const errs=[],outside=[]
async function main(){
  const browser=await chromium.launch({headless:true})
  const ctx=await browser.newContext({serviceWorkers:'block',reducedMotion:'reduce',viewport:{width:1440,height:1000}})
  const p=await ctx.newPage()
  const file=pathToFileURL(resolve("private/lead-review.html")).href
  await ctx.route('**/*',r=>{
    const u=r.request().url()
    if(u===file||u.startsWith(origin+'/'))return r.continue()
    outside.push(new URL(u).protocol)
    return r.abort()
  })
  p.on('pageerror',e=>errs.push(e.message))
  p.on('response',resp=>{if(resp.status()>=400)errs.push([resp.status(),new URL(resp.url()).pathname])})
  const get=id=>p.locator('#'+id)
  const wait=async tester=>p.waitForFunction(tester,undefined,{timeout:170000})
  const record=async title=>p.screenshot({animations:'disabled',path:resolve(folder,title+'.png')})
  try{
    await fs.mkdir(folder,{recursive:true})
    await p.goto(file)
    await p.waitForURL(origin+'/')
    await p.goto(origin+'/research')
    await get('order').waitFor({state:'visible'})
    const change=async city=>{
      const c=p.locator('[name=city]')
      await c.fill(city)
      await c.press('Tab')
      await p.waitForFunction(c=>document.getElementById("cityTitle").textContent===c,city)
      await p.waitForFunction(()=>!document.getElementById("settings").elements.city.disabled)
    }
    const start=async (target,pool)=>{
      await p.locator('[name=target]').fill(String(target))
      await get('pool').fill(String(pool))
      console.log('before',await get('allowance').innerText())
      const response=p.waitForResponse(r=>r.url()===origin+'/api/v1/research/engine' && r.request().method()==='POST')
      await get('discover').click()
      const launched=await response
      assert.equal(launched.status(),200)
      const created=(await launched.json()).id
      await p.waitForFunction(id=>document.getElementById('history').value===id,created)
      await wait(()=>document.getElementById('stage').textContent.includes('tasks')||!document.getElementById('error').hidden)
      if(!await get('error').isHidden())throw Error(await get('error').innerText())
      await wait(()=>/Run complete|Ready for review|Partial results/.test(document.getElementById('stage').textContent))
      console.log('finished',await get('stage').innerText(),(await get('metrics').innerText()).replaceAll('\n',' '))
    }
    const save=async kind=>{
      const link=p.locator('#leadFiles a').nth(kind)
      const pending=p.waitForEvent('download')
      await link.click()
      const d=await pending
      const stream=await d.createReadStream(),parts=[]
      for await(const part of stream)parts.push(part)
      const csv=Buffer.concat(parts)
      assert.equal(csv.toString('utf8').trimEnd().split('\n').length-1,Number((await link.innerText()).match(/\d+/)[0]))
      return csv
    }
    if(process.argv.includes('--archive')){
      await start(50,180)
      for(let j=0;j<3;j++){
        const csv=await save(j)
        const expected=await fs.readFile(resolve(process.env.BB_REPLAY_OUTPUT || '../S82-Recovery',['Current-Inventory','Ranked-Prospects','Assessment-Ready'][j]+'.csv'))
        assert.equal(Buffer.compare(csv,expected),0,'Browser download must exactly match offline replay')
      }
      console.log('retained export parity confirmed')
    }
    if(process.argv.includes('--fixtures')){
      for(const city of ['Leipzig','Bremen']){
        await change(city)
        await start(4,8)
        assert.equal(await get('leadRows').locator('tr').count(),4)
        await get('leadFilter').selectOption('complete')
        assert.equal(await get('leadRows').locator('tr').count(),2)
        await get('leadSearch').fill('Wolkenprobe')
        assert.equal(await get('leadRows').locator('tr').count(),1)
        await save(1)
        await get('leadSearch').fill('')
        await get('leadFilter').selectOption('all')
        await record('Desktop')
        await get('leadResults').scrollIntoViewIfNeeded()
        await record('Ranked')
        await p.locator('.leadOpen').first().click()
        await get('detail').waitFor()
        await record('Evidence')
        await p.keyboard.press('Escape')
        await p.setViewportSize({width:390,height:844})
        await p.evaluate(()=>scrollTo(0,0))
        await p.waitForFunction(()=>document.querySelector('#nav').getAttribute('aria-expanded')==='false')
        await record('Mobile')
        await get('leadRows').locator('tr').first().scrollIntoViewIfNeeded()
        await record('Mobile-results')
        assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),390)
        await p.setViewportSize({width:1440,height:1000})
        await get('reviewHandoff').click()
        await p.getByText('Prepare reviewed handoff',{exact:true}).click()
        await wait(()=>document.getElementById('reviewNote').textContent.includes('Reviewed for draft'))
        await p.goto(origin+'/outreach')
        const result=await p.evaluate(async()=> {
          const resp=await fetch('/api/v1/outreach')
          const v=await resp.json()
          return [resp.status,v.city,v.records?.length,v.send_allowed,v.records?.filter(x=>x.research_hold).length]
        })
        assert.deepEqual(result,[200,city,4,false,3])
        console.log('handoff confirmed',city)
        await p.goto(origin+'/research')
        await get('order').waitFor({state:'visible'})
      }
    }
    if(process.argv.includes('--inspect')){
      await change('Leipzig')
      await record('Desktop')
    }
    assert.deepEqual(outside,[])
    assert.deepEqual(errs,[])
    console.log('external requests 0, page errors 0')
  }catch(e){
    console.log('failed',e.message.slice(0,320),errs,outside,await get('error').textContent({timeout:800}).catch(()=>''),await get('stage').textContent({timeout:800}).catch(()=>''))
    process.exitCode=1
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
