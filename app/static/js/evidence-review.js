const text=(tag,copy)=>{
  const item=document.createElement(tag)
  item.textContent=copy
  return item
}
const labels={buyer:'Professional',address:'Workplace',frequency:'Lunch frequency',company_staff:'Company workforce'}
export function evidenceReview(state,source,submit) {
  const panel=document.getElementById('evidenceReview')
  panel.hidden=!state
  panel.replaceChildren()
  if(!state) return
  const head=text('div','')
  head.className='tools'
  const replay=text('button',state.edition?'Replay evidence':'Load retained evidence')
  replay.className='secondary'
  const run=async fields=>{
    panel.inert=true
    try { await submit({edition:state.edition,request:crypto.randomUUID(),...fields}) }
    finally { panel.inert=false }
  }
  replay.onclick=()=>run({action:'replay',reason:'Operator requested retained evidence extraction'})
  head.append(text('h2','Evidence review'),replay)
  const status=text('p',state.edition?
    'Edition '+state.edition+' · '+state.blocks+(state.blocks===1?' source passage · ':' source passages · ')+state.queue.length+' pending · '+state.records.filter(r=>r.assessment_ready).length+' assessment ready':
    'Extract workplace facts from saved sources. No live searches or model requests.')
  status.setAttribute('role','status')
  panel.append(head,status)
  if(!state.edition) return
  const grid=text('div','')
  grid.className='review-grid'
  const evidence=text('div',''),controls=text('div','')
  grid.append(evidence,controls)
  const choose=text('select','')
  choose.setAttribute('aria-label','Pending evidence')
  for(const item of state.queue) choose.add(new Option((item.deferred?'Deferred · ':'')+item.company+' · '+(labels[item.field]||item.field)+' · '+item.value,item.id))
  function show() {
    const item=state.queue[choose.selectedIndex]
    evidence.replaceChildren()
    controls.replaceChildren()
    if(!item) return
    const row=state.records.find(r=>r.id===item.key)
    evidence.append(text('h3',item.company),text('strong',(labels[item.field]||item.field)+' · '+item.value),
      text('blockquote',item.quote),source({url:item.url}),text('p',[item.scope,item.acquisition,item.method,item.confidence].join(' · ')))
    controls.append(text('h3',item.reason),text('p',item.conflicts.length?'Other values · '+item.conflicts.join(' / '):'No competing value in this batch.'),
      text('p','P1 '+row.prospect.score+' / 100 · '+row.recommendation))
    const note=text('label','Decision reason')
    const reason=document.createElement('textarea')
    reason.rows=2
    reason.maxLength=240
    reason.placeholder='What does the source establish?'
    note.append(reason)
    const correction=text('select','')
    correction.setAttribute('aria-label','Supported correction')
    const quote=text('div','')
    for(const alt of item.alternatives) correction.add(new Option(alt.value,alt.id))
    correction.onchange=()=>{
      const alt=item.alternatives[correction.selectedIndex]
      quote.replaceChildren(text('blockquote',alt.quote),source({url:alt.url}))
    }
    if(item.alternatives.length) {
      controls.append(text('p','Supported correction'),correction,quote)
      correction.onchange()
    }
    const actions=text('div','')
    actions.className='tools'
    for(const [key,label] of Object.entries({accept:'Accept fact',correct:'Correct',reject:'Reject',defer:'Defer'})){
      const button=text('button',label)
      button.disabled=(key==='accept'&&!item.can_accept)||(key==='correct'&&!item.alternatives.length)
      if(key!=='accept') button.className='secondary'
      button.onclick=()=>{
        reason.setCustomValidity(reason.value.trim().length<4?'Explain the evidence decision.':'')
        if(!reason.reportValidity()) return
        run({ref:item.id,action:key,reason:reason.value,choice:key==='correct'?correction.value:''})
      }
      actions.append(button)
    }
    controls.append(note,actions)
    if(!item.can_accept) controls.append(text('small','Acceptance needs stronger evidence. Defer or reject this item.'))
  }
  if(state.queue.length){
    choose.onchange=show
    panel.append(choose,grid)
    show()
  } else panel.append(text('p','No pending evidence. Review the updated records below.'))
  const last=state.history.at(-1)?.action
  if(last?.company){
    const row=state.records.find(r=>r.name===last.company)
    if(row) panel.append(text('strong',row.name+' · P1 '+row.prospect.score+' / 100 · '+row.assessment_percent+'% complete · '+row.recommendation))
  }
  const records=text('details','')
  records.append(text('summary','Reviewed records and decision history'))
  for(const row of state.records) records.append(text('p',row.name+' · P1 '+row.prospect.score+' · '+(row.buyer||'Professional unknown')+' · '+row.workplace+' · '+row.lunch+' · '+row.recommendation))
  for(const h of state.history.slice().reverse()) records.append(text('p',new Date(h.created).toLocaleString('de-DE')+' · '+h.action.request.action+' · '+(h.action.value||'Saved sources')+' · '+h.action.request.reason))
  panel.append(records)
}
