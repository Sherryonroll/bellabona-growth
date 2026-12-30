// Real controlled order, submitted once through the private console. No arbitrary navigation.
const { chromium }=require('playwright')
const fs=require('node:fs/promises')
const {resolve}=require('node:path')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const origin='http://127.0.0.1:8778'
const phase=process.argv[2]
const inspect=process.argv.includes('--inspect')
assert(/^[A-E]$/.test(phase))
const root=resolve('../S82-Regional-Recovery/Evidence')
const dst=resolve(root,'Stage-'+phase)
const read=async n=>JSON.parse(await fs.readFile(n,'utf8'))
const now=()=>new Date().toISOString()
const sleep=ms=>new Promise(r=>setTimeout(r,ms))
async function main(){
  await fs.mkdir(dst,{recursive:true})
  const order=await read(resolve(root,'Order-'+phase+'.json'))
  assert.equal(order.phase,phase)
  const entry=pathToFileURL(resolve("private/lead-review.html")).href
  const b=await chromium.launch({headless:true})
  const context=await b.newContext({serviceWorkers:'block',reducedMotion:'reduce',viewport:{width:1500,height:1040}})
  const p=await context.newPage()
  const get=id=>p.locator('#'+id)
  const problems=[]
  const record=async (name,obj)=>fs.writeFile(resolve(dst,name+'.json'),JSON.stringify(obj,null,2),{flag:'wx'})
  const readState=async()=>p.evaluate(async()=>{
    const r=await fetch('/api/v1/research')
    return r.ok?await r.json():{problem:r.status}
  })
  await context.route('**/*',r=>r.request().url()===entry||r.request().url().startsWith(origin+'/')?r.continue():r.abort())
  context.on('request',req=>{
    if(req.url()!==entry&&!req.url().startsWith(origin+'/'))problems.push("Unexpected browser traffic")
  })
  p.on('pageerror',err=>problems.push(err.name))
  const city=phase==='E'?'Leipzig':'Nuremberg'
  try{
    p.setDefaultTimeout(75000)
    await p.goto(entry)
    await p.waitForURL(origin+'/')
    await p.goto(origin+'/research')
    await get('controlled').waitFor({timeout:18000})
    const input=p.locator('[name=city]')
    const original=await input.inputValue()
    if(original!==city){
      await input.fill(city)
      await input.press('Tab')
      await p.waitForFunction(c=>document.getElementById('cityTitle').textContent===c,city)
    }
    await p.waitForFunction(stage=>document.getElementById('controlled').textContent.includes('Stage '+stage),phase)
    let d=await readState()
    assert.equal(d.controlled?.id,order.order)
    assert.equal(d.controlled?.preset?.program,phase)
    assert.equal(d.controlled?.preset.city,city)
    if(!d.run && !inspect){
      assert.equal(d.controlled.preset.regional,true)
      assert.equal(d.controlled.preset.scope,phase==='E'?'core':'radius')
      assert(d.controlled.ready && d.permits.some(g=>g.id===order.order))
      await p.screenshot({path:resolve(dst,'desktop.png')})
      await p.setViewportSize({width:390,height:844})
      await get('controlled').scrollIntoViewIfNeeded()
      await p.screenshot({path:resolve(dst,'mobile.png')})
      await p.setViewportSize({width:1500,height:1040})
      await record('Start',{at:now(),phase,city,original,grant:d.controlled.id,preset:d.controlled.preset})
      const pending=p.waitForResponse(r=>r.request().method()==='POST'&&r.url()===origin+'/api/v1/research/engine')
      await get('discover').click()
      const answer=await pending
      assert.equal(answer.status(),200)
      assert.equal((await answer.json()).id,order.order)
      console.log(now(),phase,'submitted')
    }else if(!d.run)throw Error('No submitted research order')
    const start=Date.now()
    let last=''
    while(Date.now()-start<6550000){
      await sleep(9500)
      d=await readState()
      if(d.problem)throw Error('Console response '+d.problem)
      assert.equal(d.run?.id,order.order)
      const status=[d.controlled.provider,d.run.state,d.engine.done,d.engine.used].join(' ')
      if(status!==last){
        console.log(now(),phase,status)
        last=status
      }
      if(['blocked','closed'].includes(d.controlled.provider))break
    }
    assert.equal(d.run.config.city,city)
    await record(inspect?'Recheck':'First-run',{observed:now(),problems,data:d})
    assert.equal(problems.length,0)
    await get('refresh').click()
    await p.waitForFunction(n=>document.getElementById('stage').textContent.includes(n+' tasks'),d.jobs.length)
    await sleep(1200)
    await get('evidenceMetrics').screenshot({path:resolve(dst,'coverage.png')})
    for(const kind of ['inventory','ranked','complete']){
      const pending=p.waitForEvent('download',{timeout:90000})
      await p.locator('#leadFiles a[href*="/leads/'+kind+'"]').click()
      const dl=await pending
      await dl.saveAs(resolve(dst,(inspect?'recheck-':'')+kind+'.csv'))
    }
    console.log(now(),phase,'CSVs',d.engine.rows.length,d.engine.rows.filter(r=>r.local).length,
      d.engine.rows.filter(r=>r.complete).length,d.controlled.provider)
  }finally{await b.close()}
}
main().catch(e=>{console.log(e.name,e.message.replace(/file:\S+/g,'[private]').slice(0,230));process.exitCode=1})
