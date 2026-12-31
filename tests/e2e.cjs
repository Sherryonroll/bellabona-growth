// Run against the local app. Synthetic microphone only, no recordings on disk.
const { chromium } = require('playwright')
const { pathToFileURL } = require('node:url')
const fs = require('node:fs')
const assert = require('node:assert/strict')
const shots = process.argv.includes('--s4') ? 'private/s4-final/ui/' : process.argv.includes('--s3') ? 'private/s3-resolution/regression/' : 'private/screenshots/'
const endpoint = '**/api/v1/intelligence/analyse'

async function run() {
  fs.mkdirSync(shots, {recursive: true})
  const browser = await chromium.launch({args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream']})
  try {
    const context = await browser.newContext()
    const page = await context.newPage()
    page.setDefaultTimeout(7500)
    const errors = []
    const requests = []
    // A standalone checkout has no published research database.
    // Keep service-backed modes intact and mock only the empty overview read.
    if (!process.argv.some(arg => ['--live','--s3','--s4'].includes(arg))) {
      await page.route(/\/api\/v1\/research\?brief=true$/, async route => {
        const response = await context.request.get(new URL('/api/v1/campaign',route.request().url()).href)
        assert.equal(response.status(),200)
        const {revision} = await response.json()
        return route.fulfill({json:{revision,run:null,rows:[]}})
      })
    }
    page.on('pageerror', e => errors.push(e.message))
    page.on('console', m => {
      if (m.type() === 'error') errors.push(m.text())
    })
    page.on('request', r => {
      const url = new URL(r.url())
      if (url.protocol.startsWith('http')) {
        assert.equal(url.hostname, '127.0.0.1')
        requests.push(url.pathname)
      }
    })
    await context.addInitScript(() => {
      const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices)
      const createUrl = URL.createObjectURL.bind(URL)
      URL.createObjectURL = blob => { window.testSample = blob; return createUrl(blob) }
      window.testTracks = []
      navigator.mediaDevices.getUserMedia = async constraints => {
        const stream = await original(constraints)
        window.testTracks.push(...stream.getTracks())
        return stream
      }
    })
    await page.goto(pathToFileURL(process.argv.includes('--s3') ? 'private/research/launch-8766.html' : 'private/open.html').href)
    await page.waitForSelector('#backend[data-state=Available]')
    await page.waitForSelector('#refresh:enabled')
    const byId = id => page.locator('#' + id)
    const click = id => byId(id).click()
    const value = id => byId(id).inputValue()
    const text = id => byId(id).innerText()
    const visible = id => byId(id).isVisible()
    const ready = () => page.waitForSelector('#scenario:enabled')
    const select = async (id, option) => {
      await byId(id).selectOption(option)
      await ready()
    }
    const assertFit = async () => {
      const overflow = await page.evaluate(() => [...document.querySelectorAll('main, .panel, header, .actions, .pipeline li, .choices')]
        .filter(n => n.scrollWidth > n.clientWidth + 1).map(n => n.className || n.tagName))
      assert.deepEqual(overflow, [], 'Layout at ' + page.viewportSize().width + 'px')
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    }
    assert.equal(await value('city'), 'Nuremberg')
    assert.equal(await text('microphone'), 'Not tested')
    assert.deepEqual(await page.locator('.pipeline b').allTextContents(), Array(4).fill('0'))
    assert.match(await page.locator('.stages').textContent(), /Ranked 0 · Drafted 0 · Interested 0/)
    assert.deepEqual((await page.locator('.upcoming').allTextContents()).map(s=>s.trim()), ['Lunch Planner','Analytics','Settings'])
    assert.equal(await page.locator('nav a[href="/research"]').count(), 1)
    for (const [width, name] of [[1440,'desktop'],[768,'tablet'],[390,'mobile'],[320],[901],[1024],[1141],[1280]]) {
      await page.setViewportSize({width, height: width === 390 ? 844 : 900})
      await page.evaluate(() => document.activeElement?.blur())
      await page.waitForTimeout(300)
      await assertFit()
      if (name) {
        const bounds = await byId('analyse').boundingBox()
        console.log(name, 'Analyse button bottom', bounds.y + bounds.height, 'viewport', page.viewportSize().height)
        assert(bounds.y >= 0 && bounds.y + bounds.height <= page.viewportSize().height)
        await page.screenshot({path: shots + name + '.png',fullPage:true})
      }
      if (width === 1440 || width === 390) {
        await byId('nav').focus()
        await page.keyboard.press('Enter')
        await page.waitForTimeout(280)
        if (width === 390) {
          assert(await visible('closeNav'))
          assert(await byId('closeNav').evaluate(n => document.activeElement === n))
          await page.keyboard.press('Shift+Tab')
          assert(await page.locator('.environment').evaluate(n => document.activeElement === n))
          await page.keyboard.press('Tab')
          assert(await byId('closeNav').evaluate(n => document.activeElement === n))
          await page.keyboard.press('Escape')
          assert(await byId('nav').evaluate(n => document.activeElement === n))
          await byId('persona').focus()
          await page.keyboard.press('Tab')
          assert(await byId('scenario').evaluate(n => document.activeElement === n))
          assert(await byId('evidence').evaluate(n => n.scrollHeight <= n.clientHeight+1))
        } else {
          assert.equal(await byId('nav').getAttribute('aria-expanded'), 'false')
          await click('nav')
        }
      }
    }
    console.log('PASS layout at eight widths, screenshots, keyboard navigation and pipeline')
    await page.emulateMedia({reducedMotion: 'reduce'})
    await page.setViewportSize({width:390,height:844})
    await click('nav')
    await page.locator('nav a[href="#lab"]').click()
    assert.equal(await page.evaluate(() => location.hash), '#lab')
    assert.equal(await page.evaluate(() => getComputedStyle(document.querySelector('main')).animationName), 'none')
    for (const city of ['Hamburg','Munich','Berlin']) {
      await select('city', city)
      assert.equal(await text('cityTitle'), city)
      assert((await value('evidence')).includes(city))
    }
    await select('city','')
    await byId('cityInput').fill('bad2')
    await page.keyboard.press('Enter')
    assert((await text('cityError')).includes('letters'))
    await byId('cityInput').fill('Fürth')
    await page.keyboard.press('Enter')
    await page.waitForSelector('#custom',{state:'hidden'})
    assert.equal(await value('city'), 'Fürth')
    await select('persona','HR / People and Culture')
    await assertFit()
    await select('city','Nuremberg')
    await select('persona','Finance / CFO')
    await page.reload()
    await ready()
    assert.equal(await value('persona'),'Finance / CFO')
    for (let i=0; i<7; i++) {
      await select('scenario', String(i))
      assert((await value('evidence')).includes('Nuremberg'))
    }
    await select('scenario','0')
    console.log('PASS all city presets, custom city, persona, session reload, scenarios and reduced motion')

    let mode = 'cancel'
    let calls = 0
    await page.route(endpoint, async route => {
      calls++
      const body = route.request().postDataJSON()
      if (mode === 'cancel') {
        await new Promise(resolve => setTimeout(resolve, 600))
        return route.abort().catch(() => {})
      }
      if (mode === 'error') return route.fulfill({status:503, json:{
        error:{code:'offline',message:'Local model unavailable. Check Ollama and the installed model.'},request_id:'abc123456'}})
      const result = {classifications:[{kind:'suspicious',source:'aaaa-1',count:null}],
        hiring_signals:[],conflicts:{},evidence_references:{},suspicious:true,suggested_internal_action:'review_suspicious_input'}
      return route.fulfill({json:{revision:body.revision, submission:body.submission, persona:await value('persona'),
        run:await byId('main').getAttribute('data-run'), validation:'passed', result,sources:{'aaaa-1':body.text},timing:{}}})
    })
    const original = await value('evidence')
    await click('analyse')
    assert(await visible('cancel'))
    assert(await byId('analyse').isDisabled())
    await click('cancel')
    assert.equal(await value('evidence'), original)
    assert.equal(calls, 1)
    mode = 'error'
    await click('analyse')
    await byId('error').waitFor()
    assert.match(await text('error'), /unavailable/)
    assert.equal(await value('evidence'), original)
    mode = 'unsafe'
    await byId('evidence').fill('<img src=x onerror=alert(1)>')
    await click('analyse')
    await byId('result').waitFor()
    assert.equal(await text('notice'), '')
    await page.locator('#result summary').first().click()
    assert.match(await text('result'), /<img src=x/)
    assert.equal(await page.locator('#result img').count(),0)
    await assertFit()
    await select('scenario','0')
    assert(!await visible('result'))
    await select('scenario','custom')
    assert.equal(await value('evidence'), '<img src=x onerror=alert(1)>')
    await byId('evidence').fill('')
    await select('scenario','0')
    await page.unroute(endpoint)
    assert.equal(errors.filter(e => e.includes('503')).length, 1)
    console.log('PASS mocked loading, cancel, HTTP 503 recovery and hostile text rendering')

    if (process.argv.includes('--live')) {
      await page.setViewportSize({width:1440, height:900})
      await click('analyse')
      await page.waitForSelector('#result:not([hidden]), #error:not([hidden])',{timeout:55000})
      if (await visible('error')) throw Error(await text('error'))
      assert.match(await text('result'), /180/)
      await page.locator('#result summary').last().click()
      const raw = JSON.parse(await page.locator('#result pre').textContent())
      assert.equal(raw.persona, 'Finance / CFO')
      assert.equal(raw.result.decision_maker_name, null)
      assert.equal(raw.result.canteen_status, null)
      await page.locator('#result summary').last().click()
      await page.evaluate(() => { document.activeElement.blur(); window.scrollTo(0,0) })
      await page.waitForFunction(() => window.scrollY === 0 && !document.querySelector('#notice').textContent)
      await page.setViewportSize({width:1440, height:Math.ceil(await page.evaluate(() => document.documentElement.scrollHeight))})
      await page.screenshot({path:shots+'result.png',fullPage:true})
      console.log('PASS live browser analysis A, Finance / CFO, validated JSON and nulls',raw.timing)
    }
    await page.setViewportSize({width:390,height:844})
    await click('openMic')
    assert.equal(await page.evaluate(() => window.testTracks.length), 0)
    const before = requests.length
    await click('record')
    await byId('stop').waitFor()
    await page.waitForFunction(() => document.querySelector('meter').value > 0)
    await page.waitForTimeout(700)
    await click('stop')
    await page.waitForSelector('#microphone[data-state=Available]')
    await page.locator('audio').evaluate(audio => audio.play())
    await page.waitForFunction(() => document.querySelector('audio').currentTime > .1)
    await click('discard')
    assert(!await page.locator('audio').getAttribute('src'))
    await click('record')
    await byId('stop').waitFor()
    await byId('discard').waitFor({timeout:11500})
    const seconds = await page.evaluate(async () => {
      const context = new AudioContext()
      try {
        const bytes = await window.testSample.arrayBuffer()
        delete window.testSample
        return (await context.decodeAudioData(bytes)).duration
      } finally { await context.close() }
    })
    console.log('Auto-stop sample seconds', seconds)
    assert(seconds > 9 && seconds <= 10)
    assert(await page.evaluate(() => window.testTracks.length === 2 && window.testTracks.every(t=>t.readyState==='ended')))
    await click('closeMic')
    await page.waitForFunction(() => !document.querySelector('audio').hasAttribute('src'))
    await click('openMic')
    await click('record')
    await byId('stop').waitFor()
    await page.evaluate(() => window.testTracks.at(-1).dispatchEvent(new Event('ended')))
    assert.match(await text('audioMessage'), /disconnected/)
    await page.evaluate(() => {
      const getMedia = navigator.mediaDevices.getUserMedia
      navigator.mediaDevices.getUserMedia = async () => {
        const stream = await getMedia({audio:true})
        stream.getTracks()[0].enabled = false
        return stream
      }
    })
    await click('record')
    await byId('stop').waitFor()
    await page.waitForTimeout(600)
    await click('stop')
    await page.getByText('No audio detected', {exact:true}).waitFor()
    await click('discard')
    assert.match(await text('audioMessage'), /discarded/)
    await click('record')
    await byId('stop').waitFor()
    await page.evaluate(() => { location.hash = 'health' })
    await byId('audio').waitFor({state:'hidden'})
    await page.waitForFunction(() => window.testTracks.every(t=>t.readyState==='ended'))
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('Missing','NotFoundError') }
    })
    await click('openMic')
    await click('record')
    await page.getByText(/No input device/).waitFor()
    await click('closeMic')
    await page.evaluate(() => {
      navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('Denied','NotAllowedError') }
    })
    await click('openMic')
    await click('record')
    await page.waitForSelector('#microphone[data-state=Unavailable]')
    assert.match(await text('audioMessage'), /denied/)
    await click('closeMic')
    assert.equal(before,requests.length)
    console.log('PASS synthetic mic permission, level, playback, auto-stop, release, discard, no uploads and denied access')
    assert.deepEqual(errors.filter(e => !e.includes('503')), [])
    console.log('PASS no unexpected console errors')
  } finally { await browser.close() }
}

run().catch(error => {console.error(error);process.exitCode=1})
