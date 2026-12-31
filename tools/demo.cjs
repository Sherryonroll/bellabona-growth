// Operator-only launch. Proofs stay on inherited pipes and in memory.
const {spawn}=require('node:child_process')
const path=require('node:path')
const {chromium}=require('playwright')
const {once}=require('node:events')
const readline=require('node:readline')
const assert=require('node:assert/strict')


async function run(mode,task){
 const children=[], pages={}, services={}, contexts={}
 let browser, stopping=false, stop
 const done=new Promise(resolve=>{stop=resolve})
 async function start(name){
   const child=spawn(path.resolve('../../../.venv/Scripts/python.exe'),['-B','-m','tools.showcase',name],
     {windowsHide:true,stdio:['pipe','pipe','inherit']})
   child.renderer=name==='creative'
   children.push(child)
   child.once('exit',()=>{if(!stopping)stop('Service stopped: '+name)})
   const lines=readline.createInterface({input:child.stdout})
   const timeout=setTimeout(()=>child.kill(),45000)
   try{
     const message=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('Check '+name+' resources and port')})])
     const s=services[name]=JSON.parse(message[0])
     const c=contexts[name]=await browser.newContext({permissions:[],serviceWorkers:'block',
       ...(mode==='show'?{viewport:null}:{viewport:{width:1920,height:1080}})})
     const allowed=new Set([s.origin])
     if(name==='planner') allowed.add('http://127.0.0.1:54321')
     await c.route('**/*',r=>allowed.has(new URL(r.request().url()).origin)?r.continue():r.abort())
     if(s.launch){
       const login=await c.request.post(s.origin+'/session',{headers:{Origin:'null'},form:{launch:s.launch}})
       assert.equal(login.status(),200)
       if(name==='practice'){
         const extra=contexts.outreach=await browser.newContext({permissions:[],serviceWorkers:'block',
           ...(mode==='show'?{viewport:null}:{viewport:{width:1920,height:1080}})})
         services.outreach={origin:s.origin}
         await extra.route('**/*',r=>new URL(r.request().url()).origin===s.origin?r.continue():r.abort())
         const signed=await extra.request.post(s.origin+'/session',{headers:{Origin:'null'},form:{launch:s.launch}})
         assert.equal(signed.status(),200)
       }
       delete s.launch
     }
     const page=pages[name]=await c.newPage()
     page.on('pageerror',()=>console.error('Browser error in '+name))
     page.setDefaultTimeout(12500)
     const route={review:'/',practice:'/voice',creative:'/creative',planner:'/'}[name]
     assert.equal((await page.goto(s.origin+route)).status(),200)
     const api=async endpoint=>(await c.request.get(s.origin+'/api/v1/'+endpoint,{timeout:16000})).status()
     if(name==='review') {
       await page.waitForFunction(()=>document.querySelector('.pipeline li b')?.textContent==='180')
       assert.equal(await api('research?brief=true'),200)
       assert.equal(await api('outreach'),200)
       const anon=await browser.newContext()
       try{
         assert.equal((await anon.request.get(s.origin+'/api/v1/campaign')).status(),401)
         assert.equal((await c.request.post(s.origin+'/api/v1/research/engine',{data:{}})).status(),403)
       }finally{await anon.close()}
     }
     if(name==='practice') {
       const csrf=await page.locator('meta[name=csrf]').getAttribute('content')
       const post=await c.request.post(s.origin+'/api/v1/booking/availability',{data:{},headers:{Origin:s.origin,'X-CSRF-Token':csrf}})
       assert.equal(post.status(),200,'Booking availability '+post.status())
       assert.equal(await api('outreach'),200)
     }
     if(name==='creative') assert.equal(await api('creative'),200)
     if(name==='planner'){
       await page.locator('#result').filter({hasText:'576'}).waitFor()
       const check=await c.request.fetch('http://127.0.0.1:54321/functions/v1/intake',{
         method:'OPTIONS',headers:{Origin:s.origin,'Access-Control-Request-Method':'POST'},maxRedirects:0,timeout:6000})
       assert.equal(check.headers()['access-control-allow-origin'],s.origin,'Local intake origin check failed')
     }
     console.log('Ready  '+name+'  '+s.origin)
   }finally{clearTimeout(timeout)}
 }
 try{
   process.once('SIGINT',()=>stop())
   browser=await chromium.launch({headless:mode!=='show',args:['--start-maximized','--disable-background-networking']})
   browser.on('disconnected',()=>stop())
   for(const name of ['review','practice','creative','planner']) await start(name)
   if(task) await task({browser,pages,services,contexts})
   if(mode==='show'||mode==='tour-test'){
     await require('./tour.cjs')({browser,pages,services,contexts,stop})
     if(mode==='show'){
       console.log('Press Enter here to close the demo. Shared Docker services stay available.')
       process.stdin.resume()
       process.stdin.once('data',()=>stop())
     }
     const failure=await done
     process.stdin.pause()
     if(failure) throw Error(failure)
   }
 }finally{
   stopping=true
   if(browser) await browser.close().catch(()=>{})
   await Promise.all(children.map(async child=>{
     if(child.exitCode!==null||child.signalCode)return
     const exited=once(child,'exit')
     child.stdin.end()
     const timer=setTimeout(()=>child.kill(),child.renderer?350000:9000)
     await exited
     clearTimeout(timer)
   }))
   console.log('Private demo closed')
 }
}
module.exports=run
if(require.main===module) run(process.argv[2]).catch(e=>{console.error(e.message.split('\n')[0]);process.exitCode=1})

