import './rail.js'
import {paintCity} from './city.js'

const $ = id => document.getElementById(id)
const root = $('s7')
const practice = root.dataset.mode === 'practice'
const crm = Boolean($('lookup'))
const panel = $('caseView')
const updates = 'BroadcastChannel' in window ? new BroadcastChannel('growth-voice-refresh') : null
import {keep,restore} from './state.js'
const attended=new URLSearchParams(location.search).get('talk')==='1'
const last = attended?'bb.attended.last':'bb.booking.last'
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
  const res = await fetch((attended?'/attended':'')+'/api/v1/booking/'+path,{method:'POST',cache:'no-store',redirect:'error',
    headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('[name=csrf]').content},
    body:JSON.stringify(body),signal:AbortSignal.timeout(12000)})
  if ((path==='recording'||path==='amend/audio') && res.ok) return res.blob()
  const data = await res.json()
  if (!res.ok) throw Object.assign(new Error(data.error?.message || 'Check the review and retry.'),{status:res.status})
  return data
}

let slots=[], day, selected, current, generation=0, saving=false, audioURL
function releaseAudio() {
  panel.querySelector('dialog[open]')?.close()
  if (audioURL) URL.revokeObjectURL(audioURL)
  audioURL=null
}
window.addEventListener('pagehide',releaseAudio)
function selection(type) {
  const box=$('selection')
  box.replaceChildren()
  if(selected) {
    node(box,'strong',type+' · '+when(selected,{hour:'2-digit',minute:'2-digit'}))
    node(box,'span',when(selected,{weekday:'long',day:'numeric',month:'long',year:'numeric'}))
    node(box,'small','Proposed · Not held · Europe/Berlin')
    node(box,'small','Available at last check')
  } else {
    node(box,'strong',type+' · Choose a slot')
    node(box,'small','Europe/Berlin · 30 minutes · No reservation')
  }
  $('chooseSlot').querySelector('summary').textContent=selected?'Change time or type':'Choose a time'
}

function captions(turns=[]) {
  // Informational only. Partial ASR is never sent to the booking API.
  const agent=turns.findLastIndex(t=>t.role==='agent' && /tasting|demo|berlin|\byear\b|\b20\d\d\b/i.test(t.content))
  const a=turns[agent]?.content.toLowerCase()||''
  const reply=turns[agent+1]
  const fields={
    'Type':/\b(tasting|demo|demonstration)\b/.test(a),
    'Date':/\b(january|february|march|april|may|june|july|august|september|october|november|december)\b/.test(a) &&
      /\b(\d{1,2}(st|nd|rd|th)?|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|[a-z]+teenth|twentieth|thirtieth)\b/.test(a),
    'Year':/\b(20\d\d|twenty twenty|two thousand)\b/.test(a),
    'Time':/\d:\d\d|\b(am|pm|o.clock|morning|afternoon|evening|noon)\b/.test(a),
    'Berlin time':/berlin (local )?time/.test(a)
  }
  fields['Readback']=Object.values(fields).every(Boolean)
  fields['Assent']=fields.Readback && reply?.role==='user' && /^(yes|yeah|exactly|i confirm|that's correct|that works for me)([.,! ]+(i confirm|exactly|let's do that))?[.! ]*$/i.test(reply.content.trim()) &&
    !turns.slice(agent+2).some(t=>t.role==='user')
  const missing=Object.keys(fields).filter(key=>!fields[key])
  $('cues').querySelector('summary').textContent=agent<0?'Readback checklist':
    missing.length?'Provisional · Check '+missing.slice(0,2).join(' & '):'Provisional · Verify after call'
  const box=$('signals')
  box.replaceChildren()
  for(const [label,seen] of Object.entries(fields)) {
    const line=node(box,'span',(seen?'✓ ':'○ ')+label,seen?'heard':'')
    line.title=seen?'Heard in provisional captions':'Check verbally'
  }
}

const labels={late_shift:'Late shift',current:'Current meals',expected:'Expected meals',frequency:'Attendance pattern',arrangement:'Lunch arrangement',provider:'External provider',
  satisfaction:'Satisfaction',pain:'Pain point',cuisine:'Cuisine',meal:'Meal preference',price:'Price concern',
  contribution:'Employer share',employee_share:'Employee share',budget:'Budget',interest:'Interest',
  objection:'Objection classification',next:'Next action'}

