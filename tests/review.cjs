// Run from the project root against the private local server. No microphone permission.
const {chromium} = require('playwright')
const {pathToFileURL} = require('node:url')
const fs = require('node:fs')
const assert = require('node:assert/strict')
const out = process.argv.includes('--s4') ? 'private/s4-final/ui/' : process.argv.includes('--s3') ? 'private/s3-resolution/regression/' : 'private/fix/'
const analyse = '**/api/v1/intelligence/analyse'
const live = process.argv.includes('--live')
const errors = []

async function open(browser) {
  const page = await browser.newPage({viewport:{width:1440,height:900}})
  page.setDefaultTimeout(7500)
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.protocol === 'file:' || url.hostname === '127.0.0.1') return route.continue()
    errors.push('Unexpected request outside the app')
    return route.abort()
  })
  await page.goto(pathToFileURL(process.argv.includes('--s3') ? 'private/research/launch-8766.html' : 'private/open.html').href)
  await page.waitForSelector('#refresh:enabled')
  await page.evaluate(() => document.fonts.ready)
  return page
}

async function performanceCheck(page) {
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.evaluate(async () => { window.render = (await import('/static/js/city.js')).paintCity })
  await page.context().setOffline(true)
  const result = await page.evaluate(async () => {
    const next = () => new Promise(requestAnimationFrame)
    const scene = () => document.querySelector('#scene')
    const names = ['Nuremberg','Malmö','Bad Homburg','Düsseldorf','Hamburg','Leipzig','上海','Łódź']
    const nodes = [], build = [], layout = [], frame = []
    const html = scene().outerHTML
    const original = document.querySelectorAll('*').length
    let timeouts = 0
    const timer = window.setTimeout
    window.setTimeout = (...args) => { timeouts++; return timer(...args) }
    for (let i=0;i<80;i++) {
      await next()
      const start = performance.now()
      build.push(window.render(names[i % names.length]))
      scene().getBBox()
      layout.push(performance.now()-start)
      nodes.push(scene().querySelectorAll('*').length)
      await next()
      frame.push(performance.now()-start)
    }
    window.setTimeout = timer
    window.render(' NUREMBERG ')
    return {build,layout,frame,nodes,timeouts,original,after:document.querySelectorAll('*').length,
      same:scene().outerHTML === html, animations:document.getAnimations().length}
  })
  await page.context().setOffline(false)
  fs.writeFileSync(out+'performance.json',JSON.stringify(result))
  assert(result.same)
  assert.equal(result.original,result.after)
  assert.equal(result.animations,0)
  assert.equal(result.timeouts,0)
  for (let i=8;i<80;i++) assert.equal(result.nodes[i],result.nodes[i-8])
  for (const key of ['build','layout','frame']) {
    const a = result[key].sort((a,b)=>a-b)
    console.log(key,'median/p95/max ms',[(a[39]+a[40])/2,a[75],a[79]].map(n=>n.toFixed(2)))
  }
  console.log('DOM before/after',result.original,result.after)
  assert(Math.max(...result.build)<100)
}

async function staleChecks(page) {
  // Let an old request finish despite cancellation, to exercise the UI's independent identity checks.
  await page.evaluate(() => {
    const send = window.fetch
    window.fetch = (url, options) => send(url,url.endsWith('/analyse') ? {...options,signal:undefined} : options)
  })
  let calls = 0
  let mismatch = ''
  let release
  const delayed = new Promise(resolve => { release = resolve })
  await page.route(analyse, async route => {
    const n = ++calls
    const body = route.request().postDataJSON()
    const identity = await page.locator('#main').evaluate(el=>({...el.dataset}))
    const persona = await page.inputValue('#persona')
    const response = {result:{classifications:[],hiring_signals:[],conflicts:{},employee_count_on_site:n+100},
      ...identity, persona, submission:body.submission, validation:'passed',timing:{},sources:{}}
    if (mismatch) response[mismatch]='wrong'
    if (n<4) await delayed
    await route.fulfill({json:response})
  })
  for (const [id,value] of [['persona','Procurement'],['city','Berlin'],['cancel']]) {
    const request = page.waitForRequest(analyse)
    await page.evaluate(() => { for(let i=0;i<6;i++) document.querySelector('#analyse').click() })
    await request
    if (value) await page.selectOption('#'+id,value)
    else await page.click('#cancel')
    await page.waitForSelector('#analyse:enabled')
    assert(!await page.isVisible('#result'))
  }
  await page.click('#analyse')
  await page.waitForSelector('#result')
  release()
  await page.waitForTimeout(500)
  assert.equal(calls,4)
  assert.match(await page.innerText('#result'),/104/)
  for (mismatch of ['run','revision','persona','submission','validation']) {
    await page.click('#analyse')
    await page.waitForSelector('#error')
    assert(!await page.isVisible('#result'))
    assert.match(await page.innerText('#error'),/no longer matches/)
    await page.waitForSelector('#refresh:enabled')
  }
  await page.unroute(analyse)
  await page.context().clearCookies()
  const expired = page.waitForResponse('**/api/v1/health')
  await page.click('#refresh')
  assert.equal((await expired).status(),401)
  await page.waitForSelector('#backend[data-state=Unavailable]')
  console.log('PASS delayed responses, repeated clicks, immediate retry, wrong identity, lost session')
}

