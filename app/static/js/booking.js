import './rail.js'
import {paintCity} from './city.js'

const $ = id => document.getElementById(id)
const root = $('s7')
const practice = root.dataset.mode === 'practice'
const crm = Boolean($('lookup'))
const panel = $('caseView')
const updates = 'BroadcastChannel' in window ? new BroadcastChannel('growth-voice-refresh') : null
const last = 'bb.booking.last'
const when = (value,opts={dateStyle:'medium',timeStyle:'short'}) =>
  new Intl.DateTimeFormat('en-GB',{...opts,timeZone:'Europe/Berlin'}).format(new Date(value))
const node = (el,tag,text='',cls='') => {
  const part = document.createElement(tag)
  part.textContent = text
  if (cls) part.className = cls
  el.append(part)
  return part
}
function button(el,label,action,cls='secondary') {
  const b = node(el,'button',label,cls)
  b.type = 'button'
  b.onclick = action
  return b
}
function link(el,label,target) {
  node(el,'a',label,'s7link').href = target
}
function notice(message='') {
  $('notice').textContent = message
}
function failure(err) {
  notice(err.message)
}
async function post(path,body={}) {
  const res = await fetch('/api/v1/booking/'+path,{method:'POST',cache:'no-store',redirect:'error',
    headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('[name=csrf]').content},
    body:JSON.stringify(body),signal:AbortSignal.timeout(12000)})
  if (path==='recording' && res.ok) return res.blob()
  const data = await res.json()
  if (!res.ok) throw Object.assign(new Error(data.error?.message || 'Check the review and retry.'),{status:res.status})
  return data
}

let slots=[], day, selected, current, generation=0, saving=false, audioURL
function releaseAudio() {
  if (audioURL) URL.revokeObjectURL(audioURL)
  audioURL=null
}
window.addEventListener('pagehide',releaseAudio)
function choose() {
  const type=$('example').value
  const needed = ['Tasting','Demo'].includes(type)
  $('calendar').hidden = !needed
  $('selection').textContent = needed ? selected ?
    type+' · '+when(selected)+' Berlin' : 'Choose an available time.' : 'Review only · No appointment'
  if (practice) $('generate').disabled = needed && !selected
}
function drawTimes() {
  $('times').replaceChildren()
  $('timesTitle').textContent = day ? when(day,{weekday:'long',day:'numeric',month:'long',year:'numeric'}) : 'No available dates'
  for (const cell of slots.filter(s=>s.date===day)) {
    const b = button($('times'),cell.time,()=>{
      selected=cell.slot
      for (const other of $('times').children) other.setAttribute('aria-pressed',String(other===b))
      choose()
    })
    b.disabled=!cell.free
    b.setAttribute('aria-pressed',String(selected===cell.slot))
    b.setAttribute('aria-label',cell.time+(cell.free?'':' unavailable'))
  }
  choose()
}
function drawDates() {
  $('dates').replaceChildren()
  for (const date of new Set(slots.map(s=>s.date))) {
    const b = button($('dates'),'',()=>{
      if (day!==date) selected=null
      day=date
      for (const other of $('dates').children) other.setAttribute('aria-pressed',String(other===b))
      drawTimes()
    })
    b.disabled=!slots.some(s=>s.date===date && s.free)
    b.setAttribute('aria-pressed',String(day===date))
    node(b,'span',when(date,{weekday:'short'}))
    node(b,'strong',when(date,{day:'numeric',month:'short'}))
  }
  drawTimes()
}
async function availability() {
  $('reloadSlots').disabled=true
  try {
    slots=await post('availability')
    if (!slots.some(s=>s.free && s.slot===selected)) selected=null
    if (!slots.some(s=>s.free && s.date===day)) day=slots.find(s=>s.free)?.date
    drawDates()
    notice(day?'':'No free times in this window. Refresh later.')
  } catch(err) {
    selected=null
    slots=[]
    drawDates()
    failure(err)
  } finally { $('reloadSlots').disabled=false }
}

