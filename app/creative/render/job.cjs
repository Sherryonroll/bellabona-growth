const fs=require('node:fs'),path=require('node:path')
const {pathToFileURL}=require('node:url')
const {stage,frame,video}=require('./engine.cjs')
const files=['ink','posters','actors','layout','stories','film','campaign'].map(x=>path.join(__dirname,x+'.js'))
async function render(b,dir,proof=false){
 const movie=b.format==='Video',pages=b.format==='Carousel'?4:1
 const {browser,page}=await stage(movie?1920:1080,files)
 try{
  const {calculate}=await import(pathToFileURL(path.resolve(__dirname,'../../../planner/plan.mjs')))
  const plan=rate=>calculate({people:b.people,bps:rate*100,cents:b.cents,weeks:4,
   days:Array.from({length:5},(_,i)=>({attendance:i===1?b.people:0,covered:false,selected:i===1}))})
  b.plan=plan(b.rate);b.high=plan(b.rate+10)
  if(b.story==='budget'){
   const v=b.example,p=b.plan,h=b.high
   if(!v||v.meals!==p.daily[1]||v.day!==p.daily[1]*b.cents||v.four!==p.employer||
      v.high!==h.employer||v.delta!==h.employer-p.employer)throw Error('Planner mismatch')
  }
  const asset=name=>fs.readFileSync(path.resolve(__dirname,'../../../private/creative/full-assets',name)).toString('base64')
  const sources=['tastes','table','resignation'].includes(b.story)?['lunch-A.png','lunch-B.png'].map(asset):[]
  await page.evaluate(async({b,sources,font})=>{
   const display=new FontFace('Display','url(data:font/ttf;base64,'+font+')',{weight:'700'})
   document.fonts.add(await display.load())
   window.photos=await Promise.all(sources.map(async raw=>{
    const im=new Image();im.src='data:image/png;base64,'+raw;await im.decode()
    if(im.naturalWidth!==1536||im.naturalHeight!==1024)throw Error('Incorrect photo size')
    return im
   }))
   window.paint=(t,i)=>compose(b,t,i)
   window.brief=b
   window.texts=[]
   const draw=ctx.fillText.bind(ctx)
   ctx.fillText=(text,...args)=>{if(window.record)texts.push(String(text));draw(text,...args)}
  },{b,sources,font:asset('BarlowCondensed_700Bold.ttf')})
  const snapshots=movie?(b.story==='resignation'&&!b.variation?[.92,2.88,3.8,5.51,6.41,7.12,7.84,9.5,10.96,12.66,14,15.95]:
    [.07,.155,.245,.35,.46,.54,.595,.69,.74,.84,.91,.98].map(t=>t*b.seconds)):Array.from({length:pages},(_,i)=>i/30)
  const strip=await page.evaluate(({snapshots,proof,movie,hook})=>{
   const strip=document.createElement('canvas'),p=strip.getContext('2d')
   const n=movie?(proof?4:3):snapshots.length,w=movie?288:420,h=movie?512:420
   strip.width=n*w;strip.height=h*Math.ceil(snapshots.length/n)
   snapshots.forEach((time,i)=>{
    ctx.reset();texts.length=0;window.record=true;paint(time,Math.round(time*30));window.record=false
    const normalize=s=>s.replace(/\s+/g,' ').trim()
    if(!i&&!normalize(texts.join(' ')).includes(normalize(hook)))throw Error('Opening hook mismatch')
    const b=window.brief,copy=normalize(texts.join(' '))
    if(copy.includes(b.city+' / '+b.audience)||/AI.generated|KI.generiert/i.test(copy))throw Error('Internal label')
    if(i===snapshots.length-1&&!texts.includes(b.cta))throw Error('Missing CTA')
    if(b.story==='orders'&&b.format==='Carousel'&&i===2&&/Zwiebeln|onions|extra (scharf|spicy)/i.test(copy))
     throw Error('Unsupported customization')
    p.drawImage(canvas,i%n*w,Math.floor(i/n)*h,w,h)
   })
   return strip.toDataURL('image/jpeg',.92).split(',')[1]
  },{snapshots,proof,movie,hook:b.hook})
  fs.writeFileSync(path.join(dir,'proof.jpg'),Buffer.from(strip,'base64'))
  if(proof)return
  if(movie){
   fs.writeFileSync(path.join(dir,'poster.png'),await frame(page,b.story==='resignation'?87:32))
   const meta=await video(page,path.join(dir,'film.mp4'),b.seconds*30,i=>console.log(i))
   console.log(JSON.stringify(meta))
  }else{
   for(let i=0;i<pages;i++){
    const png=await frame(page,i)
    if(png.length<15000||png.readUInt32BE(16)!==1080||png.readUInt32BE(20)!==1080)throw Error('Invalid PNG')
    fs.writeFileSync(path.join(dir,(i+1)+'.png'),png)
   }
  }
 }finally{await browser.close()}
}
module.exports={render}
if(require.main===module)render(JSON.parse(fs.readFileSync(0,'utf8')),process.argv[2],process.argv[3]==='proof')
.catch(e=>{console.error(e.message);process.exitCode=1})
