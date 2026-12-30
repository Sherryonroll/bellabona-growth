// Local, saved review only. No account requests, discovery, approvals or outbound traffic.
const {chromium}=require('playwright')
const {resolve}=require('node:path')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs/promises')
const assert=require('node:assert/strict')
const origin='http://127.0.0.1:8778'
const entry=pathToFileURL(resolve("private/lead-review.html")).href
const base=resolve('../S82-Final/Evidence')
const target=process.argv.includes('--recheck')?resolve(base,'Recheck'):base
const generate=process.argv.includes('--generate')
const verify=generate||process.argv.includes('--verify')
async function run(){
 await fs.mkdir(target,{recursive:true})
 const b=await chromium.launch({headless:true})
 const ctx=await b.newContext({serviceWorkers:'block',reducedMotion:'reduce',viewport:{width:1480,height:960}})
 const p=await ctx.newPage()
 const $=id=>p.locator('#'+id)
 const issues=[]
 const sizes=[]
 const counts={}
 p.setDefaultTimeout(15500)
 const results=async()=>p.evaluate(async()=>await (await fetch('/api/v1/research')).json())
 p.on('pageerror',e=>issues.push(e.name+' '+e.message.slice(0,95)))
 p.on('response',r=>{if(r.status()>=400)issues.push([new URL(r.url()).pathname.split('/').slice(0,4).join('/'),r.status()])})
 await ctx.route('**/*',r=>{
   const url=r.request().url()
   if(url===entry||url.startsWith(origin+'/'))return r.continue()
   issues.push('Network denied')
   return r.abort()
 })
 try{
   await p.goto(entry)
   await p.waitForURL(origin+'/')
   await p.goto(origin+'/research')
   await $('companyQuery').waitFor()
   const src=await results()
   const e=src.engine,m=e.portfolio,rows=e.rows.filter(r=>r.local)
   assert.equal(rows.length,m.reviewed)
   assert.equal(await p.locator('button.company-line').count(),m.reviewed)
   assert.equal(await p.locator('#metrics b').first().textContent(),String(m.reviewed))
   const picked=p.locator('button.company-line').first()
   for(const width of [1480,870,390]){
     await p.setViewportSize({width,height:width===390?844:960})
     await p.evaluate(()=>scrollTo(0,0))
     const layout=await p.evaluate(()=>({
       page:document.documentElement.scrollWidth,
       nav:document.getElementById('rail').getBoundingClientRect().height,
       height:innerHeight,
       list:document.querySelector('.commercial-list').scrollWidth
     }))
     console.log('Layout',width,layout)
     assert(layout.page<=width+1)
     sizes.push([width,layout])
     await picked.focus()
     await p.keyboard.press('Enter')
     await $('detail').waitFor()
     assert.equal(await $('name').textContent(),rows[0].company)
     assert((await $('body').textContent()).includes(rows[0].score+'/100'))
     assert((await $('body').textContent()).includes(rows[0].fields.address.value))
     assert(await $('detail').evaluate(e=>e.scrollWidth<=e.clientWidth+1&&e.scrollHeight>e.clientHeight))
     await p.locator('#body details summary').first().click()
     assert(await $('body').locator('details[open] a').count()>0)
     await p.keyboard.press('Escape')
     if(width===390){
       await $('nav').click()
       await p.waitForFunction(()=>document.getElementById('nav').getAttribute('aria-expanded')==='true')
       await $('nav').click({force:true})
       await p.keyboard.press('Escape')
     }
   }
   await p.setViewportSize({width:1480,height:960})
   const checkCSV=async name=>{
     const url=await p.locator('.csv-link').getAttribute('href')
     const response=await ctx.request.get(origin+url)
     assert.equal(response.status(),200)
     const raw=await response.body()
     const lines=raw.toString('utf8').trim().split(/\r?\n/).slice(1)
     const n=await p.locator('button.company-line').count()
     assert.equal(lines.length,n)
     counts[name]=n
     if(name==='all')assert(lines.every((l,j)=>l.includes('"'+rows[j].id+'"')))
     if(verify){
       const path=resolve(target,'UI-'+name+'.csv')
       try {await fs.writeFile(path,raw,{flag:'wx'})}
       catch(err){if(err.code!=='EEXIST')throw err;assert(raw.equals(await fs.readFile(path)))}
     }
   }
   for(const facet of ['all','icp','top','buyer','functional','workforce','incumbent','complete','signal','negative','review','inventory']){
     await $('companyFacet').selectOption(facet)
     await checkCSV(facet)
     if(facet==='negative'){
       const moved=e.rows.find(r=>r.receivers.length)
       await p.locator('button.company-line').filter({hasText:moved.company}).first().click()
       assert((await $('body').textContent()).includes('unranked'))
       assert(!await p.locator('#body .draft-link').count())
       await $('close').click()
     }
   }
   await $('companyFacet').selectOption('all')
   await $('companyQuery').fill('zz_no_matches_zz')
   await checkCSV('empty')
   await $('companyQuery').fill(rows[0].company)
   await checkCSV('match')
   await $('companyQuery').fill('')
   if(process.argv.includes('--layout')){
     await p.evaluate(()=>{
       for(const el of document.querySelectorAll('button.company-line')){
         const values=[['Musterwerk GmbH','Beispielweg 10, 90402 Nürnberg'],['Software','Staff  ·  ≈75'],['Canteen unknown',''],['Julia Beispiel','HR Manager'],['51 / 100','Moderate confidence'],['Verify weekday attendance','']]
         Array.from(el.children).forEach((c,i)=>{
           c.querySelector('strong').textContent=values[i][0]
           c.querySelector('small:last-child').textContent=values[i][1]
         })
       }
     })
     for(const width of [1480,390]){
       await p.setViewportSize({width,height:990})
       await p.evaluate(()=>{scrollTo(0,document.querySelector('.tracker').getBoundingClientRect().top+scrollY-12)})
       await p.screenshot({path:resolve(target,'Synthetic-layout-'+width+'.png')})
     }
   }
   await p.setViewportSize({width:1480,height:960})
   const input=p.locator('[name=city]')
   async function change(city){
     await input.fill(city)
     await input.press('Tab')
     await p.waitForFunction(c=>document.getElementById('cityTitle').textContent===c,city)
   }
   await change('Leipzig')
   await p.locator('#leadRows button').first().waitFor()
   const second=await results()
   assert(second.run.id!==src.run.id&&second.run.config.city==='Leipzig'&&!second.engine.portfolio)
   const leipzig=second.engine.rows.filter(r=>r.local).length
   assert.equal(await p.locator('button.company-line').count(),0)
   await change(src.run.config.city)
   await $('companyQuery').waitFor()
   const again=await results()
   assert.equal(again.ranking.revision,src.ranking.revision)
   if(verify){
     const artifact=JSON.parse(await fs.readFile(resolve(base,'Edition.json'),'utf8'))
     assert.equal(artifact.digest,again.ranking.revision)
     if(!again.engine.reviewed){
       assert(generate)
       await picked.click()
       await p.locator('#body button').filter({hasText:'Use this top ten'}).click()
       await $('detail').waitFor({state:'hidden'})
       await p.waitForFunction(()=>!document.getElementById('settings').elements.city.disabled)
     }
     const pick=p.locator('button.company-line[data-rank="3"]')
     await pick.click()
     await p.locator('#body .draft-link').click()
     await $('studio').waitFor()
     assert.equal(await $('company').textContent(),rows[2].company)
     assert.equal(await $('method').inputValue(),'offline')
     if(generate){
       await $('batch').click()
       await p.waitForFunction(()=>document.getElementById('feedback').textContent.includes('Batch complete')||document.getElementById('error').textContent,null,{timeout:160000})
       assert.equal(await $('error').textContent(),'')
     }
     const studio=await p.evaluate(async()=>await (await fetch('/api/v1/outreach')).json())
     assert.equal(studio.engine_revision,src.ranking.revision)
     assert.equal(studio.records.length,10)
     assert(studio.send_allowed===false)
     const bodies=new Set()
     for(const [i,r] of studio.records.entries()){
       assert.equal(r.id,rows[i].id)
       assert.equal(r.messages.length,6)
       assert.equal(r.status,'Research hold')
       assert(!r.approval)
       assert(r.issues.every(list=>!list.length))
       for(const [j,message] of r.messages.entries()){
         bodies.add(message.body_de)
         assert.equal(message.channel,j<3?'Email':'LinkedIn')
         assert(message.body_de&&message.body_en&&message.evidence.length)
       }
     }
     assert.equal(bodies.size,60)
     await fs.writeFile(resolve(target,'Studio.json'),JSON.stringify(studio.records.map(r=>({id:r.id,company:r.company,messages:r.messages,status:r.status,issues:r.issues,version:r.version}))),{flag:'wx'})
   }
   assert.deepEqual(issues,[])
   const info={at:new Date(),sizes,counts,leipzig,issues,studio:verify}
   if(verify)await fs.writeFile(resolve(target,'Browser.json'),JSON.stringify(info),{flag:'wx'})
   console.log('Checked',JSON.stringify(counts),leipzig,'saved Leipzig workplaces')
 }catch(err){
   console.error(issues,await $('error').textContent({timeout:400}).catch(()=>'No status'))
   throw err
 }finally{await b.close()}
}
run().catch(e=>{console.error(e.message.slice(0,235),e.stack.split('\n').filter(l=>l.includes('commercial_flow')).slice(-2));process.exitCode=1})
