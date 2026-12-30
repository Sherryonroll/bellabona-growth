// An isolated browser. No navigation or requests beyond the assessment console.
const {chromium}=require('playwright')
const {resolve}=require('node:path')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs/promises')
const assert=require('node:assert/strict')
const origin='http://127.0.0.1:8778'
const base=resolve(process.env.BB_EVIDENCE_CHECK||'private/evidence-check')
const results=[]
async function main(){
  await fs.mkdir(base,{recursive:true})
  const browser=await chromium.launch({headless:true})
  const context=await browser.newContext({serviceWorkers:'block',reducedMotion:'reduce',viewport:{width:1500,height:1100}})
  const p=await context.newPage()
  const file=pathToFileURL(resolve("private/lead-review.html")).href
  const get=id=>p.locator('#'+id)
  const field=k=>p.locator('[name="'+k+'"]')
  const problems=[]
  const wait=async test=>p.waitForFunction(test,undefined,{timeout:320000})
  context.on('request',req=>{
    if(req.url()!==file&&!req.url().startsWith(origin+'/'))problems.push('Outside browser request')
  })
  await context.route('**/*',r=>{
    const url=r.request().url()
    return url===file||url.startsWith(origin+'/')?r.continue():r.abort()
  })
  p.on('pageerror',err=>{problems.push(err.name);console.log('Page error',err.message.slice(0,90))})
  p.on('response',resp=>{if(resp.status()>=400)console.log('HTTP',resp.status(),new URL(resp.url()).pathname)})
  const shot=async label=>p.screenshot({path:resolve(base,label+'.png'),animations:'disabled'})
  async function check(type,city,options={}){
    const recorded=!!options.recorded
    if(await field('city').inputValue()!==city){
      await field('city').fill(city)
      await field('city').press('Tab')
      await p.waitForFunction(c=>document.getElementById('cityTitle').textContent===c,city)
    }
    await wait(()=>!document.getElementById('settings').elements.city.disabled)
    const persona=options.persona||'Office Manager'
    if(await field('persona').inputValue()!==persona){
      const changed=p.waitForResponse(r=>r.url().includes('/api/v1/research?'))
      await field('persona').selectOption(persona)
      await changed
    }
    await wait(()=>!document.getElementById('settings').elements.city.disabled)
    const picker=get('orderId')
    const grant=picker.locator('option').filter({hasText:recorded?'Offline · Retained':'Offline · Synthetic'}).first()
    await picker.selectOption(await grant.getAttribute('value',{timeout:7500}))
    const enrich=!!options.enrich
    await get('researchMode').selectOption(enrich?'enrich':'discover')
    if(enrich){
      const saved=get('planSource').locator('option').filter({hasText:options.source||'Synthetic fixture'}).first()
      await get('planSource').selectOption(await saved.getAttribute('value',{timeout:6000}))
    }
    await field('target').fill(String(options.target||5))
    await get('pool').fill(String(options.pool||8))
    await get('simBudget').fill(String(options.units||64))
    await field('minimum').fill(String(options.min||50))
    if(options.filter){
      await get('planFilters').locator('summary').click()
      await get('planSectors').locator('input[value="'+options.filter+'"]').check()
    }
    if(!recorded&&options.shot){
      await p.evaluate(()=>scrollTo(0,0))
      await shot(type+'-order')
    }
    const response=p.waitForResponse(r=>r.url()===origin+'/api/v1/research/engine' && r.request().method()==='POST')
    const start=Date.now()
    await get('discover').click()
    const resp=await response
    if(!resp.ok())throw Error('Submission '+resp.status()+' '+await get('error').innerText())
    const run=(await resp.json()).id
    console.log('Accepted',type)
    await p.waitForFunction(id=>document.getElementById('history').value===id,run)
    await wait(()=>/Run complete|Ready for review|Partial results/.test(document.getElementById('stage').textContent)||!document.getElementById('error').hidden)
    assert(await get('error').isHidden())
    const result=await p.evaluate(async id=>{
      const response=await fetch('/api/v1/research?run='+id)
      const d=await response.json()
      if(!d.engine)return {error:response.status}
      const e=d.engine
      return {id:d.run.id,city:d.run.config.city,persona:d.run.config.persona,provider:d.run.config.provider,
        mode:d.run.config.plan.mode,state:d.run.state,minimum:d.run.config.minimum,sector:d.run.config.plan.sectors,
        units:e.evidence.units,allowance:e.evidence.allowance,traffic:e.evidence.reported,fields:e.evidence.coverage,
        queries:e.evidence.queries?.length,selected:e.rows.length,local:e.rows.filter(r=>r.local).length,
        potential:e.rows.filter(r=>r.potential).length,complete:e.rows.filter(r=>r.complete).length,
        buyers:e.rows.filter(r=>r.buyer).length,icp:e.rows.filter(r=>r.icp).length,
        events:e.rows.filter(r=>r.current.length).length,qualified:e.rows.filter(r=>r.qualified).length,
        errors:d.jobs.filter(j=>j.state==='failed').length,held:e.rows.filter(r=>r.research_hold).length,
        outside:e.rows.filter(r=>r.stage==='Outside size').length,failures:e.rows.reduce((a,r)=>a+r.errors.length,0)}
    },run)
    console.log(type,JSON.stringify({...result,id:undefined}))
    assert.equal(result.id,run)
    assert.equal(result.traffic,0)
    assert.equal(result.qualified,0)
    assert(result.units<=result.allowance)
    assert.equal(result.city,city)
    assert.equal(result.persona,persona)
    assert.equal(result.errors+result.failures,0)
    assert.equal(result.mode,enrich?'enrich':'discover')
    if(!enrich)assert(result.queries>0)
    if(!recorded)assert(result.local>0)
    for(const kind of ['inventory','ranked','complete']){
      const pending=p.waitForEvent('download')
      await p.locator('#leadFiles a[href*="/leads/'+kind+'"]').click()
      const dl=await pending
      await dl.saveAs(resolve(base,type+'-'+kind+'.csv'))
    }
    result.elapsedToCsvMs=Date.now()-start
    if(!recorded&&options.shot){
      await get('evidenceMetrics').scrollIntoViewIfNeeded()
      await get('evidenceMetrics').screenshot({path:resolve(base,type+'-coverage.png')})
      await get('evidenceMetrics').locator('summary').click()
      await get('evidenceMetrics').screenshot({path:resolve(base,type+'-queries.png')})
      await get('evidenceMetrics').locator('summary').click()
      await get('leadResults').screenshot({path:resolve(base,type+'-results.png')})
      await p.locator('.leadOpen').first().click()
      await get('detail').waitFor()
      await get('body').getByText('Research trail',{exact:true}).scrollIntoViewIfNeeded()
      await get('body').getByText('Page selection and cache decisions',{exact:true}).click()
      await get('body').getByText('Research trail',{exact:true}).evaluate(el=>el.scrollIntoView({block:'start'}))
      await shot(type+'-trace')
      await p.keyboard.press('Escape')
      await p.setViewportSize({width:390,height:844})
      await get('evidenceMetrics').scrollIntoViewIfNeeded()
      await wait(()=>document.getElementById('nav').getAttribute('aria-expanded')==='false')
      result.mobileWidth=await p.evaluate(()=>document.documentElement.scrollWidth)
      assert(result.mobileWidth<=390)
      await get('evidenceMetrics').screenshot({path:resolve(base,type+'-mobile.png')})
      await p.setViewportSize({width:1500,height:1100})
    }
    if(options.handoff){
      assert(!recorded)
      await get('reviewHandoff').click()
      await p.getByText('Prepare reviewed handoff',{exact:true}).click()
      await wait(()=>document.getElementById('reviewNote').textContent.includes('Reviewed for draft'))
      await p.goto(origin+'/outreach')
      const summary=await p.evaluate(async()=>{
        const resp=await fetch('/api/v1/outreach')
        const d=await resp.json()
        return [resp.status,d.city,d.records?.length,d.send_allowed]
      })
      assert.deepEqual(summary,[200,city,Math.min(result.local,10),false])
      result.handoff=summary[2]
      await shot(type+'-handoff')
    }
    results.push({type,...result})
    await fs.writeFile(resolve(base,'summary.json'),JSON.stringify(results,null,2))
    await p.goto(origin+'/research')
    await get('planInputs').waitFor({timeout:9500})
  }
  try{
    await p.goto(file)
    await p.waitForURL(origin+'/')
    await p.goto(origin+'/research')
    await get('planInputs').waitFor({timeout:9500})
    if(process.argv.includes('--thin')){
      await check('thin','Bremen',{units:5,pool:8})
      await check('deeper','Bremen',{units:52,pool:8,enrich:true})
      assert(results[1].local>results[0].local)
    }else if(process.argv.includes('--scale')){
      await check('scale','Hannover',{target:50,pool:140,units:500})
      assert.equal(results[0].selected,140)
      assert(results[0].complete>=50)
      assert(results[0].icp>=50)
    }else if(process.argv.includes('--recorded')){
      await check('pilot-replay','Nuremberg',{enrich:true,source:'Saved pilot',recorded:true,pool:5,units:25})
      await check('recorded-city','Nuremberg',{recorded:true,pool:15,target:10,units:80})
    }else{
      await check('nuremberg','Nuremberg',{handoff:true})
      if(!process.argv.includes('--smoke')){
        await check('leipzig','Leipzig',{handoff:true,shot:true})
        await check('targeted','Leipzig',{enrich:true,shot:true,target:2})
        await check('hannover','Hannover',{handoff:true})
        await check('threshold','Hannover',{min:300})
        await check('buyer','Hannover',{persona:'HR / People and Culture'})
        await check('industry','Hannover',{filter:'Manufacturing',shot:true})
      }
    }
    assert.deepEqual(problems,[])
    console.log("Offline dashboard checks completed",results.length)
  }finally{await browser.close()}
}
main().catch(e=>{console.log(e.name,e.message.replace(/file:\S+/g,'[private]').slice(0,360));process.exitCode=1})
