// Real dashboard templates and navigation. No worker, business APIs or real workspace.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')

async function checkBackground(page, png, name){
  const result=await page.evaluate(async encoded=>{
    const rail=document.querySelector('#rail')
    const width=rail.offsetWidth
    const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
    const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}))
    const canvas=document.createElement('canvas')
    canvas.width=bitmap.width
    canvas.height=bitmap.height
    const ctx=canvas.getContext('2d')
    ctx.drawImage(bitmap,0,0)
    const rgb=getComputedStyle(rail).backgroundColor.match(/[0-9]+/g).map(Number)
    const pixels=ctx.getImageData(0,0,width+2,bitmap.height).data
    function green(x,y){
      const offset=4*(y*(width+2)+x)
      return rgb.every((value,i)=>pixels[offset+i]===value)
    }
    let gaps=0
    for(let y=innerHeight;y<bitmap.height;y++){
      if(!green(2,y)||!green(width-2,y)||green(width+1,y))gaps++
    }
    return {width,height:bitmap.height,belowFold:bitmap.height-innerHeight,gaps}
  },png.toString('base64'))
  assert(result.belowFold>0,name+' needs tall content')
  assert.equal(result.gaps,0,name+' background gaps below the viewport')
  return result
}
module.exports={checkBackground}

async function run(){
  const {origin,token}=JSON.parse(fs.readFileSync(0,'utf8'))
  const browser=await chromium.launch()
  const results=[]
  try{
    const context=await browser.newContext({reducedMotion:'reduce',permissions:[],serviceWorkers:'block'})
    await context.addCookies([{name:'growth_session',value:token,url:origin,httpOnly:true,sameSite:'Strict'}])
    const page=await context.newPage()
    page.setDefaultTimeout(5000)
    const errors=[]
    page.on('pageerror',e=>errors.push(e.name))
    await context.route('**/*',route=>{
      const u=new URL(route.request().url())
      if(u.origin!==origin){errors.push('external');return route.abort()}
      if(u.pathname.startsWith('/api/'))return route.fulfill({status:503,json:{error:{message:'Offline fixture'}}})
      return route.continue()
    })
    for(const path of ['/#overview','/#lab','/research','/outreach','/voice','/creative','/crm']){
      await page.setViewportSize({width:1440,height:800})
      await page.goto(origin+path)
      await page.evaluate(async()=>{
        await document.fonts.ready
        // Stress short empty states too, without loading real data.
        document.querySelector('.workspace').style.minHeight='220vh'
        scrollTo(0,0)
      })
      const rail=page.locator('#rail')
      assert.equal(await rail.locator('nav a').count(),7)
      const states=[]
      for(const [width,height,fold] of [[1440,800,false],[1440,800,true],[1024,720,false],[901,680,true]]){
        await page.setViewportSize({width,height})
        await page.evaluate(()=>scrollTo(0,0))
        if(await page.evaluate(()=>document.body.classList.contains('fold'))!==fold)await page.click('#nav')
        await page.waitForFunction(f=>document.querySelector('#rail').offsetWidth===(f?78:innerWidth<=1239?211:238),fold)
        const measure=()=>page.evaluate(()=>{
          const rail=document.querySelector('#rail')
          const rect=q=>document.querySelector(q).getBoundingClientRect()
          return {logo:rect('.brand img').top,bottom:innerHeight-rect('.environment').bottom,
            left:rect('.workspace').left,width:rail.offsetWidth,top:rect('#rail').top,
            innerOverflow:rail.scrollHeight-rail.clientHeight,
            xOverflow:document.documentElement.scrollWidth-innerWidth,
            visible:document.elementFromPoint(25,rect('nav a').top+15)?.closest('aside')===rail}
        })
        const before=await measure()
        assert(before.logo>=0 && before.logo<90 && before.bottom>=0 && before.bottom<35)
        assert.equal(before.innerOverflow,0)
        assert.equal(before.xOverflow,0)
        assert.equal(before.left,before.width)
        assert(before.visible)
        states.push(await checkBackground(page,await page.screenshot({fullPage:true}),path))
        await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight))
        assert(await page.evaluate(()=>scrollY>0))
        assert.deepEqual(await measure(),before)
      }
      // Keep the environment link reachable even with Upcoming open on a short laptop.
      await page.setViewportSize({width:1024,height:540})
      await page.evaluate(()=>scrollTo(0,0))
      await page.click('#nav')
      await page.click('#rail summary')
      assert(await page.evaluate(()=>{
        const r=document.querySelector('#rail')
        const env=r.querySelector('.environment').getBoundingClientRect()
        return r.scrollHeight===r.clientHeight && env.bottom<=innerHeight && env.top>0
      }),path+' short desktop rail overflow')
      await page.locator('#rail .environment').focus()
      await page.keyboard.press('Shift+Tab')
      assert(await page.locator('#rail summary').evaluate(n=>n===document.activeElement && n.getBoundingClientRect().top>=0))
      await page.keyboard.press('Enter')
      for(const width of [900,390]){
        await page.setViewportSize({width,height:844})
        await page.evaluate(()=>scrollTo(0,0))
        await page.click('#nav')
        await page.waitForFunction(()=>document.querySelector('#rail').getBoundingClientRect().left===0)
        assert.equal(await page.locator('#nav').getAttribute('aria-expanded'),'true')
        assert(await page.locator('.workspace').evaluate(n=>n.inert))
        await page.keyboard.press('Escape')
        await page.waitForFunction(()=>document.activeElement.id==='nav'&&!document.body.classList.contains('drawer'))
        await page.click('#nav')
        await page.click('#closeNav')
        assert.equal(await page.locator('#nav').getAttribute('aria-expanded'),'false')
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      }
      results.push({path,states,drawers:[900,390]})
    }
    assert.deepEqual(errors,[])
    console.log('Seven dashboard destinations passed: 28 full-height pixel scans, fixed positioning, collapse and 14 drawer checks.')
    fs.mkdirSync('private/creative',{recursive:true})
    fs.writeFileSync('private/creative/rail.json',JSON.stringify(results,null,2))
  }finally{await browser.close()}
}
if(require.main===module)run().catch(e=>{console.error(e.message,e.stack.split('\n').filter(l=>l.includes('dashboard_rail.cjs')));process.exitCode=1})
