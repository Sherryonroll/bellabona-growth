import {product,keep,restore} from './state.js'
import {drawer,trackMarket} from './rail.js'
import {setupMicrophone} from './microphone.js'
import {paintCity} from './city.js'
import {showResult} from './result.js'

const el = id => document.getElementById(id)
const csrf = document.querySelector('meta[name=csrf]').content
const city = el('city'), persona = el('persona'), scenario = el('scenario'), input = el('evidence')
let campaign = {run: el('main').dataset.run, city: city.value, persona: persona.value, revision: el('main').dataset.revision}
let running, saving = false, notification, pending, lastCancel = -Infinity, checkId = 0
paintCity(campaign.city)
import {pipeline as pipelineView} from './pipeline.mjs'
const initialStages = document.querySelector('.stages').cloneNode(true)
const stageLabels = [...document.querySelectorAll('.pipeline li')]
const initialLabels = stageLabels.map(item=>item.querySelector('span').textContent)
async function updatePipeline() {
  if(product)return
  const revision = campaign.revision
  const badge = document.querySelector('.pipeline-label span')
  const stages = document.querySelector('.stages')
  function display(labels, values, status) {
    badge.textContent = status
    if(product){
      el('coverage').textContent=status==='Loading research…'?status:
        values[0]?values[1]+' '+labels[1].toLowerCase()+' from '+values[0]+' candidates. '+values[2]+' '+labels[2].toLowerCase()+'.':
        'No saved pipeline for this selection.'
      el('nextAction').textContent=values[0]?'Next · Check site headcount and buyer authority before considering a draft.':'Next · Explore offline simulation or choose a saved research city.'
    }
    stageLabels.forEach((item,i)=>{
      item.title = labels[i]
      item.querySelector('span').textContent = labels[i]
      item.querySelector('b').textContent = values[i]
    })
  }
  display(initialLabels, ['–','–','–','–'], 'Loading research…')
  const notes = stages.querySelectorAll('p')
  notes.forEach((p,i)=>{p.textContent = initialStages.querySelectorAll('p')[i].textContent})
  try {
    const data = await api('research?brief=true')
    if (revision !== campaign.revision || data.revision !== revision) return
    const view = pipelineView(data)
    if (!view) return display(initialLabels, [0,0,0,0], 'Preview · no live activity')
    display(view.labels, view.values, view.status)
    if(product)el('coverage').textContent+=' '+view.note
    notes[0].textContent = view.note
    notes[1].textContent = 'Qualification requires verified fit, a named buyer and genuine interest. Simulations never count.'
  } catch {
    if (campaign.revision === revision) display(initialLabels,[0,0,0,0],'Research unavailable · reload to retry')
  }
}
updatePipeline()

async function api(path, method = 'GET', body, signal) {
  const request = await fetch('/api/v1/' + path, {
    method, signal: signal || AbortSignal.timeout(6000),
    headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
    body: body && JSON.stringify(body)
  })
  const data = await request.json()
  if (!request.ok) throw new Error(data.error.message + ' (' + data.request_id.slice(0,8) + ')')
  return data
}

function notify(text, duration = 2600) {
  clearTimeout(notification)
  el('notice').textContent = text
  notification = setTimeout(() => { el('notice').textContent = '' }, duration)
}

function reveal(node) {
  node.classList.remove('changed')
  requestAnimationFrame(() => requestAnimationFrame(() => node.classList.add('changed')))
}

function status(id, value, label = value) {
  const target = el(id)
  target.dataset.state = value
  target.textContent = label
  reveal(target)
}

async function health() {
  const id = ++checkId
  el('refresh').disabled = true
  for (const id of ['backend','ollama','model','overall']) status(id, 'Checking', 'Checking…')
  const [server, local] = await Promise.allSettled([api('health'), api('health/ollama')])
  if (checkId !== id) return
  const backend = server.value?.backend || 'Unavailable'
  status('backend', backend)
  status('ollama', local.value?.ollama || 'Not tested')
  status('model', local.value?.model || 'Not tested')
  el('local').textContent = backend === 'Available' ? 'Connected' : 'Unavailable'
  const ready = backend === 'Available' && local.value?.model === 'Available' && local.value?.ollama === 'Available'
  const label = ready ? 'Local services online' : 'Check local services'
  status('overall', ready ? 'Available' : 'Unavailable', label)
  el('overall').setAttribute('aria-label', label + ' · View system health')
  el('overall').title = label + ' · View system health'
  el('checked').textContent = server.status === 'rejected' ? server.reason.message :
    'Last checked ' + new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', second: '2-digit'})
  el('refresh').disabled = false
}

