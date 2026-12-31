import {keep,restore} from './state.js'
const root=document.querySelector('#target95'), route=location.pathname
const leads=route==='/research', desk=route==='/outreach', wide=leads||desk
let state,profile,busy=false,epoch=0,detailId,filter=restore('filter95'+route)||'All',query='',limit=15
const text=(v)=>v==null||v===''?'Unknown':String(v)
const make=(tag,label,cls)=>{
  const e=document.createElement(tag)
  if(label!=null)e.textContent=label
  if(cls)e.className=cls
  return e
}
const group=(...children)=>{const box=make('div',null,'t-row');box.append(...children);return box}
const note=v=>make('p',v)
const small=v=>make('small',v)
const title=v=>make('h3',v)
const button=(name,action,primary=false)=>{
  const b=make('button',name,primary?'':'secondary')
  b.type='button'; b.onclick=action;return b
}
function fold(name,open=false){
  const box=make('details')
  box.open=open;box.append(make('summary',name));return box
}
const input=(label,value,opts=null,type='text')=>{
  const l=make('label',label)
  const el=make(opts?'select':type==='area'?'textarea':'input')
  if(opts)for(const opt of opts)el.add(new Option(opt,opt))
  else if(type!=='area')el.type=type
  if(type==='checkbox')el.checked=value
  else el.value=value??''
  if(type==='number')el.min=0
  el.setAttribute('aria-label',label)
  if(type==='checkbox'){l.className='t-check';l.prepend(el)}else l.append(el)
  l.field=el
  l.read=()=>type==='checkbox'?el.checked:type==='number'?el.valueAsNumber:el.value
  return l
}
const grid=(...children)=>{const box=group(...children);box.className='t-grid';return box}
const flash=make('p',null,'t-flash')
flash.setAttribute('role','status')
// Protect in-progress edits when switching markets, navigating away or closing a detail.
const unsaved=()=>root.querySelector('#company95 .t-dirty,#company95 [data-editing]')
window.addEventListener('beforeunload',event=>{
  if(unsaved()){event.preventDefault();event.returnValue=true}
})
root.addEventListener('click',event=>{
  const b=event.target.closest('button')
  if(!b||!unsaved()||b.dataset.tab||/^Save (message |verification)/.test(b.textContent))return
  if(!confirm('Discard unsaved workplace or message edits?')){
    event.preventDefault()
    event.stopImmediatePropagation()
  }else{
    root.querySelector('#company95 .t-dirty')?.remove()
    root.querySelector('#company95 [data-editing]')?.removeAttribute('data-editing')
  }
},true)
function warn(msg){flash.textContent=msg;flash.scrollIntoView({block:'nearest'})}
async function request(action='view',extra={},done){
  if(busy&&action!=='view')return
  if(['plan','apply','load','city','reset','import','leave','practice'].includes(action))runFilter=''
  const turn=++epoch
  busy=true;root.setAttribute('aria-busy','true')
  flash.textContent='Checking local campaign…'
  try{
    const options=action==='view'?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name=csrf]').content},
      keepalive:action==='invalidate',body:JSON.stringify({action,serial:state.serial,revision:state.revision,id:detailId,...extra})}
    const res=await fetch('/api/v1/targets',{...options,signal:AbortSignal.timeout(14000)}),data=await res.json()
    if(turn!==epoch)return
    if(!res.ok){
      const error=data.error?.message||'Review your inputs and reload.'
      if(action==='verify'&&validationFeedback&&data.error?.code==='campaign'){
        flash.textContent=''
        validationFeedback(error)
        return
      }
      throw Error(error)
    }
    const moved=state&&state.revision!==data.revision
    state=data;profile=data.profile
    flash.textContent=''
    if(['practice','reset','import','load','city','leave','plan'].includes(action)){
      filter='All';query=''
      keep('filter95/research','All')
      keep('filter95/outreach','All')
      keep('workspace',false)
    }
    if(leads&&['practice','reset','import','city','leave'].includes(action))selectTab('Leads')
    if(moved&&action!=='view'){location.reload();return}
    if(done)done()
    else paint()
  }catch(e){if(!flash.isConnected)root.append(flash);warn(e.name==='TimeoutError'?'Local response timed out. Refresh to check the saved state before retrying.':e.message)}
  finally{if(turn===epoch){busy=false;root.removeAttribute('aria-busy')}}
}
function chips(p){
  const labels={minimum:'Local min',maximum:'Local max',onsite:'On site',globalMin:'Global min',globalMax:'Global max',score:'Score ≥',coverage:'Evidence % ≥',excludeFull:'Exclude sufficient service',verified:'Verified site',named:'Named buyer',authority:'Authority',freshness:'Age limit (days)'}
  const all=Object.entries(p).filter(([k,v])=>!['city','persona','practice','weights'].includes(k)&&
    (k==='minimum'||k==='area'||k==='radius'&&p.area==='Bounded towns'||k!=='radius'&&String(v)!==String(state.original[k])))
  return group(...all.map(([k,v])=>make('span',(labels[k]||k)+(v===true?'':' · '+(Array.isArray(v)?v.join(', '):v)),'t-chip')))
}
const tabs=['Leads','Targeting','Discover','Simulation']
let tab=location.hash==='#targets'?'Targeting':tabs.find(n=>location.hash==='#'+n)||'Leads'
let progressTimer,validationFeedback,runFilter=''
function selectTab(name){
  tab=name
  history.replaceState(null,'',location.pathname+location.search+'#'+name)
  for(const item of root.querySelectorAll('[data-pane]'))item.hidden=item.dataset.pane!==name
  for(const item of root.querySelectorAll('[data-tab]'))item.setAttribute('aria-pressed',String(item.dataset.tab===name))
  document.querySelector('#offline951').hidden=name!=='Simulation'
  document.querySelector('#publication951').hidden=name!=='Leads'
  if(name==='Discover')root.querySelector('#pane-Discover').refreshMarkets?.()
  if(name==='Simulation')document.querySelector('#demoOptions').open=true
}
function paint(){
  clearTimeout(progressTimer)
  const p=profile,m=state.metrics
  if(['Starting','Running','Stopping'].includes(state.live?.state)&&!state.detail&&route!=='/creative'){
    const poll=()=>{
      if(!busy&&!document.hidden&&(!leads||['Discover','Leads'].includes(tab))&&!root.contains(document.activeElement))request()
      else progressTimer=setTimeout(poll,4000)
    }
    progressTimer=setTimeout(poll,4000)
  }
  if(route==='/'){
    const main=document.querySelector('#main')
    if(main.dataset.revision!==state.revision)return
    document.querySelector('.pipeline-label h2').textContent=p.practice?'Practice pipeline':'Campaign pipeline'
    document.querySelector('.pipeline-label span').textContent=p.practice?'Fictional only':p.city+' · saved evidence'
    const values=[m.total,m.local,m.identified,m.qualified]
    const labels=['Discovered','Verified sites','Named buyers','Qualified']
    document.querySelectorAll('.pipeline li').forEach((line,i)=>{
      line.querySelector('span').textContent=labels[i];line.querySelector('b').textContent=values[i];line.title=labels[i]
    })
    document.querySelector('#coverage').textContent=m.local+' verified workplaces from '+m.total+' records. '+m.ready+' ready for outreach review.'
    document.querySelector('#nextAction').textContent=m.total?'Review evidence holds in Leads. Matching does not establish interest.':'Choose Discover or try an offline simulation.'
    const notes=document.querySelectorAll('.stages p')
    if(notes[0])notes[0].textContent=(m.total-m.local)+' without an accepted local workplace. Named buyers are counted only at verified sites.'
    if(notes[1])notes[1].textContent='Qualification needs verified fit, a named buyer and genuine interest. Simulation contributes zero.'
    const select=document.querySelector('#city')
    for(const n of state.markets)if(![...select.options].some(o=>o.value===n))select.add(new Option(n,n),select.options.length-1)
  }
  const bar=group(title((p.practice?'Fictional practice':'Saved research')+' · '+p.city+' · '+p.persona),small((state.name||'Working profile')+' · '+state.campaignId.slice(0,8)))
  root.replaceChildren(bar,flash)
  if(route==='/creative'){
    root.append(chips(p),small('Use '+p.city+' campaign · review local copy before rendering. Delivery coverage is unverified.'),button('Use campaign in a new proposal',()=>{
      const form=document.querySelector('#conceptBrief')
      if(!form||form.inert)return warn('Wait for the catalogue and current proposal to finish.')
      const fields=form.elements
      const city=({Nuremberg:'Nürnberg',Munich:'München',Cologne:'Köln','Frankfurt am Main':'Frankfurt'})[p.city]||p.city
      const buyer=['Office Manager','HR Manager','Facilities Manager','Finance Manager'][state.personas.indexOf(p.persona)]
      if(!buyer||![...fields.city.options].some(o=>o.value===city))return warn('This market or buyer is outside the proposal catalogue. No change.')
      if(!confirm('Replace proposal city, buyer and industry? Existing concepts and artwork are preserved.'))return
      fields.city.value=city
      fields.buyer.value=buyer
      fields.buyer.dispatchEvent(new Event('change'))
      const industry=p.industries.join(', ')||'Cross-industry'
      fields.industry.value=industry.length<=65?industry:p.industries[0]
      fields.instructions.value=[p.pattern!=='Any'?p.pattern:'',...p.signals].filter(Boolean).join(', ').slice(0,150)
      document.querySelector('#proposals').open=true
      form.scrollIntoView({block:'center'})
      warn('Review the objective and pain point before generation.'+(industry.length>65?' First selected industry only.':''))
    }),button('Use campaign in current brief',()=>{
      const city=document.querySelector('#city'),buyer=document.querySelector('#persona')
      const target=['Office Manager','HR Manager','Facilities Manager','Finance Manager','Managing Director','Procurement'][state.personas.indexOf(p.persona)]
      const match=(el,values)=>[...el.options].find(o=>values.includes(o.value))?.value
      const c=match(city,[p.city,({Nuremberg:'Nürnberg',Munich:'München',Cologne:'Köln','Frankfurt am Main':'Frankfurt'})[p.city]]),b=match(buyer,[p.persona,target])
      if(!c||!b)return warn('This brief catalogue does not support that city or persona. No change.')
      if(!confirm('Replace city and buyer in the current editable brief? Existing renders stay unchanged.'))return
      for(const [el,v] of [[city,c],[buyer,b]]){el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}))}
      warn('Applied city and buyer. Review the hook for '+(p.industries.join(', ')||'all industries')+' before rendering.')
    }))
    return
  }
  const metrics={total:p.practice?'Fictional':'Saved',matching:'Matching',research:'Need data',excluded:'Excluded',buyers:'Matched buyers',ready:'Ready for review',approved:'Private approvals',qualified:'Genuine qualified'}
  const counts=make('div',null,'t-counts')
  for(const [k,v] of Object.entries(metrics)){
    const item=make('div');item.append(make('b',m[k]),small(v));counts.append(item)
  }
  if(!leads)root.append(counts,chips(p))
  if(!wide){
    const link=make('a','Configure target customer →');link.href='/research#targets'
    root.append(group(link,small(m.gaps+' incomplete records · current targeting only. Published run below stays unchanged.')))
    return
  }
  const modes=group(button(p.practice?'Return to saved research':'Offline simulation · five cases',()=>request(p.practice?'leave':'practice')),
    button('Reset to original assessment',()=>request('reset')))
  if(p.practice)modes.append(small('Fictional evidence only · no acquisition credit'))
  let content=root
  if(leads){
    const navigation=group()
    navigation.classList.add('t-tabs')
    const panes=tabs.map(name=>{
      const b=button(name,()=>selectTab(name))
      const pane=make('section',null,'t-pane')
      pane.id='pane-'+name;pane.dataset.pane=name;b.dataset.tab=name
      pane.setAttribute('aria-label',name)
      b.setAttribute('aria-controls',pane.id)
      navigation.append(b)
      return pane
    })
    root.prepend(navigation)
    root.append(...panes)
    content=panes[0]
    bar.append(button('Edit targeting',()=>selectTab('Targeting')))
    content.append(counts,small('Matches meet filters. Qualification requires verified fit, a named buyer and genuine interest.'))
    if(!m.total)content.append(title('No saved companies here yet'),group(button('Prepare fresh research',()=>selectTab('Discover')),button('Try simulation',()=>selectTab('Simulation'))))
    configure(panes[1])
    order(panes[2])
    const sim=panes[3]
    sim.append(title('Fictional practice · zero live credits'),small('Cases use a separate workspace. No genuine leads, calls or sends.'),modes)
    const cases=grid()
    for(const [id,label] of Object.entries({A:'Missing evidence verification',B:'Fully eligible prospect',C:'Partial catering coverage',D:'Refusal and suppression',E:'Conflicting evidence',draft:'Outreach preparation and approval'})){
      cases.append(button(label,()=>{
        keep('case951',id)
        if(!p.practice)request('practice',{},()=>{paint()})
        else {selectTab('Leads');paint()}
      }))
    }
    sim.append(cases,small('For the conflict exercise, record a contrary canteen finding for Cedar Demo. Use the simulated research form below to explore a new order.'))
    selectTab(tab)
    const chosen=restore('case951')
    if(chosen&&p.practice){
      keep('case951',null)
      if(chosen==='draft')location.href='/outreach#target=B'
      else setTimeout(()=>open(chosen),0)
    }
  }else{
    root.append(modes,note('Campaign shortlist · private only. Prepare six messages here. The original published sequences below stay separate.'))
  }
  const list=desk?fold(p.practice?'Practice drafts · campaign shortlist':'Outreach shortlist',true):make('div',null,'t-list')
  const search=input('Find company',query)
  const options=['All','Match','Match + research','Research','Excluded','Ready for outreach review','Research required','Blocked','Suppressed','Missing buyer','Previously drafted','Needs review · stale','Approved']
  const view=input('Show',filter,options)
  const results=make('div')
  search.field.oninput=()=>{query=search.read();limit=15;rows()}
  view.field.onchange=()=>{filter=view.read();keep('filter95'+route,filter);limit=15;rows()}
  const detail=make('div');detail.id='company95'
  list.append(group(search,view),detail,results)
  if(runFilter)list.prepend(button('Show entire market',()=>{runFilter='';paint()}))
  content.append(list)
  function rows(){
    const visible=state.rows.filter(r=>(!runFilter||r.researchRun===runFilter)&&r.company.toLowerCase().includes(query.toLowerCase())&&
      (['All',r.bucket,r.status,r.draft].includes(filter)||filter==='Match + research'&&r.bucket!=='Excluded'||filter==='Missing buyer'&&!r.buyer||filter==='Previously drafted'&&r.draft!=='Not generated'))
    results.replaceChildren(small(visible.length+' results · '+m.gaps+' lack at least one of the six research fields. Rank is across the full market.'))
    if(m.total&&!visible.length)results.append(note('No records in this view. Clear filters, check geography or prepare research.'))
    if(m.total&&!m.matching){
      const causes={}
      for(const row of state.rows)for(const reason of row.reasons)causes[reason]=(causes[reason]||0)+1
      results.append(note('No confirmed matches. '+Object.entries(causes).map(([k,v])=>k+' · '+v).join(' / ')+'. Missing evidence remains unknown. Review the corresponding source or adjust the criteria.'))
    }
    for(const r of visible.slice(0,limit)){
      const line=make('div',null,'t-result')
      const company=make('div')
      company.append(make('strong','#'+r.rank+'  '+r.company),small([r.industry||'Industry unknown',r.address||'Site unverified',r.staff?r.staff+(r.high&&r.high!==r.staff?'–'+r.high:'')+' local · '+r.staffSource:'Staff unknown','Canteen · '+r.meal].join(' · ')))
      const grade=make('div')
      grade.append(make('b',r.score+' pts · '+r.coverage+'% evidence'),small('Previously '+text(r.previous.score)+' pts · #'+text(r.previous.rank)))
      const result=make('div')
      result.append(badge(r),small([r.bucket,r.gaps.length?r.gaps.length+' missing':'6 fields present',r.buyer?'Named buyer':'Buyer missing',r.verified?'Human review ×'+r.verified:'','Profile · '+r.draft].filter(Boolean).join(' · ')))
      line.append(company,grade,result,button(desk?'Open sequence':'Review & verify evidence',()=>open(r.id)))
      results.append(line)
    }
    if(visible.length>limit)results.append(button('Show more',()=>{limit+=30;rows()}))
  }
  rows()
  if(state.detail)inspect(detail)
  if(location.hash==='#targets'&&!state.detail)root.scrollIntoView()
}
function badge(r){
  return make('strong',r.status,'t-'+(r.ready?'green':r.status==='Research required'?'amber':'red'))
}
function configure(container){
  const p=profile,config=make('div',null,'t-pane')
  config.append(small('Filter existing research or rescore its priority. Both are local and cost zero credits. Changes can invalidate earlier approvals.'),chips(p))
  const controls={},weights={}
  function field(k,label,opts){
    const type=typeof p[k]
    return controls[k]=input(label,p[k],opts,type==='boolean'?'checkbox':type==='number'?'number':'text')
  }
  function checks(k,items,label){
    const box=make('fieldset');box.append(make('legend',label))
    const options=items.map(v=>input(v,p[k].includes(v),null,'checkbox'))
    box.append(group(...options));controls[k]={read:()=>items.filter((_,i)=>options[i].read())}
    return box
  }
  const advanced=fold('Workplace, signals & evidence quality')
  const scoring=fold('Scoring weights & ranking comparison')
  const sum=make('strong')
  function total(){
    const n=Object.values(weights).reduce((a,l)=>a+l.read(),0)
    sum.textContent='Total '+n+' / 100'
    return n
  }
  for(const k in p.weights){
    const f=weights[k]=input(k,p.weights[k],null,'number')
    f.field.oninput=total
  }
  total()
  function apply(recalculate){
    const values=Object.fromEntries(Object.entries(controls).map(([k,l])=>[k,l.read()]))
    const w=recalculate?Object.fromEntries(Object.entries(weights).map(([k,l])=>[k,l.read()])):p.weights
    if(recalculate&&total()!==100)return warn('Weights must total 100.')
    request('apply',{profile:{...p,...values,weights:w}},()=>{filter=values.unknown==='Strict'?'Match':values.unknown==='Include for research'?'Match + research':'All'
      keep('filter95'+route,filter);query='';paint();warn('Local results updated · 0 provider credits')})
  }
  scoring.append(grid(...Object.values(weights)),group(sum,button('Normalize',()=>{
    const n=total()
    if(!(n>0)||Object.values(weights).some(l=>l.read()<0))return warn('Use positive total weights.')
    let a=0
    for(const l of Object.values(weights)){const before=Math.round(a);a+=100*l.read()/n;l.field.value=Math.round(a)-before}
    total()
  }),button('Reset original weights',()=>{for(const k in weights)weights[k].field.value=state.original.weights[k];total()}),
    button('Recalculate rankings',()=>apply(true),true)),small('Recalculate applies both filters and weights. Scores prioritize research. They cannot qualify a buyer.'))
  advanced.append(grid(field('maximum','Maximum local staff'),field('globalMin','Company minimum'),field('globalMax','Company maximum'),
    field('onsite','Minimum regular attendance'),field('pattern','Work pattern',['Any',...state.options.pattern]),
    field('coverage','Minimum evidence %'),field('score','Minimum lead score'),field('freshness','Source age limit · days'),
    field('unknown','Unknown data',['Research','Include for research','Strict']),field('radius','Town boundary · km (1–25)')),
    group(field('verified','Verified site'),field('named','Named buyer'),field('roleMatch','Match professional role'),field('authority','Verified buyer authority')),
    checks('signals',state.signals,'Commercial signals · any selected'),
    small('Zero removes numeric limits. Global headcount, schedules and attendance counts often need human evidence. Strict excludes unknowns and requires verified counts when filtering local size. Include for research keeps them in the review queue. Bounded towns uses conservative Nuremberg municipality limits, not site distances.'))
  const saved=fold('Save & compare profiles')
  const names=Object.keys(state.profiles),name=input('Profile name',state.name),pick=input('Saved profile',names[0],names)
  const comparison=make('div')
  const commit=op=>request(op,{name:name.read(),old:pick.read()})
  saved.append(group(name,button('Save current profile',()=>commit('save'))),small('Save applied filters and weights. Use a new name to preserve an earlier version.'))
  if(names.length){
    const compare=()=>{
      const q=state.profiles[pick.read()]
      comparison.replaceChildren(note('Updated '+new Date(q.updated).toLocaleString()))
      for(const k in p)if(JSON.stringify(p[k])!==JSON.stringify(q.profile[k]))comparison.append(small(k+' · active '+JSON.stringify(p[k])+' → saved '+JSON.stringify(q.profile[k])))
    }
    pick.field.onchange=compare
    saved.append(group(pick,button('Load',()=>request('load',{name:pick.read()})),button('Rename',()=>commit('rename')),button('Duplicate',()=>commit('duplicate')),button('Compare',compare)),comparison)
    compare()
  }
  config.append(grid(field('city','Campaign market',[...new Set(['Nuremberg','Leipzig','Hamburg','Berlin','Munich',...state.markets,p.city])]),
    field('area','Area',['Approved area','Core city','Bounded towns']),field('persona','Target buyer',state.personas),
    field('minimum','Minimum local staff'),field('canteen','Catering',['Any',...state.options.canteen.filter(x=>x!=='Contradictory')])),
    checks('industries',state.sectors,'Industries · any selected'),group(field('excludeFull','Exclude only confirmed sufficient service')),
    advanced,group(button('Apply filters',()=>apply(false),true),button('Clear all filters',()=>request('apply',{profile:{...state.original,minimum:0,city:p.city,persona:p.persona,practice:p.practice,weights:p.weights}})),small('Local only · no credits')),scoring,saved)
  for(const r of state.rows.filter(r=>r.score!==r.previous.score||r.rank!==r.previous.rank).slice(0,10))
    scoring.append(small(r.company+' · #'+text(r.previous.rank)+' → #'+r.rank+' · '+text(r.previous.score)+' → '+r.score+' points'))
  container.append(config,group(button('View leads · '+state.metrics.matching+' matches',()=>selectTab('Leads')),button('Reset to original assessment',()=>request('reset'))))
}
function open(id){
  detailId=String(id)
  request('detail',{id:detailId})
}
function update(action,extra={}){
  const binding=state.rows.find(i=>i.id===detailId)?.binding
  request(action,{...extra,binding},()=>setTimeout(()=>open(detailId),0))
}
function inspect(box){
  const r=state.rows.find(i=>i.id===detailId),d=state.detail
  if(!r)return
  box.className='t-detail'
  box.append(group(title(r.company),badge(r),button('Close',()=>{state.detail=null;paint()})),note(text(r.address)),
    small([r.bucket,r.score+' / 100',r.coverage+'% complete',r.opportunity?'Meal opportunity supported':'Check meal relevance',
           r.authority?'Authority confirmed':'Target authority unconfirmed',r.qualified?'Qualified':'No genuine qualification'].join(' · ')))
  box.append(small('Buyer · '+text(r.buyer)+' · '+text(r.role)+' · '+(r.roleMatch?'Role matches':'Check role for '+profile.persona)),
    small('Observed signals · '+(r.signals.join(', ')||'None established')+' · '+text(d.decision)))
  const labels={website:'Company website',address:'Workplace address',workforce:'Local workforce',industry:'Industry',canteen:'Existing canteen',buyer:'Named professional',attendance:'Regular attendance',authority:'Authority for '+profile.persona,clearance:'Internal clearance',coverage:'Meal coverage',hours:'Opening hours',provider:'Incumbent service',global:'Company workforce',interest:'Buyer interest'}
  const name=k=>labels[k]||k
  const operator=v=>v===state.operator?'You · authenticated operator':'Authenticated operator'
  const saved=d.saved
  const impact=make('div',null,'t-pane')
  impact.append(title('Impact on outreach readiness'),note('Current targeting profile · '+r.draft),
    small('A · Six research fields · '+r.coverage+'% complete. Field coverage can include estimates. It does not confirm authority or commercial fit.'),
    small('B · Target criteria · '+r.bucket+(r.reasons.length?' · '+r.reasons.join(', '):'')),
    small('C · Outreach · '+(r.ready?'Research checks completed. Ready for human outreach review. No outstanding research holds.':r.status)),
    small('D · Genuine qualification · '+(r.qualified?'Verified':profile.practice?'Not applicable to fictional practice':'Not established')),
    small('E · Human approval · '+(r.draft==='Approved'?'Approved for private review':'No current approval')+' · no sending'))
  if(saved){
    const link=make('a','Open saved sequence →')
    link.href='/outreach#company='+encodeURIComponent(r.id)+'&revision='+encodeURIComponent(saved.revision)
    box.append(group(make('strong','Saved assessment sequence · '+saved.status+' · '+saved.count+'/6'),link))
  }else if(!profile.practice)box.append(small('No linked assessment sequence for this reviewed source and buyer.'))
  box.append(impact)
  const latest=d.events.at(-1)
  if(latest){
    const result=make('div',null,'t-success')
    result.append(make('strong','Verification recorded · '+name(latest.field)+' · '+latest.value),
      note('Evidence '+latest.before.coverage+'% → '+latest.after.coverage+'% · Score '+latest.before.score+' → '+latest.after.score),
      small('Resolved holds · '+(latest.resolved.join(', ')||'none')),small('Remaining blockers · '+(r.holds.join(', ')||'none')),
      small(r.ready?'Next · review the current messages in Outreach Studio.':r.status==='Suppressed'?'Stop · suppression cannot be overridden.':'Next · review the open checks below.'))
    box.append(result)
  }
  const facts=make('div',null,'t-pane')
  facts.append(title('Existing evidence'))
  const factsGrid=grid()
  for(const k of ['canteen','hours','coverage','provider']){
    const v=d.fields[k],cell=make('div')
    cell.append(make('strong',name(k)),note(v?.conflict?'Conflicting':text(v?.value)),small('Evidence source · '+(v?.source||v?.url||v?.origin||'No accepted source')),
      small('Verification date · '+(v?.date||'Not human verified')))
    factsGrid.append(cell)
  }
  facts.append(factsGrid,small('Select an evidence category below to compare the original finding and current record.'))
  const checklist=make('div')
  checklist.append(title('Missing information & approval checklist'))
  const represented=new Set()
  const check=(k,reason,label=name(k))=>{
    const f=d.fields[k]
    const row=make('div',null,'t-checklist'),left=make('div'),right=make('div')
    const status=f?.conflict?'Conflicting':!f||f.value==='Unknown'?'Missing':f.status==='Supported estimate'?f.status:reason?'Verification required':f.status||'Verified'
    left.append(make('strong',label),small(status))
    right.append(note(f?text(f.value):'No accepted evidence'),small(f?.reference||f?.url||f?.origin||''),small(reason||'Requirement supported'))
    row.append(left,right)
    if(state.categories.includes(k)&&r.status!=='Suppressed')row.append(button('Verify '+name(k),()=>{
      verify.open=true;category.field.value=k;finding();category.field.focus();verify.scrollIntoView({block:'center'})
    }))
    else if(reason)row.append(small(k==='website'?'Review the source publication.':'Review restrictions or targeting.'))
    checklist.append(row)
  }
  const reasons={workforce:'Verified site scale',attendance:'Verify regular attendance',canteen:'Check meal coverage',authority:'Confirm authority',clearance:'Document internal clearance',address:'Workplace identity',global:'Local workforce exceeds'}
  for(const k of new Set([...Object.keys(r.checks),'attendance','authority','clearance',...r.conflicts])){
    const why=r.holds.filter(v=>v.endsWith(' '+k)||reasons[k]&&v.startsWith(reasons[k]))
    why.forEach(h=>represented.add(h))
    check(k,why.join(' · '))
  }
  for(const h of r.holds.filter(h=>!represented.has(h))){
    if(h.startsWith('Refresh '))check(h.slice(8),h)
    else checklist.append(note(h),small(h.includes('Target')?r.reasons.join(', '):'Keep progression on hold until resolved.'))
  }
  box.append(facts,checklist)
  const explain=fold('Explain this score · '+text(r.previous.score)+' → '+r.score+' points · #'+text(r.previous.rank)+' → #'+r.rank)
  for(const [k,v] of Object.entries(r.components)){
    const evidence=d.trace?.find?.(e=>e.key===k)
    explain.append(note(k+' · weight '+r.previous.weights[k]+' → '+profile.weights[k]+' · evidence '+r.raw[k]+'/'+state.original.weights[k]+' · '+v+' pts'),
      small(evidence?.reason?'Original review · '+evidence.reason:'Check source fields and verification history below.'))
  }
  explain.append(small('Rank uses the full publication. Contributions scale the supported points to the new weights. A negative event can deduct up to 12, incumbent or caution can cap priority at 35. Original score '+text(r.original)+'.'))
  box.append(explain)
  const audit=fold('Verification history · '+d.events.length+' human entries')
  for(const e of [...d.events].reverse()){
    audit.append(title(e.field+' · '+e.old+' → '+e.value),note([operator(e.operator),e.at,e.city,e.site,e.scope,e.source,e.reference,e.date,e.excerpt,e.reason,e.notes].filter(Boolean).join(' · ')),
      small([e.conflict?'Conflict open':e.resolution?'Resolution':'Recorded',e.before.score+' → '+e.after.score+' pts',e.before.status+' → '+e.after.status,
        'Resolved '+(e.resolved.join(', ')||'none'),'Added '+(e.added.join(', ')||'none')].join(' · ')))
  }
  const verify=fold('Human verification · Review & verify evidence',!desk||!!r.conflicts.length)
  const category=input('Evidence category',r.conflicts[0]||'canteen',state.categories)
  for(const opt of category.field.options)opt.textContent=labels[opt.value]||opt.value[0].toUpperCase()+opt.value.slice(1)
  const panel=make('div')
  function finding(){
    const k=category.read(),base=d.baseline[k],now=d.fields[k],choices=state.options[k]
    const date=input('Verification date',new Date().toLocaleDateString('sv-SE'),null,'date')
    const value=input('Verified finding',choices?.[0]||'',choices)
    if(k==='address')value.field.placeholder='Street and number, postcode and city'
    const source=input('Source type',state.sources[0],state.sources)
    const ref=input('Supporting reference',''),excerpt=input('Factual explanation','',null,'area')
    const reason=input('Reason for change',''),notes=input('Additional notes','')
    const persona=input('Professional remit',profile.persona,state.personas)
    const scope=k==='global'?'Company':'Workplace'
    const resolve=input('Resolve conflicting accounts · explain which source supersedes the other',false,null,'checkbox')
    panel.replaceChildren()
    delete panel.dataset.editing
    panel.oninput=()=>{panel.dataset.editing='true'}
    const comparison=grid()
    for(const [which,v] of [['Original',base],['Current',now]]){
      const cell=make('div')
      cell.append(make('strong',which+' · '+name(k)),note('Finding · '+text(v?.value)),
        small('Evidence status · '+(v?.conflict?'Conflicting':v?.status||'Missing')),
        small('Source · '+(v?.reference||v?.url||v?.origin||'No accepted source')),
        small('Confidence · '+(v?.confidence||'Not assessed')),small('Retrieved · '+(v?.retrieved||'No retrieval date')),
        small('Verification date · '+(v?.date||'Not human verified')),small([v?.excerpt,v?.method].filter(Boolean).join(' · ')))
      comparison.append(cell)
    }
    panel.append(comparison,small(scope+' · '+operator(state.operator)+' · '+(profile.practice?'Fictional practice only':'Genuine documented evidence only. Keep unnecessary personal details out.')))
    if(k==='buyer')panel.append(small('Enter the professional name, then select the verified role. Changing a professional resets authority.'),persona)
    if(k==='address')panel.append(small('A different address invalidates existing workplace evidence. An unverified legal identity remains blocked.'))
    if(k==='clearance')panel.append(small('Only record documented internal review of legal identity and restrictions. This cannot override a refusal.'))
    if(now?.conflict){
      panel.append(make('strong','Conflicting evidence · approval held','t-red'))
      for(const e of d.events.filter(e=>e.field===k))panel.append(note(e.value+' · '+e.reference+' · '+e.excerpt))
      panel.append(resolve)
    }
    panel.append(grid(value,source,ref,date),excerpt,grid(reason,notes),small('Reference ≥ 5 characters. Explain the evidence in at least four words and 20 characters. Give a reason of 10 characters or more, or 24 for conflict resolution.'),
      button('Save verification',()=>{
        const fields=[value,source,ref,date,excerpt,reason,notes]
        for(const f of fields){f.querySelector('.t-invalid')?.remove();f.field.removeAttribute('aria-invalid')}
        const issue=(field,message)=>{
          field.append(make('small',message,'t-invalid'));field.field.setAttribute('aria-invalid','true');field.field.focus()
        }
        if(!value.read().trim())return issue(value,'Enter the documented finding.')
        if(['authority','clearance','interest','restriction'].includes(k)&&!state.sources.slice(2,5).includes(source.read()))return issue(source,'Use direct confirmation or an authorised CRM record.')
        if(ref.read().trim().length<5)return issue(ref,'Enter a supporting reference of at least five characters.')
        if(source.read()===state.sources[0]&&!/^https:\/\/[a-z\d.-]+\.[a-z]{2,}(\/\S*)?$/i.test(ref.read()))return issue(ref,'Use the full HTTPS page address.')
        const days=(Date.parse(new Date().toLocaleDateString('sv-SE'))-Date.parse(date.read()))/86400000
        if(!date.read()||days<0||days>=366)return issue(date,'Select a date within the past year.')
        if(excerpt.read().trim().length<20||new Set(excerpt.read().trim().toLowerCase().split(/\s+/)).size<4)return issue(excerpt,'Provide at least four distinct words and 20 characters.')
        if(reason.read().trim().length<(resolve.read()?24:10))return issue(reason,'Explain why this finding changes the record.')
        validationFeedback=message=>{
          const control=/source|direct confirmation|direct refusal|authorised CRM/.test(message)?source:
            /date|year/.test(message)?date:/supersede|resol/.test(message)?reason:
            /explain|explanation|coverage evidence|expression|verified figure|Describe/i.test(message)?excerpt:
            /reference/.test(message)?ref:value
          issue(control,message)
        }
        if(!profile.practice&&!confirm('Record this documented finding against the genuine workplace? This adds a permanent audit entry.'))return
        update('verify',{evidence:{field:k,value:value.read(),source:source.read(),reference:ref.read(),excerpt:excerpt.read(),reason:reason.read(),date:date.read(),
          notes:notes.read(),scope,persona:persona.read(),resolve:resolve.read()}})
      },true))
  }
  let priorCategory=category.read()
  category.field.onchange=()=>{
    if(panel.dataset.editing&&!confirm('Discard this unsaved verification and change categories?')){
      category.field.value=priorCategory
      return
    }
    priorCategory=category.read()
    finding()
  }
  finding()
  verify.append(category,panel)
  const originals=fold('All source fields · '+d.asof)
  originals.append(small(profile.practice?'Simulated dossier. No genuine attribution.':'Public research · extraction method and source shown where retained. Estimates require verification.'))
  for(const [k,v] of Object.entries(d.baseline))originals.append(note(k+' · '+text(v.value)+' · '+text(v.status)+' · '+text(v.retrieved)),small([v.origin,v.method,v.url,v.excerpt].filter(Boolean).join(' · ')))
  box.append(originals,verify,audit)
  if(d.observations?.length){
    const history=fold('Workplace research history · '+d.observations.length)
    for(const v of d.observations){
      history.append(title(v.at+' · '+v.run.slice(0,8)))
      for(const [k,f] of Object.entries(v.fields))history.append(small([name(k),f.status,f.value,f.url,f.retrieved].filter(Boolean).join(' · ')))
    }
    box.append(history)
  }
  if(desk){
    const link=make('a','Return to this research record →')
    link.href='/research#target='+encodeURIComponent(r.id)
    box.append(link)
  }else if(!profile.practice){
    const lines=Object.values(d.fields).filter(f=>!f.operator&&!f.person&&!f.conflict&&f.excerpt).map(f=>f.excerpt)
    if(lines.length)box.append(button('Review excerpts in AI Intelligence Lab',()=>{
      keep('evidence952',{revision:state.revision,city:profile.city,text:lines.join('\n').slice(0,900)})
      location.href='/#lab'
    }))
  }
  if(desk)sequence(box,r,d)
  else{
    const a=make('a',profile.practice?'Transfer to Practice drafts →':'Open in Outreach Studio →')
    a.href='/outreach#target='+encodeURIComponent(r.id)
    box.append(a)
  }
  box.scrollIntoView({block:'start'})
}
function sequence(box,r,d){
  const last=d.versions.at(-1),blocked=['Blocked','Suppressed'].includes(r.status)
  const current=last?.binding===r.binding
  box.append(title((profile.practice?'Practice drafts':'Private drafts')+' · '+r.draft))
  if(!blocked)box.append(button(last?'Regenerate six':r.ready?'Prepare six messages':'Prepare discovery draft',()=>update('prepare'),true))
  if(!r.ready)box.append(note(blocked?'Progression blocked. See restrictions above.':'Neutral exploratory questions only. Approval is waiting for additional research.'))
  if(!last)return
  if(!current)box.append(note('Historical version only. Evidence or targeting changed. Prepare and review a new version.'))
  const history=fold('Compare versions & approval history')
  for(const v of [...d.versions].reverse()){
    const entry=fold('v'+v.version+' · '+v.status+' · '+v.action+' · '+v.at)
    entry.append(small([v.operator===state.operator?'You · authenticated operator':'Authenticated operator',v.recipient,v.site,v.profile.persona,v.digest].filter(Boolean).join(' · ')))
    for(const m of v.messages)entry.append(note(m.step),small(m.body_de),small(m.body_en))
    history.append(entry)
  }
  box.append(history,note('Six messages prepared · private only. No sending. Edit both translations consistently. Validated greetings include Hallo and Hi.'))
  last.messages.forEach((m,index)=>{
    const line=fold((index+1)+' · '+m.channel+' · '+m.step,index===0||last.issues[index].length>0)
    const de=input(m.subject_de||'German',m.body_de,null,'area'),en=input(m.subject_en||'English',m.body_en,null,'area')
    line.append(grid(de,en),small(last.issues[index].join(' · ')||'Consistent'))
    if(current&&!blocked)line.append(button('Save message '+(index+1),()=>update('edit',{version:last.version,index,de:de.read(),en:en.read()})))
    else de.field.readOnly=en.field.readOnly=true
    box.append(line)
  })
  if(current&&r.ready&&last.status!=='Approved'){
    box.append(button('Review all six',()=>update('review',{version:last.version})))
    if(last.status==='Ready for review'){
      const consent=input('I reviewed the recipient, evidence and all six saved messages in both languages',false,null,'checkbox')
      const approve=button('Approve private sequence',()=>update('approve',{version:last.version,confirm:consent.read()}),true)
      approve.disabled=true;consent.field.onchange=()=>approve.disabled=!consent.read()||!!box.querySelector('.t-dirty')
      box.append(consent,approve)
    }
    box.oninput=e=>{
      if(e.target.tagName==='TEXTAREA'){
        for(const b of box.querySelectorAll('button'))if(['Review all six','Approve private sequence'].includes(b.textContent))b.disabled=true
        if(!box.querySelector('.t-dirty'))box.append(make('small','Save edits before review.','t-dirty'))
      }
    }
  }
}
function order(panel){
  const o=state.order,live=state.live,p=o?.profile||profile
  if(p.practice){
    panel.append(note('Live discovery is isolated from fictional practice.'),button('Return to saved research',()=>request('leave')))
    return
  }
  const city=input('Research city',p.city)
  const suggestions=make('datalist')
  suggestions.id='market-cities'
  city.field.setAttribute('list',suggestions.id)
  city.field.autocomplete='off'
  const suggest=items=>suggestions.replaceChildren(...[...new Set([...state.markets,...items])].map(v=>new Option(v,v)))
  suggest([])
  city.append(suggestions)
  const buyer=input('Research buyer',p.persona,state.personas)
  const area=input('Geographic area',p.city==='Nuremberg'?p.area:'Core city',['Core city','Approved area','Bounded towns'])
  const industries=input('Industry',p.industries.join(', ')||'All industries',[...new Set(['All industries',...state.sectors,...(p.industries.length?[p.industries.join(', ')]:[])])])
  const target=input('Companies',o?.target??3,[1,2,3])
  const purpose=input('Evidence scope',o?.purpose||'Discovery',['Discovery','Refresh','Missing fields'])
  const language=input('Source language',o?.language||'de+en',['de+en','de','en'])
  const cap=input('Maximum credits',o?.cap??15,null,'number'),minutes=input('Time limit · min',o?.minutes??10,null,'number')
  ;['German and English','German','English'].forEach((label,i)=>language.field.options[i].textContent=label)
  cap.field.max=15;minutes.field.max=10;cap.field.min=minutes.field.min=1
  const form=grid(city,buyer,area,industries,target,purpose,language,cap,minutes)
  const summary=make('div',null,'t-pane'),market=small('')
  const prepare=button('Prepare research order',()=>{
    const invalid=[cap,minutes].find(f=>!f.field.reportValidity()||!Number.isInteger(f.read()))
    if(invalid)return warn('Enter whole credits and minutes within the limits.')
    const next={...p,city:city.read(),persona:buyer.read(),area:area.read(),industries:industries.read()==='All industries'?[]:industries.read().split(', ')}
    request('plan',{profile:next,target:+target.read(),purpose:purpose.read(),language:language.read(),cap:cap.read(),minutes:minutes.read()})
  },true)
  let checkId=0,timer
  const readiness=()=>{
    const core=city.read().trim()!=='Nuremberg'
    if(core)area.field.value='Core city'
    area.field.disabled=core
    prepare.disabled=false
  }
  async function check(search=false){
    const id=++checkId,q=city.read().trim()
    if(!q){market.textContent='Enter a German municipality to check its scope.';return}
    market.textContent='Checking the local municipality register…'
    try{
      const res=await fetch('/api/v1/targets/city?'+new URLSearchParams({q,search}),{signal:AbortSignal.timeout(8000)})
      const data=await res.json()
      if(id!==checkId||q!==city.read().trim())return
      if(!res.ok)throw Error(data.error.message)
      if(search){suggest(data);market.textContent='Select a municipality or choose Validate city. The active campaign is unchanged.';return}
      city.field.value=data.city
      readiness()
      market.textContent=[data.city,data.state,'Germany',data.count+' saved companies',data.city==='Nuremberg'?'Core city and approved towns prepared':'Core city prepared','Offline simulation available','Delivery coverage unverified',data.city===p.city?'Active city':'Proposed city only'].join(' · ')
    }catch(e){if(id===checkId)market.textContent=(e.name==='TimeoutError'?'Check timed out. Retry Validate city.':e.message)+' Use Simulation for the current market.'}
  }
  const validate=()=>{clearTimeout(timer);return check()}
  city.field.oninput=()=>{++checkId;clearTimeout(timer);timer=setTimeout(()=>check(true),180)}
  panel.refreshMarkets=validate
  market.setAttribute('role','status')
  readiness()
  panel.append(small('Type a German city. Validate first, then open its saved campaign or create one. Preparing applies the proposed criteria. No credits are spent.'),form,
    group(button('Validate city',validate),button('Open or create campaign',()=>request('city',{city:city.read()}))),market,
    small('Municipalities · © Statistisches Bundesamt (Destatis), GV100AD 2025. Core scope requires workplace evidence.'),
    group(prepare,small('Protected floor 100 · no automatic spending')),summary)
  let dirty=false
  form.oninput=()=>{
    readiness()
    if(!o||dirty)return
    dirty=true
    clearTimeout(progressTimer)
    summary.replaceChildren(note('Selections changed. Prepare a new order for review.'))
    prepare.disabled=true
    request('invalidate',{order:o.id},readiness)
  }
  if(!o){summary.append(small('Approval required · provider balance unchecked. Prepare an order before the operator check.'));return}
  const active=['Starting','Running','Stopping'].includes(live.state)
  form.inert=active
  prepare.hidden=active
  summary.append(title(live.state==='Ready'?'Research ready · final approval required':active||['Completed','Failed','Stopped'].includes(live.state)?'Research '+live.state.toLowerCase():live.state),
    note([p.city,p.persona,o.target+' requested',industries.read(),o.purpose,language.field.selectedOptions[0].textContent].join(' · ')),
    note(o.estimated+' estimated credits · '+o.cap+' maximum · '+o.minutes+' min · '+o.cache+' cached records'),
    small(live.balance!=null?'Balance '+live.balance+' · usable allowance '+live.available+' · checked '+new Date(live.verified).toLocaleString():'Provider balance unverified · no spending available.'))
  if(live.reason)summary.append(small(live.reason))
  if(['Approval required','Provider balance unavailable'].includes(live.state)){
    summary.append(note('Independent approval required. In a second PowerShell at the project root, run the operator check.'),
      make('code','& .\\private\\S9\\Development\\Review-Discovery.ps1'),small('Enter exits without approval. Only seal an order after confirming separate spending permission and disabled billing.'))
  }
  const controls=group(button('Refresh progress',()=>request()))
  if(live.state==='Ready'){
    controls.append(button('Approve & start research',()=>{
      if(!dirty&&confirm('Use up to '+o.cap+' live Tavily credits for this exact '+p.city+' order? No guaranteed matches.'))
        request('authorize',{order:o.id,confirmation:live.token,confirm:true})
    },true))
  }
  if(active){
    if(live.state!=='Stopping')controls.append(button('Cancel remaining work',()=>request('cancel',{order:o.id})))
  }
  summary.append(controls)
  if(live.results){
    if(live.results.length){
      summary.append(note(o.target+' requested · '+live.added+' new workplaces · '+live.rejected+' locations unresolved. Further paid enrichment needs separate approval.'))
      if(live.evidence?.length||live.added||live.duplicates)summary.append(button('View discovered companies',()=>{
        filter='All';query='';runFilter=o.id;selectTab('Leads');paint()
      }))
    }
    summary.append(note(live.screened+' candidates · '+live.duplicates+' duplicate employers · '+live.repeatHits+' repeated hits · '+live.results.length+' reviewed · '+live.spent+' measured / '+live.reserved+' reserved credits'))
    for(const r of live.results)summary.append(title(r.company),note([r.site,r.status,r.score+' points',r.coverage+'% complete'].join(' · ')),
      small('Missing fields · '+(r.missing.join(', ')||'none')),small(r.source||'Source unresolved'),small('Outstanding checks · '+(r.holds.join(', ')||'none')))
  }
  const advanced=fold('Advanced research details')
  advanced.append(small('Order '+o.id),note('Tavily · Germany · '+o.area.join(', ')),small('Local staff '+p.minimum+'–'+(p.maximum||'open')+' · '+o.queries.length+' basic searches + up to 2 basic requests per candidate. No retries or advanced searches.'),
    small('No guaranteed matches. Duplicates, missing evidence and unresolved locations stay separate from the saved publication.'))
  for(const q of o.queries)advanced.append(small(q))
  summary.append(advanced)
}
window.addEventListener('market95',()=>request())
window.addEventListener('sample95',()=>request('import'))
window.addEventListener('verify95',e=>{selectTab('Leads');open(e.detail)})
const targetLink=location.hash.startsWith('#target=')?decodeURIComponent(location.hash.slice(8)):''
request('view',{},()=>{
  paint()
  if(wide&&targetLink)setTimeout(()=>open(targetLink),0)
})

