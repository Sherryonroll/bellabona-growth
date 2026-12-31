import {trackMarket} from './rail.js'
import {product} from './state.js'
import {showOrder} from './order.js'
import {orderPanel, startOrder, showResults, clearResults} from './lead-results.js'
import {evidenceReview} from './evidence-review.js'
import {paintCity} from './city.js'
import {overview, matches, preview, publicBreakdown, breakdown, researchOrder, researchPlan} from './ranking.js'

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
let weighting=''
let committed={city:city.value,persona:persona.value}
paintCity(city.value)
preview(form)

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
    const params=new URLSearchParams()
    if(id) params.set('run',id)
    if(weighting) params.set('weights',weighting)
    const next = await api('research?'+params)
    if (ticket!==epoch) return
    if (next.revision!==revision) throw new Error('Campaign changed in another tab. Reload the page.')
    if(next.run && next.run.id!==data?.run?.id){
      for(const field of ['radius','target','minimum','locale','hiring_days','move_days','domain_delay']){
        form.elements[field].value=next.run.config[field]
      }
      for (const [k,v] of Object.entries(next.ranking.weights)) form.elements['weight_'+k].value=v
      el('sector').value=next.run.config.sector||'All'
      el('maxStaff').value=next.run.config.maximum||''
      el('skipAgency').checked=!!next.run.config.exclude_agencies
      form.elements.scope.value=next.run.config.scope||'core'
      form.elements.municipalities.value=(next.run.config.municipalities||[]).join(', ')
      for(const field of form.querySelectorAll('[name^=public_]')) field.value=next.run.config.prospect_weights?.[field.name.slice(7)]??field.defaultValue
      preview(form)
    }
    if(next.register?.length){
      next.rows=next.register.map((r,index)=>({...r,values:{industry:r.industry},hints:{},flags:[],document:{errors:[],pages:[]},
        commercial:{name:r.name,prospect:r.prospect,industry:r.industry,staff:{confidence:r.prospect.basis},
          confidence:r.prospect.confidence,missing:r.missing,tier:r.old_tier,lunch:r.lunch,buyer:{person:r.buyer,value:r.buyer},
          site:r.prospect.stages.verified_local,signals:{},address:{value:r.workplace},branches:[],rank:index+1,
          score:r.previous,completeness:r.completeness}}))
    }
    if(product)next.permits=[]
    data=next
    selected=data.run?.id || ''
    error()
    render()
  } catch(e) {
    if (ticket===epoch) { clearResults();data=null;error(e); el('stage').textContent='Research unavailable'; el('empty').textContent='Refresh when storage is ready.' }
  }
}
async function action(fn) {
  if(busy) return
  busy=true
  ++epoch
  for(const control of form.elements) control.disabled=true
  try { await fn() } catch(e) { error(e) }
  finally { busy=false; for(const control of form.elements) control.disabled=false; if(data)orderPanel(data) }
}
async function change() {
  let c
  try{
    c=await api('campaign',{city:city.value,persona:persona.value,revision},'PUT')
  }catch(error){
    city.value=committed.city
    persona.value=committed.persona
    throw error
  }
  committed={city:c.city,persona:c.persona}
  city.value=c.city
  persona.value=c.persona
  if (revision!==c.revision) {
    if(product)el('rehearsal').hidden=true
    revision=c.revision
    window.dispatchEvent(new Event('market95'))
    selected=''
    page=0
    data=null
    clearResults()
    weighting=''
    el('weightStatus').textContent=''
    portfolio(null)
    evidenceReview(null)
    overview({},revision)
    el('screening').hidden=true
    el('cost').textContent=''
    el('rows').replaceChildren()
    el('metrics').replaceChildren()
    el('history').replaceChildren()
    el('main').dataset.revision=revision
    document.querySelector('.campaign').dataset.city=c.city
    el('cityTitle').textContent=city.value=c.city
    paintCity(c.city)
    requestId=crypto.randomUUID()
  }
}
city.onchange=persona.onchange=()=>action(async()=>{
  const write=change()
  trackMarket(write.then(()=>true,()=>false))
  await write
  await load()
})
form.oninput=()=>{requestId=crypto.randomUUID();preview(form)}
el('rescore').onclick=()=>{
  const weights=[...form.querySelectorAll('[name^=weight_]')].map(i=>i.valueAsNumber)
  if(!data?.run || weights.some(v=>!Number.isInteger(v)||v<0)||weights.reduce((a,b)=>a+b,0)!==100){
    el('weightStatus').textContent='Select a saved run and enter whole weights totalling 100.'
    return
  }
  weighting=weights.join(',')
  action(async()=>{page=0;await load()})
}
form.onsubmit=e=>{
  e.preventDefault()
  if(product)return
  if(data?.controlled){
    const p=data.controlled
    if(!p.ready||!p.preset||data.run||!data.permits.length)return
    return action(async()=>{
      const result=await api('research/engine',{...p.preset,revision,request:requestId})
      await load(result.id)
    })
  }
  const order=startOrder(data,error)
  if(!order) return
  const values=Object.fromEntries(new FormData(form))
  for (const input of form.querySelectorAll('input[type=number][name]')) values[input.name]=input.valueAsNumber
  values.commercial=true
  values.municipalities=values.municipalities.split(',').map(s=>s.trim()).filter(Boolean)
  values.prospect_weights={}
  for(const key of Object.keys(values).filter(k=>k.startsWith('public_'))){
    values.prospect_weights[key.slice(7)]=values[key]
    delete values[key]
  }
  if(Object.values(values.prospect_weights).reduce((a,b)=>a+b,0)!==100) return error(new Error('Prospect weights must total 100.'))
  values.weights={}
  for(const key of Object.keys(values).filter(k=>k.startsWith('weight_'))){
    values.weights[key.slice(7)]=values[key]
    delete values[key]
  }
  if(Object.values(values.weights).reduce((a,b)=>a+b,0)!==100) return error(new Error('Weights must total 100.'))
  action(async()=>{
    await change()
    const result=await api('research/engine',{...values,...order,city:city.value,revision,request:requestId})
    weighting=''
    requestId=crypto.randomUUID()
    page=0
    await load(result.id)
  })
}
function attention(r){return r.missing.length || r.flags.length || r.document.errors.length}
const grades={A:'Strong',B:'Promising',C:'Deferred',D:'Excluded'}
const directoryFilter=[...el('filter').options]
function render() {
  const {run,rows,budget,history}=data
  orderPanel(data)
  if(product){
    showOrder(data,revision)
    el('legacyQueue').hidden=!run||!!data.engine
    if(!run){
      el('stage').textContent='No saved research · '+city.value
      el('history').hidden=true
      for(const key of ['metrics','cost','problem','history','evidenceLog'])el(key).replaceChildren()
      for(const key of ['pause','cancel','screening','leadResults','controlled','evidenceMetrics','opportunities'])el(key).hidden=true
      return
    }
  }
  el('weightStatus').textContent=weighting?'Preview only · Saved evidence unchanged':''
  el('history').replaceChildren(...history.map(h=>new Option(date(h.created)+' · '+(data.register && h.id===run.id?'Prospect comparison':countText(h.config.target,'company','companies')),h.id)))
  el('history').value=selected
  el('history').hidden=!run
  el('rescore').disabled=product||!!data.register
  if(data.register) el('weightStatus').textContent='Frozen comparison · select a company run to recalculate commercial fit'
  const active=['queued','running','paused'].includes(run?.state)
  el('pause').hidden=el('cancel').hidden=!active
  el('pause').textContent=run?.state==='paused'?'Resume':'Pause'
  const state=({queued:'Waiting for worker',running:(data.engine?.rows.length||rows.length)?'Checking company sources':'Discovering companies',
    review:'Ready for review',partial:'Partial results',completed:'Run complete',paused:'Paused',failed:'Run failed',cancelled:'Cancelled'})[run?.state]
  if(data.engine) return showResults(data,state,revision,async digest=>action(async()=>{
    await api('research/'+run.id+'/handoff',{digest,revision})
    modal.close()
    await load(run.id)
  }))
  if(data.controlled){
    el('stage').textContent=data.controlled.ready?(data.controlled.phase?'Ready for stage '+data.controlled.phase:'Ready for targeted research'):'Awaiting preflight'
    el('metrics').replaceChildren()
    el('legacyQueue').hidden=true
    el('cost').textContent=data.controlled.preset?.plan?.mode==='discover'?'City and workplace criteria only. No supplied employer list.':'The controlled order uses saved evidence before targeted research.'
    return
  }
  el('stage').textContent=(data.synthetic?'Synthetic · ':run?.config.preview?'Discovery preview · ':
    rows.some(r=>r.parent)&&rows.every(r=>!r.document.followed_up)?'Retained evidence · ':run?'Saved research · ':'')+(state||'Ready for discovery')
  const count=fn=>rows.filter(r=>fn(r.commercial)).length
  const staged=k=>count(p=>p.prospect.stages[k])
  const metrics=[['Inventory',rows.length],['Local workplaces',staged('verified_local')],['Candidates',staged('candidate')],
    ['Potential customers',staged('potential')],['Priority',count(p=>p.prospect.priority)],['Complete',staged('complete')],
    ['Export ready',staged('export_ready')],['Qualified',staged('qualified')]]
  if(data.register) el('stage').textContent='Supervised register · '+data.register[0].reference_day+' · Archived evidence'
  const counts=data.market?Object.entries(grades).map(([grade,label])=>
    [label,data.screening.filter(r=>r.category===grade).length]):metrics
  el('metrics').replaceChildren(...counts.map(([label,count])=>{
    const span=node('span',label);span.prepend(node('b',count));return span
  }))
  el('cost').textContent='Project · '+budget.measured+' reported · S3 reserved '+budget.reserved+' · '+countText(budget.hits,'cache hit')
  overview(data,revision,detail,()=>{page=0;table()})
  portfolio(data.portfolio)
  evidenceReview(data.assessment,source,fields=>action(async()=>{
    await api('research/'+run.id+'/assessment',{...fields,revision})
    await load(run.id)
  }))
  el('problem').textContent=[...new Set((data.jobs||[]).map(j=>j.message).filter(m=>m && m!=='Screened out'))].join(' ')
  const audit=data.screening||[], panel=el('screening')
  if(!!data.market!==(el('filter').dataset.inventory==='true')){
    el('filter').dataset.inventory=String(!!data.market)
    el('filter').replaceChildren(...(data.market?
      [new Option('All screening','all'),...Object.entries(grades).map(([k,v])=>new Option(k+' · '+v,k))]:
      directoryFilter))
    el('filter').value='all'
    el('sort').hidden=el('facets').closest('details').hidden=!!data.market
    el('find').value=''
    page=0
  }
  if(data.market){
    panel.hidden=true
    el('opportunities').hidden=true
    el('stage').textContent='Discovery screening · '+state+' · No commercial qualification'
    return table()
  }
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
    for(const role of ['owner','tenant','agency','developer','parent','subsidiary','operator']){
      if(item[role]) p.append(node('small',role+' · '+item[role]))
    }
    if(item.priority) p.append(node('small',item.priority+' research'))
    for(const s of item.channel_requests||[]) p.append(node('small',s.channel+' · '+s.hits+' results · '+(s.retained??'unknown')+' retained · '+(s.reserved??'unknown')+' reserved · '+(s.reported??'unknown')+' reported'))
    for(const e of item.clues||[]) p.append(node('small',eventLabel(e)))
    return p
  }))
  table()
}
function screenedRow(r) {
  const tr=node('tr'), cell=node('td'), button=node('button',r.employer)
  button.onclick=()=>{
    el('name').textContent=r.employer
    const body=el('body')
    body.replaceChildren(node('h3',r.category+' · '+grades[r.category]),node('p',r.reason),
      node('p',r.role+' · '+r.relationship+' · '+r.industry),
      node('p',(r.indicator||'Unknown')+' · '+r.workforce),
      node('p',r.domain||'Official website unresolved'),node('p',r.missing),
      node('h3','Supporting sources · '+r.source_type))
    for(const ref of r.references) body.append(source(ref),node('small','Retrieved '+date(ref.retrieved)),node('blockquote',ref.excerpt))
    modal.showModal()
    body.scrollTop=0
  }
  cell.append(button,node('small',r.industry+' · '+r.category+' · '+grades[r.category]))
  tr.append(cell)
  const cells=[r.city,r.indicator?r.indicator+' · '+r.workforce:'Unknown','Unknown','Unchecked',
    'Unchecked','Unassessed',r.identity+' · '+(r.previous?'Prior match':'No prior match')]
  cells.forEach((v,i)=>{
    const td=node('td',v)
    td.dataset.label=document.querySelectorAll('th')[i+1].textContent
    tr.append(td)
  })
  return tr
}
function table() {
  if(!data) return
  const filter=el('filter').value, term=el('find').value.trim().toLowerCase()
  const filtered=data.market?data.screening.filter(r=>(filter==='all'||filter===r.category)&&
    [r.employer,r.city,r.industry,r.domain,r.reason,r.workforce,r.publisher].join(' ').toLowerCase().includes(term)):
    data.rows.filter(r=>matches(r.commercial)&&[r.name,r.domain,...Object.values(r.values)].join(' ').toLowerCase().includes(term)
    && (filter==='all'||(filter==='review'?attention(r):filter==='signal'?Object.keys(r.commercial.signals).length:
        filter==='buyer'?r.commercial.buyer.person:filter==='address'?r.commercial.site:r.values[filter])))
  if(!data.market) filtered.sort((a,b)=>el('sort').value==='public'?b.commercial.prospect.score-a.commercial.prospect.score||a.name.localeCompare(b.name):
    el('sort').value==='priority'?(data.register?a.commercial.rank-b.commercial.rank:researchOrder(a,b)):
    el('sort').value==='score'?(data.register?(Number(b.previous)||0)-(Number(a.previous)||0):a.commercial.rank-b.commercial.rank):el('sort').value==='size'?(b.lower||0)-(a.lower||0):
    el('sort').value==='gaps'?a.missing.length-b.missing.length:a.name.localeCompare(b.name,'de'))
  page=Math.max(0,Math.min(page,Math.ceil(filtered.length/8)-1))
  const tbody=el('rows')
  tbody.replaceChildren()
  for (const r of filtered.slice(page*8,page*8+8)) {
    if(data.market){tbody.append(screenedRow(r));continue}
    const tr=node('tr'), v=r.values
    const p=r.commercial
    const name=node('button',(!data.register && el('sort').value==='score'?p.rank+' · ':'')+p.name)
    name.onclick=()=>detail(r)
    const company=node('td')
    company.append(name,node('small',v.industry||r.hints.industry||r.domain))
    const plan=p.research
    const q=p.prospect
    const priority=node('strong',q.score+'/100 attractiveness'+(q.priority?' · Priority':''))
    priority.className='priority-label'
    company.append(priority,node('small',data.register?r.prior_priority:plan.priority+'/100 research priority · '+plan.maximum+' credits'))
    tr.append(company)
    const cells=[p.address.value||(p.branches.length?p.branches.length+' locations · select site':null),
      data.register?q.basis+' · '+r.scale:p.staff.level==='E'?'Company only':p.staff.original?p.staff.original+' · '+p.staff.confidence:p.capacity.value||v.local,
      p.lunch,Object.values(p.signals).map(c=>c.value).join(' · '),p.buyer.value||(v.professional?'Role only':r.hints.buyer),
      data.register?r.previous+' · '+p.tier:p.score+'/100 · '+plan.assessment,p.confidence+' · '+(p.completeness==null?'Not assessed':p.completeness+'%')+' · '+p.tier]
    cells.forEach((value,i)=>{
      const td=node('td',value||'Unknown')
      td.dataset.label=document.querySelectorAll('th')[i+1].textContent
      tr.append(td)
    })
    tbody.append(tr)
  }
  el('empty').hidden=!!filtered.length
  el('empty').textContent=(data.market?data.screening:data.rows).length?'No matches. Try a different filter.':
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
function portfolio(view){
  const panel=el('founder')
  panel.replaceChildren()
  panel.hidden=!view
  if(!view) return
  const head=node('div','')
  head.className='tools'
  head.append(node('h2','Founder shortlist'))
  const args=new URLSearchParams({revision,ranking:data.ranking.revision})
  for(const [kind,label] of [['founder','Ranked CSV'],['handover','Build 2 JSON']]){
    const link=node('a',label)
    link.href='/api/v1/research/'+data.run.id+'/export/'+kind+'?'+args
    link.download=''
    head.append(link)
  }
  const rows=view.rows
  panel.append(head,node('p','Saved evidence · '+view.inventory+' labels reviewed → '+rows.length+
    ' workplaces · '+rows.filter(r=>r.potential).length+' potential customers · '+
    rows.filter(r=>r.assessment_ready).length+' assessment ready'))
  const show=node('details','')
  show.append(node('summary',rows.length>=10?'Top ten and supporting evidence':'Inspect the saved workplace'))
  const grid=node('div','')
  grid.className='founder-grid'
  const pick=node('select','')
  pick.setAttribute('aria-label','Ranked workplace')
  rows.forEach(r=>pick.add(new Option(r.rank+'. '+r.company+' · '+r.score+'/100',r.id)))
  function display(){
    const row=rows[pick.selectedIndex]
    const profile=node('div',''),proof=node('div','')
    profile.append(node('strong',row.stage+' · '+row.completeness+'% complete'),
      node('h3',row.company),node('p',row.workplace+' · '+row.industry),
      node('p',row.rationale),node('p','P1 '+row.score+' / 100 · '+Object.entries(row.components)
        .filter(([,n])=>n).map(([k,n])=>k+' '+n).join(' + ')),
      node('p',row.risk),node('strong',row.question))
    proof.append(node('strong',row.research_hold?'Research hold':'Draft candidate · approval required'),
      node('p',row.person?row.person+' · '+row.role:'Decision-maker unknown'),node('p',row.meals),
      node('p',row.method),node('p',row.signal_detail))
    const links=node('details','')
    links.append(node('summary','Evidence and sources'))
    row.evidence.forEach(e=>links.append(node('p',e.fact+' · '+e.observed+' '),source({url:e.url,title:e.label})))
    proof.append(links)
    grid.replaceChildren(profile,proof)
  }
  pick.onchange=display
  display()
  show.append(pick,grid)
  panel.append(show)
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
  body.append(node('small',date(data.run.created)+' · '+(r.parent?'Reassessment of '+r.parent:'Original run')+' · '+data.ranking.version))
  if(data.register){
    el('name').textContent=r.name
    body.append(node('p','Research status · '+r.old_tier+' · Previous score '+r.previous),
      node('p',r.workplace+' · '+r.industry),node('p',r.scale),node('p','Lunch · '+r.lunch),
      node('p',r.buyer||'Relevant professional unknown'),node('p','Research '+(r.prospect.stages.complete?'complete':'incomplete')+' · Authority unconfirmed'))
    if(r.interpretation) body.append(node('h3','Commercial hypothesis'),node('p',r.interpretation),
      node('p','Workplace evidence · '+r.benefits),node('p','Research spend · '+r.spend))
    publicBreakdown(body,r.prospect,source)
    body.append(node('h3','Verification'),node('p',r.next),node('p','Missing · '+r.missing.join(', ')))
    if(r.supporting?.length){
      for(const entry of r.supporting){
        const section=node('details')
        section.append(node('summary',entry.kind+' · '+entry.method+' · '+entry.retrieved.slice(0,10)),
          node('blockquote',entry.wording),source(entry))
        body.append(section)
      }
    }else for(const url of r.urls) body.append(node('p',''),source({url}))
    modal.showModal()
    modal.scrollTop=0
    return
  }
  const brief=r.document.briefing
  if(brief){
    body.append(node('h3','Commercial evidence review'),node('p',brief.conclusion),
      node('p','Next check · '+brief.next),node('p','Score basis · '+brief.scoring))
    for(const item of brief.findings){
      const section=node('details')
      section.append(node('summary',item.field+' · '+item.value),
        node('p',item.basis),node('blockquote',item.excerpt),source(item),
        node('small',item.method+' · Retrieved '+date(item.retrieved)+' · Published '+(item.published||'unknown')))
      body.append(section)
    }
  }
  researchPlan(body,r.commercial,source)
  breakdown(body,r.commercial,source)
  el('name').textContent=r.values.legal||r.name
  body.append(node('p',r.domain+' · '+r.fit+' · No recorded interest'),
    node('p',r.values.address||'Location unverified'),node('small','Source coverage · '+countText(r.document.pages.length,'extracted page')+(r.document.followed_up?' · Targeted follow-up':r.document.reassessed?' · Rechecked from cache':'')),
    node('h3','Research status'),
    node('p',r.priority==='Not assessed'?'Priority not assessed':r.priority+' research · '+r.priority_reason),
    node('p',['Discovered',r.researched?'Researched':r.research_attempted?'Attempted':'Pending',
      r.commercial.complete?'Core evidence complete':'Incomplete',r.commercial.tier,
      r.commercial.buyer.person?'Buyer candidate identified':'Buyer unknown','Unqualified'].join(' · ')),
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
el('history').onchange=e=>{page=0;weighting='';load(e.target.value)}
for(const id of ['pause','cancel']) el(id).onclick=()=>action(async()=>{
  if(id==='cancel'&&!confirm('Cancel this run? Saved evidence will remain.')) return
  const command=id==='pause'&&data.run.state==='paused'?'resume':id
  await api('research/'+selected+'/control',{revision,action:command})
  await load()
})
load()
setInterval(()=>{
  if(!busy&&!modal.open&&!document.hidden&&(['running','queued'].includes(data?.run?.state)||(data?.controlled&&(!data.run||data.controlled.provider==='ready'))))load()
},5000)
