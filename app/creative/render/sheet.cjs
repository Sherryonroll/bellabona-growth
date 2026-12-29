// Compose only from authenticated, hash-checked JPEG proofs supplied by the server.
const {stage}=require('./engine.cjs')
const fs=require('node:fs')
async function sheet(){
 const data=JSON.parse(fs.readFileSync(0,'utf8'))
 const {browser,page}=await stage(1080,[])
 try{
  const sheet=await page.evaluate(async rows=>{
   const height=r=>r.format==='Video'?454:340
   canvas.width=1600
   canvas.height=128+rows.reduce((n,r)=>n+height(r),0)
   ctx.fillStyle='#fffbec';ctx.fillRect(0,0,canvas.width,canvas.height)
   ctx.fillStyle='#004836';ctx.font='800 44px M';ctx.fillText('Creative Studio    /    Private assessment concepts',48,73)
   ctx.font='700 28px M';ctx.fillText(rows[0].city+'   /   '+rows[0].language,1140,72,408)
   let y=120
   for(const r of rows){
    const im=new Image()
    im.src='data:image/jpeg;base64,'+r.proof
    await im.decode()
    ctx.font='800 30px M';ctx.fillText(r.creative_id+'   ·   '+r.format,48,y+31,410)
    ctx.font='650 23px M';ctx.fillText(r.persona,48,y+75,410)
    ctx.fillText(r.angle,48,y+110,410)
    let line='',n=0
    for(const word of r.hook.split(' ')){
     if(ctx.measureText(line+' '+word).width>400&&line){ctx.fillText(line,48,y+161+n++*32,405);line=''}
     line+=(line?' ':'')+word
    }
    ctx.fillText(line,48,y+161+n*32,405)
    ctx.fillText('QA passed   /   Review '+r.decision,48,y+height(r)-67,420)
    if(r.format==='Video'){
     for(const [j,i] of [0,3,5,8,11].entries()){
      ctx.drawImage(im,(i%3)*288,Math.floor(i/3)*512,288,512,490+j*215,y,211,375)
     }
    }else{
     ctx.drawImage(im,490,y,im.width*(r.format==='Static'?306:264)/420,r.format==='Static'?306:264)
     if(r.format==='Static'){
      ctx.font='800 35px M';ctx.fillText(r.cta,864,y+82,660)
      ctx.font='650 25px M';ctx.fillText(r.placement+'   /   '+r.revision,864,y+140,660)
      ctx.fillText('Original concept · private review only',864,y+191)
     }
    }
    y+=height(r)
   }
   return canvas.toDataURL('image/jpeg',.92).split(',')[1]
  },data)
  process.stdout.write(Buffer.from(sheet,'base64'))
 }finally{await browser.close()}
}
sheet().catch(()=>process.exitCode=1)
