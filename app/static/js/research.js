import './rail.js'
import {paintCity} from './city.js'

const el = id => document.getElementById(id)
const node = (tag, text) => {
  const item = document.createElement(tag)
  if (text !== undefined) item.textContent = text
  return item
}
const csrf = document.querySelector('meta[name=csrf]').content
const form = el('settings')
const city = form.elements.city, persona = form.elements.persona
const modal = el('detail')
const date = value => new Date(value).toLocaleString('de-DE',{timeZone:'Europe/Berlin'})
const countText = (n,one,many=one+'s')=>n+' '+(n===1?one:many)
let revision = el('main').dataset.revision, page = 0, data, epoch = 0, busy = false
let requestId = crypto.randomUUID(), selected = ''
paintCity(city.value)

async function api(path, body, method='POST') {
  const res = await fetch('/api/v1/'+path,{method:body?method:'GET',signal:AbortSignal.timeout(9000),
    headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:body && JSON.stringify(body)})
  const result = await res.json()
  if (!res.ok) throw new Error(result.error?.message || 'Check your session and retry.')
  return result
}
function error(e) {
  el('error').hidden = !e
  el('error').textContent = e ? e.message+' Use Refresh to try again.' : ''
}
async function load(id=selected) {
  const ticket = ++epoch
  try {
    const next = await api('research'+(id?'?run='+encodeURIComponent(id):''))
    if (ticket!==epoch) return
    if (next.revision!==revision) throw new Error('Campaign changed in another tab. Reload the page.')
    if(next.run && next.run.id!==data?.run?.id){
      for(const field of ['radius','target','minimum','locale','hiring_days','move_days','domain_delay']){
        form.elements[field].value=next.run.config[field]
      }
    }
    data=next
    selected=data.run?.id || ''
    error()
    render()
  } catch(e) {
    if (ticket===epoch) { error(e); el('stage').textContent='Research unavailable'; el('empty').textContent='Refresh when storage is ready.' }
  }
}
async function action(fn) {
  if(busy) return
  busy=true
  ++epoch
  for(const control of form.elements) control.disabled=true
  try { await fn() } catch(e) { error(e) }
  finally { busy=false; for(const control of form.elements) control.disabled=false }
}
async function change() {
  const result=await api('campaign',{city:city.value,persona:persona.value,revision},'PUT')
  const c=result
  if (revision!==c.revision) {
    revision=c.revision
    selected=''
    page=0
    data=null
    el('rows').replaceChildren()
    el('metrics').replaceChildren()
    el('history').replaceChildren()
    el('cityTitle').textContent=city.value=c.city
    paintCity(c.city)
    requestId=crypto.randomUUID()
  }
}
city.onchange=persona.onchange=()=>action(async()=>{ await change(); await load() })
form.oninput=()=>{requestId=crypto.randomUUID()}
form.onsubmit=e=>{
  e.preventDefault()
  const values=Object.fromEntries(new FormData(form))
  for (const input of form.querySelectorAll('input[type=number]')) values[input.name]=input.valueAsNumber
  action(async()=>{
    await change()
    const result=await api('research',{...values,city:city.value,revision,request:requestId})
    requestId=crypto.randomUUID()
    page=0
    await load(result.id)
  })
}
function attention(r){return r.missing.length || r.flags.length || r.document.errors.length}
function render() {
  const {run,rows,budget,history}=data
  el('history').replaceChildren(...history.map(h=>new Option(date(h.created)+' · '+countText(h.config.target,'company','companies'),h.id)))
  el('history').value=selected
  el('history').hidden=!run
  const active=['queued','running','paused'].includes(run?.state)
  el('pause').hidden=el('cancel').hidden=!active
  el('pause').textContent=run?.state==='paused'?'Resume':'Pause'
  const state=({queued:'Waiting for worker',running:rows.length?'Checking company sources':'Discovering companies',
    review:'Ready for review',partial:'Partial results',completed:'Research complete',paused:'Paused',failed:'Run failed',cancelled:'Cancelled'})[run?.state]
  el('stage').textContent=(data.synthetic?'Synthetic · ':run?.config.preview?'Discovery preview · ':run?'Saved research · ':'')+(state||'Ready for discovery')
  const metrics=[['Discovered',rows.length],['Researched',rows.filter(r=>r.researched).length],
    ['Buyer candidates',rows.filter(r=>r.values.buyer).length],['Verified locations',rows.filter(r=>r.values.address).length],
    ['Need review',rows.filter(r=>r.id && attention(r)).length]]
  el('metrics').replaceChildren(...metrics.map(([label,count])=>{
    const span=node('span',label);span.prepend(node('b',count));return span
  }))
  el('cost').textContent='S3 credits · '+budget.measured+' reported · '+budget.reserved+' reserved including spend · '+
    (budget.ceiling-budget.reserved)+' available in this phase · '+(150-budget.reserved)+' remaining overall · '+countText(budget.hits,'cache hit')
  el('problem').textContent=[...new Set((data.jobs||[]).map(j=>j.message).filter(m=>m && m!=='Screened out'))].join(' ')
  const audit=data.screening||[], panel=el('screening')
  panel.hidden=!audit.length
  const kept=new Set(audit.flatMap(s=>s.outcome==='Retained'?[s.domain||s.employer]:
    (s.matched_domains||[]).filter(domain=>rows.some(r=>r.domain===domain))).filter(Boolean))
  panel.querySelector('summary').textContent='Screening · '+countText(kept.size,'employer domain')+' retained from '+countText(audit.length,'source match','source matches')
  panel.querySelector('div').replaceChildren(...audit.map(item=>{
    const p=node('p',(item.outcome?item.outcome+' · ':'')+(item.domain||item.employer||item.candidate||'Publisher')+' · '+item.reason+' · ')
    if(item.url) p.append(source(item))
    if(item.publisher) p.append(node('small','Publisher · '+item.publisher+' · '+(item.document_type||'Source')))
    for(const s of item.subjects||[]){
      p.append(node('small',s.status+' · '+s.name+' · '+s.relation+' · '+(s.domain||'Official website unresolved')))
      p.append(node('small',s.reason), node('blockquote',s.excerpt))
    }
    if(item.unresolved_employer) p.append(node('small',item.unresolved_employer))
    for(const role of ['owner','tenant','agency','developer']){
      if(item[role]) p.append(node('small',role+' · '+item[role]))
    }
    if(item.priority) p.append(node('small',item.priority+' research'))
    for(const s of item.channel_requests||[]) p.append(node('small',s.channel+' · '+s.hits+' results · '+(s.retained??'unknown')+' retained · '+(s.reserved??'unknown')+' reserved · '+(s.reported??'unknown')+' reported'))
    for(const e of item.clues||[]) p.append(node('small',eventLabel(e)))
    return p
  }))
  table()
}
function table() {
  if(!data) return
  const filter=el('filter').value, term=el('find').value.trim().toLowerCase()
  const filtered=data.rows.filter(r=>[r.name,r.domain,...Object.values(r.values)].join(' ').toLowerCase().includes(term)
    && (filter==='all'||(filter==='review'?attention(r):filter==='signal'?r.values.move||r.values.hiring:r.values[filter])))
  filtered.sort((a,b)=>el('sort').value==='size'?(b.lower||0)-(a.lower||0):
    el('sort').value==='gaps'?a.missing.length-b.missing.length:a.name.localeCompare(b.name,'de'))
  page=Math.max(0,Math.min(page,Math.ceil(filtered.length/8)-1))
  const tbody=el('rows')
  tbody.replaceChildren()
  for (const r of filtered.slice(page*8,page*8+8)) {
    const tr=node('tr'), v=r.values
    const name=node('button',v.legal||r.name)
    name.onclick=()=>detail(r)
    const company=node('td')
    company.append(name,node('small',v.industry||r.hints.industry||r.domain))
    if(r.priority && r.priority!=='Not assessed') company.append(node('small',r.priority+' research'))
    tr.append(company)
    const cells=[v.address,v.local,v.lunch||(v.employer_lunch?v.employer_lunch+' · Employer only':r.hints.lunch),[v.hiring||r.hints.hiring,v.move||r.hints.move].filter(Boolean).join(' · '),v.buyer||(v.professional?'Role verified only':r.hints.buyer),
      (6-r.missing.length)+'/6 supported',r.id && attention(r)?'Review':r.state]
    cells.forEach((value,i)=>{
      const td=node('td',value||'Unknown')
      td.dataset.label=document.querySelectorAll('th')[i+1].textContent
      tr.append(td)
    })
    tbody.append(tr)
  }
  el('empty').hidden=!!filtered.length
  el('empty').textContent=data.rows.length?'No matches. Try a different filter.':
    data.run?'No companies recorded yet. Check the worker and run status.':'Choose your market above to discover local employers.'
  el('page').textContent=filtered.length? (page*8+1)+'–'+Math.min(filtered.length,(page+1)*8)+' of '+filtered.length:'0 companies'
  el('prev').disabled=!page
  el('next').disabled=(page+1)*8>=filtered.length
}
function eventLabel(e) {
  return [e.kind,'Subject '+(e.subject||e.employer||'unknown'),e.location,e.lifecycle||e.status,
    e.confidence||'Check evidence','Event '+(e.date||'undated'),
    'Published '+(e.published||'unknown'),'Retrieved '+date(e.retrieved),'Publisher '+e.publisher].join(' · ')
}
function source(c) {
  if(!/^https:\/\/[a-z0-9.-]+\//i.test(c.url||'')) return node('span','Source unavailable')
  const link=node('a',c.title || c.url)
  link.href=c.url
  link.target='_blank'
  link.rel='noopener noreferrer'
  return link
}
function detail(r) {
  const body=el('body')
  body.replaceChildren()
  el('name').textContent=r.values.legal||r.name
  body.append(node('p',r.domain+' · '+r.fit+' · No recorded interest'),
    node('p',r.values.address||'Location unverified'),node('small','Source coverage · '+countText(r.document.pages.length,'extracted page')+(r.document.followed_up?' · Targeted follow-up':r.document.reassessed?' · Rechecked from cache':'')),
    node('h3','Research status'),
    node('p',r.priority==='Not assessed'?'Priority not assessed':r.priority+' research · '+r.priority_reason),
    node('p',['Discovered',r.researched?'Researched':r.research_attempted?'Attempted':'Pending',
      r.research_complete?'Core evidence complete':'Incomplete',r.commercially_eligible?'Commercially eligible':'Eligibility unconfirmed',
      r.buyer_identified?'Buyer candidate identified':'Buyer unknown','Unqualified'].join(' · ')),
    node('small',Object.entries(r.field_status).map(([field,status])=>field+' · '+status).join(' / ')),
    node('h3','Internal review'),node('p',r.missing.length?'Missing · '+r.missing.join(', '):'Core fields documented'),
    node('p',r.flags.length?'Check evidence for '+r.flags.join(', '):'Verify current site coverage before considering fit.'))
  if(r.domain_basis){
    body.append(node('p','Employer · '+r.name+' · Official website · '+r.domain),
      source({title:'Website evidence',url:r.domain_basis}))
  }
  for(const item of r.blockers) body.append(node('p',item))
  if(r.values.local) body.append(node('p','Workforce · '+r.values.local+' · Minimum '+data.run.config.minimum+(r.threshold?' supported':' unconfirmed')))
  if(r.values.local) body.append(node('small',r.confidence+' · Scope '+(r.scope||'requires review')))
  if(r.whole_site) body.append(node('p','Reported site total · '+r.whole_site))
  if(r.values.employer_lunch) body.append(node('p','Employer benefit · '+r.values.employer_lunch+(r.values.lunch?' · See site evidence':' · Site coverage unverified')))
  if(r.values.professional) body.append(node('p','Verified professional · '+r.values.professional))
  if(r.values.buyer) body.append(node('p','Buyer candidate · '+r.values.buyer))
  if(r.values.professional) body.append(node('p','Purchasing authority · '+(r.values.authority||'Unconfirmed')))
  if(r.hints.buyer) body.append(node('p','Public role candidates require an employer and currency check.'))
  if(r.lower && !r.upper) body.append(node('p','Supported lower bound · '+r.lower+' people. No confirmed site total.'))
  if(r.document.errors.length) body.append(node('p',r.document.errors.join(' ')))
  if(r.lower && r.lower===r.upper){
    const box=node('details'), output=node('p')
    box.append(node('summary','Illustrative weekday meals'))
    const controls=['Attendance assumption (%)','Participation assumption (%)'].map((title,i)=>{
      const label=node('label',title), input=node('input')
      input.type='number'; input.min=0;input.max=100;input.value=i?40:60
      label.append(input);box.append(label);return input
    })
    function calculate() {
      const rate=controls.reduce((v,input)=>v*input.valueAsNumber/100,1)
      output.textContent=controls.every(i=>i.value && i.checkValidity())?
        r.lower+' staff × '+controls[0].value+'% × '+controls[1].value+'% ≈ '+Math.round(r.lower*rate)+' meals · hypothetical only':'Use percentages from 0 to 100.'
    }
    controls.forEach(i=>i.oninput=calculate);calculate();box.append(output);body.append(box)
  }
  const doc=r.document
  for(const hint of doc.role_hints||[]){
    body.append(node('p',(hint.classification||'Unverified professional')+' · '+hint.person+' · '+hint.role),node('small',hint.reason),source(hint))
  }
  if('ai_added' in doc){
    const checks=doc.checks||[], decisions=checks.flatMap(c=>c.decisions||[])
    body.append(node('h3','Local AI contribution'),node('p',checks.filter(c=>c.status==='ok').length+' of '+checks.length+
      ' passages processed · '+decisions.length+' proposals · '+doc.ai_added+' additional supported at extraction'))
    const idea=doc.interpretation
    if(idea && doc.claims.some(c=>c.ref===idea.ref && c.status==='supported' && !['flag','reject'].includes(c.decision))){
      body.append(node('p','Observed · '+idea.observation),node('p','Hypothesis only · '+idea.potential),
        node('p','Uncertain · '+idea.unknown),node('p','Next check · '+idea.action))
    }
  }else body.append(node('small','Historical record · Independent AI contribution unavailable'))
  for(const [title,items] of [['Event clues for review',doc.events],['Source selection',doc.selection]]){
    if(!items?.length) continue
    const box=node('details')
    box.append(node('summary',title+' · '+items.length))
    for(const c of items){
      box.append(node('p',c.event?eventLabel(c):c.kind+' · '+c.language+' · '+(c.reason||'Selected')),source(c))
      if(c.excerpt) box.append(node('blockquote',c.excerpt))
    }
    body.append(box)
  }
  body.append(node('h3','Evidence by field'))
  const priority=c=>c.status==='supported'?0:c.status==='conflict'?1:c.source==='extract'?2:3
  for (const c of [...r.document.claims].sort((a,b)=>priority(a)-priority(b))) {
    const box=node('details')
    const heading=node('summary',({buyer:'Professional',employer_lunch:'Employer meal benefit',lunch:'Site provision',local:'Local workforce'})[c.field]||c.field)
    heading.textContent+=' · '+c.value+' — '+(c.decision||c.status)
    if(c.status!=='supported') heading.className='warn'
    box.append(heading,node('p',c.reason),node('blockquote',c.excerpt),source(c),
      node('small',(c.provenance||'Provider')+' · '+c.source+' · Published '+(c.published||'unknown')+' · Retrieved '+date(c.retrieved)),
      node('small','Model check · '+(c.model||'not run')))
    if(c.method) box.append(node('small',c.method+' · '+c.confidence_basis))
    if(c.field==='buyer') box.append(node('small','Scope · '+c.scope+' · '+(c.relevance||'Check relevance')+' · Authority '+(c.status==='supported'&&c.authority||'unconfirmed')))
    if(c.report_year) box.append(node('small','Report edition '+c.report_year+' · '+c.unit+' · '+c.site_evidence+
      ' · Count date '+(c.measurement_date||'unknown')+' · No current minimum'))
    if(c.kind) box.append(node('small',c.kind+' · '+c.scope+' · No extrapolation'))
    if(c.freshness) box.append(node('p',(c.event||'No event date')+' · '+c.freshness))
    for(const n of r.reviews.filter(n=>n.field===c.ref)) box.append(node('p',date(n.created)+' · '+n.decision+' · '+n.note))
    if(c.field!=='warning'){
      const review=node('form'), decision=node('select'), note=node('input'), save=node('button','Save review'),msg=node('p')
      msg.setAttribute('role','alert')
      decision.setAttribute('aria-label','Review decision')
      decision.append(new Option('Flag for correction','flag'),new Option('Reject claim','reject'))
      if(c.source==='extract') decision.append(new Option('Confirm after source check','confirm'))
      note.required=true; note.minLength=4;note.maxLength=300;note.placeholder='Reason or correction…'
      note.setAttribute('aria-label','Reason or correction')
      review.append(decision,note,save,msg)
      const run=selected, request=crypto.randomUUID()
      review.onsubmit=async e=>{
        e.preventDefault();save.disabled=true
        try{
          await api('research/'+run+'/review',{revision,request,snapshot:r.id,ref:c.ref,decision:decision.value,note:note.value})
          await load(run)
          if(modal.open) { detail(data.rows.find(row=>row.id===r.id)); el('close').focus() }
        } catch(e){msg.textContent=e.message;save.disabled=false}
      }
      box.append(review)
    }
    body.append(box)
  }
  body.append(node('h3','Source pages'))
  for(const p of [...r.document.pages,...r.seeds]) {
    const line=node('p');line.append(source(p),node('small',p.source+' · '+date(p.retrieved)))
    if(p.text) line.append(node('small',p.text))
    body.append(line)
  }
  if(!modal.open)modal.showModal()
  modal.scrollTop=0
}
el('close').onclick=()=>modal.close()
for(const id of ['find','filter','sort']) el(id).oninput=()=>{page=0;table()}
el('prev').onclick=()=>{page--;table()}
el('next').onclick=()=>{page++;table()}
el('refresh').onclick=()=>load()
el('history').onchange=e=>{page=0;load(e.target.value)}
for(const id of ['pause','cancel']) el(id).onclick=()=>action(async()=>{
  if(id==='cancel'&&!confirm('Cancel this run? Saved evidence will remain.')) return
  const command=id==='pause'&&data.run.state==='paused'?'resume':id
  await api('research/'+selected+'/control',{revision,action:command})
  await load()
})
load()
setInterval(()=>{
  if(!busy&&!modal.open&&!document.hidden&&['running','queued'].includes(data?.run?.state))load()
},5000)
