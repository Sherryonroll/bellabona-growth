import './rail.js'
import {paintCity} from './city.js'

const el = id => document.getElementById(id)
const text = (id, value) => { el(id).textContent = value }
const make = (tag, value) => {
  const item = document.createElement(tag)
  item.textContent = value
  return item
}
const base = '/api/v1/outreach'
const csrf = document.querySelector('meta[name=csrf]').content
const city = el('main').dataset.city
let revision = el('main').dataset.revision
let data, index = 0, step = 0, dirty = false, busy = false, pause = false
const current = () => data.records[index]
const discard = () => !dirty || confirm('Discard the unsaved message changes?')
const info = (id, title, description) => {
  const value = Array.isArray(description) ? description.join(' · ') : description
  el(id).append(make('h3', title), make('p', value || 'Unknown'))
}
async function request(path, method = 'GET', body) {
  const response = await fetch(path, {method, headers:{'X-CSRF-Token':csrf, 'Content-Type':'application/json'},
    body:JSON.stringify(body), signal:AbortSignal.timeout(60000)})
  if (!response.ok) {
    const error = await response.json()
    throw new Error(error.error?.message || 'Check the session and reload.')
  }
  return response
}
async function work(note, job) {
  if (busy) return
  busy = true
  const focused = document.activeElement
  text('feedback',note)
  text('error','')
  el('studio').inert = true
  for (const id of ['buyer','load','export']) el(id).disabled = true
  try {
    text('feedback',await job())
  } catch (error) {
    text('feedback','')
    text(el('review').open?'reviewError':'error',error.name === 'TimeoutError' ? 'Interrupted. Import again before retrying.' : error.message)
  } finally {
    busy = false
    el('studio').inert = false
    el('buyer').disabled = el('load').disabled = false
    el('export').disabled = !data || dirty
    el('stop').hidden = true
    if (focused?.isConnected && focused.getClientRects().length && !focused.disabled) focused.focus({preventScroll:true})
    else if (data) (el('generate').getClientRects().length ? el('generate') : el('options')).focus({preventScroll:true})
  }
}
function selectCompany(i) {
  if (!discard()) { el('jump').value = index; return }
  index = i
  language = 'de'
  step = 0
  draw()
  el('companies').children[index]?.focus({preventScroll:true})
}
function count() {
  const body = el('body').value.trim()
  text('count',(body ? body.split(/\s+/).length : 0)+' words · '+body.length+' characters')
}
let view = 'preview', language = 'de'
const message = () => current().messages[step]
const offline = () => el('method').value === 'offline'
const replay = () => el('method').value === 'saved'
function activate(name) {
  view = name
  for (const id of ['compose','preview','evidence']) el(id).setAttribute('aria-pressed',id===name)
  el('reading').hidden = name!=='preview'
  el('writing').hidden = el('save').hidden = name!=='compose'
  el('evidenceView').hidden = name!=='evidence'
  el('intel').hidden = name==='evidence' && !el('draft').hidden
  if (name==='evidence') {
    const details = el('intel').cloneNode(true)
    details.hidden = false
    details.removeAttribute('id')
    details.querySelectorAll('[id]').forEach(node=>node.removeAttribute('id'))
    details.querySelector('details').open = true
    el('evidenceView').replaceChildren(details)
  }
}
function method() {
  const has = !!current().messages.length
  el('batch').disabled = replay() || !data.records.some(r=>!r.messages.length && !r.blockers.length)
  el('one').disabled = replay()
  text('generate',replay() ? 'Reload saved' : has ? 'Regenerate sequence' : current().research_hold ? 'Generate preview' : 'Generate sequence')
}
function editor() {
  const m = message()
  el('subject').value = m['subject_'+language]
  el('body').value = m['body_'+language]
  el('subject').lang = el('body').lang = language
  for (const id of ['de','en']) el(id).setAttribute('aria-pressed',language===id)
  text('draftLabel',language==='de'?'German draft':'English draft')
  text('translate',language==='de'?'Regenerate English':'Regenerate German')
  el('translate').disabled = m.stale===language
  el('validate').disabled = !m.stale
  dirty = false
  el('save').disabled = true
  el('export').disabled = busy
  count()
}
function previewMessage(r,m) {
  text('recipient',r.recipient || 'Target role · '+r.strategy.persona)
  text('mailSubject',m.subject)
  el('mailSubject').hidden = !m.subject
  el('letter').replaceChildren()
  if (m.language_mode==='both') el('letter').append(make('small','English version below'))
  for (const lang of m.language_mode==='both'?['de','en']:[m.language_mode]) {
    if (lang==='en' && m.language_mode==='both') el('letter').append(make('h4','English'))
    const body = make('p',m['body_'+lang])
    body.lang = lang
    el('letter').append(body)
  }
  text('copy',step>=3?'Copy message':m.language_mode==='both'?'Copy complete email':'Copy selected email')
  text('copyResult','')
  for (const id of ['copy','copyDe','copyEn']) el(id).disabled = !!r.issues[step].length
}
function showStep(i) {
  const row = current()
  if (!row.messages.length) return
  step = i
  const m = message()
  const start = i<3?0:3
  for (const id of ['email','linkedin']) el(id).setAttribute('aria-pressed',m.channel.toLowerCase()===id)
  el('languageMode').options[0].disabled = i>=3
  el('languageMode').value = m.language_mode
  el('timeline').replaceChildren(...row.messages.slice(start,start+3).map((part,k) => {
    const button = make('button',part.step==='Discovery'?'Practical value':part.step)
    const badge = row.issues[start+k].length?'Check':row.research_hold?'Held':row.status==='Approved for simulation'?'Approved':row.status
    button.append(make('small','Day '+part.day+' · '+badge))
    button.setAttribute('aria-pressed',start+k===i)
    button.onclick = () => {
      if (!discard()) return
      showStep(start+k)
      el('timeline').children[k].focus()
    }
    return button
  }))
  el('titleLabel').hidden = i>=3
  const origin = [m.origin,m.model,m.reason,m.edit_kind].filter(Boolean).join(' · ')
  text('origin',origin)
  text('stepMethod',origin)
  text('purpose',row.messages[0].stale || row.issues[0].length ? 'Check both versions before review.' : row.messages[0].body_en.split('\n\n').at(-2))
  text('warnings',row.issues[i].join(' · ') || 'DE and EN consistent · translation v'+m.translation_revision)
  el('warnings').classList.toggle('bad',!!row.issues[i].length)
  previewMessage(row,m)
  editor()
  activate(view)
}
function draw() {
  dirty = false
  el('studio').hidden = false
  const rows = data.records
  const total = list => list.reduce((n,r) => n+r.messages.length,0)
  const eligible = rows.filter(r=>r.mode==='Reviewable draft')
  const held = rows.filter(r=>r.research_hold)
  const metrics = [[rows.length,'Companies',eligible.length+' eligible'],
    [total(rows),'Draft messages',rows.filter(r=>r.messages.length===6).length+' sequences'],
    [eligible.filter(r=>!['Approved for simulation','Rejected','Changes requested'].includes(r.status)).reduce((n,r)=>n+(r.issues.some(a=>a.length)?0:r.messages.length),0),'Ready for review',rows.filter(r=>r.status==='Approved for simulation').length+' approved sequences'],
    [held.length,'Research holds',total(held)+' held previews']]
  el('metrics').replaceChildren(...metrics.map(([n,title,caption]) => {
    const label = make('span','')
    label.append(make('b',n),make('strong',title),make('small',caption))
    return label
  }))
  el('companies').replaceChildren()
  el('jump').replaceChildren()
  el('eligible').disabled = !rows.some(r=>r.mode==='Reviewable draft')
  if (el('eligible').disabled) el('eligible').checked = false
  if (el('eligible').checked && current().mode!=='Reviewable draft') index = rows.findIndex(r=>r.mode==='Reviewable draft')
  rows.forEach((r,i) => {
    const button = make('button','')
    button.setAttribute('aria-pressed',i===index)
    const details = make('small',r.score+' pts · '+r.completeness+'% evidence')
    const status = make('small',(r.research_hold ? 'Held' : r.status)+' · '+r.messages.length+'/6')
    if (r.research_hold) status.className = 'hold'
    button.append(make('b',String(r.rank).padStart(2,'0')),make('span',r.company),make('small',r.industry),details,status)
    button.onclick = () => selectCompany(i)
    button.hidden = el('eligible').checked && r.mode!=='Reviewable draft'
    el('companies').append(button)
    if (!button.hidden) el('jump').add(new Option(r.rank+'. '+r.company+' · '+status.textContent,i,false,i===index))
  })
  method()
  const r = current()
  text('company',r.company)
  text('topic',r.strategy.topic+' · '+r.strategy.persona)
  text('mode',r.mode)
  el('mode').classList.toggle('held',r.mode!=='Reviewable draft')
  text('status',r.status+(r.saved_version?' · v'+r.saved_version:''))
  text('gate',r.blockers.join(' ') || (r.research_hold ? 'Approval blocked. Check '+(r.missing.join(', ') || r.risk) : ''))
  el('draft').hidden = !r.messages.length
  el('generate').classList.toggle('secondary',!!r.messages.length)
  el('all').classList.remove('secondary')
  el('create').hidden = !!r.blockers.length
  el('intel').hidden = false
  for (const id of ['facts','refs','limits','ideas']) el(id).replaceChildren()
  for (const key of r.context.refs) {
    const source = r.evidence.find(e=>e.id===key)
    const label=r.commercial?(source.label==='workforce'?'Workforce estimate':source.label==='buyer'?'Professional role · authority unverified':source.label==='event'?'Investigation signal':'Public evidence'):'Verified observation'
    info('facts',label,source.fact)
    info('refs','Opening evidence · '+source.observed,source.fact)
    el('refs').append(make('small',source.url))
  }
  if (!r.context.refs.length) info('facts','Verified site',r.workplace)
  info('facts','Buyer focus',r.strategy.persona+' · '+r.strategy.topic)
  info('facts','Commercial hypothesis',r.strategy.hypothesis)
  info('facts','Proposed value',r.strategy.value)
  info('facts','Opening question',r.strategy.opportunity)
  el('facts').lastChild.id = 'purpose'
  info('facts','Proposed next step',r.strategy.invitation)
  info('facts','Scope and unknowns',[r.context.limit,...r.missing,...r.blockers].join(' '))
  info('facts','Current step',r.messages.length?'Saved draft':'Awaiting generation')
  el('facts').lastChild.id = 'origin'
  info('limits','Verified workplace',r.workplace)
  info('limits','Why rank '+r.rank+' · '+r.score+' pts',r.rationale)
  info('limits','Public role · authority unconfirmed',r.recipient ? r.recipient+' · '+r.role : 'No verified professional')
  info('refs','Review date',r.as_of)
  for (const f of r.verified_facts) {
    info('refs','Verified fact',f.text)
    for (const key of f.evidence) {
      const e = r.evidence.find(x=>x.id===key)
      info('refs',e.label+' · '+e.observed,e.fact)
      el('refs').append(make('small',e.url))
    }
  }
  info('limits','Site estimate',r.estimate)
  info('limits','Basis and confidence',[r.method,r.confidence])
  info('limits','Meals · scope matters',r.meals)
  info('limits','Signal history',[r.signal,r.signal_date,r.signal_detail].filter(Boolean))
  info('limits','Research question',r.question)
  info('ideas','Hypothesis',r.hypothesis)
  info('ideas','Potential objections',r.possible_objections)
  info('ideas','Proposed value',r.value_proposition)
  info('ideas','Suggested next step',r.strategy.cta)
  showStep(step)
}
async function load() {
  const next = await (await request(base)).json()
  if (next.campaign.revision !== revision) throw new Error('Campaign changed. Reload the page.')
  if (data?.source !== next.source) {
    index = step = 0
    const ref = new URLSearchParams(location.hash.slice(1))
    if(ref.get('revision')===next.engine_revision){
      const pos=next.records.findIndex(r=>r.id===ref.get('company'))
      if(pos>=0) index=pos
    }
  }
  data = next
  draw()
  return data.synthetic ? 'Synthetic demonstration · no external communication.' :
    'Saved replay · verified against the private shortlist.'
}
function reload() {
  if (!discard()) return
  work('Verifying the private shortlist…',async () => {
    data = null
    el('studio').hidden = true
    dirty = false
    return load()
  })
}
async function write(row,action,fields={}) {
  const payload = {key:crypto.randomUUID().replaceAll('-',''),company:row.id,version:row.version,
    revision,source:data.source,action,...fields}
  await request(base,'POST',payload)
}
function change(action,fields={}) {
  if (action!=='edit' && !discard()) return
  const reviewing = el('review').open
  if (reviewing) {
    text('reviewError','')
    el('decision').inert = true
  }
  work(action==='generate'?'Generating German copy…':'Saving a new version…',async () => {
    try {
      await write(current(),action,fields)
      await load()
      if (reviewing) el('review').close()
    } finally { el('decision').inert = false }
    const result = current()
    const fallback = result.messages.filter(m=>m.reason).length
    return result.status+' saved. '+(fallback ? fallback+' deterministic alternatives. ' : '')+'Nothing sent.'
  })
}
function dialog(history) {
  const r = current()
  text('reviewTitle',history ? 'Compare saved versions' : 'Review all six messages')
  text('summary',r.company+' · '+r.mode+' · '+(r.recipient || 'No named recipient')+' · '+r.strategy.persona)
  text('context',el('summary').textContent+' · v'+r.saved_version+' · '+r.workplace)
  text('reviewError','')
  el('copies').replaceChildren()
  el('decision').hidden = !!history
  el('comment').value = ''
  const blocked = r.mode!=='Reviewable draft' || r.issues.some(a=>a.length) ||
    ['Rejected','Changes requested'].includes(r.status)
  el('approve').disabled = blocked
  text('rule',r.research_hold?'Research hold. Approval blocked. Check '+[...r.missing,r.risk].filter(Boolean).join(', '):blocked?'Revise the flagged or returned copy first.':
    'Approval covers this exact private simulation only. Nothing will be sent.')
  for (const version of history || [r]) {
    const section = make('section','')
    const when = new Date(version.created).toLocaleString('en-GB',{timeZone:'Europe/Berlin'})
    section.append(make('h3','v'+version.version+' · '+version.status+' · '+version.persona),
      make('small',when+' Berlin · '+version.actor+' · '+(version.comment || 'No comment')))
    version.messages.forEach((m,i)=>{
      if (history && i!==step) return
      const copy = make('p',[m.subject,m.body].filter(Boolean).join('\n\n'))
      copy.lang = 'de'
      section.append(make('h3',m.channel+' · '+m.step+' · '+m.origin),copy,make('p',version.issues[i].join(' ')))
    })
    el('copies').append(section)
  }
  el('review').showModal()
  el('review').scrollTop = 0
}
el('buyer').onchange = () => {
  if (!discard()) { el('buyer').value = data.campaign.persona; return }
  work('Updating persona…',async () => {
    const campaign = await (await request('/api/v1/campaign','PUT',{revision,city,persona:el('buyer').value})).json()
    revision = campaign.revision
    el('studio').hidden = true
    const savedIndex = index
    language = 'de'
    await load()
    index = savedIndex
    step = 0
    draw()
    const generating = !current().messages.length && !current().blockers.length
    if (generating && !replay()) {
      await write(current(),'generate',{offline:offline()})
      await load()
    }
    return (generating && !replay() ? 'New sequence. ' : current().messages.length ? 'Saved sequence. ' : 'Check evidence. ')+
      'Buyer focus and questions updated. Previous approvals no longer apply.'
  })
}
el('batch').onclick = () => {
  if (!discard()) return
  work('Generating missing sequences…',async () => {
    pause = false
    el('stop').hidden = false
    for (const r of data.records) {
      if (pause) break
      if (r.messages.length || r.blockers.length) continue
      text('feedback','Generating '+r.company+'…')
      await write(r,'generate',{offline:offline()})
      await load()
    }
    return pause?'Paused. Generate missing to resume.':'Batch complete. Inspect origins and quality before review.'
  })
}
el('stop').onclick = () => { pause = true }
el('eligible').onchange = () => {
  if (!discard()) { el('eligible').checked = !el('eligible').checked; return }
  draw()
}
el('jump').onchange = () => selectCompany(Number(el('jump').value))
el('email').onclick = () => { if (discard()) showStep(0) }
el('linkedin').onclick = () => { if (discard()) showStep(3) }
el('load').onclick = reload
function regenerate(one) {
  if (current().messages.length && !confirm('Replace '+(one?'this step':'all six messages')+
    '? Saved edits stay in Versions. This revokes any approval.')) return
  change('generate',{step:one?step:null,offline:offline()})
}
el('one').onclick = () => regenerate(true)
el('generate').onclick = () => replay()?reload():regenerate(false)
el('method').onchange = method
el('options').onclick = () => {
  el('options').setAttribute('aria-expanded',el('options').getAttribute('aria-expanded')!=='true')
}
for (const name of ['compose','preview','evidence']) el(name).onclick = () => {
  if (dirty && !discard()) return
  showStep(step)
  activate(name)
}
for (const id of ['de','en']) el(id).onclick = () => {
  if (!discard()) return
  language = id
  showStep(step)
}
el('languageMode').onchange = () => {
  const mode = el('languageMode').value
  el('languageMode').value = message().language_mode
  if (!confirm('Change the output for all three steps in this channel? Any approval will be revoked.')) return
  change('mode',{step,language_mode:mode})
}
const revisionFields = () => ({step,language,translation_revision:message().translation_revision})
el('save').onclick = () => change('edit',{...revisionFields(),subject:el('subject').value,body:el('body').value})
el('translate').onclick = () => {
  if (confirm('Replace the other language with a reviewed translation? Edits remain in Versions.')) {
    change('translate',{...revisionFields(),replace_translation:true})
  }
}
el('validate').onclick = () => change('validate',revisionFields())
for (const [id,lang] of [['copy',''],['copyDe','_de'],['copyEn','_en']]) el(id).onclick = async () => {
  const m = message()
  try {
    await navigator.clipboard.writeText([m['subject'+lang],m['body'+lang]].filter(Boolean).join('\n\n'))
    text('copyResult','Copied to clipboard. Keep this draft private.')
  } catch { text('copyResult','Clipboard unavailable. Select the draft text to copy it manually.') }
}
el('close').onclick = () => el('review').close()
el('all').onclick = () => { if (discard()) { showStep(step); dialog() } }
el('history').onclick = () => work('Loading history…',async () => {
  const history = await (await request(base+'/history?company='+encodeURIComponent(current().id))).json()
  dialog(history)
  return 'Showing saved versions of this step. Earlier decisions are historical.'
})
for (const name of ['approve','reject','request','reviewAction']) {
  el(name).onclick = () => change(name==='reviewAction'?'review':name,{comment:el('comment').value})
}
for (const id of ['body','subject']) el(id).oninput = () => {
  dirty = true
  el('save').disabled = false
  el('export').disabled = true
  text('warnings','Unsaved changes. Save to check wording and revoke any approval.')
  el('validate').disabled = el('translate').disabled = true
  count()
}
window.addEventListener('beforeunload',event=>{ if (dirty) { event.preventDefault(); event.returnValue = true } })
el('export').onclick = () => work('Checking the saved versions…',async () => {
  const blob = await (await request(base+'/export?'+new URLSearchParams({revision,source:data.source}))).blob()
  const a = make('a','')
  a.href = URL.createObjectURL(blob)
  a.download = 'Private_Outreach_Assessment.zip'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  return 'Private assessment package prepared. Keep it outside version control.'
})
paintCity(city)
reload()
