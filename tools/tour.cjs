// Browser-side routing across isolated operator contexts. No tokens in links or URLs.
const path=require('node:path')
const {pathToFileURL}=require('node:url')
module.exports=async({browser,pages,services,contexts,stop})=>{
 const show=process.argv[2]==='tour-test'
 const home=await browser.newPage(show?{viewport:{width:1440,height:900}}:{viewport:null})
 const hub=pathToFileURL(path.resolve('tools/tour.html')).href
 const routes=[
   ['review','/'],['review','/research'],['review','/outreach'],['outreach','/outreach'],
   ['practice','/voice'],['practice','/crm?view=voice'],['creative','/creative'],
   ['planner','/'],['practice','/crm'],['review','/#lab']
 ]
 const tabs=[pages.review,null,null,null,pages.practice,null,pages.creative,pages.planner]
 const gallery=pathToFileURL(path.resolve('../../creative/S8-Final-Polish/Review.html')).href
 let saved
 async function go(i){
   if(i===0)return home.bringToFront()
   if(i===11){
     if(!saved||saved.isClosed()){
       saved=await browser.newPage()
       await saved.route(/^https?:/,r=>r.abort())
       await saved.goto(gallery)
     }
     return saved.bringToFront()
   }
   if(!Number.isInteger(i)||i<1||i>routes.length)return
   const [key,route]=routes[i-1]
   let page=tabs[i-1]
   const url=services[key].origin+route
   if(!page||page.isClosed())page=tabs[i-1]=await contexts[key].newPage()
   if(page.url()!==url||[1,2,3,6,9,10].includes(i))await page.goto(url)
   await page.bringToFront()
 }
 await home.exposeBinding('openDemo',({frame},id)=>{
   if(frame===home.mainFrame()&&frame.url()===hub)return go(id)
 })
 await home.goto(hub)
 home.on('close',()=>stop())
 for(const [key,c] of Object.entries(contexts)){
   await c.exposeBinding('switchDemo',({page,frame},id)=>{
     if(frame===page.mainFrame()&&new URL(frame.url()).origin===services[key].origin)return go(id)
   })
   const bind=key=>{
     if(window.demoBound)return
     window.demoBound=true
     function setNavigation(){
       const menu=document.querySelector('#rail nav')
       if(!menu)return
       const roadmap=menu.querySelector('details.roadmap')
       if(!roadmap)return
       for(const [label,id,source] of [['Lunch Planner',8,'.upcoming svg'],['Demo hub · Alt + 0',0,'a svg']]){
         const link=document.createElement('a'),caption=document.createElement('span')
         link.href='#demo-'+id
         link.dataset.demo=String(id)
         link.title=label
         link.setAttribute('aria-label',label)
         caption.textContent=label
         link.append(menu.querySelector(source).cloneNode(true),caption)
         roadmap.before(link)
       }
       roadmap.remove()
     }
     if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',setNavigation,{once:true})
     else setNavigation()
     document.addEventListener('keydown',e=>{
       if(e.altKey&&e.code==='Digit0'){e.preventDefault();window.switchDemo(0)}
     })
     document.addEventListener('click',e=>{
       const a=e.target.closest('#rail nav a')
       if(!a||e.defaultPrevented)return
       if(a.dataset.demo!==undefined){
         e.preventDefault()
         window.switchDemo(Number(a.dataset.demo))
         return
       }
       const id={'/research':2,'/outreach':['practice','outreach'].includes(key)?4:3,'/voice':5,'/creative':7,'/crm':9,'/':a.hash==='#lab'?10:1}[a.pathname]
       if(!id)return
       e.preventDefault()
       window.switchDemo(id)
     },true)
   }
   await c.addInitScript(bind,key)
   for(const p of c.pages())await p.evaluate(bind,key)
 }
 await home.bringToFront()
 if(show){
   for(const id of [1,2,3,4,5,6,7,8,9,10,11]){
     await home.locator('[data-page="'+id+'"]').evaluate(b=>b.click())
     await home.waitForTimeout(700)
     if(id<=10 && (!tabs[id-1] || !tabs[id-1].url().includes(routes[id-1][1])))throw Error('Missing demo view '+id)
     if(id===11&&!saved) throw Error('Missing gallery')
   }
   await pages.review.bringToFront()
   await pages.review.goto(services.review.origin+'/')
   await pages.review.waitForFunction(()=>document.querySelector('.pipeline li b')?.textContent==='180')
   await pages.review.screenshot({path:'../After/rail.png'})
   await pages.review.getByRole('link',{name:'Lunch Planner'}).click()
   await pages.planner.keyboard.press('Alt+0')
   await home.bringToFront()
   await home.screenshot({path:'../Hub.png'})
   stop()
 }
}