el('refresh').onclick = health
health()
if(product){
  el('openMic').hidden=true
  el('microphone').textContent='Off in local mode'
}else setupMicrophone(status)

// The compact rail and the off-canvas drawer have independent states.

const phone = matchMedia('(max-width: 760px)')
const pipeline = document.querySelector('.pipeline')
function orderPanels() {
  const work = document.querySelector('.work')
  if (phone.matches) work.after(pipeline)
  else work.before(pipeline)
}
phone.onchange = orderPanels
orderPanels()
function navigation() {
  if(product){
    const lab=location.hash==='#lab'
    el('overview').classList.toggle('lab-page',lab)
    el('lab').hidden=!lab
    el('health').hidden=el('overviewActions').hidden=pipeline.hidden=lab
    if(lab)requestAnimationFrame(()=>window.scrollTo(0,0))
  }
  document.querySelectorAll('aside a').forEach(a => {
    if (a.hash === (location.hash || '#overview')) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  })
}
window.addEventListener('hashchange', navigation)
document.querySelectorAll('aside a').forEach(a => a.onclick = () => {
  drawer(false)
  if (!a.hash) return
  const target = document.querySelector(a.hash)
  target.tabIndex = -1
  target.focus()
})
navigation()

function count() {
  el('counter').textContent = input.value.length + ' / 900'
}
function clearResult() {
  analysis=null
  el('result').replaceChildren()
  el('result').hidden = el('error').hidden = true
}
let draft = ''
let analysis=null
function recent(){
  if(!product)return
  const list=el('labHistory')
  list.querySelectorAll('button').forEach(b=>b.remove())
  const rows=(restore('labHistory')||[]).filter(r=>r.data.revision===campaign.revision && r.data.run===campaign.run)
  list.hidden=!rows.length
  for(const entry of rows){
    const b=document.createElement('button')
    b.type='button'
    b.className='secondary'
    b.textContent=entry.at+' · '+entry.text.slice(0,40)
    b.onclick=()=>{
      if(running||saving)return
      if(input.value!==entry.text&&!confirm('Restore this earlier analysis and replace the current text?'))return
      scenario.value='custom'
      draft=input.value=entry.text
      count()
      analysis=entry
      showResult(el('result'), entry.data, entry.elapsed)
    }
    list.append(b)
  }
}
function saveLab(){
  keep('lab:'+campaign.city,{draft,scenario:scenario.value})
  keep('labResult',analysis)
}
function restoreLab(){
  const local=restore('lab:'+campaign.city)
  draft=local?.draft||''
  scenario.value=local?.scenario||'0'
  input.value=scenario.selectedOptions[0]?.dataset.text??draft
  const saved=restore('labResult')
  if(saved?.data?.revision===campaign.revision && saved.data.run===campaign.run){
    analysis=saved
    showResult(el('result'), saved.data, saved.elapsed, false)
  }
  count()
}
restoreLab()
const handoff=restore('evidence952')
if(product&&handoff){
  keep('evidence952',null)
  if(handoff.city===campaign.city&&handoff.revision===campaign.revision&&(!draft||confirm('Replace your current Lab text with saved research excerpts?'))){
    clearResult()
    draft=input.value=handoff.text;scenario.value='custom';count()
    document.querySelector('#lab .tag').textContent='Saved source excerpts · review only'
  }
}
recent()
window.addEventListener('pagehide',saveLab)
function selectScenario() {
  clearResult()
  input.value = scenario.selectedOptions[0].dataset.text ?? draft
  if (scenario.value === 'custom') input.focus()
  count()
}
scenario.onchange = selectScenario
input.oninput = () => {
  draft = input.value
  scenario.value = 'custom'
  clearResult()
  count()
}
count()

function controls() {
  // Keep the selectors interactive while requests are serialized.
  el('customForm').querySelector('button:not([type])').disabled = saving
  scenario.disabled = input.readOnly = el('analyse').disabled = Boolean(running) || saving
  el('cancel').hidden = document.querySelector('.skeleton').hidden = !running
  el('analyse').querySelector('span').textContent = running ? 'Analysing…' : 'Analyse'
  el('analysis').setAttribute('aria-busy', Boolean(running))
}
function cancel() {
  if (running) lastCancel = performance.now()
  running?.abort()
  running = null
  controls()
}