function choose() {
  const type=$('example').value
  const needed = ['Tasting','Demo','Recovery'].includes(type)
  $('calendar').hidden = !needed
  if (!practice) return selection(type)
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
      if (!practice) {
        $('chooseSlot').open=false
        $('chooseSlot').querySelector('summary').focus({preventScroll:true})
      }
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
  if($('reloadSlots').disabled)return
  const label=$('reloadSlots')
  label.textContent='Refreshing…'
  const stamp=$('slotStatus')||node(label.parentNode,'small')
  stamp.id='slotStatus'
  stamp.setAttribute('role','status')
  stamp.textContent='Checking test calendar…'
  $('reloadSlots').disabled=true
  try {
    slots=await post('availability')
    if (!slots.some(s=>s.free && s.slot===selected)) selected=null
    if (!slots.some(s=>s.free && s.date===day)) day=slots.find(s=>s.free)?.date
    drawDates()
    label.textContent='Refresh'
    stamp.textContent=day?'Updated '+when(Date.now(),{timeStyle:'medium'})+' · Berlin':'No free times. Refresh later.'
    notice(day?'':'No free times in this window. Refresh later.')
  } catch(err) {
    selected=null
    slots=[]
    label.textContent='Retry'
    stamp.textContent='Calendar unavailable. Retry to check availability.'
    drawDates()
    failure(err)
  } finally { $('reloadSlots').disabled=false }
}

