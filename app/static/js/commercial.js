// Same frozen review as the CSV and draft brief. Text nodes only, including citations.
import {excerpt,question} from './citations.js'
const get=id=>document.getElementById(id)
const node=(tag,text='',cls='')=>{
  const e=document.createElement(tag)
  e.textContent=text
  e.className=cls
  return e
}
const labels={website:'Website',address:'Workplace',industry:'Industry',buyer:'Public professional',workforce:'Local workforce',canteen:'Canteen',meals:'Other meals',attendance:'Attendance',event:'Workplace event'}
const filters=[
  ['all','All reviewed'],['top','Top ten'],['icp','Potential fit'],['workforce','Local size known'],
  ['functional','Functional or local manager'],['buyer','All named roles'],['incumbent','Confirmed canteen'],
  ['signal','Current signals'],['complete','All six fields'],['missing','Missing fields'],
  ['negative','Negative signals'],['review','Excluded or unresolved'],['inventory','Discovery inventory']
]
const day=d=>d?String(d).slice(0,10):'Undated'
const source=(url,title)=>{
  const a=node('a',title)
  try {
    const u=new URL(url)
    if(u.protocol==='https:'&&!u.username&&!u.password){
      a.href=u.href
      a.rel='noreferrer noopener'
      a.target='_blank'
    }
  } catch {}
  return a
}
const choice=(r,facet)=>({
  all:true,inventory:true,icp:r.potential,workforce:['Verified','Supported estimate'].includes(r.fields.workforce.status),
  top:r.rank&&r.rank<=10,functional:['Functional professional','Local management'].includes(r.buyer_kind),
  incumbent:r.fields.canteen.value==='Confirmed canteen',buyer:r.buyer,signal:r.current.length,complete:r.complete,
  missing:r.missing.length,review:!r.local,negative:r.signals.some(v=>v.direction==='negative')
})[facet]
const matches=(r,q)=>[r.company,...Object.values(r.fields).map(f=>f.value)].join(' ').toLowerCase().includes(q.trim().toLowerCase())
const button=(text,action,cls='secondary')=>{
  const b=node('button',text,cls)
  b.type='button'
  b.onclick=action
  return b
}
import {restore,keep} from './state.js'
export function resetPortfolio(){
  const target=get('workplaces')
  if(!target||target.hidden)return
  target.replaceChildren()
  target.hidden=true
  get('main').classList.remove('reviewed-portfolio')
  get('detail').close()
  get('body').replaceChildren()
}
function drawer(r,data,review){
  const content=get('body')
  content.replaceChildren()
  get('name').textContent=r.company
  const heading=t=>content.append(node('h3',t))
  const line=(k,v)=>{
    const p=node('p','','fact-line')
    p.append(node('strong',k),typeof v==='string'?node('span',v):v)
    content.append(p)
  }
  const f=r.fields
  content.append(node('p',r.local?'#'+r.rank+'   ·   '+r.score+'/100   ·   '+r.priority+' priority   ·   '+r.coverage+'% complete':r.stage+'   ·   '+r.decision_date,'profile-strip'))
  if(r.local){
    heading('Verified facts')
    line('Employer',source(f.website.value,f.website.value))
    for(const k of ['address','industry','canteen','meals','buyer'])line(labels[k],f[k].value)
    if(r.buyer)line('Role scope',r.buyer_kind+' · authority unverified')
    if(f.meals.ref)line('Meal scope',f.meals.scope+' · '+(f.meals.note||'Check eligibility and days.'))
    heading('Supported estimates')
    line('Assigned staff',f.workforce.value+' · '+day(f.workforce.observation_date))
    if(f.workforce.ref)line('Basis',(f.workforce.basis||f.workforce.method.split(' · ')[0])+' · '+f.workforce.confidence)
    line('Regular attendance',f.attendance.value)
  }else{
    line('Decision',r.decision)
    if(f.address.ref)line('Original address',f.address.value)
    line('Recovery',r.action)
  }
  if(r.signals.length){
    heading('Dated signals')
    for(const v of r.signals)line(v.value,v.event_date+' · '+v.age_days+' days at review · '+v.direction+' · '+(v.note||'No purchase intent inferred'))
    for(const v of r.receivers)line(v.city,v.status+' · staff unknown · separate site, unranked')
  }
  if(r.local){
    heading('Opportunity to test')
    line('Hypothesis',r.opportunity)
    line('Uncertainty',r.uncertainty)
    line('Possible objection',r.risk)
    line('Next action',r.action)
    heading('Outreach strategy')
    line('Approach',r.angle)
    content.append(node('blockquote',question(r.question)))
    if(r.rank<=10){
      if(data.engine.reviewed){
        const link=node('a','Open Outreach Studio draft →','draft-link')
        link.href='/outreach#'+new URLSearchParams({company:r.id,revision:data.ranking.revision})
        content.append(link)
      }else content.append(button('Use this top ten for drafts',()=>review(data.ranking.revision)))
      content.append(node('small','Draft only · research hold · no approval or sending'))
    }
    heading('How the score adds up')
    for(const t of r.trace)line(t.key+'  '+(t.points>0?'+':'')+t.points,t.reason)
  }
  heading('Source evidence')
  const seen=new Set()
  for(const v of r.evidence){
    const key=JSON.stringify([v.field,v.url,v.excerpt,v.observation_date,v.ref])
    if(seen.has(key))continue
    seen.add(key)
    const block=node('details')
    const title=node('summary',(labels[v.field]||v.field)+' · '+v.value+' · '+v.status)
    block.append(title,node('p',v.scope+' · '+(v.origin||'Retained')+' · '+(v.transport||v.method)),
      node('small','Observation '+day(v.observation_date)+' · retrieved '+day(v.retrieved)+' · '+v.ref),
      node('p',excerpt(v.excerpt,'Source fragment · inspect the original below.')))
    const raw=node('details','','citation')
    raw.append(node('summary','Original retained excerpt'),node('blockquote',v.excerpt))
    block.append(raw)
    if(v.note)block.append(node('p',v.note))
    block.append(source(v.url,'Open source ↗'))
    content.append(block)
  }
  if(!r.evidence.length)content.append(node('p','No accepted workplace evidence in this revision.'))
  get('detail').showModal()
  get('detail').scrollTop=0
}
export function showPortfolio(data,revision,review){
  const target=get('workplaces'),m=data.engine.portfolio
  const rows=data.engine.rows
  get('main').classList.add('reviewed-portfolio')
  target.hidden=false
  target.replaceChildren()
  get('leadResults').hidden=true
  get('evidenceMetrics').hidden=true
  get('stage').textContent='Saved regional research  ·  '+day(rows[0].as_of)
  get('history').selectedOptions[0].textContent='Reviewed portfolio  ·  '+m.reviewed+' workplaces'
  get('metrics').replaceChildren(...[
    ['Reviewed sites',m.reviewed],['Potential fit',m.potential],['Local workforce',m.coverage.workforce+' / '+m.reviewed],
    ['Functional or local roles',m.professionals],['Current signals',m.events],['Fields covered',m.fill+'%']
  ].map(([label,num])=>{const s=node('span',label);s.prepend(node('b',num));return s}))
  get('cost').textContent=m.inventory+' candidates   ·   '+m.automatic+' automatic matches   ·   '+m.complete+' with all six fields   ·   '+m.icp+' confirmed fits   ·   '+m.qualified+' qualified   ·   '+m.approved+' approved'
  get('problem').textContent=''
  const notes=node('details','','scope-notes')
  notes.append(node('summary','Research criteria and review decisions'),
    node('p',data.run.config.radius+' km research area, restricted to checked municipalities. A potential fit has a supported industry and local size of at least '+data.run.config.minimum+'. Verify attendance, meal needs and interest separately.'),
    node('p',m.previous+' previous sites, '+(m.status['Inactive site']||0)+' inactive, '+(m.status.Recovered||0)+' recovered. '+(m.status['Previous exclusion']||0)+' earlier exclusions remain on hold. '+m.addresses+' distinct addresses.'),
    node('p',m.populated+' / '+m.possible+' fields. A named public professional may be a referral. A dated event does not establish purchasing intent. Review includes analyst decisions.'))
  const toolbar=node('div','','commercial-tools')
  const search=node('input')
  search.id='companyQuery'
  search.type='search'
  search.maxLength=120
  search.placeholder='Search employers or fields'
  search.setAttribute('aria-label','Search workplaces')
  const select=node('select')
  select.id='companyFacet'
  select.setAttribute('aria-label','Filter reviewed workplaces')
  for(const [key,text] of filters)select.append(new Option(text,key))
  const link=node('a','Export CSV ↓','csv-link')
  const title=node('h2','Research priorities')
  toolbar.append(title,search,select,link)
  const bar=node('div','','commercial-bar')
  for(const [key,text] of [['all','Reviewed'],['top','Top ten'],['signal','Current signals'],['negative','Negative signals']]){
    const b=button(text,()=>{select.value=key;select.onchange()})
    b.dataset.facet=key
    bar.append(b)
  }
  const count=node('small')
  count.setAttribute('role','status')
  bar.append(count)
  const panel=node('div','','commercial-list')
  target.append(notes,toolbar,bar,panel)
  function draw(){
    const filter=select.value
    const inventory=['negative','review','inventory'].includes(filter)
    const shown=rows.filter(r=>(inventory||r.local)&&matches(r,search.value)&&choice(r,filter))
    const args=new URLSearchParams({revision,digest:data.ranking.revision,q:search.value,facet:filter==='inventory'?'all':filter})
    link.href='/api/v1/research/'+data.run.id+'/leads/'+(inventory?'inventory':'ranked')+'?'+args
    for(const b of bar.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.facet===filter))
    count.textContent=shown.length+' companies'
    panel.replaceChildren()
    const head=node('div','','company-line company-head')
    for(const s of ['Company & location','Workplace','Lunch','Public role','Priority','Next action'])head.append(node('span',s))
    panel.append(head)
    if(!shown.length)panel.append(node('p','No matches. Try another filter or search term.'))
    for(const r of shown){
      const f=r.fields
      const item=button('',()=>drawer(r,data,review),'company-line')
      item.dataset.rank=r.rank||''
      const cell=(label,main,sub)=>{
        const c=node('span')
        c.append(node('small',label,'narrow-label'),node('strong',main),node('small',sub))
        item.append(c)
      }
      cell('Employer',(r.rank?'#'+r.rank+'  ':'')+r.company,f.address.value)
      cell('Workplace',f.industry.value,'Staff  ·  '+f.workforce.value)
      cell('Lunch',f.canteen.value==='Unknown'?'Canteen unknown':f.canteen.value,f.meals.ref?f.meals.value+' · '+f.meals.scope:'')
      cell('Professional',r.buyer?f.buyer.person:'Unknown',r.buyer?f.buyer.role:'')
      cell('Priority',r.local?r.score+' / 100':'Hold',r.local?r.confidence+' confidence':r.stage)
      cell('Next action',r.action,r.signals.map(v=>v.value+' · '+v.age_days+'d').join(' / '))
      panel.append(item)
    }
  }
  const previous=restore('leads')
  if(previous?.revision===revision && previous.digest===data.ranking.revision){
    search.value=previous.search
    select.value=previous.filter
  }
  select.onchange=search.oninput=()=>{
    keep('leads',{revision,digest:data.ranking.revision,search:search.value,filter:select.value})
    draw()
  }
  draw()
}