function evidence(el,r) {
  const e=r.evidence, x=r.extra, c=r.commercial
  const metric=node(el,'div','','workforce')
  for (const [label,name] of [['Employees','employees'],['Regularly on site','attendance']]) {
    const field=node(metric,'div')
    node(field,'strong',r.changes?.[name] ?? e[name] ?? 'Unknown')
    node(field,'span',label+(r.changes?.[name]!=null?' · corrected':''))
  }
  const meals=[e.canteen?'Canteen'+(e.closing?' closes at '+e.closing:''):null,e.home?'Packed lunches':null,
    e.restaurants?'Restaurants':null,e.cook?'Home cooking':null].filter(Boolean)
  const coverage=x.covered && e.gap?'Conflicting reports · Check turns':x.covered?'All shifts covered':e.gap?'Coverage gap reported':e.later?'Late shifts mentioned':'Unknown'
  const facts=node(el,'dl','','facts7')
  function fact(name,value) {
    const row=node(facts,'div')
    node(row,'dt',name)
    node(row,'dd',value||'Unknown')
  }
  fact('Lunch today',meals.join(' · '))
  fact('Coverage',coverage+(e.infrequent?' · Infrequent late shifts':''))
  fact('Employer share',x.contribution || (e.contribution?'Discussed · Amount unknown':null))
  fact('Budget',x.budget)
  fact('Authority',x.authority)
  fact('Interest',r.stopped?'Declined':e.tasting?'Tasting discussed':e.demo?'Demo discussed':e.interest?'Interest expressed':null)
  node(el,'h3','Commercial hypothesis')
  node(el,'p',c.opportunity)
  node(el,'h3','Objections & responses')
  if (!r.objections.length) node(el,'p','No verified objection.')
  for (const o of r.objections) {
    node(el,'strong',o.title+' · Turn '+o.turn,'issue')
    node(el,'p',o.answer ? 'Emma, turn '+o.response+' · '+o.answer : 'Response unknown')
  }
  const missing=c.missing.filter(s=>!(s==='Total employees' && r.changes?.employees) &&
    !(s==='Office attendance' && r.changes?.attendance!=null))
  if (missing.length) {
    node(el,'h3','Still unknown')
    node(el,'p',missing.join(' · '))
  }
  if (c.question && !r.stopped) {
    node(el,'h3','Suggested discovery question')
    node(el,'p',c.question)
  }
  const details=node(el,'details')
  node(details,'summary','Evidence & corrections')
  for (const t of e.corrections) node(details,'p',t)
  for (const [key,value] of Object.entries(r.changes||{})) node(details,'p','Human review · '+key+' changed from '+(e[key]??'unknown')+' to '+value)
  for (const [name,n] of Object.entries({...r.references,employees:e.employee_turn,attendance:e.attendance_turn,
    location:e.location_turn,canteen:e.canteen,coverage:e.gap,interest:e.interest,acceptance:e.accepted})) {
    if (n) node(details,'p',name+' · Turn '+n)
  }
  r.turns.forEach((t,i)=>node(details,'p',(i+1)+' · '+(t.role==='user'?'Buyer':'Emma')+' · '+t.content))
  node(details,'p',r.recording?'Private recording · Open the authorized Voice Studio review for playback.':'No recording attached.')
  if (r.playable && crm) {
    const play=button(details,'Load private recording',async()=>{
      play.disabled=true
      try {
        const blob=await post('recording',{id:r.id})
        if (current!==r || !details.isConnected) return
        releaseAudio()
        const audio=node(details,'audio')
        audio.controls=true
        audioURL=URL.createObjectURL(blob)
        audio.src=audioURL
        play.remove()
      } catch(err) { play.disabled=false;failure(err) }
    })
  }
  if (r.duration_ms!=null) node(details,'p','Duration '+Math.ceil(r.duration_ms/1000)+' seconds')
  if (r.cost_cents!=null) node(details,'p','Recorded cost $'+(r.cost_cents/100).toFixed(4))
  const history=node(el,'div','','history7')
  node(history,'h3','Activity history')
  for (const h of r.history) {
    const row=node(history,'div')
    node(row,'span',h.event)
    node(row,'small',when(h.created))
  }
}