async function run() {
  fs.mkdirSync(out,{recursive:true})
  const browser = await chromium.launch()
  try {
    const page = await open(browser)
    const shot = async name => {
      await page.evaluate(()=>window.scrollTo(0,0))
      assert(await page.evaluate(()=>innerWidth<=900 || document.querySelector('.campaign').getBoundingClientRect().left
          >=document.querySelector('aside').getBoundingClientRect().right), 'Rail overlaps '+name)
      await page.screenshot({path:out+name+'.png',fullPage:true})
    }
    const art = () => page.locator('#scene').evaluate(n=>n.outerHTML)
    const settled = () => page.waitForSelector('#scenario:enabled')
    const choose = async (id,name) => {
      await page.selectOption('#'+id,name)
      await settled()
    }
    const custom = async name => {
      await choose('city','')
      await page.fill('#cityInput',name)
      await page.press('#cityInput','Enter')
      await page.waitForSelector('#custom',{state:'hidden'})
      await settled()
    }
    const fit = async () => {
      assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth &&
        [...document.querySelectorAll('.panel,.scope,.choices,header,.actions,.pipeline li')]
          .every(e=>e.scrollWidth<=e.clientWidth+1)))
    }
    for (const [width,height] of [[1920,1080],[1440,900],[1366,768],[1280,800],[1024,768],
                                   [768,1024],[430,932],[390,844],[360,800]]) {
      await page.setViewportSize({width,height})
      await page.waitForTimeout(520)
      await fit()
      const box = await page.locator('#analyse').boundingBox()
      console.log(width,'Analyse bottom',Math.round(box.y+box.height),'of',height)
      assert(box.y+box.height<=height)
      await shot(width)
    }
    await page.setViewportSize({width:1440,height:900})
    await page.click('#nav')
    await page.waitForTimeout(400)
    await shot('collapsed')
    await page.click('#nav')
    const original = await art()
    const scenes = new Set()
    const cities = ['Nuremberg','Hamburg','Berlin','Munich','Cottbus','Leipzig','Cologne','Frankfurt','Malmö','Bad Homburg']
    const shapes = []
    for (const [i,name] of cities.entries()) {
      if (i<4) await choose('city',name)
      else await custom(name)
      await page.waitForTimeout(520)
      await fit()
      assert.equal(await page.innerText('#cityTitle'),name)
      const style = await page.getAttribute('#scene','data-style')
      assert.equal(style==='procedural', i>=8)
      if (i>=8) shapes.push(await page.locator('#scene g').evaluateAll(ns=>ns.map(n=>n.getAttribute('transform'))))
      scenes.add(await art())
      await page.evaluate(()=>{ document.activeElement.blur(); window.scrollTo(0,0) })
      await page.locator('.campaign').screenshot({path:out+'city'+i+'.png'})
      await page.waitForFunction(()=>!document.querySelector('#notice').textContent)
      await shot('dashboard'+i)
    }
    assert.equal(scenes.size,cities.length)
    assert.notDeepEqual(...shapes)
    const last = await art()
    const node = await page.locator('#scene').elementHandle()
    await choose('persona','HR / People and Culture')
    assert(await node.evaluate(n=>n.isConnected))
    assert.equal(await art(),last)
    await page.reload()
    await page.waitForSelector('#refresh:enabled')
    assert.equal(await art(),last)
    await custom('  BAD HOMBURG  ')
    assert.equal(await art(),last)
    await choose('city','')
    await page.fill('#cityInput','<svg onload=alert(1)>')
    await page.press('#cityInput','Enter')
    assert.match(await page.innerText('#cityError'),/letters/)
    await page.click('#dismiss')
    await page.route('**/api/v1/campaign',route=>route.fulfill({status:422,
      json:{error:{message:'Rejected change'},request_id:'fixture1'}}),{times:1})
    await choose('city','Munich')
    assert.equal(await art(),last)
    assert.equal(await page.inputValue('#city'),'Bad Homburg')
    assert(await page.isVisible('#syncError'))
    for (const name of ['Köln','München','Łódź','São Paulo','Baden-Baden','西安市','W'.repeat(48)]) {
      await custom(name)
      if (name==='Köln') assert.equal(await page.inputValue('#city'),'Cologne')
      if (name.normalize()==='München') assert.equal(await page.inputValue('#city'),'Munich')
      await fit()
    }
    await page.setViewportSize({width:360,height:800})
    await fit()
    await page.setViewportSize({width:1440,height:900})
    await page.evaluate(()=>{
      const city=document.querySelector('#city')
      for (let i=0;i<40;i++) {
        city.value=['Nuremberg','Hamburg','Munich','Berlin'][i%4]
        city.dispatchEvent(new Event('change'))
      }
    })
    await settled()
    assert.equal(await page.innerText('#cityTitle'),'Berlin')
    assert.equal(await page.getAttribute('#scene','data-style'),'capital')
    await custom('Nürnberg')
    assert.equal(await art(),original)
    assert.equal(await page.locator('#city option').count(),5)
    await choose('persona','Office Manager')
    await page.waitForTimeout(500)
    await page.waitForFunction(()=>!document.querySelector('#notice').textContent)
    await page.evaluate(()=>window.scrollTo(0,0))
    await page.click('#openMic')
    await page.waitForTimeout(300)
    await shot('microphone')
    await page.click('#closeMic')
    await page.route('**/api/v1/health/ollama',route=>route.fulfill({
      json:{ollama:'Unavailable',model:'Not tested'}}),{times:1})
    await page.click('#refresh')
    await page.waitForSelector('#ollama[data-state=Unavailable]')
    await page.waitForTimeout(320)
    await shot('unavailable')
    await choose('persona','Procurement')
    await page.click('#refresh')
    await page.waitForSelector('#refresh:enabled')
    if (live) assert.equal(await page.innerText('#ollama'),'Available')
    await choose('persona','Office Manager')
    console.log('PASS city identities, distinct geometry, bounds, rejection, reload, burst switching, service recovery')
    const second = await open(browser)
    assert.notEqual(await page.getAttribute('#main','data-run'),await second.getAttribute('#main','data-run'))
    await second.selectOption('#city','Hamburg')
    await second.waitForSelector('#scenario:enabled')
    assert.equal(await page.inputValue('#city'),'Nuremberg')
    if (live) {
      for (const [id,name,expected] of [['0','success',/180/],['4','conflict',/120 vs 210/],
          ['3','suspicious',/Quarantined/],['5','german',/165/],['6','hybrid',/80/]]) {
        await choose('scenario',id)
        await page.click('#analyse')
        if (id==='0') {
          await page.waitForSelector('.skeleton')
          await shot('loading')
        }
        await page.waitForSelector('#result:visible,#error:visible',{timeout:55000})
        if (await page.isVisible('#error')) throw Error(await page.innerText('#error'))
        assert.match(await page.innerText('#result'),expected)
        await page.waitForTimeout(320)
        await fit()
        await shot(name)
        if (id==='0') {
          await page.getByRole('button',{name:'View evidence for Site employees'}).click()
          assert(await page.evaluate(()=>document.activeElement.id.startsWith('source-')))
          await shot('citation')
        }
      }
      await second.selectOption('#scenario','1')
      await second.click('#analyse')
      await second.waitForSelector('#result:visible,#error:visible',{timeout:55000})
      assert.match(await second.innerText('#result'),/Hamburg/)
      assert.doesNotMatch(await second.innerText('#result'),/Nuremberg|300|Tuesday/)
      assert.doesNotMatch(await page.innerText('#result'),/Hamburg|900/)
      console.log('PASS six live browser requests, citations and two independent contexts')
    }
    await staleChecks(second)
    await performanceCheck(page)
    assert.deepEqual(errors,[])
  } finally { await browser.close() }
}
run().catch(error=>{console.error(error);process.exitCode=1})
