const {chromium}=require('playwright')
const assert=require('node:assert/strict'),fs=require('fs')
const {origin,token,turns}=JSON.parse(fs.readFileSync(0,'utf8'))
const summary=[]
const {checkBackground}=require('./dashboard_rail.cjs')
const out=process.env.GROWTH_TEST_94==='1'?'private/acceptance-94-dev/legacy':'private/s6/final/browser'
fs.mkdirSync(out,{recursive:true})
async function main(){
 const browser=await chromium.launch({args:['--mute-audio']})
 try{
 const context=await browser.newContext({reducedMotion:'reduce',permissions:[],serviceWorkers:'block'})
 await context.addCookies([{name:'growth_session',value:token,url:origin,httpOnly:true,sameSite:'Strict'}])
 const page=await context.newPage()
 page.setDefaultTimeout(4500)
 let blockAudio=false,fails=[],requests=0,stops=0,hold=false,mode='regular',mic=0
 page.on('pageerror',()=>fails.push('pageerror'))
 await context.route('**/*',async r=>{
  const u=new URL(r.request().url())
  if(u.origin!==origin){fails.push('external request');return r.abort()}
  if(u.pathname.endsWith('/sessions') && mode.startsWith('failure-')){
    const code=mode.slice(8)
    if(['mic','gateway','expired','late','delay','permission_delay','units'].includes(code)){
      const now=Date.now()
      const expiration={expired:now-1,delay:now+50,permission_delay:now+700,units:Math.floor(now/1000)}
      if(code==='delay')await new Promise(resolve=>setTimeout(resolve,130))
      return r.fulfill({json:{origin:'synthetic',call_id:'call_fixture',access_token:'fixture_only',
        duration_ms:238000,transport:'gateway',server_time_ms:now,expires_at:expiration[code]??now+7800000,
        ice_servers:[{urls:'stun:stun.l.google.com:19302'},{urls:'stun:stun.cloudflare.com:3478'}]}})
    }
    return r.fulfill({status:503,json:{error:{code,message:'PRIVATE_BODY'}}})
  }
  if(u.pathname.endsWith('/sessions'))requests++
  if(u.pathname.endsWith('/discard'))stops++
  if(u.pathname.endsWith('/recording') && blockAudio)return r.fulfill({status:503,json:{error:{message:'fixture'}}})
  if(u.pathname.endsWith('/finish') && hold)return r.fulfill({status:503,json:{error:{message:'Synthetic results pending'}}})
  if(u.pathname.endsWith('/captions'))return r.fulfill({json:{status:'listening',turns:
    ['regular','contract'].includes(mode)?turns.slice(0,5):[...turns,{role:'user',content:mode==='refusal'?'No thanks.':'Stop recording.'},
    {role:'user',content:'Delayed caption'}]}})
  if(u.pathname.endsWith('/sdk/client.js') && (mode.startsWith('failure-')||mode==='contract')) return r.continue()
  if(u.pathname.endsWith('/sdk/client.js'))return r.fulfill({contentType:'text/javascript',body:
    'export class RetellWebClient {on(k,v){this[k]=v} async startCall(o){ if(o.callId!=="call_fixture"||o.accessToken!=="fixture_only"||o.transport!=="gateway") throw Error();window.fake=this;this.call_started()} stopCall(){this.call_ended()} mute(){window.muted=true} unmute(){window.muted=false}}'})
  return r.continue()
 })
 await page.addInitScript(()=>{window.m=0;navigator.mediaDevices.getUserMedia=()=>{window.m++;throw Error('disabled')};window.RTCPeerConnection=class{constructor(){window.m++;throw Error('disabled')}}})
 const id=x=>page.locator('#'+x)
 const wait=(x,s)=>page.waitForFunction(([x,s])=>document.getElementById(x).textContent.includes(s),[x,s])
 async function open(){
   await page.goto(origin+'/voice')
   await wait('auth','Verified')
   assert(await id('start').isDisabled())
   await id('review').click()
   await id('consent').waitFor()
   for(const field of ['hosted','microphone','recording']){
      assert(await id('start').isDisabled())
      await id(field).check()
   }
   assert(await id('start').isEnabled())
 }
 async function start(){
   await id('start').click()
   if(mode==='refusal'){
     await wait('facts','Refusal')
   }else{
     await wait('connection','Mock connected')
     await wait('turns','fifty-six employees')
   }
   assert(await id('start').isDisabled())
 }
 async function capture(state){
   for(const width of [1440,768,390]){
    await page.setViewportSize({width,height:960})
    await page.evaluate(()=>window.scrollTo(0,0))
    let overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
    assert.equal(overflow,0)
    assert.match(await id('origin').textContent(),/Synthetic simulation/)
    summary.push({state,width,overflow})
    const png=await page.screenshot({path:out+'/'+state+'-'+width+'.png',fullPage:true})
    if(width>900)await checkBackground(page,png,state)
   }
 }
 async function confirmRemoval(idName){
   await id(idName).click()
   await page.getByRole('button',{name:'Withdraw consent and delete',exact:true}).click()
 }
 const messages=[]
 page.on('console',msg=>{if(msg.text().includes('PRIVATE_BODY'))fails.push('raw error')})
 for(const [code,expected] of [['join_ice','ICE server'],['create_http_403','Retell denied access. Check the operator account and agent.'],
        ['create_timeout','timed out'],['reservation','reservation'],['expired','expired'],
        ['expiry_missing','omitted'],['expiry_elapsed','server before handoff'],['units','invalid join timestamp'],
        ['delay','expired before browser'],['permission_delay','expired before browser'],
        ['mic','Microphone permission'],['gateway','Gateway HTTP 403']]){
    mode='failure-'+code
    await open()
    // Drive the actual installed SDK using synthetic objects, with no device, RTC or gateway access.
    await page.evaluate(code=>{
      window.steps=[]
      const realNow=Date.now
      if(code==='expired'||code==='delay')Date.now=()=>realNow()-14400000
      if(code==='gateway')Date.now=()=>realNow()+14400000
      window.RTCPeerConnection=class {
        constructor(opts){window.steps.push(opts.iceServers[1].urls)}
        createDataChannel(){return {close(){}}}
        async createOffer(){return {sdp:'fixture'}}
        async setLocalDescription(desc){this.localDescription=desc}
        close(){}
      }
      navigator.mediaDevices.getUserMedia=async()=>{
        window.steps.push('media stub')
        if(code==='permission_delay')return new Promise(()=>{})
        if(code==='mic')throw new DOMException('PRIVATE_BODY','NotAllowedError')
        return {getTracks:()=>[]}
      }
      const original=window.fetch
      window.fetch=async (url,opts)=>{
        if(String(url).startsWith('https://api.retellai.com/')){
          window.steps.push(url==='https://api.retellai.com/webrtc-proxy/call_fixture/v1/webrtc/sessions'
            && opts.method==='POST' && opts.headers.Authorization==='Bearer fixture_only'?'gateway stub':'unexpected')
          return new Response('PRIVATE_BODY',{status:403})
        }
        return original(url,opts)
      }
    },code)
    await id('start').click()
    await wait('error',expected)
    assert.equal(await id('capture').textContent(),'Not started')
    assert.match(await id('origin').textContent(),/not connected/)
    assert.equal(await id('mic').textContent(),'Off')
    assert(!((await page.locator('body').textContent()).includes('PRIVATE_BODY')))
    assert(await id('start').isDisabled())
    const steps=await page.evaluate(()=>window.steps)
    assert.deepEqual(steps,['gateway','mic','permission_delay'].includes(code)?['stun:stun.cloudflare.com:3478','media stub',
      ...(code==='gateway'?['gateway stub']:[])]:[])
    messages.push(code)
 }
 mode='failure-late'
 await open()
 await page.evaluate(()=>{
    window.RTCPeerConnection=class {close(){}}
    navigator.mediaDevices.getUserMedia=()=>new Promise(resolve=>{
      window.releaseMock=()=>resolve({getTracks:()=>[{stop(){window.trackStopped=true}}]})
    })
 })
 await id('start').click()
 await page.waitForFunction(()=>window.releaseMock!==undefined)
 await confirmRemoval('withdrawActive')
 await wait('outcome','Local copy deleted')
 await page.evaluate(()=>window.releaseMock())
 await page.waitForFunction(()=>window.trackStopped)
 assert.equal(await id('mic').textContent(),'Off')
 assert.equal(stops,1)
 stops=0
 summary.push({sanitizedFailures:messages,lateMockStreamStopped:true})

 // Real 3.0.5 module + FastAPI + complete provider fixture. No sockets or media devices.
 mode='contract'
 await open()
 await page.evaluate(()=>{
   const realFetch=window.fetch
   const steps=window.lifecycle=[]
   const track=window.testTrack={kind:'audio',enabled:true,stop(){steps.push('track stopped')}}
   const stream={getTracks:()=>[track],getAudioTracks:()=>[track]}
   const remote={}
   navigator.mediaDevices.getUserMedia=async opts=>{
     if(!opts.audio || opts.video)throw Error()
     steps.push('permission');return stream
   }
   window.Audio=class {
     async play(){if(this.srcObject!==remote)throw Error();steps.push('play')}
   }
   window.RTCPeerConnection=class {
     constructor({iceServers:ice}){
       if(ice.length!==4 || !ice[0].urls.startsWith('turn:') || !ice[1].urls.startsWith('turns:') ||
         !ice[0].credential || !ice[1].username || ice[2].urls!=='stun:stun.l.google.com:19302' ||
         ice[3].urls!=='stun:stun.cloudflare.com:3478')throw Error()
       steps.push('ICE')
     }
     addTrack(t,s){if(t!==track||s!==stream)throw Error();steps.push('track')}
     createDataChannel(name){steps.push(name);return window.control={close(){steps.push('channel closed')}}}
     async createOffer(){return {type:'offer',sdp:'fixture offer'}}
     async setLocalDescription(desc){
       this.localDescription=desc
       this.onicecandidate({candidate:{toJSON:()=>({candidate:'fixture'})}})
     }
     async setRemoteDescription(desc){
       if(desc.sdp!=='fixture answer'||desc.type!=='answer')throw Error()
       steps.push('answer')
       this.ontrack({streams:[remote],track:{kind:'audio'}})
       this.connectionState='connected'
       this.onconnectionstatechange()
     }
     close(){steps.push('peer closed')}
   }
   window.fetch=async (url,opts)=>{
     const path='https://api.retellai.com/webrtc-proxy/call_fixture/v1/webrtc/sessions'
     if(String(url).startsWith('https:')){
       if(opts.headers.Authorization!=='Bearer fixture_only' ||
         opts.headers['X-Retell-Client-JS-SDK-Version']!=='3.0.5')throw Error()
       if(url===path && opts.method==='POST' && JSON.parse(opts.body).sdp==='fixture offer'){
         steps.push('POST');return Response.json({session_id:'fixture',sdp:'fixture answer'})
       }
       if(url===path+'/fixture' && ['PATCH','DELETE'].includes(opts.method)){
         steps.push(opts.method);return new Response(null,{status:204})
       }
       steps.push('unexpected');throw Error()
     }
     return realFetch(url,opts)
   }
 })
 await start()
 await page.waitForFunction(()=>window.lifecycle.includes('PATCH'))
 await id('mute').click();assert.equal(await page.evaluate(()=>window.testTrack.enabled),false)
 await id('mute').click();assert.equal(await page.evaluate(()=>window.testTrack.enabled),true)
 await page.evaluate(()=>window.control.onmessage({data:JSON.stringify({type:'status',state:'ended'})}))
 await wait('capture','Two channels')
 assert.equal(await id('connection').textContent(),'Disconnected')
 const lifecycle=await page.evaluate(()=>window.lifecycle)
 assert.deepEqual(lifecycle,['ICE','permission','track','control','POST','answer','play','play','PATCH',
   'DELETE','channel closed','track stopped','peer closed'])
 assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0)
 summary.push({installedSdkMockLifecycle:lifecycle})
 assert.equal(requests,1)
 requests=0
 mode='regular'
 await open();await start()
 await id('mute').click();assert.equal(await page.evaluate(()=>window.muted),true)
 await id('mute').click();assert.equal(await page.evaluate(()=>window.muted),false)
 await page.waitForFunction(()=>document.querySelector('#timer').textContent!=='00:00')
 await capture('active')
 blockAudio=true
 await id('end').click();await wait('capture','Load failed')
 await wait('mediaStatus','Retry playback')
 assert(await id('download').isHidden())
 blockAudio=false
 await id('listen').click()
 await wait('capture','Two channels')
 await wait('evidence','Employees 56')
 await wait('evidence','On site 24');await wait('evidence','Canteen')
 await wait('objections','Cost concern · not raised')
 await wait('facts','infrequent')
 await wait('facts','from home')
 await wait('appointment','year not stated')
 await wait('assessment','Human review pending')
 await wait('live','Synthetic')
 await wait('outcome','Mock cost')
 await wait('appointment','Assent heard')
 assert(!(await id('appointment').innerText()).includes('Explicit acceptance'))
 await wait('playbackSource','Saved playback · Synthetic simulation')
 await wait('objections','Employer contribution')
 await wait('facts','changed from 80')
 await page.waitForFunction(()=>document.querySelector('audio').readyState>=1)
 assert.equal(await id('audio').evaluate(x=>x.duration),2)
 assert.equal(await id('audio').evaluate(x=>x.paused),true)
 await capture('review')
 await id('audio').evaluate(async x=>{x.muted=true;await x.play()})
 await page.waitForFunction(()=>document.querySelector('audio').currentTime>0.1)
 await id('audio').evaluate(x=>x.pause())
 const dl=page.waitForEvent('download')
 await id('download').click()
 const file=await dl
 await wait('mediaStatus','Download requested')
 assert.equal(file.suggestedFilename(),'synthetic-simulation.wav')
 assert.equal(fs.statSync(await file.path()).size,64044)
 await file.delete()
 await confirmRemoval('discard');await wait('outcome','Local copy deleted')
 assert(await id('audio').isHidden())
 await open();await start();await page.evaluate(()=>window.fake.call_ended())
 await wait('capture','Two channels')
 assert.equal(await id('connection').textContent(),'Disconnected')
 await open();await start();await page.evaluate(()=>window.fake.error())
 await wait('error','Voice connection failed')
 assert(await id('retry').isVisible())
 await id('retry').click();await wait('capture','Two channels')
 await open();await start();hold=true
 await id('end').click()
 await id('retry').waitFor({timeout:15000})
 await wait('error','Synthetic results pending')
 hold=false
 await id('retry').click();await wait('capture','Two channels')
 mode='refusal'
 await open();await start()
 assert.equal(await id('connection').textContent(),'Disconnected')
 await page.evaluate(()=>{window.fake.call_started();window.fake.call_ended();window.fake.error()})
 assert.equal(await id('connection').textContent(),'Disconnected')
 assert.equal(await id('error').textContent(),'')
 summary.push({afterNoThanks:await id('connection').textContent()})
 assert(await id('end').isDisabled())
 await wait('capture','Two channels')
 mode='regular'
 await open();await start();await confirmRemoval('withdrawActive')
 await wait('outcome','Local copy deleted');assert.equal(stops,2)
 mode='withdraw'
 await open();await id('start').click()
 await page.getByRole('button',{name:'Withdraw consent and delete',exact:true}).click()
 await wait('outcome','Local copy deleted')
 await page.evaluate(()=>{window.fake.call_started();window.fake.error();window.fake.call_ended()})
 assert.equal(await id('connection').textContent(),'Disconnected')
 assert(await id('recap').isHidden())
 assert(await id('audio').isHidden())
 assert.equal(stops,3)
 mic=await page.evaluate(()=>window.m)
 assert.equal(requests,7)
 assert.equal(mic,0);assert.deepEqual(fails,[])
 summary.push({mockJoins:requests,discardRequests:stops,unexpectedRequestsOrErrors:fails,blockedDeviceOrRtcAttempts:mic,mutedSilentPlaybackProgress:true,downloadBytes:64044,disconnectAndRetry:true,pendingThenRetry:true})
 console.log(JSON.stringify(summary))
 fs.writeFileSync(out+'/browser.json',JSON.stringify(summary,null,2))
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.name,e.stack.split('\n').filter(l=>l.includes('voice_ui.cjs')).slice(-3));process.exitCode=1})