function outcome(el,r) {
  const block=node(el,'div','',r.saved?'result7 saved':'result7')
  node(block,'strong',r.status,'badge7')
  if (r.booking) {
    node(block,'h3',r.kind+' · 30 minutes')
    node(block,'p',when(r.starts,{weekday:'long',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'})+' Berlin time')
    node(block,'small','Test booking '+r.booking.slice(0,8)+' · No invitation')
  } else if (r.saved) node(block,'p','No appointment booked')
  else if (r.proof) {
    node(block,'h3',r.proof.kind+' · 30 minutes')
    node(block,'p',r.proof.label)
    node(block,'small','Readback, turn '+r.proof.readback+' · Agreement, turn '+r.proof.agreement)
    const proof=node(block,'div','','exchange7')
    node(proof,'p','Emma · '+r.proof.readback_text)
    node(proof,'p','Buyer · '+r.proof.agreement_text)
    if (r.blocked || !r.valid) node(block,'p',r.blocked || 'Offer expired. A fresh agreement is required.')
  } else node(block,'p',r.stopped?'Closed · No further contact':'No complete, confirmed appointment. Save the review without booking.')
  node(block,'h3',r.saved?'Internal next step':'Recommended next step')
  node(block,'p',(r.saved?r.action:r.commercial.action) || 'Closed · No follow-up task')
  if (r.saved) {
    node(block,'small','Human reviewed · CRM updated'+(r.action?' · Task created':''))
    if (!crm) link(block,'Open CRM record','/crm?view=voice#'+r.id)
  }
}

function review(r,focus=true) {
  releaseAudio()
  current=r
  panel.replaceChildren()
  notice()
  if (!crm) {
    $('planner').hidden=true
    sessionStorage.setItem(last,JSON.stringify({id:r.id,key:r.key}))
  }
  panel.setAttribute('aria-label','Commercial review for '+r.company)
  const head=node(panel,'div','','heading')
  const intro=node(head,'div')
  node(intro,'h2',r.company)
  node(intro,'p',r.persona+' · '+(r.evidence.location||'Location unknown')+' · '+(r.origin==='live'?'Recorded simulation':'Synthetic conversation'))
  node(head,'span',r.saved?'Reviewed':'Human review required','badge7')
  node(panel,'p',r.summary || r.commercial.summary,'summary7')
  const columns=node(panel,'div','','review7')
  const info=node(columns,'div')
  const side=node(columns,'div','','decision7')
  outcome(side,r)
  evidence(info,r)
  if (!crm) {
    if (!r.saved) approval(side,r)
    if (practice) button(side,'New role-play',reset)
    if (practice) button(side,'Withdraw simulation',async()=>{
      if (saving || !confirm('Remove this simulation, release its test slot and remove its CRM task?')) return
      try {
        await post('withdraw',{id:r.id})
        updates?.postMessage('remove')
        reset()
      } catch(err) { failure(err) }
    },'text7')
    if (!practice && r.saved) {
      $('callStatus').textContent=r.booking?'Simulated appointment booked. CRM updated.':'Review saved to CRM. No booking.'
      $('assessment').textContent='Human reviewed'
      $('source').textContent='Original evidence · Before CRM review'
    }
  }
  if (focus) {
    panel.focus({preventScroll:true})
    panel.scrollIntoView({block:'start'})
  }
}

function approval(side,r) {
  const box=node(side,'details')
  node(box,'summary','Correct workplace figures')
  const fields={}
  for (const [label,name] of [['Employees','employees'],['Regularly on site','attendance']]) {
    const input=node(node(box,'label',label),'input')
    input.type='number'
    input.placeholder=r.evidence[name]??'Unknown'
    input.min=name==='employees'?1:0
    input.max=999999
    fields[name]=input
  }
  const check=node(side,'label','','agree7')
  const tick=node(check,'input')
  tick.type='checkbox'
  node(check,'span',r.proof?'I checked the latest facts, full readback and agreement.':'I checked the conversation and next step.')
  const controls=[]
  const recovery=node(side,'div','','recovery7')
  recovery.setAttribute('role','status')
  let pending=false
  function freeze(value) {
    pending=value
    tick.disabled=value
    for(const field of Object.values(fields)) field.disabled=value
    for(const b of side.querySelectorAll('button:not(.text7)')) b.disabled=value
    toggle()
  }
  async function resolve() {
    try {
      const result=await post('status',{id:r.id,key:r.key})
      if (current!==r) return
      if (result.saved) {
        review(result)
        updates?.postMessage('refresh')
      } else {
        recovery.replaceChildren()
        node(recovery,'p','No committed decision found. Review the same request before retrying.')
        tick.checked=false
        freeze(false)
      }
    } catch {
      recovery.replaceChildren()
      node(recovery,'p','Save unverified. Check the original request when storage is available.')
      freeze(true)
      button(recovery,'Check original result',resolve).focus()
    }
  }
  function toggle() {
    for(const b of controls) b.disabled=!tick.checked || saving || pending
  }
  tick.onchange=toggle
  for (const input of Object.values(fields)) input.oninput=()=>{tick.checked=false;toggle()}
  async function send(book) {
    if (saving || pending || !tick.checked || current!==r) return
    const corrections={}
    for (const [name,field] of Object.entries(fields)) {
      if (!field.checkValidity()) { box.open=true;field.reportValidity();return }
      if (field.value!=='') corrections[name]=Number(field.value)
    }
    const body={id:r.id,key:r.key,revision:r.revision,approved:true,book,corrections}
    if (book) Object.assign(body,{slot:r.proof.slot,kind:r.proof.kind})
    saving=true
    freeze(true)
    recovery.replaceChildren()
    node(recovery,'p','Verifying your decision…')
    try {
      const result=await post('confirm',body)
      if (!result.saved) throw new Error()
      if (current===r) review(result)
      updates?.postMessage('refresh')
    } catch(err) {
      if (current!==r) return
      recovery.replaceChildren()
      if (err.status && err.status<500) {
        node(recovery,'p',err.message)
        tick.checked=false
      } else await resolve()
    } finally {
      saving=false
      if (!recovery.querySelector('button')) freeze(false)
    }
  }
  const available=r.proof && r.valid && !r.blocked
  if (available) controls.push(button(side,'Book simulated '+r.proof.kind.toLowerCase(),()=>send(true),''))
  controls.push(button(side,r.stopped?'Close in CRM':'Save without booking',()=>send(false),available?'secondary':''))
  toggle()
}

function reset() {
  if (saving) return
  generation++
  current=null
  panel.replaceChildren()
  sessionStorage.removeItem(last)
  $('planner').hidden=false
  selected=null
  availability()
  $('planner').scrollIntoView()
}

async function start() {
  const seq=++generation
  $('generate').disabled=true
  try {
    const r=await post('practice',{example:$('example').value,persona:$('role').value,slot:selected,attempt:crypto.randomUUID()})
    if (seq===generation) review(r)
  } catch(err) {
    await availability()
    failure(err)
  } finally { choose() }
}

function setup() {
  if (practice) paintCity('Nuremberg')
  $('reloadSlots').onclick=availability
  $('example').onchange=choose
  if (practice) $('generate').onclick=start
  const seq=++generation
  const saved=sessionStorage.getItem(last)
  if (saved && practice) {
    post('status',JSON.parse(saved)).then(r=>{if(seq===generation) review(r,false)}).catch(()=>{
      notice('Previous review unavailable. Open the CRM to check saved results.')
      button($('notice'),'Start again',reset)
    })
  } else availability()
  let active
  window.addEventListener('booking-review',async event=>{
    if (active===event.detail) return
    active=event.detail
    const seq=++generation
    try {
      const result=await post('prepare',{review:active})
      if (seq===generation) review(result,false)
    } catch(err) {
      active=null
      failure(err)
      button($('notice'),'Retry review',()=>window.dispatchEvent(new CustomEvent('booking-review',{detail:event.detail})))
    }
  })
  window.addEventListener('booking-discard',()=>{active=null;reset()})
  window.addEventListener('booking-removed',()=>updates?.postMessage('remove'))
}

function inbox() {
  let page=0,dirty=false,request=0,arrivalTimer
  let filters={term:'',status:'',upcoming:false}
  const results=$('results')
  const toggle=$('upcoming')
  for(const name of ['Conversation completed','Further discovery required','Interested','Pricing concern',
    'Appointment interest','Awaiting appointment confirmation','Simulated tasting booked',
    'Simulated demo booked','Declined','Verification required']) node($('stage'),'option',name)

  function entry(r) {
    const b=button(results,'',()=>open(r.id),'entry7')
    b.dataset.id=r.id
    b.setAttribute('aria-controls','caseView')
    b.setAttribute('aria-pressed',String(current?.id===r.id))
    b.append($('chosen').content.cloneNode(true))
    if (r.starts) {
      const time=node(b,'time','','appointment7')
      time.dateTime=r.starts
      node(time,'strong',when(r.starts,{hour:'2-digit',minute:'2-digit'}))
      const date=node(time,'span',when(r.starts,{weekday:'short',day:'numeric',month:'short',year:'numeric'}))
      node(date,'small',r.kind+' · Berlin time')
    }
    node(b,'strong',r.company,'company7')
    node(b,'span',r.persona)
    node(b,'span',r.status,'listState')
    node(b,'time','Created '+when(r.created)+' Berlin','created7').dateTime=r.created
    return b
  }

  function clearRecord() {
    releaseAudio()
    current=null
    panel.replaceChildren()
    panel.removeAttribute('aria-label')
    for (const b of results.querySelectorAll('[aria-pressed=true]')) b.setAttribute('aria-pressed','false')
    history.replaceState(null,'',location.pathname+location.search)
  }

  function announce() {
    clearTimeout(arrivalTimer)
    $('arrivals').textContent='New conversation added'
    arrivalTimer=setTimeout(()=>{ $('arrivals').textContent='' },8000)
  }

  async function open(id,focus=true,index=++request) {
    try {
      const r=await post('status',{id})
      if (index!==request) return
      if (!r.saved) return clearRecord()
      // A linked or selected record can move beyond page one after another save.
      if (![...results.querySelectorAll('[data-id]')].some(b=>b.dataset.id===id)) {
        const pinned=entry(r)
        pinned.dataset.pinned='true'
        results.prepend(pinned)
      }
      for(const b of results.querySelectorAll('[data-id]')) {
        b.setAttribute('aria-pressed',String(b.dataset.id===id))
        if (b.dataset.pinned && b.dataset.id!==id) b.remove()
      }
      if (current?.id!==id || current.playable!==r.playable) review(r,focus && window.innerWidth<900)
      history.replaceState(null,'','#'+r.id)
    } catch(err) {
      if (index===request) {
        clearRecord()
        if (err.status===401 || err.status===403) results.replaceChildren()
        failure(err)
      }
    }
  }

  async function load(preferred='',refresh=false,previous=current?.id) {
    const index=++request
    const before=new Set([...results.querySelectorAll('[data-id]')].map(b=>b.dataset.id))
    if (!refresh) {
      $('arrivals').textContent=''
      notice('Checking the local CRM…')
    }
    try {
      const list=await post('search',{page,...filters})
      if(index!==request) return
      const focused=document.activeElement?.dataset.id
      const scroll=results.scrollTop
      results.replaceChildren()
      notice()
      if (list.limited) node(results,'p',filters.upcoming?'Searching the next 500 appointments.':'Searching the latest 500 records.')
      for(const r of list.items) entry(r)
      if (!list.items.length) {
        node(results,'p',filters.upcoming?'No upcoming appointments match.':'No matching reviews.')
        link(results,'Open Voice Studio','/voice')
      }
      const paging=node(results,'div','','heading')
      if (page) button(paging,'Previous',()=>{page--;load()})
      if (list.more) button(paging,'Next',()=>{page++;load()})
      if (refresh && list.items.some(r=>!before.has(r.id))) announce()
      const match=list.items.some(r=>r.id===preferred)
      const keep=preferred && (match || !refresh || list.more || page>0)
      const selected=keep?preferred:list.items.find(r=>r.id===previous)?.id || list.items[0]?.id
      if (selected) await open(selected,false,index)
      else clearRecord()
      if (index!==request) return
      if (refresh) results.scrollTop=scroll
      const active=results.querySelector('[aria-pressed=true]')
      const keyboard=[...results.querySelectorAll('[data-id]')].find(b=>b.dataset.id===focused)
      if (keyboard) keyboard.focus({preventScroll:true})
      if (active && results.scrollHeight>results.clientHeight) {
        const offset=active.getBoundingClientRect().top-results.getBoundingClientRect().top
        if (offset<0 || offset+active.offsetHeight>results.clientHeight) results.scrollTop+=offset
      }
    } catch(err) {
      if(index!==request) return
      if (err.status===401 || err.status===403) {
        clearRecord()
        results.replaceChildren()
      }
      failure(err)
    }
  }
  $('sync').onclick=()=>load(current?.id,true)
  function applyFilters() {
    page=0
    filters={term:$('term').value,status:$('stage').value,upcoming:toggle.getAttribute('aria-pressed')==='true'}
    load()
  }
  $('lookup').onsubmit=e=>{e.preventDefault();applyFilters()}
  toggle.onclick=()=>{
    toggle.setAttribute('aria-pressed',String(!filters.upcoming))
    applyFilters()
  }
  const refresh=()=>{
    dirty=document.hidden
    if(!dirty) load(current?.id,true)
  }
  if (updates) updates.onmessage=event=>{
    if(event.data==='remove') {
      const selected=current?.id
      clearRecord()
      results.replaceChildren()
      load('',false,selected)
      return
    }
    refresh()
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden && (dirty||!updates)) refresh()})
  const id=location.hash.slice(1)
  load(/^[a-f0-9-]{36}$/.test(id)?id:'')
}
if (crm) inbox()
else setup()
