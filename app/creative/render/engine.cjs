// Offline Canvas renderer. One explicit frame clock for stills, sequences and video.
const fs=require('node:fs'),path=require('node:path')
const {execFileSync,spawn}=require('node:child_process')
const {chromium}=require('playwright')
const {once}=require('node:events')
const bin=name=>path.join(process.env.CREATIVE_BIN,name+'.exe')
const args={windowsHide:true,timeout:60000,encoding:'utf8'}
function probe(file,frames){
 const data=JSON.parse(execFileSync(bin('ffprobe'),['-v','error','-show_streams','-of','json',file],args))
 const [s]=data.streams
 if(data.streams.length!==1||s.width!==1080||s.height!==1920||s.pix_fmt!=='yuv420p'||s.codec_name!=='h264'||s.avg_frame_rate!=='30/1'||+s.nb_frames!==frames||Math.abs(+s.duration-frames/30)>.001)throw Error('Incorrect video contract')
 execFileSync(bin('ffmpeg'),['-nostdin','-v','error','-xerror','-i',file,'-f','null','-'],args)
 return [s.codec_name,s.pix_fmt,s.width,s.height,s.avg_frame_rate,s.nb_frames,s.duration,fs.statSync(file).size]
}
async function stage(height,files){
 const browser=await chromium.launch({args:['--disable-background-networking']})
 try{
 const page=await browser.newPage({offline:true,serviceWorkers:'block'})
 await page.route('**/*',r=>r.abort())
 const font=fs.readFileSync(path.resolve(__dirname,'../../static/assets/manrope.woff2')).toString('base64')
 await page.setContent('<style>@font-face{font-family:M;font-weight:200 800;src:url(data:font/woff2;base64,'+font+')}</style><canvas width="1080" height="'+height+'"></canvas>')
 await page.evaluate(async()=>{
  if(!(await document.fonts.load('800 64px M','ä ß €')).length)throw Error('Manrope unavailable')
  window.canvas=document.querySelector('canvas')
  window.ctx=canvas.getContext('2d',{alpha:false,willReadFrequently:true})
 })
 for(const file of files)await page.addScriptTag({path:file})
 return {browser,page}
 }catch(e){await browser.close();throw e}
}
async function frame(page,i,movie=false){
 const data=await page.evaluate(({i,movie})=>{
  ctx.reset()
  window.paint(i/30,i)
  return canvas.toDataURL(movie?'image/jpeg':'image/png',.965).split(',')[1]
 },{i,movie})
 return Buffer.from(data,'base64')
}
async function video(page,file,count,progress=()=>{}){
 const child=spawn(bin('ffmpeg'),['-v','error','-nostdin','-f','image2pipe','-framerate','30','-vcodec','mjpeg','-i','pipe:0','-an','-vf','scale=in_range=full:out_range=tv,format=yuv420p','-color_range','tv','-c:v','libx264','-threads','5','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart','-n',file],{windowsHide:true,stdio:['pipe','ignore','inherit'],timeout:300000})
 const done=once(child,'close')
 child.stdin.on('error',()=>{})
 try{
  for(let i=0;i<count;i++){
   const png=await frame(page,i,true)
   if(child.stdin.destroyed)throw Error('Encoder closed')
   if(!child.stdin.write(png))await once(child.stdin,'drain')
   if(i%15===0)progress(i)
  }
  child.stdin.end()
  if((await done)[0]!==0)throw Error('Encoding failed')
  return probe(file,count)
 }finally{if(child.exitCode===null)child.kill()}
}
module.exports={stage,frame,video,probe}
