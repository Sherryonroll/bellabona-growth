function append(parent, tag, value) {
  const node = document.createElement(tag)
  if (value !== undefined) node.textContent = value
  parent.append(node)
  return node
}

function recommendation(r) {
  if (r.suspicious) return 'Quarantined instruction. Check the original source before using any facts.'
  if (r.review_notes?.length) return 'Check the flagged claims before deciding on next steps.'
  if (r.switching) return Object.keys(r.conflicts).length ?
    'The company is seeking a new provider. Resolve the conflicting headcounts before estimating demand.' :
    'The company is seeking a replacement. Verify timing, requirements and who decides.'
  if (r.suggested_internal_action === 'no_active_targeting') return 'Satisfaction or a decision to retain the provider was reported. No active targeting.'
  if (Object.keys(r.conflicts).length) return 'Compare the sources and dates. The estimates disagree, so no value was selected.'
  if (r.satisfaction==='dissatisfied') return 'Verify the service problem. Dissatisfaction alone does not establish intent to switch.'
  if (r.employee_count_on_site && r.employee_count_on_site<50) return 'This site is below the 50-person screen. Do not use global headcount to qualify it.'
  if (r.self_arranged_days?.length) return 'Verify whether the team needs lunch on the days it arranges its own meals.'
  if (r.recommended_buyer_role) return 'Verify who is responsible for office lunch. A vacancy does not establish buying interest.'
  if (!r.employee_count_on_site) return 'Verify the local headcount. Capacity and wider company totals cannot establish site staffing.'
  return 'Check the office schedule and lunch provision before assessing fit.'
}

const quantities = {
  employee_count_on_site:'Site employees', tuesday_estimate:'Tuesday attendance (approx.)',
  onsite:'Reported on-site attendance', global_count:'Global employees', country_count:'Employees in Germany',
  office_capacity:'Office capacity', projected_count:'Future projection'
}

export function showResult(panel, {result:r, sources, timing, persona}, duration, focus=true) {
  panel.replaceChildren()
  const heading = append(panel,'div')
  heading.className = 'heading'
  const conflict = Object.keys(r.conflicts).length > 0
  const unsupported = r.classifications.some(o => o.kind === 'other') || !!r.review_notes?.length
  const title = r.suspicious ? 'Suspicious instruction' : conflict ? 'Conflicting evidence' :
    unsupported ? 'Evidence needs review' : 'Company intelligence'
  append(heading, 'h3', title)
  append(heading, 'small', 'Checked in ' + (duration / 1000).toFixed(2) + ' s')
  const note = append(panel, 'div')
  note.className = r.suspicious || conflict || unsupported ? 'review warning' : 'review'
  append(note,'strong','Next internal step')
  append(note,'p',recommendation(r))
  append(panel,'p', unsupported ? 'Unrecognised statements were withheld. Check the company, city and wording.' :
    'Checked against synthetic evidence only. Human review required.')
  for(const note of r.review_notes||[]) append(panel,'p',note)
  if(r.corrected)append(panel,'p','A stated correction supersedes the earlier site figure. Both statements remain below.')
  const list = append(panel, 'dl')
  function fact(label, value, key) {
    const row = append(list,'div')
    append(row,'dt',label)
    const dd = append(row,'dd',value ?? 'Unknown')
    if (value == null) dd.className = 'unknown'
    const refs = r.evidence_references?.[key]
    if (refs?.length) {
      const link = append(dd,'button',refs.map(id => 'E' + id.split('-').at(-1)).join(', '))
      link.type = 'button'
      link.setAttribute('aria-label','View evidence for ' + label)
      link.onclick = () => {
        evidence.open = true
        const citation = document.getElementById('source-' + refs[0])
        citation?.focus()
      }
    }
  }
  if (r.company_name) fact('Company',r.company_name,'company_name')
  fact('City',r.city,'city')
  for (const [key,label] of Object.entries(quantities)) {
    if (key === 'employee_count_on_site' || r[key] || r.conflicts[key]) {
      fact(label, r.conflicts[key] ? r.conflicts[key].join(' vs ') + ' · disputed' : r[key], key)
    }
  }
  fact('Canteen',r.canteen_status,'canteen_status')
  if (r.external_provider) fact('Catering','External provider','external_provider')
  if (r.satisfaction) fact('Satisfaction',r.satisfaction,'satisfaction')
  if (r.subsidy) fact('Meal subsidy','Reported','subsidy')
  if (r.switching!=null) fact('Provider change',r.switching?'Seeking a replacement':'No plans to change','switching')
  if (r.provider_satisfied) fact('Lunch provider','Satisfied · renewed','provider_satisfied')
  if (r.self_arranged_days?.length) fact('Self-arranged lunch',r.self_arranged_days.join(', '),'self_arranged_days')
  if(r.hybrid)fact('Working model','Hybrid','hybrid')
  if(r.hours)fact('Canteen closes',r.hours,'hours')
  if(r.shift)fact('Shift coverage','Reported gap · verify affected times','shift')
  if(r.objection)fact('Objection','Price or budget concern','objection')
  fact('Decision-maker',r.decision_maker_name || 'Not yet identified')
  if (r.employee_benefits) fact('Employee benefits','Reported','employee_benefits')
  if (r.hiring_signals.length) fact('Recruitment',r.hiring_signals.join(', '),'hiring_signals')
  if (r.recommended_buyer_role) fact('Role to verify',r.recommended_buyer_role,'recommended_buyer_role')
  const evidence = append(panel,'details')
  append(evidence,'summary','Evidence & classifications (' + r.classifications.length + ')')
  for (const obs of r.classifications) {
    const source = append(evidence,'p')
    source.id = 'source-' + obs.source
    source.tabIndex = -1
    append(source,'strong','E' + obs.source.split('-').at(-1) + ' · ' + obs.kind + '  ')
    append(source,'span',sources[obs.source])
  }
  const why=append(panel,'details')
  append(why,'summary','How this was checked')
  append(why,'p',(timing.model||'Local model')+' · '+timing.attempts+' model pass(es) · '+Math.round(timing.total_ms)+' ms · No fallback. Claims require matching source, type and number.')
  append(why,'p','Reported facts only. No probability score or independent company verification. Suggested next steps are hypotheses.')
  for(const [key,value] of Object.entries(sources)){
    const o=r.classifications.find(v=>v.source===key)
    const keys=Object.keys(r.evidence_references).filter(k=>r.evidence_references[k].includes(key))
    const reason=!o?'Withheld after model disagreement':o.kind==='suspicious'?'Instruction quarantined':
      o.kind==='other'?'Unsupported wording or scope':keys.length?'Evidence for '+keys.join(', ').replaceAll('_',' '):'No supported current value'
    append(why,'p','E'+key.split('-').at(-1)+' · '+reason+' · '+value)
  }
  if(conflict)append(why,'p','Disputed figures remain unselected.')
  const tech = append(panel,'details')
  append(tech,'summary','Validated JSON & timings')
  append(tech,'pre',JSON.stringify({result:r, persona, timing},null,2))
  panel.hidden = false
  if(focus){
    panel.focus({preventScroll:true})
    panel.scrollIntoView({block:'start'})
  }
}
