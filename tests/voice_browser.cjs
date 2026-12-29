const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const {origin, token, mock} = JSON.parse(fs.readFileSync(0,'utf8'))

async function run() {
  const browser = await chromium.launch()
  try {
    const context = await browser.newContext({reducedMotion:'reduce'})
    await context.addCookies([{name:'growth_session',value:token,url:origin,httpOnly:true,sameSite:'Strict'}])
    const page = await context.newPage()
    page.setDefaultTimeout(5000)
    const errors = []
    page.on('pageerror', () => errors.push('script error'))
    await context.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin !== origin || (!mock && url.pathname.endsWith('/sessions'))) {
        errors.push('unexpected request')
        return route.abort()
      }
      if (mock && url.pathname.endsWith('/sdk/client.js')) return route.fulfill({
        contentType:'text/javascript', body:`export class RetellWebClient {
          on(name, fn) { this[name] = fn }
          async startCall(options) {
            if (options.transport !== 'gateway' || options.accessToken !== 'synthetic_join'
                || options.callId !== 'call_fixture') throw new Error('Bad mock join')
            this.call_started()
          }
          stopCall() { this.call_ended() }
          mute() {}
          unmute() {}
        }`})
      return route.continue()
    })
    await page.addInitScript(() => {
      window.micAttempts = 0
      navigator.mediaDevices.getUserMedia = () => { window.micAttempts++; throw new Error('Forbidden') }
    })
    await page.goto(origin+'/voice')
    const loc = id => page.locator('#'+id)
    await page.waitForFunction(() => document.querySelector('#auth').textContent === 'Verified')
    assert.equal(await loc('connection').textContent(), 'Disconnected')
    assert.equal(await loc('version').textContent(), 'Draft v0')
    assert.equal(await loc('live').textContent(), 'Unverified')
    assert.ok(await loc('start').isDisabled())
    assert.ok(await page.evaluate(async () => {
      const {RetellWebClient} = await import('/api/v1/voice/sdk/client.js')
      const client = new RetellWebClient()
      return ['startCall','stopCall','mute','unmute','on'].every(name => typeof client[name] === 'function')
    }))
    for (const width of [1440,1024,768,390]) {
      await page.setViewportSize({width,height:920})
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      assert.ok(await page.evaluate(() => document.querySelector('#scene').childElementCount > 0 &&
        getComputedStyle(document.querySelector('#callStatus')).position !== 'fixed'))
      if (width <= 900) {
        await loc('nav').click()
        await page.keyboard.press('Escape')
        assert.ok(await loc('nav').evaluate(n => n === document.activeElement))
      }
      if (!mock && process.env.BB_VOICE_SCREENSHOT && [1440,390].includes(width))
        await page.screenshot({path:'private/s6/voice-'+width+'.png',fullPage:true})
    }
    await loc('persona').selectOption('Finance Manager')
    assert.match(await loc('focus').textContent(), /budget/)
    await loc('review').click()
    await page.waitForFunction(() => document.querySelector('#decision').textContent.includes('approved'))
    assert.ok(await loc('start').isDisabled())
    if (mock) {
      await loc('microphone').check()
      await loc('hosted').check()
      assert.ok(await loc('start').isDisabled())
      await loc('recording').check()
      await loc('start').click()
      await page.waitForFunction(() => !document.querySelector('#mute').disabled)
      await loc('mute').click()
      assert.equal(await loc('mic').textContent(),'Muted')
      await loc('end').click()
      await page.waitForFunction(() => document.querySelector('#turns').textContent.includes('Please stop.'))
      assert.equal(await loc('connection').textContent(),'Disconnected')
      assert.match(await loc('callStatus').textContent(), /No booking/)
    }
    await loc('persona').selectOption('Facilities Manager')
    // The old approval must be invalidated server-side before the new review opens.
    await page.waitForFunction(() => !document.querySelector('#review').disabled)
    assert.ok(await loc('start').isDisabled())
    assert.ok(await loc('review').isEnabled())
    await loc('refresh').click()
    await page.waitForFunction(() => !document.querySelector('#refresh').disabled)
    assert.equal(await page.evaluate(() => window.micAttempts + localStorage.length + sessionStorage.length), 0)
    assert.deepEqual(errors, [])
    console.log(mock ? 'Mock session, consent, mute, stop and transcript passed. No real media.' :
      'Offline Studio passed at 1440, 1024, 768 and 390. SDK loaded. No microphone or call requests.')
  } finally { await browser.close() }
}
run().catch(error => {
  console.error(error.name, error.stack.split('\n').filter(line => line.includes('voice_browser.cjs')).slice(-2))
  process.exitCode = 1
})
