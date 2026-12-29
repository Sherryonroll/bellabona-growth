// Explicit operator launch required. Run against a staging launcher unless piloting privately.
const fs=require('node:fs'),path=require('node:path')
const {pathToFileURL}=require('node:url')
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const mode=process.argv[2]||'inspect'
const staging=process.argv.includes('--stage')
const root=path.resolve('private',staging?'bb_s8_stage':'bb_s8')
const origin='http://127.0.0.1:'+(staging?8869:8868)
const out=path.join(root,'checks',mode+'-'+Date.now())
fs.mkdirSync(out,{recursive:true})
console.log(out)
async function run(){
 const browser=await chromium.launch()
 try{
  const c=await browser.newContext({viewport:{width:1440,height:940},acceptDownloads:true,serviceWorkers:'block',reducedMotion:'reduce'})
  const p=await c.newPage(),errors=[]
  p.setDefaultTimeout(7500)
  p.on('pageerror',e=>{errors.push(e.message);console.log(e.message)})
  p.on('response',r=>{if(r.status()>=400)console.log(r.status(),new URL(r.url()).pathname)})
  const launcher=pathToFileURL(path.join(root,'open.html')).href
  await c.route('**/*',r=>{
   const u=r.request().url()
   if(u===launcher||new URL(u).origin===origin)return r.continue()
   return r.abort()
  })
  await p.goto(launcher)
  await p.waitForURL(origin+'/creative')
  await p.locator('#options input').first().waitFor({state:'attached'})
  await p.click('#catalogue')
  assert.equal(await p.locator('#options input').count(),30)
  assert.equal(await p.locator('#rail [aria-current]').getAttribute('href'),'/creative')
  const rootAPI='/api/v1/creative'
  async function snapshot(id){
   const response=await p.request.get(origin+rootAPI+'/'+id)
   return response.json()
  }
  async function complete(id){
   for(let i=0;i<1200;i++){
    const jobs=await snapshot(id)
    if(i===3||i===40)await p.screenshot({path:path.join(out,'progress-'+i+'.png'),fullPage:true})
    if(i%20===0)console.log(id,jobs.filter(x=>x.state==='passed').length,'passed',jobs.filter(x=>x.error).map(x=>[x.item.id,x.error]))
    if(jobs.some(j=>j.error)&&jobs.every(j=>['failed','passed'].includes(j.state)))throw Error('Export failed')
    if(jobs.every(j=>j.state==='passed')){
     console.log(id,jobs.map(j=>[j.item.creative_id,j.info.seconds,j.info.files,j.info.video]))
     fs.writeFileSync(path.join(out,id+'.json'),JSON.stringify(jobs,null,2))
     return jobs
    }
    await p.waitForTimeout(1000)
   }
   throw Error('Run timeout')
  }
  async function submit(button){
   const event=p.waitForResponse(r=>r.url()===origin+rootAPI&&r.request().method()==='POST')
   await p.click(button)
   const response=await event
   if(!response.ok())throw Error((await response.json()).error.message)
   return (await response.json()).run
  }
  if(['full','english','reopen'].includes(mode)){
   assert(!staging)
   if(mode==='english'){
    await p.selectOption('#source','1')
    await p.selectOption('#city','Hamburg')
    await p.selectOption('#persona','HR Manager')
    await p.fill('#hook','Who invited the spreadsheet to lunch?')
    assert((await p.textContent('#hint')).includes('English detected'))
    assert.equal(await p.locator('#media img,#media video').count(),0)
   }
   await p.click('#catalogue')
   await p.screenshot({path:path.join(out,'before.png'),fullPage:true})
   const start=performance.now()
   const id=mode==='reopen'?process.argv[3]:await submit(mode==='full'?'#campaign':'#three')
   if(mode==='reopen')await p.selectOption('#runs',id)
   console.log('Run',id)
   await p.locator('.gallery').scrollIntoViewIfNeeded()
   const rows=await complete(id)
   if(mode!=='reopen'){
    const elapsed=(performance.now()-start)/1000,total=rows.reduce((n,r)=>n+r.info.seconds,0)
    const timing={run:id,elapsed_seconds:+elapsed.toFixed(3),job_seconds:+total.toFixed(3)}
    fs.writeFileSync(path.join(out,'time.json'),JSON.stringify(timing))
    console.log(timing)
   }
   assert.equal(new Set(rows.map(r=>r.item.creative_id)).size,rows.length)
   if(mode==='english')assert(rows.every(r=>r.item.id==='NUE-03-C'))
   assert.equal(rows.length,mode==='english'?3:30)
   assert(rows.every(j=>j.decision==='pending'&&(mode==='english'?
    j.item.language==='en-GB'&&j.item.city==='Hamburg'&&j.item.persona==='HR Manager'&&
    j.item.hook==='Who invited the spreadsheet to lunch?':!j.item.variant)))
   await p.waitForFunction(()=>!document.querySelector('#zip').disabled)
   await p.locator('#media img').evaluate(img=>img.decode())
   await p.screenshot({path:path.join(out,'studio.png'),fullPage:true})
   const wait=p.waitForEvent('download',{timeout:120000})
   await p.click('#zip')
   await (await wait).saveAs(path.join(out,'review.zip'))
   await p.locator('#items button').nth(2).click()
   await p.locator('video').evaluate(async v=>{
    v.muted=true;await v.play();v.currentTime=v.duration*.68
    await new Promise(yes=>v.addEventListener('seeked',yes,{once:true}));v.pause()
   })
   await p.screenshot({path:path.join(out,'film.png'),fullPage:true})
   await p.locator('#items button').first().click()
  }
  if(mode==='pilot'||mode==='review'){
   const previous=await p.inputValue('#runs')
   if(previous){
    const saved=await snapshot(previous)
    console.log('Persisted run available',saved.length,'items')
   }
   const id=mode==='pilot'?await submit('#batch'):previous
   const rows=await complete(id)
   assert.equal(rows.length,3);assert.equal(rows.flatMap(r=>r.info.files).length,6)
   assert(rows.every(j=>j.decision==='pending'&&!j.item.variant))
   await p.waitForFunction(()=>!document.querySelector('#zip').disabled)
   const wait=p.waitForEvent('download',{timeout:45000})
   await p.click('#zip')
   const d=await wait
   await d.saveAs(path.join(out,'review.zip'))
   await p.screenshot({path:path.join(out,'studio.png')})
   await p.locator('#items button').nth(1).click()
   for(let i=1;i<=4;i++){
    await p.waitForFunction(i=>document.querySelector('#index').textContent.startsWith(i+' '),i)
    await p.locator('#media img').evaluate(img=>img.decode())
    if(i<4)await p.click('#next')
   }
   await p.click('#prev')
   assert.equal(await p.textContent('#index'),'3 / 4')
   await p.locator('#items button').last().click()
   const v=p.locator('video')
   await v.waitFor()
   console.log('Gallery playing',await v.evaluate(async v=>{
    await v.play()
    await new Promise(yes=>v.addEventListener('ended',yes,{once:true}))
    v.currentTime=10.95
    await new Promise(yes=>v.addEventListener('seeked',yes,{once:true}))
    return [v.duration,v.currentTime,v.videoWidth,v.videoHeight]
   },null,{timeout:26000}))
   await p.screenshot({path:path.join(out,'video.png')})
  }
  if(mode==='hooks'){
   assert(!staging)
   await p.selectOption('#source','1')
   assert.equal(await p.inputValue('#format'),'Carousel')
   assert.equal(await p.inputValue('#hook'),'Schon wieder eine Bestellliste?')
   assert.equal(await p.inputValue('#city'),'Nürnberg')
   await p.selectOption('#persona','Office Manager')
   await p.selectOption('#cta','Bedarf prüfen')
   assert.equal(await p.inputValue('#placement'),'LinkedIn feed')
   const shot=async label=>p.screenshot({path:path.join(out,label+'.png'),fullPage:true})
   const choose=async(h,lang)=>{
    await p.fill('#hook',h)
    assert((await p.textContent('#hint')).includes(lang))
    assert.equal(await p.locator('#media img,#media video').count(),0)
   }
   const round=async(h,lang,expected)=>{
    await choose(h,lang)
    const jobs=await complete(await submit('#one'))
    assert.equal(jobs.length,1)
    const j=jobs[0]
    assert.equal(j.item.hook,h)
    assert.equal(j.item.format,await p.inputValue('#format'))
    assert.equal(j.item.story,expected)
    await p.waitForFunction(h=>document.querySelector('#detail strong')?.textContent===h,h)
    if(j.item.format!=='Video')await p.locator('#media img').evaluate(img=>img.decode())
    else await p.locator('#media video').waitFor()
    return j
   }
   const rough='So are you hungeryy'
   await choose(rough,'English detected');await shot('typo')
   const first=await round(rough,'English','table')
   await shot('rough-export')
   await p.click('#correct')
   assert.equal(await p.inputValue('#hook'),'So, are you hungry?')
   await p.selectOption('#language','de-DE')
   assert.equal(await p.inputValue('#hook'),'')
   await p.fill('#hook','Warum essen wir am Schreibtisch?')
   await p.selectOption('#language','en-GB')
   assert.equal(await p.inputValue('#hook'),'So, are you hungry?')
   await p.selectOption('#language','de-DE')
   assert.equal(await p.inputValue('#hook'),'Warum essen wir am Schreibtisch?')
   await p.selectOption('#language','auto')
   await round('Warum essen wir am Schreibtisch?','Deutsch','table')
   await p.selectOption('#language','en-GB')
   await p.selectOption('#format','Static')
   await round('So, are you hungry?','English selected','table')
   await p.selectOption('#language','auto')
   await choose('Wir want lunch today','Uncertain')
   await p.click('#one')
   assert.match(await p.textContent('#error'),/language/)
   await p.selectOption('#language','en-GB')
   assert.equal(await p.inputValue('#hook'),'Wir want lunch today')
   await p.selectOption('#language','auto')
   const long='Who '+('wants lunch '.repeat(11))
   await choose(long,'English')
   await p.click('#one')
   assert.match(await p.textContent('#error'),/Shorten/)
   assert.equal(await p.inputValue('#hook'),long)
   for(const h of ['We love Bella&Bona','Wir empfehlen diesen Lunch!','Free delivery for you','Wir liefern garantiert',
    'We give it five stars','Wir geben fünf Sterne','Who <img src=x>','Wir bestellen jeden Tag']){
    await p.fill('#hook',h)
    const event=p.waitForResponse(r=>r.url()===origin+rootAPI&&r.request().method()==='POST')
    await p.click('#one')
    assert.equal((await event).status(),422,h)
    await p.waitForFunction(()=>document.querySelector('#hook').getAttribute('aria-invalid')==='true')
    assert.equal(await p.inputValue('#hook'),h)
    assert.equal(await p.locator('#media img').count(),0)
   }
   await shot('claim-held')
   await round('Lunch just left the group chat.','English','chat')
   await p.selectOption('#variation','1')
   const original='My fork’s out of office until the soup comes back'
   const one=await round(original,'English','table')
   await shot('reverse')
   await p.selectOption('#variation','2')
   const two=await round(original,'English','table')
   assert.notEqual(one.info.sha256['1.png'],two.info.sha256['1.png'])
   await p.selectOption('#runs',one.batch)
   await p.locator('#detail button').click()
   assert.equal(await p.inputValue('#variation'),'1')
   await p.selectOption('#language','auto')
   await p.selectOption('#variation','0')
   await round('Große Pause, kleine Gabel. Wer deckt den Tisch?','Deutsch','table')
   await p.selectOption('#story','desks')
   await round('Lunch just left the group chat.','English','desks')
   await p.click('#reset')
   await round('Schon wieder eine Bestellliste?','Deutsch','orders')
   for(let i=1;i<=3;i++)await p.click('#next')
   assert.equal(await p.textContent('#index'),'4 / 4')
   await p.click('#prev')
   assert.equal(await p.textContent('#index'),'3 / 4')
   await p.selectOption('#source','0')
   await p.fill('#people','80')
   await p.fill('#cents','2.50')
   assert.equal(await p.inputValue('#hook'),'32 Essen. Wie viel gebt ihr dazu?')
   await p.selectOption('#language','en-GB')
   assert.equal(await p.inputValue('#hook'),'32 meals. How much will you contribute?')
   await p.selectOption('#language','de-DE')
   const finance=await round('32 Essen. Wie viel gebt ihr dazu?','Deutsch','budget')
   assert.equal(finance.item.example.day,8000)
   assert.equal(finance.item.people,80);assert.equal(finance.item.cents,250)
   await shot('finance')
   await p.click('#original')
   assert.equal(await p.inputValue('#hook'),'Was kostet ein gemeinsamer Dienstag?')
   await p.fill('#hook','Wie hoch ist das Budget?')
   await p.fill('#people','99')
   assert.equal(await p.inputValue('#hook'),'Wie hoch ist das Budget?')
   const sourceOption=async id=>p.locator('#source option').evaluateAll((opts,id)=>opts.find(o=>o.text.startsWith(id)).value,id)
   await p.selectOption('#source',await sourceOption('NUE-06-V'))
   await p.fill('#people','65')
   await p.fill('#rate','50')
   await p.fill('#cents','2.50')
   assert.equal(await p.inputValue('#hook'),'Wie werden aus 2,50 € plötzlich 330 €?')
   await p.selectOption('#language','en-GB')
   const english=await round('How does €2.50 turn into €330?','English','budget')
   assert.equal(english.item.example.high,39000)
   await p.selectOption('#source',await sourceOption('NUE-03-S'))
   assert.equal(await p.inputValue('#hook'),'Wer hat mich zum Bestellservice gemacht?')
   await p.click('#original')
   assert.equal(await p.inputValue('#hook'),'Wer hat mich zur Speisekarte gemacht?')
   await round('Wo ist die Bestellliste?','Deutsch','orders')
   await p.selectOption('#source','2')
   await p.check('#food')
   const film=await round('Ich kündige.','Deutsch','resignation')
   assert(film.item.food_only&&!film.item.disclosure.includes('diners'))
   await p.selectOption('#batchLang','en-GB')
   await p.check('#batchFood')
   const result=await complete(await submit('#batch'))
   assert.equal(result.length,3)
   assert(result.every(j=>j.item.food_only&&j.item.language==='en-GB'))
   await p.reload()
   await p.waitForFunction(key=>[...document.querySelector('#runs').options].some(o=>o.value===key),result[0].batch)
   await p.selectOption('#runs',result[0].batch)
   await p.selectOption('#runs',first.batch)
   await p.waitForFunction(h=>document.querySelector('#detail strong')?.textContent===h,rough)
   console.log('Language drafts, custom hooks, input holds, overrides, replay, history and food-only checks passed')
  }
  if(mode==='campaign-review'){
   assert(!staging)
   await p.click('#catalogue')
   await p.waitForFunction(()=>document.querySelector('#summary').textContent.includes('30 / 30'))
   const saved=await p.inputValue('#runs')
   const rows=await snapshot(saved)
   assert.equal(rows.length,30)
   assert(rows.every(r=>r.state==='passed'&&r.decision==='pending'))
   await p.locator('#media img').evaluate(img=>img.decode())
   await p.screenshot({path:path.join(out,'campaign.png'),fullPage:true})
   await p.fill('#hook','Late lunch?')
   assert.equal(await p.locator('#media img').count(),0)
   await p.click('#latest')
   await p.waitForFunction(()=>document.querySelector('#summary').textContent.includes('30 / 30'))
   assert.equal(await p.inputValue('#runs'),saved)
   for(const i of [1,2,4,0])await p.locator('#items button').nth(i).click()
   await p.locator('#media img').evaluate(img=>img.decode())
   assert.equal(await p.locator('video').count(),0)
   await p.selectOption('#batchLang','en-GB')
   assert.match(await p.textContent('#estimate'),/English/)
   // Verify the exact all-English request without starting a second 30-ad campaign.
   let sent
   await p.route('**/api/v1/creative',async r=>{
    if(r.request().method()==='POST'){
     sent=r.request().postDataJSON()
     return r.fulfill({status:409,json:{error:{message:'Offline request captured'}}})
    }
    await r.continue()
   })
   await p.click('#campaign')
   await p.waitForFunction(()=>document.querySelector('#error').textContent==='Offline request captured')
   assert.equal(sent.language,'en-GB')
   assert(sent.campaign&&!sent.items&&!sent.selection)
   await p.click('#latest')
   await p.waitForFunction(()=>document.querySelector('#summary').textContent.includes('30 / 30'))
   console.log('Restored',saved,'and verified draft clearing, rapid slot switching and English batch payload')
  }
  if(mode==='change'){
   assert(staging)
   await p.fill('#hook','Wie viele essen am Dienstag mit?')
   await p.selectOption('#persona','Office Manager')
   await p.selectOption('#city','Hamburg')
   const [job]=await complete(await submit('#one'))
   assert(job.item.variant&&job.item.destination.includes('ham_s8_')&&!job.item.destination.includes('NUE-'))
   await p.waitForFunction(()=>document.querySelector('#detail').innerText.includes('Hamburg'))
   await p.locator('#media img').evaluate(img=>img.decode())
   await p.screenshot({path:path.join(out,'variant.png')})
  }
  for(const [w,h] of [[1440,940],[1024,680],[768,1024],[390,844]]){
   await p.setViewportSize({width:w,height:h})
   await p.evaluate(()=>document.fonts.ready)
   await p.screenshot({path:path.join(out,w+'.png'),fullPage:true})
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+w)
   if(w<=900){
    await p.click('#nav');await p.keyboard.press('Escape')
    assert(await p.evaluate(()=>document.activeElement.id==='nav'))
   }
  }
  await c.route('**/api/v1/crm**',r=>r.abort())
  await p.goto(origin+'/crm',{waitUntil:'commit'})
  assert.equal(await p.locator('#rail [aria-current]').getAttribute('href'),'/crm')
  assert.deepEqual(errors,[])
  console.log('Responsive and navigation checks passed')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
