// Isolated browser doubles only. No Cloudflare or hosted function calls.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
async function run(){
 const b=await chromium.launch()
 try{
  const p=await b.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'})
  p.setDefaultTimeout(5000)
  const ids=[], proofs=[]
  let blocked=true
  await p.route('**/settings.mjs',r=>r.fulfill({contentType:'text/javascript',
    body:"export const siteKey='fixture',endpoint='/simulate'"}))
  await p.route('https://challenges.cloudflare.com/**',r=>blocked?r.abort():r.fulfill({
    contentType:'text/javascript',body:`window.turnstile={
      render:(selector,options)=>{window.events=options;return 'widget'},
      remove:()=>{},getResponse:()=>window.token}`}))
  await p.route('**/simulate',r=>{
    const data=r.request().postDataJSON()
    ids.push(data.id);proofs.push(data.proof)
    return r.fulfill({status:ids.length===1?403:503,json:{}})
  })
  await p.goto('http://127.0.0.1:8787/')
  await p.click('#lang')
  await p.click('#cta')
  await p.click('#sample')
  await p.getByText(/Verification blocked/).waitFor()
  await p.screenshot({path:'private/fix2/verification.png',fullPage:true})
  assert(await p.isDisabled('#send'))
  blocked=false
  await p.click('#retryProof')
  await p.waitForFunction(()=>window.events)
  for(const name of ['expired','error','timeout']){
    await p.evaluate(n=>window.events[n+'-callback'](),name)
    assert(await p.isDisabled('#send'))
    await p.click('#retryProof')
  }
  for(const token of ['first','fresh']){
    await p.evaluate(t=>{window.token=t;window.events.callback(t)},token)
    await p.click('#send')
    await p.waitForFunction(()=>!document.querySelector('form').inert)
    assert(await p.isDisabled('#send'))
    assert.equal(await p.inputValue('[name=person]'),'Lena Beispiel')
    assert.match(await p.innerText('#result'),/576/)
  }
  assert.equal(ids.length,2)
  assert.equal(ids[0],ids[1])
  assert.deepEqual(proofs,['first','fresh'])
  const folder=process.argv[2]
  assert(folder && /^fallback-[a-f0-9]{12}$/.test(folder))
  await p.route('https://preview.invalid/**',route=>{
    const file=path.basename(new URL(route.request().url()).pathname)||'index.html'
    const options={path:path.join('output',folder,file)}
    if(file.endsWith('mjs')) options.contentType='text/javascript'
    return route.fulfill(options)
  })
  await p.goto('https://preview.invalid/')
  await p.waitForSelector('.total')
  await p.fill('#weeks','2')
  assert.match(await p.innerText('#result'),/288/)
  assert.equal(await p.locator('form,#cta,#challenge').count(),0)
  console.log('PASS simulated widget recovery, fresh proof, stable ID and calculator-only artifact')
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})
