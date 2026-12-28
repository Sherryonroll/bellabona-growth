const el = id => document.getElementById(id)
const text = (tag, value) => {
  const item = document.createElement(tag)
  item.textContent = value
  return item
}
const facets = {
  Attractiveness: p=>[p.prospect.score>=50?'50–100':p.prospect.score>=20?'20–49':p.prospect.score?'1–19':'No points'],
  Stage: p=>[...Object.keys(p.prospect.stages).filter(k=>p.prospect.stages[k]).map(k=>k.replaceAll('_',' ')),...(p.prospect.priority?['priority']:[])],
  Evidence: p=>[p.prospect.basis],
  Industry: p=>[p.industry || 'Unknown'],
  Workforce: p=>[p.staff.confidence],
  Buyer: p=>[p.buyer.person?'Identified':'Unknown'],
  Signal: p=>Object.keys(p.signals).length?Object.keys(p.signals):['None verified'],
  Lunch: p=>[p.lunch],
  Confidence: p=>[p.confidence],
  Missing: p=>[...new Set([...p.missing,...p.prospect.missing])],
  Eligibility: p=>[p.tier]
}
export function researchOrder(a,b) {
  const x=a.commercial.research,y=b.commercial.research
  return Number(!x.maximum)-Number(!y.maximum)||y.priority-x.priority||a.domain.localeCompare(b.domain,'de')
}
export function matches(p) {
  return [...el('facets').querySelectorAll('select')].every(s=>!s.value || facets[s.name](p).includes(s.value))
}
export function preview(form) {
  const total=[...form.querySelectorAll('[name^=weight_]')].reduce((sum,i)=>sum+i.valueAsNumber,0)
  el('preview').textContent='Up to '+(12+form.elements.target.valueAsNumber*5)+' reservations before retries · Separate worker authorization required. Weights total '+total+'/100.'
}
export function overview(data, revision, open, refresh) {
  const {run,rows,ranking,pilot}=data
  el('opportunities').hidden=el('downloads').hidden=!run
  el('facets').replaceChildren()
  el('exports').replaceChildren()
  el('researchNext')?.remove()
  if(!run) return
  const list=rows.map(r=>r.commercial)
  for(const [label,values] of Object.entries(facets)){
    const field=text('label',label)
    const select=document.createElement('select')
    select.name=label
    select.append(new Option('All',''))
    for(const value of [...new Set(list.flatMap(values))].sort()) select.append(new Option(value,value))
    select.onchange=refresh
    field.append(select)
    el('facets').append(field)
  }
  for(const [key,title] of Object.entries(data.register?{prospects:'Prospect comparison'}:data.market?{inventory:'Screening inventory'}:{all:'All companies',eligible:'Eligible only',ready:'Export ready',top:'Top ten',dictionary:'Field dictionary'})){
    const link=text('a',title)
    const weights=['need','demand','support','timing','buyer','overlap'].map(k=>ranking.weights[k]).join(',')
    link.href='/api/v1/research/'+run.id+'/export/'+key+'?'+new URLSearchParams({revision,ranking:ranking.revision,weights})
    link.download=''
    el('exports').append(link)
  }
  if(data.assessment?.edition){
    const link=text('a','Reviewed assessment')
    link.href='/api/v1/research/'+run.id+'/export/assessment?'+new URLSearchParams({revision,ranking:ranking.revision,weights:['need','demand','support','timing','buyer','overlap'].map(k=>ranking.weights[k]).join(',')})
    link.download=''
    el('exports').append(link)
  }
  document.querySelector('.focus-list h2').textContent=data.register?'Research priorities':'Commercial shortlist'
  if(data.verification && pilot.limited) el('stage').textContent='Usage check cooling down · dispatch blocked'
  if(data.register){
    el('progress').textContent='Retained research only · '+rows.length+' records · '+rows.filter(r=>r.eligible).length+' commercially eligible · 0 qualified'
    el('shortlist').replaceChildren(text('strong','Priority research · separate from commercial eligibility'))
    for(const r of rows.filter(r=>r.priority).slice(0,3)){
      const button=text('button',r.name+' · '+r.prospect.score+'/100')
      button.append(text('small',r.prospect.strongest))
      button.onclick=()=>open(r)
      el('shortlist').append(button)
    }
    el('clusters').replaceChildren(text('strong','Core city only'),text('p','Address and postal evidence can guide research. No service commitments.'))
    el('cost').prepend('Workforce-first · '+pilot.reserved+' reserved · '+pilot.measured+' reported · '+(pilot.closed?'Closed':'Supervised')+' / ')
    return
  }
  const short=rows.filter(r=>r.commercial.shortlist)
  el('progress').textContent=rows.filter(r=>r.commercial.statuses.export_ready).length+' of 50 export ready · '+ranking.eligible+' commercially eligible · '+ranking.shortfall+' shortlist places open · 0 of 20 qualified in 30 days'
  el('shortlist').replaceChildren(...short.map(r=>{
    const p=r.commercial
    const item=text('button',p.shortlist+'   '+p.name+'   ·   '+p.score+'/100')
    item.append(text('small',p.why),text('small','Hypothesis · '+p.hypothesis+' · '+p.next))
    item.onclick=()=>open(r)
    return item
  }))
  if(!short.length) el('shortlist').append(text('strong','No sites clear the eligibility checks yet.'),
    text('p','Review local staffing, workplace evidence and lunch coverage in the ranking below.'))
  const next=rows.filter(r=>r.commercial.research.maximum).sort(researchOrder)[0]
  if(next){
    const p=next.commercial, plan=p.research
    const band=document.createElement('section')
    band.id='researchNext'
    const heading=text('div','')
    const clue=p.staff.level==='C'?p.staff.original+' · historical':
      p.capacity.value || [p.staff.original,p.address.value].filter(Boolean).join(' · ') || plan.factors[0].reason
    heading.append(text('small','Next research priority · '+plan.priority+'/100'),
      text('h2',p.name),text('p',clue))
    const action=text('div','')
    action.append(text('strong',plan.next),text('p',p.tier+' · Fit '+p.score+'/100 · '+p.completeness+'% complete'),
      text('small',p.confidence+' confidence · '+(p.eligible?'Eligible':'Not eligible')))
    const button=text('button','Preview plan · ≤ '+plan.maximum+' credits')
    button.onclick=()=>open(next)
    band.append(heading,action,button)
    document.querySelector('.tracker').before(band)
  }
  el('clusters').replaceChildren(...ranking.clusters.map(c=>{
    const item=document.createElement('details')
    item.append(text('summary',c.area+' · '+c.companies.length+' sites · '+(c.minimum?'≥ '+c.minimum+' staff':'Staff unknown')),
      text('p',c.companies.join(' · ')))
    return item
  }))
  if(!ranking.clusters.length) el('clusters').append(text('strong','Waiting for verified addresses'))
  const last=rows.flatMap(r=>r.document.pages.map(p=>p.retrieved)).sort().at(-1)
  el('progress').append(text('small','Last extract '+(last?.slice(0,10)||'unknown')+' · Assessed '+ranking.asof+' · '+ranking.version))
  if(pilot) el('cost').prepend('S4 allocation · '+pilot.reserved+' of '+pilot.ceiling+' reserved · '+pilot.measured+' reported'+(pilot.closed?' · Closed':'')+'   /   ')
}
export function publicBreakdown(body,q,source) {
  body.append(text('h3','Prospect attractiveness · '+q.score+'/100 · '+q.version),
    text('p',q.basis+' · '+q.confidence+' confidence · Service '+q.service),
    text('p',q.strongest),text('p','Risk · '+q.risk),text('strong',q.question))
  for(const [label,c] of Object.entries(q.components)){
    const row=text('p',label.charAt(0).toUpperCase()+label.slice(1)+'   '+c.points+'/'+c.cap)
    row.className='component'
    const meter=document.createElement('meter')
    meter.max=c.cap||1
    meter.value=c.points
    meter.setAttribute('aria-label','Prospect '+label)
    row.append(meter,text('small',c.reason))
    for(const ref of c.references) row.append(' ',source({...ref,title:'Evidence '+ref.ref.slice(0,7)}))
    body.append(row)
  }
  const questions=document.createElement('details')
  questions.append(text('summary','Open sales questions · simulation only'))
  for(const value of Object.values(q.questions)) questions.append(text('p',value))
  body.append(questions)
}
export function breakdown(body,p,source) {
  publicBreakdown(body,p.prospect,source)
  body.append(text('p',p.tier+' · '+p.completeness+'% complete · '+p.confidence+' confidence'),
    text('h3','Commercial score · '+p.score+'/100'))
  for(const [label,c] of Object.entries(p.components)){
    const row=text('p',label.charAt(0).toUpperCase()+label.slice(1)+'   '+c.points+'/'+c.cap)
    row.className='component'
    const meter=document.createElement('meter')
    meter.max=c.cap||1
    meter.value=c.points
    meter.setAttribute('aria-label',label)
    row.append(meter,text('small',c.reason))
    for(const ref of c.references) row.append(' ',source({...ref,title:'Evidence '+ref.ref.slice(0,5)}))
    body.append(row)
  }
  body.append(text('p',p.why),text('p','Hypothesis · '+p.hypothesis),text('p','Next check · '+p.next),
    text('small','Missing · '+(p.missing.join(', ')||'No core gaps')),
    text('p','Workforce '+p.staff.level+' · '+p.staff.basis),
    text('p','Lunch · '+p.lunch))
  const states=p.statuses
  body.append(text('p',[states.research_candidate?'Research candidate':'Review status',p.prospect.stages.potential?'Potential customer':'Fit unresolved or excluded',
    states.research_complete?'Research complete':'Research incomplete',states.buyer_verified?'Relevant professional verified':'Buyer unresolved',
    states.authority?'Authority documented':'Authority unconfirmed',states.export_ready?'Export ready':'Outside final list'].join(' · ')))
  for(const c of p.contacts) body.append(text('p',c.value+' · '+c.classification+' · '+c.scope+' · '+(c.department||c.role_family||'Check remit')),source(c))
  for(const c of p.observations) body.append(text('p',c.value+' · '+c.scope+' · '+c.status),source(c))
  for(const c of p.branches) body.append(text('p',c.value+' · Separate site, staffing unassigned'),source(c))
  for(const c of p.groups.policy||[]) body.append(text('p',c.value+' · Check date and relevance'),source(c))
  if(p.capacity.value) body.append(text('p',p.capacity.value+' · Workload only'),source(p.capacity))
  for(const c of Object.values(p.signals)) body.append(text('p',c.value+' · '+c.interpretation))
}