function evidence(el,r) {
  const e=r.evidence, x=r.extra, c=r.commercial
  const edits=r.changes?.details||{}, original=r.facts||{}
  const get=(k,fallback='')=>edits[k]?.value||(original[k]?.approx?'≈ '+original[k].value:original[k]?.value)||fallback
  const metric=node(el,'div','','workforce')
  for (const [label,name] of [['Employees','employees'],['Regularly on site','attendance']]) {
    const field=node(metric,'div')
    node(field,'strong',r.changes?.[name] ?? (e[name]!=null?(original[name]?.approx?'≈ ':'')+e[name]:'Unknown'))
    node(field,'span',label+(name==='attendance'&&original.shift_scope?' across shifts':'')+(r.changes?.[name]!=null?' · corrected':''))
  }
  const meals=[e.canteen?'Canteen'+(e.closing?' closes at '+e.closing:''):null,e.home?(original.dinner?'Food from home':'Packed lunches'):null,
    e.restaurants?'Restaurants':null,e.cook?'Home cooking':null].filter(Boolean)
  const coverage=x.covered && e.gap?'Conflicting reports · Check turns':x.covered?'All shifts covered':e.gap?'Coverage gap reported':e.later?'Late shifts mentioned':'Unknown'
  const facts=node(el,'dl','','facts7')
  function fact(name,value) {
    const row=node(facts,'div')
    node(row,'dt',name)
    node(row,'dd',value||'Unknown')
  }
  if (get('provider')) meals.push(get('provider')===true?'External provider':get('provider'))
  fact(original.dinner?'Current meals':'Lunch today',get('arrangement',meals.join(' · ')))
  for(const [k,label] of Object.entries({late_shift:'Late shift',frequency:'Attendance pattern',current:'Using service now',expected:'Expected meals',
    satisfaction:'Satisfaction',pain:'Pain point',cuisine:'Cuisine',meal:'Meal preference',price:'Price concern',
    employee_share:'Employee share',objection:'Reviewed objection'})) if(get(k)) fact(label,get(k))
  if (get('switching')) fact('Buying motivation','Considering a change')
  if (get('menu')) fact('Request','Menu information')
  fact('Coverage',coverage+(e.infrequent?' · Infrequent late shifts':''))
  fact('Employer share',edits.contribution?.value || x.contribution || (e.contribution?'Discussed · Amount unknown':null))
  fact('Budget',edits.budget?.value||x.budget)
  fact('Authority',get('authority',x.authority))
  fact('Interest',r.stopped?'Declined':get('interest',e.tasting?'Tasting discussed':e.demo?'Demo discussed':e.interest?'Interest expressed':null))
  node(el,'h3','Commercial hypothesis')
  node(el,'p',c.opportunity)
  node(el,'h3','Objections & responses')
  if (!r.objections.length && !edits.objection) node(el,'p','No verified objection.')
  for (const o of r.objections) {
    node(el,'strong',o.title+' · Turn '+o.turn,'issue')
    if(o.refs) node(el,'small',[
      o.acknowledged && 'Acknowledged · '+o.acknowledged, o.explored && 'Explored · '+o.explored,
      o.solution && 'Solution · '+o.solution, o.resolved?'Resolved · '+o.resolved:'Resolution unknown'
    ].filter(Boolean).join('   /   '))
    node(el,'p',o.answer ? 'Emma, turn '+o.response+' · '+o.answer : 'Response unknown')
  }
  const resolved={'Employer contribution':'contribution','Contribution amount':'contribution','Budget amount':'budget','Meal arrangements':'arrangement','Expressed interest':'interest'}
  const missing=c.missing.filter(s=>!(r.stopped&&s==='Expressed interest') && !edits[resolved[s]] && !(s==='Total employees' && r.changes?.employees) &&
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
  for (const [k,v] of Object.entries(original)) node(details,'p',(labels[k]||k)+' · '+v.value+' · Turn '+v.turns.join(', '))
  for (const [k,v] of Object.entries(edits)) node(details,'p','Human review · '+labels[k]+' → '+v.value+' · Buyer turn '+v.turn+' · '+when(r.reviewed))
  for (const [k,value] of Object.entries(r.changes||{})) if(['employees','attendance'].includes(k)) {
    const source=r.changes.sources?.[k]
    node(details,'p','Human review · '+k+' changed from '+(e[k]??'unknown')+' to '+value+
      (source?' · Buyer turn '+source:'')+' · '+when(r.reviewed))
  }
  for (const [name,n] of Object.entries({...r.references,employees:e.employee_turn,attendance:e.attendance_turn,
    location:e.location_turn,canteen:e.canteen,coverage:e.gap,interest:e.interest,assent:e.accepted})) {
    if (n) node(details,'p',name+' · Turn '+n)
  }
  r.turns.forEach((t,i)=>node(details,'p',(i+1)+' · '+(t.role==='user'?'Buyer':'Emma')+' · '+t.content))
  node(details,'p',r.recording?'Private recording · Open the authorized Voice Studio review for playback.':'No recording attached.')
  if (r.playable && crm && (attended||!document.getElementById('rail')?.dataset.tab)) {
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
  if (r.validation && !r.saved && (!practice||r.evidence.demo||r.evidence.tasting||r.evidence.date)) {
    if(attended)node(block,'h3','Final readback and agreement')
    const list=node(block,'dl','','facts7 gates')
    for (const [label,v] of Object.entries(r.validation.checks)) {
      const row=node(list,'div')
      node(row,'dt',label)
      node(row,'dd',v||'Missing or unclear',v?'':'needs')
    }
    for (const issue of r.validation.issues) node(block,'p',issue)
  }
  node(block,'h3',r.saved?'Internal next step':'Recommended next step')
  node(block,'p',(r.saved?r.action:r.commercial.action) || 'Closed · No follow-up task')
  if (r.saved) {
    node(block,'small','Human reviewed · CRM updated'+(r.action?' · Task created':''))
    if (!crm) link(block,'Open CRM record','/crm?view=voice'+(attended?'&talk=1':'')+'#'+r.id)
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
  if (practice && !crm && r.origin==='synthetic' && r.turns.length) {
    const transcript=node(panel,'dialog','','script9')
    transcript.setAttribute('aria-label','Synthetic conversation with Emma')
    const bar=node(transcript,'div','','heading')
    const title=node(bar,'div')
    node(title,'h2','Emma & '+r.persona)
    node(title,'p','Synthetic conversation · '+r.turns.length+' turns · No live audio')
    button(bar,'Close',()=>transcript.close())
    const turns=node(transcript,'ol')
    for (const [i,t] of r.turns.entries()) {
      const buyer=t.role==='user'
      const row=node(turns,'li','',buyer?'buyer':'emma')
      node(row,'strong',(buyer?'Buyer':'Emma')+' · '+(i+1))
      node(row,'span',t.content)
    }
    button(intro,'View conversation',()=>{
      transcript.showModal()
      transcript.scrollTop=0
    },'secondary scriptOpen9')
  }
  node(head,'span',r.saved?'Reviewed':'Human review required','badge7')
  node(panel,'p',r.summary || r.commercial.summary,'summary7')
  const columns=node(panel,'div','','review7')
  const info=node(columns,'div')
  const side=node(columns,'div','','decision7')
  outcome(side,r)
  evidence(info,r)
  if (crm && r.saved) {
    if (r.can_amend && !r.stopped) button(side,'Review and amend',()=>amend(r),'')
    else if (!r.booking && !r.stopped && r.origin==='live') node(side,'p',r.amendments_ready?
      attended?'Open this recording in -History before reviewing amendments.':'Use the private amendment launcher and unlock this recording in Voice Studio.':'Local amendment storage is not enabled.')
    if (r.original) {
      const log=node(side,'details')
      node(log,'summary','Amendment history · '+r.amendments.length)
      node(log,'h3','Original decision · '+when(r.original.reviewed))
      node(log,'p',r.original.summary)
      node(log,'p',r.original.action)
      for (const [k,v] of Object.entries(r.original.facts)) node(log,'p',titleFor(k)+' · '+v.value+' · T'+v.turns.join(', '))
      showChanges(log,r.original.changes)
      for (const rev of r.amendments) {
        node(log,'h3','Revision '+rev.version+' · '+when(rev.reviewed))
        node(log,'p',rev.reason)
        compare(log,rev.previous,rev.proposed)
        for(const fix of rev.interpretations) node(log,'p','Turn '+fix.turn+' · '+fix.original+' → '+fix.replacement)
        node(log,'p','Supporting turns · '+rev.evidence.map(e=>'T'+e.turn+' '+stamp(e.start)).join(', '))
        node(log,'small','Reviewer '+rev.reviewer+' · Receipt '+rev.fingerprint.slice(0,12))
      }
    }
  }
  if (!crm) {
    if (!r.saved) approval(side,r)
    if (practice) button(side,'New role-play',reset)
    if (practice && !document.getElementById('rail')?.dataset.tab) button(side,'Withdraw simulation',async()=>{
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
  const fields={}, sources={}
  function citation(parent,label,key) {
    const turn=node(node(parent,'label',label),'select')
    node(turn,'option','Select turn').value=''
    for (const {turn:n,value} of r.choices[key]||[]) node(turn,'option','Turn '+n+' · '+value).value=n
    return turn
  }
  for (const [label,name] of [['Employees','employees'],['Regularly on site','attendance']]) {
    const input=node(node(box,'label',label),'input')
    input.type='number'
    input.placeholder=r.evidence[name]??'Unknown'
    input.min=name==='employees'?1:0
    input.max=999999
    fields[name]=input
    sources[name]=citation(box,label+' source',name)
    sources[name].onchange=()=>{tick.checked=false; toggle()}
  }
  const commercial=node(side,'details')
  node(commercial,'summary','Correct commercial details')
  node(commercial,'p','Choose a field and cite a buyer turn. Check the original speech. Appointment evidence stays locked.')
  const select=node(commercial,'select')
  select.setAttribute('aria-label','Commercial field')
  node(select,'option','Choose a field').value=''
  const details={}
  for (const [key,label] of Object.entries(labels)) {
    if (!r.choices[key]?.length || r.stopped && ['next','interest'].includes(key)) continue
    node(select,'option',label).value=key
  }
  select.onchange=()=>{
    const k=select.value
    if (!k || details[k]) return
    const box=node(commercial,'div','','edit7')
    const label=node(box,'label',labels[k])
    const numeric=['current','expected','late_shift'].includes(k)
    const value=node(label,numeric?'input':'select')
    if(numeric) {
      value.type='number'
      value.min=1
      value.max=999999
      value.placeholder=r.choices[k][0].value
    } else {
      node(value,'option','Choose a supported value').value=''
      for(const v of new Set(r.choices[k].map(o=>o.value))) node(value,'option',v)
    }
    const turn=citation(box,'Buyer turn',k)
    value.oninput=turn.onchange=()=>{tick.checked=false; toggle()}
    details[k]={value,turn}
    select.value=''
    tick.checked=false
    toggle()
    value.focus()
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
    for(const part of commercial.querySelectorAll('input,select')) part.disabled=value
    for(const field of [...Object.values(fields),...Object.values(sources)]) field.disabled=value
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
      if (field.value==='') continue
      if (!sources[name].value) {
        box.open=true
        notice('Choose the buyer turn supporting the corrected figure.')
        sources[name].focus()
        return
      }
      if (!supported(r,name,field,sources[name],box)) return
      corrections[name]=Number(field.value)
      corrections.sources??={}
      corrections.sources[name]=Number(sources[name].value)
    }
    for (const [k,pair] of Object.entries(details)) {
      const value=pair.value.value.trim()
      if(!value) continue
      if(!pair.turn.value) {
        commercial.open=true
        notice('Choose the buyer turn supporting '+labels[k]+'.')
        pair.turn.focus()
        return
      }
      if (!supported(r,k,pair.value,pair.turn,commercial)) return
      corrections.details??={}
      corrections.details[k]={value,turn:Number(pair.turn.value)}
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

function supported(r,key,input,turn,section) {
  input.setCustomValidity('')
  const ok=r.choices[key]?.some(o=>o.value===input.value && o.turn===Number(turn.value))
  if (!ok) {
    section.open=true
    input.setCustomValidity('Choose a value supported by the selected turn.')
    input.reportValidity()
    input.addEventListener('input',()=>input.setCustomValidity(''),{once:true})
    turn.addEventListener('change',()=>input.setCustomValidity(''),{once:true})
  }
  return ok
}

const titleFor=k=>({employees:'Employees',attendance:'Regularly on site',home:'Packed lunches',canteen:'Canteen',...labels}[k]||k)
const stamp=t=>t==null?'':Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')
function showChanges(el,c) {
  for (const [k,n] of Object.entries(c.sources||{})) node(el,'p',titleFor(k)+' · '+c[k]+' · Turn '+n)
  for (const [k,e] of Object.entries(c.details||{})) node(el,'p',titleFor(k)+' · '+e.value+' · Turn '+e.turn)
}
function compare(el,before,after,source) {
  const box=node(el,'div','','diff72')
  const format=v=>v===true?'Yes':v??'Unknown'
  const order=['employees','attendance','frequency','late_shift','current','expected']
  const keys=new Set([...Object.keys(before),...Object.keys(after)])
  for (const k of [...order.filter(k=>keys.has(k)),...[...keys].filter(k=>!order.includes(k))]) {
    if (before[k]===after[k] && !source) continue
    const row=node(box,'div')
    node(row,'span',titleFor(k))
    const f=source?.[k]
    if (before[k]!==after[k]) node(row,'span',format(before[k])+' →','prior72')
    node(row,'strong',(f?.approx?'≈ ':'')+format(after[k]))
    if (f) node(row,'small','T'+f.turns.join(', '))
  }
}

async function amend(r) {
  let draft
  try { draft=await post('amend/open',{id:r.id}) } catch(err) { return failure(err) }
  if (current!==r) return
  const dialog=node(panel,'dialog','','amend72')
  dialog.setAttribute('aria-label','Review and amend')
  const header=node(dialog,'div','','heading')
  const title=node(header,'div')
  node(title,'h2','Review and amend')
  node(title,'p',r.company+' · Revision '+draft.version+' · Until '+when(draft.expires,{hour:'2-digit',minute:'2-digit'})+' Berlin')
  const close=button(header,'Close',()=>dialog.close())
  const grid=node(dialog,'div','','grid72')
  const left=node(grid,'section'), right=node(grid,'section')
  const lookup={id:r.id,key:draft.key}
  let url,player,end,proposal,preview,busy=false
  const check=(el,label)=>{
    const line=node(el,'label','','agree7')
    const box=node(line,'input')
    box.type='checkbox'
    node(line,'span',label)
    return box
  }
  function excerpt(el,n) {
    const t=draft.turns[n-1]
    const row=node(el,'div','','quote72')
    node(row,'small',(t.role==='user'?'Buyer':'Emma')+' · Turn '+n+(t.start_sec==null?'':' · '+stamp(t.start_sec)))
    if (player && t.start_sec!=null && t.end_sec!=null) button(row,'Play '+stamp(t.start_sec),async()=>{
      try {
        end=t.end_sec+.12
        player.currentTime=Math.max(0,t.start_sec-.15)
        await player.play()
      } catch { problem.textContent='Load the recording and try this segment again.' }
    },'text7')
    node(row,'p',t.content)
  }
  node(left,'h3','Conversation evidence')
  if(draft.recorded) {
    player=node(left,'audio')
    player.controls=true
    player.hidden=true
    player.ontimeupdate=()=>{if(end && player.currentTime>=end){player.pause();end=null}}
    const load=button(left,'Load private recording',async()=>{
      try {
        const blob=await post('amend/audio',lookup)
        if (!dialog.isConnected) return
        url=URL.createObjectURL(blob)
        player.src=url
        load.hidden=true
        player.hidden=false
      } catch(err) { problem.textContent=err.message }
    })
  } else node(left,'p','Synthetic transcript · No recording')
  const fixes=draft.fixes.map(f=>{
    excerpt(left,f.turn)
    return check(left,'Interpret “'+f.original+'” as “'+f.replacement+'”')
  })
  const all=node(left,'details')
  node(all,'summary','Full transcript · '+draft.turns.length+' turns')
  draft.turns.forEach((t,i)=>excerpt(all,i+1))
  const original=node(left,'details')
  node(original,'summary','Original extraction & human edits')
  for(const [k,v] of Object.entries(draft.original.facts)) node(original,'p',titleFor(k)+' · '+v.value+' · T'+v.turns.join(', '))
  node(original,'strong','Saved decision')
  node(original,'p',draft.original.summary)
  showChanges(original,draft.original.changes)
  const changes=node(left,'details')
  node(changes,'summary','Cite a commercial correction')
  node(changes,'p','Select the value and buyer turn. Only evidence-backed options are available.')
  const controls={}
  for (const [k,list] of Object.entries(draft.choices)) {
    if (!labels[k] && !['employees','attendance'].includes(k)) continue
    const select=node(node(changes,'label',titleFor(k)),'select')
    node(select,'option','Use reassessment').value=''
    list.forEach((o,i)=>node(select,'option',o.value+' · Turn '+o.turn).value=i)
    controls[k]=select
  }
  node(right,'h3','Proposed commercial review')
  node(right,'p','Review all fields. Arrows show changes from the saved decision. T numbers refer to transcript turns.')
  const facts=node(right,'div')
  const appointment=node(right,'div','','decision72')
  const book=check(right,'Include this simulated booking')
  book.disabled=true
  function render(d) {
    facts.replaceChildren()
    compare(facts,d.previous,d.proposed,d.view.facts)
    node(facts,'p',d.view.commercial.opportunity)
    appointment.replaceChildren()
    const proof=d.view.proof
    node(appointment,'strong',proof?proof.kind+' · '+proof.label:'Appointment verification')
    if(proof) {
      excerpt(appointment,proof.readback)
      excerpt(appointment,proof.agreement)
    }
    for (const issue of d.view.validation.issues) node(appointment,'p',issue)
    if(d.blocked) node(appointment,'p',d.blocked)
    book.disabled=!proof||!!d.blocked
    if (book.disabled) book.checked=false
  }
  render(draft)
  const reason=node(node(right,'label','Reason for amendment'),'textarea')
  reason.rows=2
  reason.maxLength=350
  reason.placeholder='Explain which evidence changes the review.'
  const listened=draft.recorded?check(right,'I listened to the cited audio and verified each interpretation.'):null
  const previewButton=button(right,'Check revised outcome',async()=>{
    if (busy) return
    const corrections={}
    for (const [k,c] of Object.entries(controls)) {
      if(c.value==='') continue
      const choice=draft.choices[k][c.value]
      if (['employees','attendance'].includes(k)) {
        corrections[k]=Number(choice.value)
        corrections.sources??={}
        corrections.sources[k]=choice.turn
      } else {
        corrections.details??={}
        corrections.details[k]=choice
      }
    }
    proposal={...lookup,corrections,fixes:fixes.flatMap((f,i)=>f.checked?[i]:[]),book:book.checked}
    const sequence=++serial
    busy=true
    try {
      const d=await post('amend/preview',proposal)
      if(sequence!==serial || !dialog.isConnected) return
      render(d)
      preview=d
      problem.textContent=''
      summary.textContent=(proposal.book?'On approval, reserve the test slot and update this record. ':'No booking selected. ')+(d.view.action||'No next task.')
      confirm.hidden=false
      agree.checked=false
      approve.disabled=true
      summary.scrollIntoView({block:'nearest'})
    } catch(err) { problem.textContent=err.message }
    finally {busy=false}
  })
  const problem=node(right,'p','','error72')
  problem.setAttribute('role','alert')
  const confirm=node(right,'div')
  confirm.hidden=true
  const summary=node(confirm,'p')
  const agree=check(confirm,'I approve these changes and the displayed booking decision.')
  const approve=button(confirm,'Approve revision',async()=>{
    if(busy||!preview||!agree.checked) return
    if(reason.value.trim().length<8) {
      problem.textContent='Give a reason of at least eight characters.'
      reason.focus()
      return
    }
    if (listened && (!url||!listened.checked)) {
      problem.textContent='Load and review the cited recording before approving.'
      return
    }
    const body={...proposal,reason:reason.value.trim(),approved:true,listened:!!listened?.checked,fingerprint:preview.fingerprint}
    busy=true
    close.disabled=approve.disabled=true
    grid.inert=true
    try {
      let result
      try { result=await post('amend/approve',body) }
      catch(err) {
        result=await post('status',{id:r.id})
        if(!result.amendments?.some(a=>a.request===body.key)) throw err
      }
      dialog.close()
      if (current===r) review(result,false)
      updates?.postMessage('refresh')
      $('sync').click()
    } catch(err) {
      problem.textContent=err.message+' Check the CRM history before retrying.'
      close.disabled=false
      grid.inert=false
    } finally {busy=false}
  },'')
  let serial=0
  function resetApproval() {
    serial++
    preview=null
    confirm.hidden=true
    agree.checked=false
    problem.textContent=''
  }
  grid.oninput=e=>{
    if(e.target===agree) { approve.disabled=!agree.checked; return }
    if(e.target===reason || e.target===listened) { agree.checked=false;approve.disabled=true;return }
    resetApproval()
    if(fixes.includes(e.target)) {book.checked=false; book.disabled=true}
  }
  dialog.oncancel=e=>{if(busy)e.preventDefault()}
  dialog.onclose=()=>{
    player?.pause()
    if(url) URL.revokeObjectURL(url)
    dialog.remove()
  }
  dialog.showModal()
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
  if (practice) paintCity(document.getElementById('scenarioMarket')?.dataset.city||'Nuremberg')
  else {
    captions()
    if (matchMedia('(max-width:760px)').matches) $('cues').open=false
    window.addEventListener('booking-captions',event=>captions(event.detail))
  }
  $('reloadSlots').onclick=availability
  $('example').onchange=choose
  if (practice) {
    $('generate').onclick=start
    const market=$('scenarioMarket')
    const saved=restore('voice')
    const role=market?.dataset.role
    if(role&&[...$('role').options].some(o=>o.value===role))$('role').value=role
    if(saved){
      if(!market||saved.campaign===market.dataset.id)$('role').value=saved.role
      $('example').value=saved.example
      day=saved.day
      selected=saved.selected
    }
    window.addEventListener('pagehide',()=>keep('voice',{day,selected,campaign:market?.dataset.id,role:$('role').value,example:$('example').value}))
  }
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
  const inboxKey=attended?'interactiveInbox':'voiceInbox'
  const record=restore(inboxKey)
  let page=record?.page||0,dirty=false,request=0,arrivalTimer
  let filters=record?.filters||{term:'',status:'',upcoming:false}
  window.addEventListener('pagehide',()=>keep(inboxKey,{page,filters,id:current?.id}))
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
    if(r.scenario_market)node(b,'small','Scripted · '+r.scenario_market.city+' · '+r.scenario_market.campaign)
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
      if (current?.id!==id || current.playable!==r.playable || current.reviewed!==r.reviewed || current.can_amend!==r.can_amend) review(r,focus && window.innerWidth<900)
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
        node(results,'p',filters.upcoming?'No upcoming appointments match.':attended?'No reviewed decisions match. Check the attempt list above.':'No matching reviews.')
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
  $('term').value=filters.term
  $('stage').value=filters.status
  toggle.setAttribute('aria-pressed',String(filters.upcoming))
  const id=location.hash.slice(1)||record?.id
  load(/^[a-f0-9-]{36}$/.test(id)?id:'')
}
if (crm) inbox()
else setup()
