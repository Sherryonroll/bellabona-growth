const {stage,video}=require('../app/creative/render/engine.cjs')
const {chromium}=require('playwright')
const fs=require('node:fs'),path=require('node:path')
const dir=path.resolve('private/creative/Prüfung mit Leerzeichen',String(Date.now()))
async function watch(file,channel){
 const browser=await chromium.launch({channel,args:['--disable-background-networking']})
 try{
  const p=await browser.newPage({offline:true,serviceWorkers:'block',viewport:{width:864,height:512}})
  await p.route('**/*',r=>r.abort())
  await p.setContent('<style>body{margin:0}</style><video muted hidden></video><canvas width="864" height="512"></canvas>')
  const times=await p.evaluate(async data=>{
   const v=document.querySelector('video'),c=document.querySelector('canvas').getContext('2d')
   const ready=name=>new Promise((yes,no)=>{v.addEventListener(name,yes,{once:true});v.onerror=()=>no(Error('video error'));setTimeout(()=>no(Error('playback timeout')),24000)})
   const bytes=Uint8Array.from(atob(data),x=>x.charCodeAt(0))
   v.src=URL.createObjectURL(new Blob([bytes],{type:'video/mp4'}))
   await v.play()
   await ready('ended')
   const out=[]
   for(const time of [.02,v.duration/2,v.duration-.02]){
    v.currentTime=time
    await ready('seeked')
    c.drawImage(v,out.length*288,0,288,512)
    out.push(v.currentTime)
   }
   return out
  },fs.readFileSync(file).toString('base64'))
  await p.screenshot({path:file+'.png'})
  console.log(channel||'chromium','play and seek',times)
 }finally{await browser.close()}
}
async function playback(file){
 try{await watch(file)}catch(e){console.log('Chromium unavailable',e.message);await watch(file,'chrome')}
}
module.exports={playback}
async function smoke(){
 fs.mkdirSync(dir,{recursive:true})
 console.log(dir)
 const {browser,page}=await stage(1920,[])
 try{
 for(const [i,title] of ['Grüße aus Nürnberg','Süße Äpfel'].entries()){
  const start=Date.now()
  await page.evaluate(title=>{
   window.paint=(t)=>{
    ctx.fillStyle='#094835';ctx.fillRect(0,0,1080,1920)
    ctx.fillStyle='#ffacca';ctx.beginPath()
    for(let i=0;i<=36;i++)ctx.lineTo(i*30,700+Math.sin(i*9)*30+t*225)
    ctx.lineTo(1080,1920);ctx.lineTo(0,1920);ctx.fill()
    ctx.fillStyle='#dfff9e';ctx.font='800 95px M';ctx.fillText(title,70,380,940)
    ctx.fillText('Käse • heiß • 3 €',70,548)
    ctx.fillStyle='#a30000';ctx.beginPath();ctx.arc(190+225*t,1460+Math.cos(6*t)*100,140,0,7);ctx.fill()
   }
  },title)
  const file=path.join(dir,'probe'+i+'.mp4')
  console.log(await video(page,file,90),Date.now()-start,'ms')
  await playback(file)
 }
 }finally{await browser.close()}
}
if(require.main===module)smoke().catch(e=>{console.error(e);process.exitCode=1})