export function researchPlan(body,p,source){
  const plan=p.research
  const box=text('section','')
  box.className='plan-summary'
  box.append(text('strong','Research priority '+plan.priority+'/100 · Fit '+p.score+'/100'),
    text('p',plan.assessment+' · '+p.confidence+' confidence · '+p.completeness+'% complete'),
    text('p',plan.next),text('small','Dry run · 0 spent · Up to '+plan.maximum+' reservations proposed'))
  if(plan.query) box.append(text('blockquote',plan.query))
  const why=text('details','')
  why.append(text('summary','Why this priority?'))
  for(const f of plan.factors) why.append(text('p','+'+f.points+' · '+f.reason))
  box.append(why)
  body.append(box)
  if(p.indicators.length){
    const signals=text('details','')
    signals.append(text('summary','Workforce evidence · '+p.indicators.length+' observations'))
    for(const x of p.indicators){
      signals.append(text('p',x.type+' · '+x.value+' · '+x.status),
        text('small',[x.method,x.reported||x.context_year,x.location,'Retrieved '+x.retrieved.slice(0,10)].filter(Boolean).join(' · ')),
        source({url:x.url,title:'Inspect source'}))
    }
    body.append(signals)
  }
  const panel=text('details','')
  panel.append(text('summary','Research plan · '+plan.categories.filter(x=>x.status!=='Supported').length+' of 8 areas open'))
  for(const x of plan.categories){
    const item=text('details','')
    item.append(text('summary',x.label+' · '+x.status+' · '+x.maximum+' credits'),
      text('p',x.known))
    if(x.options.length){
      item.append(text('small',x.reason+' '+(x.maximum?'One search plus one optional extract.':'Deferred.')))
      for(const q of x.options) item.append(text('small',q.source+' · '+q.language),text('blockquote',q.query))
    }
    panel.append(item)
  }
  body.append(panel)
}
