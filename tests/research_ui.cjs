const {chromium} = require('playwright')
const {pathToFileURL} = require('node:url')
const fs = require('node:fs')
const assert = require('node:assert/strict')
const pilot = process.argv.includes('--pilot')
const standard=process.argv.includes('--standard')
const port = standard ? 8768 : pilot ? 8767 : 8766
const folder='private/s3-resolution/'
fs.mkdirSync(folder,{recursive:true})
async function run(){
  const browser=await chromium.launch()
  try {
    const page=await browser.newPage()
    page.setDefaultTimeout(7500)
    const errors=[]
    page.on('pageerror', e=>errors.push(e.message))
    const local='http://127.0.0.1:'+port
    assert.equal((await page.request.get(local+'/api/v1/research')).status(),401)
    if(standard){
      assert(pilot)
      const isolated=await browser.newPage()
      await isolated.goto(pathToFileURL('private/open-'+port+'.html').href)
      await isolated.waitForURL(local+'/')
      const empty=await isolated.request.get(local+'/api/v1/research')
      assert.equal(empty.status(),200)
      assert.equal((await empty.json()).rows.length,0)
      await isolated.close()
    }
    await page.goto(pathToFileURL(standard?'private/open-research-'+port+'.html':'private/research/launch-'+port+'.html').href)
    await page.waitForURL(local+'/')
    await page.getByRole('link',{name:'Lead Intelligence'}).click()
    await page.waitForSelector('#cost:not(:empty)')
    if (!pilot) {
      await page.route('**/api/v1/research*',async route=>{
        const response=await route.fetch()
        const data=await response.json()
        if (data.synthetic) data.budget={hits:1,measured:5,reserved:5,ceiling:30}
        await route.fulfill({response,json:data})
      })
      await page.route('**/api/v1/research*',route=>route.fulfill({status:503,json:{error:{message:'Offline'}}}),{times:1})
      await page.click('#refresh')
      await page.waitForSelector('#error:visible')
      await page.click('#refresh')
      await page.waitForSelector('#error',{state:'hidden'})
      await page.selectOption('[name=persona]','Finance / CFO')
      await page.waitForFunction(()=>!document.querySelector('[name=persona]').disabled)
      await page.selectOption('[name=persona]','Office Manager')
      await page.waitForFunction(()=>!document.querySelector('[name=persona]').disabled)
      await page.selectOption('#sort','size')
      assert.match(await page.innerText('#cost'),/1 cache hit$/)
    }
    for (const width of [1440,820,390]){
      await page.setViewportSize({width,height:950})
      await page.evaluate(()=>{window.scrollTo(0,0);document.activeElement?.blur()})
      await page.waitForTimeout(550)
      const overflow=await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(n=>n.getBoundingClientRect().right>innerWidth+1&&!n.closest('.grid,svg,aside,dialog')).map(n=>n.tagName+n.id))
      const scroll=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth,...[...document.querySelectorAll('body *')].filter(n=>n.scrollWidth>n.clientWidth+1&&n.clientWidth>0).map(n=>n.tagName+n.id+' '+n.scrollWidth)])
      if(!pilot) await page.screenshot({path:folder+'synthetic'+width+'.png',fullPage:true})
      assert(scroll[0]<=scroll[1],width+': '+overflow.slice(0,8)+' '+scroll.slice(0,10))
      if (await page.locator('#rows button').count()){
        await page.locator('#rows button').first().focus()
        await page.keyboard.press('Enter')
        await page.waitForSelector('#detail[open]')
        await page.waitForTimeout(450)
        assert.match(await page.innerText('#detail'),/Research status/)
        if(!pilot) await page.screenshot({path:folder+'detail'+width+'.png'})
        await page.keyboard.press('Escape')
        assert(!await page.locator('#detail').isVisible())
      }
    }
    if(pilot){
      const initial=await (await page.request.get(local+'/api/v1/research')).json()
      const historical=initial.history.find(h=>h.config.target===12)
      assert(historical)
      if(initial.run.id!==historical.id){
        assert(initial.rows.every(r=>!r.qualified))
        await page.selectOption('#history',historical.id)
        await page.waitForFunction(()=>document.querySelectorAll('#rows button').length===8)
      }
      assert.equal(await page.locator('#rows button').count(),8)
      await page.click('#next')
      assert.equal(await page.locator('#rows button').count(),4)
      await page.selectOption('#filter','address')
      const response=await page.request.get(local+'/api/v1/research?run='+historical.id)
      const data=await response.json()
      const addresses=data.rows.filter(r=>r.values.address).length
      assert.equal(data.synthetic,false)
      assert.equal(data.rows.length,12)
      assert(addresses>=6)
      assert.equal(await page.locator('#rows button').count(),Math.min(addresses,8))
      assert(data.rows.some(r=>r.values.professional))
      assert(data.rows.some(r=>r.values.lunch))
      assert(data.history.length>=2)
      assert(data.rows.every(r=>!r.qualified))
      assert(await page.locator('#screening').isVisible())
      await page.fill('#find','no-matching-company-000')
      await page.waitForSelector('#empty:visible')
      await page.reload()
      await page.waitForSelector('#rows button')
      assert.equal(await page.locator('#rows button').count(),Math.min(initial.rows.length,8))
    }else{
      assert.match(await page.innerText('#rows'),/Employer only/)
      await page.locator('#rows button').first().click()
      assert.match(await page.innerText('#body'),/Supported lower bound/)
      assert.match(await page.innerText('#body'),/Purchasing authority · Unconfirmed/)
      const field=page.locator('#body details').filter({has:page.locator('form')}).first()
      await field.locator('summary').click()
      await field.locator('input').fill('Synthetic source review')
      await field.locator('button').click()
      await page.getByText('Synthetic source review',{exact:false}).first().waitFor({state:'attached'})
      await page.keyboard.press('Escape')
      await page.goto(local+'/crm')
      await page.waitForSelector('#counts dd')
      assert(await page.locator('a[href="/research"]').count())
      await page.route('**/functions/v1/intake',route=>route.abort())
      await page.goto('http://127.0.0.1:8787/')
      assert.match(await page.innerText('#result'),/576,00/)
    }
    assert.deepEqual(errors,[])
    console.log('PASS auth, navigation, layouts, no JS errors. Visible rows:',await page.locator('#rows button').count())
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e.message.slice(0,320));process.exitCode=1})