function applyCampaign(next) {
  const moved = next.city !== campaign.city
  if(moved)saveLab()
  campaign = next
  recent()
  updatePipeline()
  const main = el('main')
  main.dataset.revision = next.revision
  main.dataset.run = next.run
  window.dispatchEvent(new Event('market95'))
  el('activeBuyer').textContent = next.persona
  if (moved) {
    draft = ''
    el('cityTitle').textContent = next.city
    document.querySelector('.campaign').dataset.city = next.city
    city.querySelector('[data-custom]')?.remove()
    if (![...city.options].some(o => o.value === next.city)) {
      const option = new Option(next.city, next.city)
      option.dataset.custom = ''
      city.add(option, city.options.length - 1)
    }
    next.scenarios.forEach((s,i) => { scenario.options[i].dataset.text = s.text })
    restoreLab()
    paintCity(next.city)
  }
  city.value = next.city
  persona.value = next.persona
  reveal(document.querySelector('.scope'))
}

let desired
function change(nextCity,buyer) {
  const active=saving
  const promise=saveCampaign(nextCity,buyer)
  if(!active)trackMarket(promise)
  return promise
}
async function saveCampaign(nextCity, buyer) {
  desired = pending = {city: nextCity, persona: buyer}
  if (saving) return
  cancel()
  clearResult()
  el('syncError').hidden = true
  saving = true
  controls()
  try {
    while (pending) {
      const selection = pending
      pending = null
      const next = await api('campaign', 'PUT', {...selection, revision: campaign.revision})
      applyCampaign(next)
      if(pending){
        city.value=pending.city
        persona.value=pending.persona
      }
    }
    el('custom').close()
    notify('Campaign updated', 1400)
    return true
  } catch (error) {
    pending = null
    if (el('custom').open) el('cityError').textContent = error.message
    else {
      el('syncError').textContent = error.message + ' Reload to sync.'
      el('syncError').hidden = false
    }
  } finally {
    city.value=campaign.city
    persona.value=campaign.persona
    desired = null
    saving = false
    controls()
  }
}

function confirmCity() {
  return product || !draft.trim() ||
    window.confirm('Changing cities clears your custom evidence. Continue?')
}
city.onchange = () => {
  const value = city.value
  if(!value || !product)city.value = campaign.city
  if (!confirmCity()) return
  if (value) return change(value, desired?.persona || campaign.persona)
  el('cityError').textContent = el('cityInput').value = ''
  el('custom').showModal()
}
el('dismiss').onclick = () => el('custom').close()
el('customForm').onsubmit = event => {
  event.preventDefault()
  const value = el('cityInput').value.trim().replace(/\s+/g,' ').normalize('NFC')
  if (!/^\p{L}[\p{L}\p{M}]*(?:[ -]\p{L}[\p{L}\p{M}]*)*$/u.test(value) ||
      [...value].length < 2 || [...value].length > 48) {
    el('cityError').textContent = 'Use 2–48 letters, single spaces or hyphens.'
    el('cityInput').focus()
  } else if (!saving) change(value, campaign.persona)
}
persona.onchange = () => change(desired?.city || campaign.city, persona.value)

el('cancel').onclick = () => {
  cancel()
  notify('Analysis cancelled')
  el('analyse').focus()
}
el('analysis').onsubmit = async event => {
  event.preventDefault()
  if (running || saving) return
  clearTimeout(notification)
  el('notice').textContent = ''
  clearResult()
  const controller = new AbortController()
  running = controller
  controls()
  const submission = crypto.randomUUID()
  const start = performance.now()
  try {
    // Give the server's 150 ms disconnect poll time to release the cancelled inference.
    const grace = 200 - (start - lastCancel)
    if (grace > 0) await new Promise(resolve => setTimeout(resolve, grace))
    if (controller !== running) return
    const data = await api('intelligence/analyse', 'POST', {
      revision: campaign.revision, submission, text: input.value
    }, AbortSignal.any([controller.signal, AbortSignal.timeout(55000)]))
    if (controller !== running) return
    if (data.revision !== campaign.revision || data.persona !== campaign.persona ||
        data.run !== campaign.run || data.submission !== submission || data.validation !== 'passed') {
      throw new Error('Analysis no longer matches this campaign. Reload and retry.')
    }
    analysis={data,elapsed:performance.now()-start,text:input.value,at:new Date().toLocaleTimeString()}
    keep('labHistory',[analysis,...(restore('labHistory')||[])].slice(0,5))
    recent()
    showResult(el('result'), data, analysis.elapsed)
  } catch (error) {
    if (controller !== running) return
    el('error').textContent = error.name === 'TimeoutError' ? 'Request timed out. Try again.' :
      error instanceof TypeError ? 'Cannot reach the local app. Check the server and try again.' : error.message
    el('error').hidden = false
    health()
  } finally {
    if (running === controller) cancel()
  }
}

window.addEventListener('pagehide', cancel)
window.addEventListener('beforeunload', event => {
  if (!product && draft.trim()) {
    event.preventDefault()
    event.returnValue = true
  }
})
