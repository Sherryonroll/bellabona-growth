function append(parent, tag, value) {
  const node = document.createElement(tag)
  if (value !== undefined) node.textContent = value
  parent.append(node)
  return node
}

function recommendation(r) {
  if (r.suspicious) return 'Quarantined instruction. Check the original source before using any facts.'
  if (r.suggested_internal_action === 'no_active_targeting') return 'The current service meets the stated need. No active targeting.'
  if (Object.keys(r.conflicts).length) return 'Compare the sources and dates. The estimates disagree, so no value was selected.'
  if (r.self_arranged_days?.length) return 'Verify whether the team needs lunch on the days it arranges its own meals.'
  if (r.recommended_buyer_role) return 'Verify who is responsible for office lunch. A vacancy does not establish buying interest.'
  if (!r.employee_count_on_site) return 'Verify the local headcount. Capacity and wider company totals cannot establish site staffing.'
  return 'Check the office schedule and lunch provision before assessing fit.'
}

const quantities = {
  employee_count_on_site:'Site employees', tuesday_estimate:'Tuesday attendance (approx.)',
  global_count:'Global employees', country_count:'Employees in Germany',
  office_capacity:'Office capacity', projected_count:'Future projection'
}

export function showResult(panel, {result:r, sources, timing, persona}, duration) {
  panel.replaceChildren()
  const heading = append(panel,'div')
  heading.className = 'heading'
  const conflict = Object.keys(r.conflicts).length > 0
  const unsupported = r.classifications.some(o => o.kind === 'other')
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
  if (r.provider_satisfied) fact('Lunch provider','Satisfied · renewed','provider_satisfied')
  if (r.self_arranged_days?.length) fact('Self-arranged lunch',r.self_arranged_days.join(', '),'self_arranged_days')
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
  const tech = append(panel,'details')
  append(tech,'summary','Validated JSON & timings')
  append(tech,'pre',JSON.stringify({result:r, persona, timing},null,2))
  panel.hidden = false
  panel.focus({preventScroll:true})
  panel.scrollIntoView({block:'start'})
}
