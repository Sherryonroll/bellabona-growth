// Released only in an explicitly attended session. No transcripts in storage or URLs.
import {confirmWithdrawal} from './withdrawal.js'
const $=id=>document.getElementById(id)
const status=$('attemptStatus'),list=$('attemptList')
let receiptIndex, busy=false
function element(parent,tag,text){
  const child=document.createElement(tag)
  child.textContent=text
  parent.append(child)
  return child
}
async function request(action,body){
  const response=await fetch('/api/v1/voice/'+action,{method:'POST',headers:{
    'Content-Type':'application/json','X-CSRF-Token':document.querySelector('[name=csrf]').content},
    body:JSON.stringify(body),cache:'no-store',signal:AbortSignal.timeout(35000)})
  if(!response.ok)throw Error((await response.json()).error.message)
  return response.json()
}
function draw(){
  list.replaceChildren()
  const latest=receiptIndex.items.find(r=>r.can_read&&!r.case)
  $('resumeLatest').hidden=!receiptIndex.local||!latest
  $('resumeLatest').onclick=()=>load('resume',latest)
  const filter=$('attemptFilter').value
  const rows=receiptIndex.items.filter(r=>filter==='All attempts'||[r.state,r.commercial,r.decision,r.appointment].includes(filter)||
    (filter==='Verification required'&&r.needs_check))
  status.textContent=rows.length?rows.length+' of '+receiptIndex.items.length+' attempts':
    receiptIndex.items.length?'No attempts match this filter.':'No interactive attempts in this workspace.'
  for(const r of rows){
    const row=element(list,'article','')
    const stamp=new Date(r.created).toLocaleString('en-GB',{timeZone:'Europe/Berlin'})
    element(row,'small',stamp+' Berlin · '+(r.duration!=null?(r.duration/1000).toFixed(1)+' s':'Duration pending')+
      (r.cost?' · $'+r.cost:r.reserved!=null?' · Ledger '+r.reserved+'¢ rounded':' · Settlement pending'))
    element(row,'h3',[r.company,r.persona,r.state].filter(Boolean).join(' · '))
    if(r.state==='Expired or deleted'){
      element(row,'p','Consent withdrawn or evidence inaccessible. Financial receipt only. No playback or recovery.')
      continue
    }
    element(row,'p',[r.decision,r.commercial,r.appointment,r.needs_check?'Verification required':''].filter(Boolean).join(' · '))
    element(row,'p',[r.end?.replaceAll('_',' '),typeof r.successful==='boolean'?'Provider outcome '+(r.successful?'successful':'unsuccessful'):'',
      r.transcript?'Transcript available':'Transcript unavailable',r.audio?'Recording cached':'Recording unavailable locally'].filter(Boolean).join(' · '))
    if(!receiptIndex.local)element(row,'p','For private recovery close this window and restart with -History.')
    function action(label,op){
      const button=element(row,'button',label)
      button.className='secondary'
      button.onclick=()=>load(op,r)
    }
    if(receiptIndex.local&&r.can_read)action(r.case?'Open recording & transcript':'Resume review','resume')
    if(receiptIndex.local&&r.can_retry)action('Retry local analysis','retry')
    if(r.can_fetch&&receiptIndex.fetch)action('Check provider result','results')
    else if(r.can_fetch&&receiptIndex.local)element(row,'small','To retrieve missing evidence use -History and authorize RESULTS.')
    if(r.case){
      const a=element(row,'a','Reviewed decision')
      a.href='#'+r.case
      a.onclick=event=>{event.preventDefault();openCase(r.case)}
    }
    const tech=element(row,'details','')
    element(tech,'summary','Private technical details')
    element(tech,'small','Attempt '+r.review+' · Provider '+(r.call||'ID pending'))
    if(receiptIndex.local&&r.company){
      const withdraw=element(tech,'button','Withdraw consent…')
      withdraw.className='withdrawLink'
      withdraw.onclick=async()=>{
        if(!busy&&await confirmWithdrawal(false,'the attempt on '+stamp+' Berlin'))await load('withdraw-attempt',r)
      }
    }
  }
}
function openCase(id){
  location.hash=id
  location.reload()
}
async function load(op,r){
  if(busy)return
  if(op==='results'&&!confirm('Retrieve this existing receipt from Retell, including consented transcript and recording if available? No new call.'))return
  busy=true
  $('refreshAttempts').disabled=$('attemptFilter').disabled=list.inert=true
  status.textContent=op==='results'?'Checking the original receipt…':'Checking private evidence…'
  try{
    if(op){
      await request(op,op==='withdraw-attempt'?{review:r.review,confirmation:'withdraw-and-delete'}:{review:r.review})
      if(op==='withdraw-attempt'){location.replace('/crm?view=voice&talk=1');return}
      if(op==='resume'){location.assign('/voice?talk=1');return}
    }
    receiptIndex=await request('attempts',{})
    draw()
    if(op)status.textContent+=' · Check completed'
  }catch(error){
    status.textContent=error.message+' Refresh to check the original receipt.'
    list.replaceChildren()
    $('resumeLatest').hidden=true
    receiptIndex=null
  }finally{
    busy=false
    $('refreshAttempts').disabled=$('attemptFilter').disabled=list.inert=false
  }
}
$('attemptFilter').onchange=()=>{if(receiptIndex)draw()}
$('refreshAttempts').onclick=()=>load()
load()

