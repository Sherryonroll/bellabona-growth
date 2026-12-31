// No injected state, API writes or synthetic DOM events. Exercise native focus and keyboard navigation.
const assert=require('node:assert/strict')
process.env.GROWTH_ISOLATED_TEST='1'
const run=require('../tools/growth.cjs')
async function markets(page){
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  page.on('dialog',async d=>{errors.push(d.type());await d.dismiss()})
  const get=s=>page.locator(s)
  const go=name=>get('#rail').getByRole('link',{name,exact:true}).click()
  const check=async (name,style)=>{
    await page.waitForFunction(([city,style])=>{
      const control=document.querySelector('#city, #settings [name=city]')
      return control?.value===city && document.querySelector('#cityTitle')?.textContent===city &&
        document.querySelector('#scene')?.dataset.style===style
    },[name,style])
  }
  async function pick(letter,name,style){
    await page.click('#city')
    await page.keyboard.press(letter)
    await page.keyboard.press('Enter')
    await check(name,style)
  }
  await pick('h','Hamburg','harbour')
  await go('AI Intelligence Lab')
  const custom='The Hamburg office has 73 employees. Our company operates a staff canteen.'
  for(const sample of [null,custom,'Our Hamburg site employs 87 people.']){
    if(sample)await page.fill('#evidence',sample)
    await page.click('#analyse')
    await get('#result:not([hidden])').waitFor({timeout:58000})
  }
  await go('Lead Intelligence')
  await get('#publication951 > summary').click()
  await check('Hamburg','harbour')
  for(const text of ['Sources and freshness','Earlier scoring weights']){
    await get('summary').filter({hasText:text}).first().click()
  }
  await go('Overview')
  await pick('n','Nuremberg','old-town')
  assert.ok(!(await get('#evidence').inputValue()).includes('Hamburg'))
  await pick('h','Hamburg','harbour')
  assert.equal(await get('#evidence').inputValue(),'Our Hamburg site employs 87 people.')
  assert.equal(await get('#result').isVisible(),false)
  for(const [keys,letter,name,style] of [['Control+r','b','Berlin','capital'],['Control+Shift+r','n','Nuremberg','old-town']]){
    const cdp=await page.context().newCDPSession(page)
    await Promise.all([page.waitForEvent('load'),cdp.send('Page.reload',{ignoreCache:keys.includes('Shift')})])
    await cdp.detach()
    await pick(letter,name,style)
  }
  await pick('h','Hamburg','harbour')
  await pick('b','Berlin','capital')
  await pick('l','Leipzig','monument')
  await page.click('#persona')
  await page.keyboard.press('f')
  await page.keyboard.press('Enter')
  await page.waitForFunction(role=>document.querySelector('#activeBuyer')?.textContent.includes(role),'Finance / CFO')
  await go('Lead Intelligence')
  await get('#publication951 > summary').click()
  await check('Leipzig','monument')
  assert.equal(await get('[name=persona]').inputValue(),'Finance / CFO')
  await get('#settings [name=city]').fill('Hamburg')
  await page.keyboard.press('Tab')
  await check('Hamburg','harbour')
  for(const name of ['Voice Studio','Lunch Planner','Creative Studio','Outreach Studio','Overview']){
    await go(name)
    await page.waitForLoadState('domcontentloaded')
  }
  await check('Hamburg','harbour')
  assert.equal(await get('#persona').inputValue(),'Office Manager','Hamburg restores its saved buyer')
  await pick('l','Leipzig','monument')
  assert.equal(await get('#persona').inputValue(),'Finance / CFO','Leipzig retains its own buyer')
  await pick('n','Nuremberg','old-town')
  await page.click('#persona')
  await page.keyboard.press('Home')
  await page.keyboard.press('Enter')
  await page.waitForFunction(role=>document.querySelector('#activeBuyer')?.textContent.includes(role),'Office Manager')
  await page.reload()
  await check('Nuremberg','old-town')
  assert.deepEqual(errors,[])
  console.log('PASS multiple analyses, restored draft, both disclosures, 4 cities, artwork, refresh, hard refresh, multiple modules, persona and navigation')
}
module.exports=markets
if(require.main===module)run('check',markets).catch(e=>{console.error(e.message.slice(0,320),e.stack.split('\n').slice(-2));process.exitCode=1})

