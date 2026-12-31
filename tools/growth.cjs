// One process, one loopback origin, one fresh browser context and one page.
const {spawn}=require('node:child_process')
const path=require('node:path')
const {chromium,request}=require('playwright')
const {once}=require('node:events')
const readline=require('node:readline')
const assert=require('node:assert/strict')
const origin='http://127.0.0.1:8787'
const intake='http://127.0.0.1:54321/functions/v1/intake'

async function run(mode,exercise){
  const child=spawn(path.resolve('../../../.venv/Scripts/python.exe'),['-B','-m',mode==='mock-discovery'?'tests.worker951':mode==='mock-inline'?'tests.inline95':mode==='mock-voice'?'tests.attended93':mode==='mock-history'?'tests.history94':'tools.showcase','unified'],
    {windowsHide:true,stdio:['pipe','pipe','inherit']})
  const lines=readline.createInterface({input:child.stdout})
  let browser,stop,stopping=false
  const done=new Promise(resolve=>{stop=resolve})
  const timer=setTimeout(()=>child.kill(),45000)
  const exited=once(child,'exit').then(()=>{if(!stopping)stop('Local server stopped.')})
  const interrupt=()=>stop()
  try{
    process.once('SIGINT',interrupt)
    const result=await Promise.race([once(lines,'line'),exited])
    if(!result)throw Error('Close the fallback launcher and check port 8787, local data and the creative worker.')
    clearTimeout(timer)
    const config=JSON.parse(result[0])
    assert.equal(config.origin,origin)
    const probe=await request.newContext({timeout:12000})
    try{
      assert.equal((await probe.get(origin+'/')).status(),401)
      const health=await probe.fetch(intake,{method:'OPTIONS',headers:{Origin:origin,'Access-Control-Request-Method':'POST'},maxRedirects:0})
      assert.equal(health.headers()['access-control-allow-origin'],origin,'Local intake unavailable')
    }finally{await probe.dispose()}
    browser=await chromium.launch({headless:mode!=='show',args:['--start-maximized','--disable-background-networking']})
    browser.once('disconnected',interrupt)
    const context=await browser.newContext({serviceWorkers:'block',
      viewport:mode==='show'?null:{width:1440,height:900}})
    await context.route('**/*',route=>{
      const r=route.request()
      const local=new URL(r.url()).origin===origin
      const submit=r.url()===intake && r.resourceType()==='fetch' && r.method()==='POST'
      const u=new URL(r.url())
      const gateway=mode==='show'&&u.origin==='https://api.retellai.com'&&u.pathname.startsWith('/webrtc-proxy/')&&
        r.frame().url().split('#')[0]===origin+'/voice?talk=1'&&!r.isNavigationRequest()
      return local||submit||gateway?route.continue():route.abort()
    })
    const api=context.request
    const login=await api.post(origin+'/session',{headers:{Origin:'null'},form:{launch:config.launch}})
    delete config.launch
    assert.equal(login.status(),200,'Private login failed')
    const market=await (await api.get(origin+'/api/v1/campaign')).json()
    const original=market.persona==='Office Manager'&&market.city==='Nuremberg'
    for(const [name,url] of Object.entries({research:'research?brief=true',portfolio:'outreach',
      practice:'outreach?practice=1',creative:'creative'})){
      if(name==='portfolio'&&!original)continue
      const result=await api.get(origin+'/api/v1/'+url)
      if(name==='creative'&&result.status()===404){console.log('Creative unavailable · verify installed encoder');continue}
      assert.equal(result.status(),200,'Check '+name+' resources ('+result.status()+')')
      console.log('Ready  '+name)
    }
    console.log('Ready  test calendar, CRM and local planner')
    const page=await context.newPage()
    page.once('close',interrupt)
    page.setDefaultTimeout(16000)
    await page.goto(origin+'/')
    if(original)await page.waitForFunction(()=>document.querySelector('.pipeline li b')?.textContent==='180')
    else await page.locator('#target95 .t-counts').waitFor()
    assert.equal(context.pages().length,1)
    assert.equal(browser.contexts().length,1)
    console.log('Ready  Growth OS · one dashboard · local simulation')
    if(exercise)await exercise(page,context,origin)
    if(mode==='show'){
      console.log('Close this window or press Enter here to exit. Shared Docker services stay available.')
      process.stdin.resume()
      process.stdin.once('data',interrupt)
      const error=await done
      if(error)throw Error(error)
    }
  }finally{
    clearTimeout(timer)
    stopping=true
    process.removeListener('SIGINT',interrupt)
    process.stdin.removeListener('data',interrupt)
    process.stdin.pause()
    if(browser)await browser.close().catch(()=>{})
    if(child.exitCode===null&&child.signalCode===null){
      child.stdin.end()
      const force=setTimeout(()=>child.kill(),350000)
      await exited
      clearTimeout(force)
    }
    console.log('Growth OS closed')
  }
}
module.exports=run
if(require.main===module)run(process.argv[2]).catch(e=>{
  console.error(e.message.split('\n')[0])
  process.exitCode=1
})
