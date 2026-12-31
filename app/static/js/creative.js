import './rail.js'
import {concepts} from './concepts.js'
import {product,keep,restore} from './state.js'
const $=id=>document.getElementById(id)
const base='/api/v1/creative'
function node(tag,text){const e=document.createElement(tag);e.textContent=text;return e}
function warn(e){$('error').textContent=e?.message||''}
async function request(path='',body){
 const res=await fetch(base+path,body?{method:'POST',headers:{'Content-Type':'application/json',
  'X-CSRF-Token':document.querySelector('[name=csrf]').content},body:JSON.stringify(body)}:{})
 if(!res.ok)throw Error((await res.json()).error.message)
 return res.headers.get('content-type').includes('json')?res.json():res.blob()
}
function options(id,values){
 $(id).replaceChildren(...values.map(v=>Array.isArray(v)?new Option(...v):new Option(v,v)))
}
let catalogue,drafts,run,rows=[],slot=0,card=0,timer,url,requestKey,busy=false,mediaVersion=0,epoch=0
const formats=['Static','Carousel','Video']
const languages={'de-DE':'Deutsch','en-GB':'English'}
const limits={Static:115,Carousel:112,Video:100}
const source=()=>catalogue.briefs[+$('source').value]
const draft=()=>drafts[+$('source').value]
const localize=(line,city)=>line.replace(/Nürnberg|Nuremberg/g,city)
const original=lang=>localize(catalogue.imported[source().id][lang]||'',$('city').value)
function preset(lang,d=draft()){
 const b=source(),en=lang==='en-GB',n=Math.floor((d.people*d.rate+50)/100)
 if(b.id==='NUE-06-S')return en?n+(n===1?' meal':' meals')+'. How much will you contribute?':n+' Essen. Wie viel gebt ihr dazu?'
 if(b.id==='NUE-06-V'){
  const money=c=>new Intl.NumberFormat(en?'en-GB':'de-DE',{style:'currency',currency:'EUR',
   minimumFractionDigits:c%100?2:0,maximumFractionDigits:2}).format(c/100).replace(/\u00a0/g,' ')
  const unit=money(d.cents),total=money(n*d.cents*4)
  return en?'How does '+unit+' turn into '+total+'?':'Wie werden aus '+unit+' plötzlich '+total+'?'
 }
 return localize(en?b.hook_en:b.hook,d.city)
}
const selected=()=>Array.from($('options').querySelectorAll(':checked'),x=>x.value)
function detect(h){
 if(!h)return ''
 for(const lang in languages)if(h===preset(lang)||h===original(lang))return lang
 const words=h.replaceAll($('city').value,'').toLowerCase().match(/\p{L}+/gu)||[]
 const has=pattern=>words.some(w=>pattern.test(w))
 const de=has(/^(was|wer|wie|wo|ich|wir|ist|heute|essen|mir|du|euch|der|das|mein|schon|sich|eine?|im|und|mal|warum|morgen|mit|unser|wieder|pause|mittag|doch|bitte|endlich|kein|alle|dieser|noch|welche|von|hier|zum|drei)$/)||has(/[äöüß]/)
 const en=has(/^(a|an|you|your|are|is|i|how|who|let|off|we|there|our|hungry|for|why|me|work|it|looks|noon|at|break|finally|on|ready|what|just|left|the|of|teamwork|can|this|my|today|does|with|where|when|please|come|another|and|first|to|time)$/)
 return de===en?'':de?'de-DE':'en-GB'
}
function language(){
 return $('language').value==='auto'?detect($('hook').value):$('language').value
}
function suggest(){
 const h=$('hook').value,lang=language()
 if(lang&&(preset(lang)===h||original(lang)===h))return catalogue.stories[source().angle]||'table'
 return catalogue.cues.find(([pattern])=>new RegExp(pattern,'i').test(h))?.[1]||'table'
}
function controls(){
 const f=$('format').value,h=$('hook').value,lang=language(),d=draft()
 const other=lang==='en-GB'?'de-DE':'en-GB'
 const mismatch=lang&&detect(h)&&lang!==detect(h)
 const note=mismatch?' · Check the opening language before rendering':d.lines[other]!=null?' · '+languages[other]+' draft saved':''
 $('hint').textContent=(lang?languages[lang]+($('language').value==='auto'?' detected':' selected'):
  'Uncertain · choose English or Deutsch')+' · '+h.length+' / '+limits[f]+note
 $('hook').placeholder='Enter the '+(languages[lang]||'new')+' opening line'
 $('correct').hidden=h!=='So are you hungeryy'
 $('original').hidden=!lang||!['NUE-03-S','NUE-06-S'].includes(d.id)||h===original(lang)
 if(!$('original').hidden)$('original').textContent='Use original · '+original(lang)
 for(const opt of $('cta').options)opt.textContent=lang==='en-GB'?catalogue.translations[opt.value]:opt.value
 const story=suggest(),names={...Object.fromEntries(Object.entries(catalogue.stories).map(([k,v])=>[v,k])),table:'Shared table'}
 $('story').options[0].text='Auto · '+names[story]
 const actual=$('story').value==='auto'?story:$('story').value
 $('numbers').hidden=actual!=='budget'
 const duration=actual==='resignation'?16:catalogue.briefs.find(b=>b.angle===source().angle&&b.format==='Video')?.seconds||12
 $('spec').textContent='Source '+source().id+' → '+$('city').value+' · '+$('placement').value+' · '+(f==='Video'?duration+' s MP4':f==='Carousel'?'4 square PNGs':'Square PNG')
 $('one').textContent='Render '+f.toLowerCase()
}
function place(){
 const f=$('format').value
 options('placement',f==='Video'?['Meta Reels']:['LinkedIn feed','Meta feed'])
 if(f!=='Video')$('placement').value=draft().feed
}
function edit(){
 const d=draft()
 for(const k of ['city','format','persona','language','hook','story','cta','variation','people','rate'])$(k).value=d[k]
 $('cents').value=(d.cents/100).toFixed(2)
 $('food').checked=d.food_only
 place();controls()
}
function fresh(b){
 return {...b,language:'auto',lines:{},feed:'LinkedIn feed'}
}
function changeLanguage(){
 const d=draft(),target=$('language').value
 const last=d.language==='auto'?detect(d.hook):d.language
 const previous=preset(last)
 if(target!=='auto'&&last&&last!==target){
  if(d.hook!==previous)d.lines[last]=d.hook
  d.hook=d.lines[target]??(d.hook===previous?preset(target):'')
 }
 d.language=target
 $('hook').value=d.hook
}
function changed(id){
 clear()
 const d=draft(),el=$(id)
 if(id==='language')changeLanguage()
 else if(id==='food')d.food_only=el.checked
 else if(id==='placement'){if(el.value!=='Meta Reels')d.feed=el.value}
 else{
  const before={...d}
  d[id]=id==='cents'?Math.round(el.value*100):['people','rate','variation'].includes(id)?+el.value:el.value
  if(['city','people','rate','cents'].includes(id)){
   for(const lang in languages){
    if(before.hook===preset(lang,before))$('hook').value=d.hook=preset(lang)
    if(d.lines[lang]===preset(lang,before))delete d.lines[lang]
   }
  }
  if(id==='persona'&&d.persona==='Finance Manager')$('cta').value=d.cta='Lunchbudget berechnen'
  if(id==='format')place()
  if(id==='hook'&&language())d.lines[language()]=d.hook
 }
 controls()
}
function selection(){
 const count=selected().length
 $('batch').textContent='Render selected ('+count+')'
 $('batch').disabled=busy||!count
 $('catalogue').textContent='Select a subset · '+count+' of 30 briefs'
 $('estimate').textContent=$('batchCity').value+' · 30 ads · 60 files · '+languages[$('batchLang').value]
}
function history(runs){
 // Keep the most recent complete campaign within reach among single-hook tests.
 const campaign=runs.find(r=>r.units===30&&r.passed===30)
 $('latest').hidden=!campaign
 if(campaign)$('latest').onclick=()=>openRun(campaign.batch)
 options('runs',[['Unrendered draft',''],...runs.map(r=>[
  r.city+' · '+(languages[r.language]||'Deutsch')+' · '+r.passed+'/'+r.units+' passed'+' · '+new Date(r.created).toLocaleString('de-DE',{dateStyle:'short',timeStyle:'medium'}),r.batch])])
 $('runs').value=run||''
}
function clear(){
 clearTimeout(timer);epoch++;mediaVersion++;run=null;slot=card=0;rows=[]
 if(url)URL.revokeObjectURL(url)
 $('runs').value='';$('items').replaceChildren();$('detail').replaceChildren()
 $('media').replaceChildren(node('p','Render this draft or choose a saved run to preview.'))
 $('tools').hidden=$('zip').disabled=true
 $('summary').textContent='Unrendered draft'
 $('hook').removeAttribute('aria-invalid')
 warn()
}
function invalid(message){
 warn(Error(message));$('hook').setAttribute('aria-invalid','true')
 $('hint').textContent=message+' Try “Lunch, anyone?” or “Wer isst mit?”'
 $('hook').focus()
}
function single(all){
 if(!$('editor').reportValidity())return
 if(!language())return invalid('Opening hook · Choose an ad language for this line.')
 if(detect($('hook').value)&&detect($('hook').value)!==language())
  return invalid('Opening hook · Enter a matching line in '+languages[language()]+'.')
 const d=draft(),list=all?formats:[d.format]
 const overflow=list.find(f=>d.hook.length>limits[f])
 if(overflow)return invalid('Opening hook · Shorten for '+overflow+' ('+limits[overflow]+' characters).')
 const {lines,feed,...brief}=d
 start({items:list.map(format=>({...brief,format,language:language(),placement:format==='Video'?'Meta Reels':feed}))})
}
async function start(payload){
 if(busy)return
 clear()
 const token=epoch
 $('summary').textContent='Submitting for local rendering…'
 busy=true
 for(const k of ['one','three','campaign'])$(k).disabled=true
 selection()
 const body=JSON.stringify(payload)
 if(requestKey?.body!==body)requestKey={body,key:crypto.randomUUID()}
 try{
  const result=await request('',{...payload,key:requestKey.key})
  if(token===epoch)run=result.run
  requestKey=null
  history((await request()).runs)
  if(token!==epoch)return
  await openRun(result.run)
  if(innerWidth<=760&&run===result.run)document.querySelector('.gallery').scrollIntoView()
 }catch(e){
  if(token!==epoch)return
  if(payload.items&&e.message.includes('Opening hook'))invalid(e.message)
  else warn(e)
 }finally{
  busy=false
  for(const k of ['one','three','campaign'])$(k).disabled=false
  selection()
 }
}
async function openRun(id,position=0,page=0){
 clear();run=id;slot=position;card=page;$('runs').value=id
 if(id)await poll()
}
async function poll(){
 const id=run,token=epoch
 try{
  const data=await request('/'+id)
  if(token!==epoch)return
  const was=rows[slot]
  rows=data
  if(!rows[slot])slot=0
  if(!rows[slot].info?.files?.[card])card=0
  const passed=rows.filter(r=>r.state==='passed').length
  const current=$('runs').selectedOptions[0]
  if(current?.value===id)current.text=current.text.replace(/\d+\/\d+ passed/,passed+'/'+rows.length+' passed')
  const failed=rows.filter(r=>r.state==='failed').length
  const active=rows.find(r=>r.state==='running')
  const progress=r=>r.item.format==='Video'?Math.floor(100*r.progress/((r.item.seconds||16)*30))+'%':'rendering'
  $('summary').textContent=passed+' / '+rows.length+' QA passed · '+failed+' failed · '+rows.filter(r=>r.decision==='approved').length+' human-approved'+
   (active?' · '+active.item.creative_id+' '+progress(active):'')+
   (passed+failed<rows.length?' · '+(rows.length-passed-failed)+' remaining · Continues while you navigate. Keep Growth OS open.':'')
  $('zip').disabled=passed!==rows.length
  if(rows.length===30&&passed===30&&$('latest').hidden){
   $('latest').hidden=false
   $('latest').onclick=()=>openRun(id)
  }
  $('items').replaceChildren(...rows.map((r,i)=>{
   const el=node('button',(rows.length<=3?r.item.format+' · ':'')+r.item.creative_id+'  '+(r.state==='passed'?'✓':r.state==='running'?progress(r):r.state))
   el.title=r.item.format+' · '+r.item.hook
   el.setAttribute('aria-pressed',String(i===slot))
   el.onclick=()=>{slot=i;card=0;show().catch(warn)}
   return el
  }))
  if(rows.some(r=>['running','queued'].includes(r.state)))timer=setTimeout(poll,1100)
  if(!was||was.state!==rows[slot].state||was.state!=='passed')await show()
 }catch(e){if(token===epoch)warn(e)}
}
function reuseDraft(b){
 clear()
 const i=catalogue.briefs.findIndex(ref=>ref.id===b.id)
 $('source').value=i
 const d=drafts[i]
 for(const k of ['hook','format','persona','city','variation','people','rate','cents','food_only'])d[k]=b[k]??catalogue.briefs[i][k]
 d.language=b.language||'de-DE';d.story=b.story_choice||'auto'
 d.cta=b.cta_key||b.cta;d.lines[d.language]=b.hook
 d.feed=b.placement==='Meta feed'?b.placement:'LinkedIn feed'
 edit();$('hook').focus()
}
async function show(){
 const version=++mediaVersion,r=rows[slot],b=r.item,media=$('media'),details=$('detail')
 if(url)URL.revokeObjectURL(url)
 Array.from($('items').children).forEach((el,i)=>el.setAttribute('aria-pressed',String(i===slot)))
 const path='/'+run+'/'+slot+'/'
 $('tools').hidden=true
 details.replaceChildren(node('strong',b.hook),node('p',b.creative_id+' · '+b.city+' · '+b.persona+' · '+b.placement+' · '+(languages[b.language]||'Deutsch')+' · '+$('variation').options[b.variation||0].textContent))
 media.replaceChildren()
 if(r.state!=='passed'){
  media.append(node('p',r.error|| (r.state==='queued'?'Queued for the local worker…':'Rendering '+(b.format==='Video'?r.progress+' / '+((b.seconds||16)*30)+' frames':'artwork…'))))
  if(r.state==='failed'&&r.attempt<3){
   if(r.error?.includes('fit')){const fix=node('button','Edit this hook');fix.onclick=()=>reuseDraft(b);media.append(fix);return}
   const retry=node('button','Retry item')
   retry.onclick=async()=>{try{await request(path+'retry',{});if(run&&path==='/'+run+'/'+slot+'/'){clearTimeout(timer);await poll()}}catch(e){warn(e)}}
   media.append(retry)
  }
  return
 }
 const info=r.info,file=info.files[card]
 const checks=node('details','')
 checks.append(node('summary','Technical checks · '+info.seconds+' s · Human review pending'),
 node('p',info.qa.join(' · ')),node('p','Revision '+b.revision+' · SHA-256 '+info.sha256[file]),node('p',b.destination))
 const reuse=node('button','Use this version as a draft')
 reuse.className='text'
 reuse.onclick=()=>reuseDraft(b)
 details.append(checks,reuse)
 if(product){
  const destination=new URL(b.destination)
  const link=node('a','Open local Lunch Planner →')
  const params=new URLSearchParams()
  for(const name of ['utm_source','utm_medium','utm_campaign','utm_content']){
   const value=destination.searchParams.get(name)
   if(value&&/^[a-zA-Z0-9_-]{1,48}$/.test(value))params.set(name,value)
  }
  params.set('local_city',b.city)
  link.href='/planner/?'+params
  link.className='text'
  details.append(link)
 }
 const film=b.format==='Video',item=document.createElement(film?'video':'img')
 if(film){
  item.controls=true;item.playsInline=true;item.poster=base+path+'poster.png'
  const blob=await request(path+file)
  if(version!==mediaVersion)return
  item.src=url=URL.createObjectURL(blob)
 }else{item.src=base+path+file;item.alt=b.hook+' · '+(card+1)}
 item.onerror=()=>warn(Error('Media unavailable. Reload the run and verify the file.'))
 media.append(item)
 $('tools').hidden=false
 $('pages').hidden=info.files.length===1
 $('index').textContent=(card+1)+' / '+info.files.length
 $('prev').disabled=!card;$('next').disabled=card===info.files.length-1
 $('download').href=base+path+file
 $('download').download=b.creative_id+'-'+file
}
async function init(){
 catalogue=await request()
 options('source',catalogue.briefs.map((b,i)=>[b.id+' · '+b.angle,i]))
 options('format',formats)
 options('story',[['Auto','auto'],...Object.entries(catalogue.stories),['Shared table','table']])
 options('persona',catalogue.buyers);options('city',catalogue.cities);options('cta',catalogue.ctas)
 options('batchCity',catalogue.cities)
 drafts=catalogue.briefs.map(fresh)
 if(product)concepts(catalogue,request,(b,c,hook)=>{
   const i=catalogue.briefs.findIndex(ref=>catalogue.stories[ref.angle]===c.story&&ref.format===b.format)
   if(i<0){warn(Error('No matching template. Select a different format.'));return}
   clear()
   $('source').value=String(i)
   drafts[i]={...fresh(source()),city:b.city,persona:b.buyer,language:b.language,cta:b.cta,hook,story:c.story,lines:{[b.language]:hook}}
   edit()
   $('summary').textContent=b.name+' · Selected question · Review the template and numbers before rendering.'
 })
 edit()
 $('coverage').textContent='10 angles · 30 briefs · English and Deutsch'
 catalogue.briefs.forEach((b,i)=>{
  const label=node('label',''),box=document.createElement('input')
  box.type='checkbox';box.checked=i<3;box.value=b.id;box.onchange=()=>{clear();selection()}
  label.append(box,b.id+' · '+b.angle)
  $('options').append(label)
 })
 selection()
 $('source').onchange=()=>{clear();edit()}
 for(const k of ['city','format','persona','language','hook','story','cta','placement','variation','people','rate','cents','food'])
  $(k).addEventListener('input',()=>changed(k))
 $('original').onclick=()=>{$('hook').value=original(language());changed('hook');$('hook').focus()}
 $('correct').onclick=()=>{$('hook').value='So, are you hungry?';changed('hook');$('hook').focus()}
 $('reset').onclick=()=>{clear();drafts[+$('source').value]=fresh(source());edit()}
 $('editor').onsubmit=e=>{e.preventDefault();single(false)}
 $('three').onclick=()=>single(true)
 const batch=mode=>start({...mode,language:$('batchLang').value,city:$('batchCity').value,food_only:$('batchFood').checked})
 for(const k of ['batchLang','batchCity','batchFood'])$(k).onchange=()=>{clear();selection()}
 $('batch').onclick=()=>batch({selection:selected()})
 $('campaign').onclick=()=>batch({campaign:true})
 $('runs').onchange=()=>openRun($('runs').value)
 $('prev').onclick=()=>{card--;show().catch(warn)}
 $('next').onclick=()=>{card++;show().catch(warn)}
 $('zip').onclick=async()=>{
  $('zip').disabled=true
  const current=run,token=epoch
  try{
   const a=document.createElement('a')
   const zip=await request('/'+current+'/review.zip')
   if(epoch!==token)return
   a.href=URL.createObjectURL(zip);a.download='review-'+current+'.zip'
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  }catch(e){warn(e)}
  finally{if(run===current)$('zip').disabled=false}
 }
 history(catalogue.runs)
 const recent=catalogue.runs[0]
 const complete=catalogue.runs.find(r=>r.units===30&&r.passed===30)
 const initial=recent?.passed===recent?.units&&complete?complete:recent
 if(initial?.units===30&&initial.passed===30){
  const first=[...catalogue.briefs].sort((a,b)=>a.id.localeCompare(b.id))[0]
  $('source').value=catalogue.briefs.indexOf(first)
  edit()
 }
 const saved=restore('creative')
 if(saved && saved.drafts.length===drafts.length && drafts.every((d,i)=>d.id===saved.drafts[i].id)){
  drafts=saved.drafts
  $('source').value=saved.source
  edit()
  for(const box of $('options').querySelectorAll('input'))box.checked=saved.selection.includes(box.value)
  $('batchLang').value=saved.language
  $('batchCity').value=saved.city
  $('batchFood').checked=saved.food
  selection()
 }
 window.addEventListener('pagehide',()=>keep('creative',{drafts,run:run||requestKey?.key||'',slot,card,source:$('source').value,
  selection:selected(),language:$('batchLang').value,city:$('batchCity').value,food:$('batchFood').checked}))
 if(saved && (!saved.run || catalogue.runs.some(r=>r.batch===saved.run)))
  await openRun(saved.run||'',saved.slot,saved.card)
 else await openRun(initial?.batch||'')
}
if($('editor'))init().catch(warn)
