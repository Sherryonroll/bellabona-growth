// Single authenticated tab. No grants for the microphone: the role-player must allow capture.
const {chromium}=require('playwright')
const {once}=require('node:events')
const assert=require('node:assert/strict')
async function start(){
 const config=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
 const origin='http://127.0.0.1:8787'
 assert.equal(config.origin,origin)
 const browser=await chromium.launch({headless:false,args:['--start-maximized','--disable-background-networking']})
 try{
  const context=await browser.newContext({viewport:null,serviceWorkers:'block'})
  await context.route('**/*',route=>{
    const r=route.request(),u=new URL(r.url())
    const gateway=!config.history&&u.origin==='https://api.retellai.com'&&u.pathname.startsWith('/webrtc-proxy/')&&
     r.frame().url().split('#')[0]===origin+'/voice?talk=1'&&!r.isNavigationRequest()
    const planner=r.url()==='http://127.0.0.1:54321/functions/v1/intake'&&r.method()==='POST'
    return u.origin===origin||gateway||planner?route.continue():route.abort()
  })
  const login=await context.request.post(origin+'/session',{headers:{Origin:'null'},form:{launch:config.launch}})
  delete config.launch
  assert.equal(login.status(),200)
  const page=await context.newPage()
  await page.goto(origin+(config.history?'/crm?view=voice&talk=1':'/'))
  await Promise.race([once(page,'close'),once(browser,'disconnected')])
 }finally{await browser.close()}
}
start().catch(()=>{console.error('Attended browser unavailable. Close old launchers and retry.');process.exitCode=1})

