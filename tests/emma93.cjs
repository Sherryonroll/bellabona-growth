const run=require('../tools/growth.cjs')
const assert=require('node:assert/strict')
process.env.GROWTH_ISOLATED_TEST='1'
require('node:fs').mkdirSync('private/final-review/regression',{recursive:true})
const calendar=process.argv.includes('--calendar')
const closing=process.argv.includes('--close')
if(closing)process.env.GROWTH_TEST_CLOSE='1'
process.env.GROWTH_TEST_TALK_PAGE=calendar?'1':'0'
run('mock-voice',async(p,c,origin)=>{
 const errors=[]
 p.on('pageerror',err=>errors.push(err.message))
 let calls=0,withdrawals=0
 p.on('request',r=>{if(/\/(?:discard|withdraw-attempt)$/.test(r.url()))withdrawals++})
 p.on('request',r=>{
   if(!r.url().startsWith(origin+'/'))errors.push('external')
   if(r.url().endsWith('/sessions'))calls++
 })
 await p.route('**/sdk/client.js',r=>r.fulfill({contentType:'text/javascript',body:`export class RetellWebClient {
  on(event,fn){this[event]=fn}
  async startCall(options){if(options.callId!=='call_fixture')throw Error('wrong fixture');this.call_started()}
  stopCall(){this.call_ended()}
  mute(){}
  unmute(){}
 }`}))
 const get=s=>p.locator(s)
 await get('#rail a[href="/voice"]').click()
 await p.getByRole('link',{name:'Talk to Emma',exact:true}).click()
 await get('#auth').filter({hasText:'Verified'}).waitFor()
 const sdk=await c.request.get(origin+'/api/v1/voice/sdk/client.js')
 assert.ok(sdk.ok()&&(await sdk.text()).includes('safeStartError'))
 assert.ok((await c.request.get(origin+'/api/v1/voice/sdk/events.js')).ok())
 assert.ok(await get('#start').isDisabled())
 await p.selectOption('#persona','HR Manager')
 if(calendar){
  await get('#profileName').filter({hasText:'S9A.4 Development'}).waitFor()
  await p.click('#chooseSlot summary')
  await get('#slotStatus').filter({hasText:'Updated'}).waitFor()
  await get('#dates button:enabled').last().click()
  await get('#times button:enabled').last().click()
  await p.evaluate(()=>scrollTo(0,0))
  await p.waitForTimeout(380)
  assert.ok(await p.evaluate(()=>document.querySelector('.campaign').getBoundingClientRect().top <
   document.querySelector('.booth').getBoundingClientRect().top))
  await p.screenshot({path:'private/final-review/regression/Emma-calendar-mock.png',fullPage:true})
  for(const [width,height] of [[1280,720],[1366,768],[1440,900],[1920,1080],[390,844]]){
   await p.setViewportSize({width,height})
   await p.waitForTimeout(300)
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'overflow '+width)
  }
  await p.setViewportSize({width:1440,height:900})
  await p.getByRole('link',{name:'Interactive history',exact:true}).click()
  await p.getByText('No reviewed decisions match. Check the attempt list above.').waitFor()
  assert.equal(calls,0)
  assert.deepEqual(errors,[])
  console.log('PASS mock attended calendar, five layouts, interactive history, zero sessions')
  return
 }
 await p.click('#review')
 await get('#consent').waitFor()
 for(const id of ['recording','microphone','hosted']){
  assert.ok(await get('#start').isDisabled())
  await p.check('#'+id)
 }
 assert.equal(calls,0)
 await p.click('#start')
 await get('#connection').filter({hasText:'Mock connected'}).waitFor()
 assert.ok(await get('#recording').isDisabled())
 assert.ok(await get('#withdrawActive').isVisible())
 await p.click('#mute')
 assert.equal(await get('#mute').innerText(),'Unmute')
 await p.click('#mute')
 if(closing){
   p.on('dialog',d=>d.accept())
   const closed=p.waitForEvent('close')
   await p.close({runBeforeUnload:true})
   await closed
   assert.equal(withdrawals,0)
   console.log('PASS closing during mock capture never requested withdrawal')
   return
 }
 if(process.argv.includes('--keep')){
   await p.click('#withdrawActive')
   assert.equal(await get('#mic').innerText(),'Off')
   await p.getByRole('button',{name:'End and keep review'}).click()
 }else await p.click('#end')
 await get('#recap').waitFor()
 assert.equal(calls,1)
 assert.equal(withdrawals,0)
 await get('#discard').click()
 const dialog=get('dialog.voiceWithdrawal')
 await dialog.waitFor()
 assert.equal(await dialog.locator(':focus').innerText(),'Keep review')
 await p.screenshot({path:'private/final-review/regression/Confirm-withdrawal.png'})
 await p.keyboard.press('Escape')
 await dialog.waitFor({state:'detached'})
 assert.ok(await get('#recap').isVisible())
 assert.equal(withdrawals,0)
 assert.match(await get('#turns').innerText(),/fifty-six employees/)
 assert.match(await get('#facts').innerText(),/56/)
 assert.ok(await get('#start').isDisabled())
 assert.equal(await get('#caseView').count(),0)
 assert.deepEqual(errors,[])
 await p.selectOption('#persona','Office Manager')
 await p.locator('#rail a[href="/voice"]').click()
 await p.waitForURL(origin+'/voice')
 await p.reload()
 await p.close()
 assert.equal(withdrawals,0)
 console.log('PASS mock consent, end, transcript, withdrawal cancellation, role change, navigation, reload and close without deletion')
}).catch(e=>{console.error(e.stack.slice(0,600));process.exitCode=1})
