import {showPortfolio, resetPortfolio} from './commercial.js'
// The dashboard and its three CSV links use the same run digest and filter values.
const el=id=>document.getElementById(id)
const node=(tag,text,cls='')=>{
  const n=document.createElement(tag)
  n.textContent=text
  if(cls)n.className=cls
  return n
}
const labels={retained:'Retained evidence',fixture:'Synthetic fixture',tavily:'Live Tavily'}
const keys={website:'Employer website',address:'Workplace',workforce:'Local staff',industry:'Industry',canteen:'Canteen',meals:'Other meals',buyer:'Professional',attendance:'Attendance'}
const day=value=>value?String(value).slice(0,10):'Undated'
const valid=f=>['Verified','Supported estimate'].includes(f.status)
const prior=['legacyQueue','opportunities','founder','evidenceReview','screening']
let offset=0, last='', token=''
export function clearResults(){
  resetPortfolio()
  el('evidenceMetrics').hidden=true
  el('controlled').hidden=true
  el('leadResults').hidden=true
  el('leadRows').replaceChildren()
  el('leadFiles').replaceChildren()
  el('orderId').replaceChildren()
  el('discover').disabled=true
  el('detail').close()
  el('body').replaceChildren()
  prior.forEach(id=>el(id).hidden=true)
  el('researchNext')?.remove()
  token=''
}
function pilotPanel(data,main){
  const card=el('controlled'), p=data.controlled
  card.hidden=!p
  if(!p)return
  const preset=p.preset
  const active=['queued','running','paused'].includes(data.run?.state)
  card.dataset.state=p.provider||'blocked'
  const head=node('div','')
  head.append(node('strong','Controlled research · '+(preset?.city||'Development')),
    node('span','Tavily · '+(p.provider||'unavailable')))
  card.replaceChildren(head)
  if(p.employers){
    const meters=node('dl','')
    for(const [name,count] of [['Authorized',p.ceiling],['Reserved',p.reserved],[preset?.regional?'At last check':'Consumed',p.spent],
      ['Remaining',p.ceiling-p.reserved],['Available now',Math.max(0,Math.min(p.available,p.ceiling-p.reserved))],
      ['Employers checked',p.done+' / '+(p.pool||p.employers.length)]]){
      const metric=node('div','')
      metric.append(node('dt',name),node('dd',count))
      meters.append(metric)
    }
    const names=node('p',p.phase?'Stage '+p.phase+' · '+(preset?.plan.mode==='enrich'?'Targeted enrichment':'City discovery')+' · Private research only':p.employers.join('  ·  '),'pilot-names')
    card.append(meters,names)
    if(preset?.regional){
      const towns=preset.municipalities
      card.append(node('p',towns.length?'Operating sites · '+preset.radius+' km · '+towns.join(', '):'City limits only','pilot-names'),
        node('small','Candidate pool up to '+preset.pool_limit+' · Research territory only · No delivery commitment'))
    }
  }
  const note=node('p',p.blocker||(active?'Checking saved evidence and missing fields.':'Preflight passed. One order is ready.'))
  note.setAttribute('role','status')
  if(p.expires)note.append(node('small',' · Expires '+new Date(p.expires).toLocaleString('de-DE',{timeZone:'Europe/Berlin'})+' Berlin'))
  card.append(note)
  el('order').hidden=true
  for(const detail of main.querySelectorAll('details'))detail.hidden=true
  for(const field of main.querySelectorAll('input,select')){
    if(preset&&field.name in preset)field.value=preset[field.name]
    if(preset?.regional&&field.name==='radius'&&preset.scope==='core')field.value=''
    if(!preset&&field.name==='target')field.value=''
    field.disabled=!!preset||!['city','persona'].includes(field.name)
  }
  const start=el('discover')
  start.disabled=!p.ready||!!data.run||!data.permits.length
  start.textContent=data.run?'Order submitted':preset?(p.phase?'Start stage '+p.phase:'Research five employers'):'Awaiting authorization'
}
import {product} from './state.js'
export function orderPanel(data){
  if(!data.engine?.portfolio)resetPortfolio()
  const grants=data.permits||[], engine=!!data.engine
  const picker=el('orderId')
  const main=el('settings')
  el('order').hidden=false
  el('preview').hidden=true
  el('leadResults').hidden=!engine
  el('evidenceMetrics').hidden=!data.engine?.evidence
  el('legacyQueue').hidden=engine
  el('discover').disabled=!grants.length||['running','queued','paused'].includes(data.run?.state)
  if(engine){
    prior.forEach(id=>el(id).hidden=true)
    el('researchNext')?.remove()
  }
  for(const panel of document.querySelectorAll('.previous-model'))panel.hidden=engine||grants.length>0
  function select(reset){
    const g=grants.find(g=>g.id===picker.value)
    const limit=el('creditLimit')
    const lab=g?.operations.includes('evidence-v2')
    el('planInputs').hidden=!lab
    el('simBudget').required=!!lab
    limit.parentElement.hidden=el('sector').parentElement.hidden=!!lab
    el('discover').textContent=lab?'Start research':'Discover companies'
    if(lab){
      const mode=el('researchMode'), sources=el('planSource')
      const selected=sources.value
      sources.replaceChildren(...g.sources.map(s=>new Option(new Date(s.created).toLocaleString('de-DE',{timeZone:'Europe/Berlin'})+' · '+s.n+' employers · '+(s.provider==='tavily'?'Saved pilot':labels[s.provider]),s.id)))
      if(g.sources.some(s=>s.id===selected))sources.value=selected
      mode.options[1].disabled=!g.sources.length
      if(!g.sources.length)mode.value='discover'
      mode.onchange=()=>{
        el('scopeSource').hidden=mode.value!=='enrich'
        el('discover').textContent=mode.value==='enrich'?'Enrich employers':'Discover employers'
      }
      mode.onchange()
      limit.value=0
      if(reset)el('pool').value=Math.max(Number(main.elements.target.value),30)
      el('allowance').textContent='Offline · '+(g.provider==='fixture'?'Fictional employer pages':'Recorded search results')+' · No provider requests or real charges. Advanced requests use two simulated units.'
      return
    }
    if(!g){
      el('allowance').textContent='Research closed · No unused order for this city and buyer. Existing runs remain available.'
      limit.value=0
      limit.readOnly=true
      return
    }
    limit.readOnly=g.provider!=='tavily'
    limit.max=g.ceiling
    if(reset){
      limit.value=g.ceiling
      el('pool').value=g.provider==='retained'?180:Math.max(Number(main.elements.target.value),30)
    }
    el('allowance').textContent=labels[g.provider]+' · Up to '+g.max_target+' companies · '+g.ceiling+
      ' authorized credits · '+g.operations.map(op=>op.startsWith('reuse=')?'follow-up '+op.slice(6,12):op.startsWith('focus=')?'targeted evidence':op).join(', ')+' · Expires '+new Date(g.expires).toLocaleString('de-DE',{timeZone:'Europe/Berlin'})+' Berlin'
  }
  const next=grants.map(g=>g.id).join(',')||'closed'
  if(token!==next){
    const prev=picker.value
    token=next
    picker.replaceChildren(...(grants.length?grants.map(g=>new Option((g.operations.includes('evidence-v2')?'Offline · ':'')+labels[g.provider]+' · '+g.id.slice(0,6),g.id)):
      [new Option('No open order','')]))
    if(grants.some(g=>g.id===prev))picker.value=prev
    select(picker.value!==prev)
  }else select(false)
  picker.onchange=()=>select(true)
  pilotPanel(data,main)
  if(product){
    el('discover').disabled=true
    el('discover').textContent='Saved research only'
    for(const field of main.elements)field.disabled=!['city','persona'].includes(field.name)
    el('order').hidden=el('controlled').hidden=true
    el('preview').hidden=true
  }
}
export function startOrder(data,error){
  const g=data?.permits?.find(p=>p.id===el('orderId').value)
  if(!g)return error(new Error('Research is closed for this selection.'))
  const target=el('settings').elements.target.valueAsNumber
  if(target>g.max_target||target>el('pool').valueAsNumber)return error(new Error('Check the authorized target and pool size.'))
  const checked=id=>Array.from(el(id).querySelectorAll('input:checked'),x=>x.value)
  const mode=el('researchMode').value
  const plan=g.operations.includes('evidence-v2')?{mode,depth:el('planDepth').value,allowance:el('simBudget').valueAsNumber,
    sectors:checked('planSectors'),buyers:checked('planBuyers'),source:mode==='enrich'?el('planSource').value:null}:null
  if(plan?.mode==='enrich'&&!plan.source)return error(new Error('Choose a matching completed order.'))
  return {...(plan?{plan}:{}),grant_id:g.id,provider:g.provider,pool_limit:el('pool').valueAsNumber,limit:el('creditLimit').valueAsNumber,
    maximum:el('maxStaff').valueAsNumber||null,sector:plan?'All':el('sector').value,exclude_agencies:el('skipAgency').checked}
}
function display(f){
  return f.value+(valid(f)||f.status==='Unknown'?'':' · '+f.status)
}
function evidence(box,f){
  box.append(node('p',display(f)))
  box.append(node('small',[f.status,f.confidence,f.scope,f.method].join(' · ')))
  if(!f.ref)return
  box.append(node('small','Observed '+day(f.retrieved)+' · Published '+day(f.published)+' · '+f.ref))
  if(f.excerpt)box.append(node('p',f.excerpt,'leadQuote'))
  if(f.basis)box.append(node('p','Basis · '+f.basis))
  if(f.url)box.append(node('small',f.url,'leadSource'))
  if(f.second_source)box.append(node('p',f.second_excerpt,'leadQuote'),node('small',f.second_source,'leadSource'))
  if(f.corroboration)evidence(box,f.corroboration)
}
function dialog(title){
  el('name').textContent=title
  const body=el('body')
  body.replaceChildren()
  if(!el('detail').open)el('detail').showModal()
  el('detail').scrollTop=0
  return body
}
function details(r,weights){
  const b=dialog(r.company)
  b.append(node('h3',r.score+' / 100 · '+r.priority+' priority'),node('p',r.group+' · '+r.stage+' · '+r.confidence+' confidence · '+r.coverage+'% complete'),
    node('p',r.opportunity),node('p','Uncertainty · '+r.risk),node('p','Next check · '+r.action),node('p','Draft angle · '+r.angle),
    node('small','Research priority only. Authority, qualification and outreach approval require separate evidence.'))
  for(const [k,max] of Object.entries(weights)){
    const row=node('div','','leadFactor')
    const bar=document.createElement('progress')
    bar.max=max
    bar.value=r.points[k]
    bar.setAttribute('aria-label',k)
    row.append(node('span',k+' · '+r.points[k]+'/'+max),bar)
    b.append(row)
    if(r.trace[k].length)b.append(node('small','Evidence · '+r.trace[k].join(' · ')))
  }
  if(r.geography){
    b.append(node('h3','Why this score'),node('p',r.rank_reason),node('p',r.geography+' · '+r.resolution),
      node('small','Ties use field coverage, then name. An unknown canteen earns no opportunity points.'))
    if(r.discovery_clue?.excerpt)b.append(node('p',r.discovery_clue.excerpt,'leadQuote'))
  }
  if(r.research){
    const d=r.discovery||{},plan=r.research
    b.append(node('h3','Research trail'),node('p',d.reason||'Pending source assessment'),
      node('small',d.source||''),node('p',d.relevance||''),
      node('p','Supported at start · '+(d.confirmed?.join(', ')||'None')),node('p','Open at start · '+(plan.initial?.join(', ')||'None')),
      node('p','Estimated next pass · '+(plan.next_cost??0)+' basic units'))
    for(const [field,why] of Object.entries(plan.remaining||{}))b.append(node('small',field+' · '+why),node('br',''))
    const log=node('details','','leadField')
    log.append(node('summary','Page selection and cache decisions'))
    for(const v of plan.traffic||[]){
      const unit=v.allocation===1?'unit':'units',result=v.received===1?'result':'results'
      log.append(node('p',v.kind+' · '+v.field+' · '+v.depth+' · '+v.allocation+' '+unit+' · '+v.received+' '+result))
    }
    if(plan.replay?.queries?.length){
      log.append(node('strong','Searches across saved passes'))
      for(const query of plan.replay.queries)log.append(node('p',query,'leadSource'))
    }
    for(const v of plan.decisions||[])log.append(node('p',(v.selected?'Selected':'Skipped')+' · '+v.reason+' · '+v.cache),node('small',v.url))
    for(const v of plan.diagnostics||[])log.append(node('p',v.reason),node('small',v.url))
    b.append(log)
    if(r.staff_rows?.length){
      b.append(node('h3','Workforce attribution'))
      for(const row of r.staff_rows)b.append(node('p',row.count+' · '+(row.entity||'Shared site or subset')+' · '+(row.period||'Period unverified')),node('small',row.reason+' · '+row.excerpt))
    }
  }
  b.append(node('h3','Field evidence'))
  for(const [k,label] of Object.entries(keys)){
    const section=node('details','','leadField')
    const f=r.fields[k]
    section.append(node('summary',label+' · '+display(f)))
    evidence(section,f)
    for(const obs of r.observations[k]||[])if(obs.ref!==f.ref)evidence(section,obs)
    b.append(section)
  }
  b.append(node('h3','Buying signals'))
  if(!r.signals.length)b.append(node('p','No attributed events in the available evidence.'))
  for(const e of r.signals){
    b.append(node('strong',e.status+' · '+(e.event_date?day(e.event_date):e.period||'Undated')),node('p',e.reason+' · '+e.interpretation))
    evidence(b,e)
  }
  b.append(node('small','Checks attempted · '+(r.attempted.join(', ')||'Existing material')))
}
function quality(data){
  const summary=data.engine.evidence
  if(!summary)return
  const n=data.engine.rows.length
  el('evidenceMode').textContent=(summary.live?'Live · ':'Offline · ')+ (data.run.config.plan.mode==='enrich'?'Targeted enrichment':'Evidence-first discovery')
  el('evidenceFlow').replaceChildren(...[
    ['Examined',summary.examined||0],['Candidates',summary.combined??summary.candidates??0],[summary.live?'Reserved credits':'Simulated units',summary.units+' / '+summary.allowance],
    ['Fields gained in follow-up',summary.recovered],['Fields per unit',summary.per_unit??'—']
  ].map(([label,num])=>{const x=node('div','');x.append(node('small',label),node('strong',num));return x}))
  el('evidenceBars').replaceChildren(...Object.entries(summary.coverage).map(([field,num])=>{
    const row=node('div',''),bar=document.createElement('progress')
    bar.max=n||1;bar.value=num;bar.setAttribute('aria-label',keys[field])
    row.append(node('span',keys[field]),bar,node('b',num+' / '+n))
    return row
  }))
  const log=el('evidenceLog')
  log.replaceChildren(node('p',summary.live?'Last check · '+summary.reported+' reported this stage · '+summary.reconciled+' posted across stages':'Actual credits · 0 reserved · '+summary.reported+' reported · '+summary.reconciled+' reconciled'))
  const entries=Object.entries(summary.diagnostics)
  log.append(node('p',entries.length?entries.map(([key,count])=>key+' '+count).join(' · '):'No extraction attempted yet.'))
  for(const q of summary.queries||[])log.append(node('p',q.topic+' · '+q.depth+' · '+q.added+' new results'),node('small',q.query))
}
export function showResults(data,state,revision,review){
  if(data.engine.portfolio)return showPortfolio(data,revision,review)
  quality(data)
  const {run,engine:e}=data,rows=e.rows
  const digest=data.ranking.revision
  if(last!==run.id){
    last=run.id
    offset=0
    el('leadSearch').value=''
    el('leadFilter').value='all'
  }
  const count=fn=>rows.filter(fn).length
  const cfg=run.config
  el('stage').textContent=(cfg.provider==='tavily'&&e.closed?'Saved research':labels[cfg.provider])+' · '+state+' · '+e.done+'/'+data.jobs.length+' tasks'
  el('metrics').replaceChildren(...[
    ['Requested',cfg.target],['Discovered',rows.length],['Local employers',count(r=>r.local)],
    ['Fully enriched',count(r=>r.complete)],['Buyers',count(r=>r.buyer)],['Current signals',rows.reduce((n,r)=>n+r.current.length,0)],
    ['ICP supported',count(r=>r.icp)],[cfg.plan?'Potential fit':data.controlled?'Unreserved credits':'Credits left',cfg.plan?count(r=>r.potential):data.controlled?cfg.limit-e.used:e.remaining]].map(([label,num])=>{
      const s=node('span',label)
      s.prepend(node('b',num))
      return s
    }))
  el('cost').textContent=cfg.city+' · '+cfg.persona+' · '+cfg.minimum+(cfg.maximum?'–'+cfg.maximum:'+')+' local staff · '+
    (cfg.provider==='tavily'?e.used+' of '+cfg.limit+' reserved':'Offline · No external credits')+
    ' · '+Math.max(0,cfg.target-count(r=>r.complete))+' short of complete target'
  el('problem').textContent=[...new Set(data.jobs.map(j=>j.message).filter(Boolean))].join(' · ')
  function draw(){
    const q=el('leadSearch').value.trim().toLowerCase(),facet=el('leadFilter').value
    const list=rows.filter(r=>[r.company,...Object.values(r.fields).map(f=>f.value)].join(' ').toLowerCase().includes(q)&&
      ({all:true,buyer:r.buyer,signal:r.current.length,missing:r.missing.length,workforce:valid(r.fields.workforce),
        icp:r.icp,incumbent:r.fields.canteen.value==='Confirmed canteen',review:r.research_hold,complete:r.complete,local:r.local})[facet])
    const links=el('leadFiles')
    links.replaceChildren()
    const params=new URLSearchParams({revision,digest,q,facet})
    for(const [kind,title,number] of [['inventory','Inventory',list.length],['ranked','Ranked prospects',list.filter(r=>r.local).length],
       ['complete','Fully enriched',list.filter(r=>r.complete).length]]){
      const a=node('a',title+' · '+number+' ↓')
      a.download=''
      a.href='/api/v1/research/'+run.id+'/leads/'+kind+'?'+params
      links.append(a)
    }
    const body=el('leadRows')
    body.replaceChildren()
    for(const r of list.slice(offset,offset+12)){
      const tr=node('tr',''),f=r.fields
      const cell=(label,value,extra)=>{
        const td=node('td','')
        td.dataset.label=label
        const div=node('div','')
        div.append(value)
        if(extra)div.append(node('small',extra))
        td.append(div)
        tr.append(td)
      }
      const open=node('button',r.company,'leadOpen')
      open.onclick=()=>details(r,e.weights)
      cell('Rank',r.rank?'#'+r.rank:'—')
      cell('Employer',open,display(f.industry))
      cell('Local staff',display(f.workforce),f.workforce.confidence+' confidence')
      cell('Meals',display(f.canteen),valid(f.meals)?f.meals.value:'')
      cell('Professional',display(f.buyer),r.buyer?(r.authority?'Authority documented':'Authority unconfirmed'):'')
      cell('Events',r.current.length?r.current.map(x=>x.value).join(', '):'None verified',r.signals.length?r.signals.length+(r.signals.length===1?' observation':' observations'):'')
      cell('Priority',node('b',r.score+'/100'),r.priority+' priority · '+r.confidence.toLowerCase()+' confidence')
      cell('Status',r.stage,r.coverage+'% complete'+(r.research_hold?' · Hold':' · Draft only'))
      body.append(tr)
    }
    el('leadPage').textContent=list.length?(offset+1)+'–'+Math.min(offset+12,list.length)+' of '+list.length:'No matching employers'
    el('backPage').disabled=offset===0
    el('nextPage').disabled=offset+12>=list.length
  }
  el('leadFilter').oninput=el('leadSearch').oninput=()=>{offset=0;draw()}
  el('backPage').onclick=()=>{offset-=12;draw()}
  el('nextPage').onclick=()=>{offset+=12;draw()}
  draw()
  const top=rows.filter(r=>r.local).slice(0,10)
  el('reviewNote').textContent=e.reviewed?'Reviewed for draft preparation · No sending':top.length+' shortlisted across the full run · '+top.filter(r=>r.research_hold).length+' on hold'
  const hand=el('reviewHandoff')
  hand.disabled=!top.length||!['review','partial','completed'].includes(run.state)||e.reviewed||data.history[0].id!==run.id
  hand.textContent='Review '+top.length+(top.length===1?' employer':' employers')
  hand.onclick=()=>{
    const b=dialog('Review the full shortlist')
    b.append(node('p','This records the listed evidence version for private drafts. Research holds remain. No messages will be sent.'))
    for(const r of top)b.append(node('h3','#'+r.rank+' '+r.company),node('p',display(r.fields.buyer)+' · '+r.action),
      node('small',r.research_hold?'Research hold':'Requires separate draft review'))
    const commit=node('button','Prepare reviewed handoff')
    commit.onclick=()=>review(digest)
    b.append(commit)
  }
}
