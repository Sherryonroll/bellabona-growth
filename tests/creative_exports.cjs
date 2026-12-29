// Read back Studio exports, never the source proofs. Caller supplies a private extracted review.
const fs=require('node:fs'),path=require('node:path')
const assert=require('node:assert/strict')
const {stage,probe}=require('../app/creative/render/engine.cjs')
const root=fs.realpathSync(process.argv[2])
assert(root.startsWith(path.resolve('private/creative')+path.sep))
const rows=JSON.parse(fs.readFileSync(path.join(root,'manifest.json')))
const out=path.join(root,'checks')
fs.mkdirSync(out,{recursive:true})
const data=file=>fs.readFileSync(file).toString('base64')
const read=(r,file)=>{
 assert(/^[A-Z]{3}-\d\d-[CSV]\/([1-4]\.png|film\.mp4)$/.test(file))
 assert(Object.hasOwn(r.media,file))
 const location=path.join(root,file)
 assert.equal(fs.realpathSync(location),location)
 assert.equal(require('node:crypto').createHash('sha256').update(fs.readFileSync(location)).digest('hex'),r.media[file])
 return location
}
async function inspect(){
 const {browser,page}=await stage(1080,[])
 try{
  const log=[],batch=[]
  assert.equal(new Set(rows.map(r=>r.creative_id)).size,rows.length)
  for(const r of rows.filter(r=>r.format==='Video')){
   const file=read(r,Object.keys(r.media)[0])
   const meta=probe(file,r.seconds*30)
   const times=r.story==='resignation'?[.94,2.9,3.8,5.63,6.45,7.05,7.88,9.54,10.97,12.7,14,15.92]:
    ({seat:[.075,.16,.29,.365,.41,.49,.56,.613,.645,.704,.85,.98],
      shift:[.075,.16,.29,.36,.404,.44,.505,.57,.71,.768,.884,.98],
      chat:[.075,.16,.29,.35,.45,.52,.57,.647,.738,.81,.9,.98]
     }[r.story]||[.075,.16,.29,.35,.37,.52,.57,.694,.735,.755,.886,.98]).map(t=>t*r.seconds)
   const result=await page.evaluate(async({data,times})=>{
    const v=document.createElement('video')
    const wait=name=>new Promise((yes,no)=>{
     const timer=setTimeout(()=>no(Error('video timeout')),32000)
     v.addEventListener(name,()=>{clearTimeout(timer);yes()},{once:true})
     v.onerror=()=>no(Error('video decode error'))
    })
    v.src=URL.createObjectURL(new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type:'video/mp4'}))
    v.muted=true;v.playbackRate=3
    await v.play()
    await wait('ended')
    if(!v.ended||v.videoWidth!==1080||v.videoHeight!==1920)throw Error('Playback failed')
    canvas.width=288*3;canvas.height=512*4
    for(const [i,t] of times.entries()){
     v.currentTime=t
     await wait('seeked')
     if(Math.abs(v.currentTime-t)>.04)throw Error('Seek failed')
     ctx.drawImage(v,i%3*288,Math.floor(i/3)*512,288,512)
    }
    URL.revokeObjectURL(v.src)
    return {image:canvas.toDataURL('image/jpeg',.95).split(',')[1],duration:v.duration}
   },{data:data(file),times})
   assert.equal(result.duration,r.seconds)
   fs.writeFileSync(path.join(out,r.creative_id+'.jpg'),Buffer.from(result.image,'base64'))
   log.push({id:r.creative_id,decoded:meta,ended:true,seeks:times})
   const group=rows.filter(x=>x.creative_id.slice(0,-1)===r.creative_id.slice(0,-1))
   const png=['Static','Carousel'].flatMap(fmt=>{
    const b=group.find(b=>b.format===fmt)
    return Object.keys(b.media).sort().map(f=>data(read(b,f)))
   })
   batch.push({png,film:result.image})
   console.log(r.creative_id,r.seconds,'seconds, full decode, playback and 12 seeks')
  }
  for(let i=0;i<batch.length;i+=5){
   for(const film of [false,true]){
    const jpg=await page.evaluate(async({group,film})=>{
     const w=film?225:310,h=film?400:w
     canvas.width=(w+6)*(film?6:5);canvas.height=(h+6)*group.length
     ctx.fillStyle='#192d26';ctx.fillRect(0,0,canvas.width,canvas.height)
     for(const [j,row] of group.entries()){
      for(const [k,b] of (film?[row.film]:row.png).entries()){
       const img=new Image()
       img.src='data:image/'+(film?'jpeg':'png')+';base64,'+b
       await img.decode()
       const y=j*(h+6)+3
       if(film){
        for(const [idx,n] of [0,2,5,7,9,11].entries())
         ctx.drawImage(img,n%3*288,Math.floor(n/3)*512,288,512,idx*(w+6)+3,y,w,h)
       }else{
        if(img.naturalWidth!==1080||img.naturalHeight!==1080)throw Error('Wrong still size')
        ctx.drawImage(img,k*(w+6)+3,y,w,h)
       }
      }
     }
     return canvas.toDataURL('image/jpeg',.94).split(',')[1]
    },{group:batch.slice(i,i+5),film})
    fs.writeFileSync(path.join(out,(film?'films-':'squares-')+(i+1)+'.jpg'),Buffer.from(jpg,'base64'))
   }
  }
  fs.writeFileSync(path.join(out,'playback.json'),JSON.stringify(log,null,2))
 }finally{await browser.close()}
}
inspect().catch(e=>{console.error(e.message);process.exitCode=1})
