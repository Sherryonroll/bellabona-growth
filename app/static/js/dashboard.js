import {setupMicrophone} from './microphone.js'
import {paintCity} from './city.js'
import {showResult} from './result.js'

const el = id => document.getElementById(id)
const csrf = document.querySelector('meta[name=csrf]').content
const city = el('city'), persona = el('persona'), scenario = el('scenario'), input = el('evidence')
let campaign = {run: el('main').dataset.run, city: city.value, persona: persona.value, revision: el('main').dataset.revision}
let running, saving = false, notification, pending, lastCancel = -Infinity, checkId = 0
paintCity(campaign.city)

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
setupMicrophone(status)

// The compact rail and the off-canvas drawer have independent states.
const compact = matchMedia('(max-width: 900px)')
const phone = matchMedia('(max-width: 760px)')
const pipeline = document.querySelector('.pipeline')
function orderPanels() {
  const work = document.querySelector('.work')
  if (phone.matches) work.after(pipeline)
  else work.before(pipeline)
}
phone.onchange = orderPanels
orderPanels()
function drawer(open) {
  document.body.classList.toggle('drawer', open)
  document.querySelector('.workspace').inert = open
  document.querySelector('.skip').inert = open
  el('nav').setAttribute('aria-expanded', compact.matches ? open : !document.body.classList.contains('fold'))
  if (open) el('closeNav').focus()
}
function closeNav() {
  drawer(false)
  el('nav').focus()
}
el('nav').onclick = () => {
  if (compact.matches) return drawer(true)
  document.body.classList.add('switching')
  document.body.classList.toggle('fold')
  drawer(false)
}
document.querySelector('.workspace').ontransitionend = event => {
  if (event.propertyName === 'margin-left') document.body.classList.remove('switching')
}
compact.onchange = () => {
  document.body.classList.remove('switching')
  drawer(false)
}
drawer(false)
el('closeNav').onclick = el('shade').onclick = closeNav
document.addEventListener('keydown', event => {
  if (!document.body.classList.contains('drawer')) return
  if (event.key === 'Escape') closeNav()
  if (event.key === 'Tab') {
    const first = el('closeNav'), last = document.querySelector('.environment')
    if (document.activeElement === (event.shiftKey ? first : last)) {
      event.preventDefault()
      ;(event.shiftKey ? last : first).focus()
    }
  }
})
function navigation() {
  document.querySelectorAll('aside a').forEach(a => {
    if (a.hash === (location.hash || '#overview')) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  })
}
window.addEventListener('hashchange', navigation)
document.querySelectorAll('aside a').forEach(a => a.onclick = () => {
  drawer(false)
  const target = document.querySelector(a.hash)
  target.tabIndex = -1
  target.focus()
})
navigation()

function count() {
  el('counter').textContent = input.value.length + ' / 900'
}
function clearResult() {
  el('result').replaceChildren()
  el('result').hidden = el('error').hidden = true
}
let draft = ''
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
  campaign = next
  const main = el('main')
  main.dataset.revision = next.revision
  main.dataset.run = next.run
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
    if (scenario.value === 'custom') scenario.value = '0'
    selectScenario()
    paintCity(next.city)
  }
  city.value = next.city
  persona.value = next.persona
  reveal(document.querySelector('.scope'))
}

let desired
async function change(nextCity, buyer) {
  desired = pending = {city: nextCity, persona: buyer}
  city.value = campaign.city
  persona.value = campaign.persona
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
    }
    el('custom').close()
    notify('Campaign updated', 1400)
  } catch (error) {
    pending = null
    if (el('custom').open) el('cityError').textContent = error.message
    else {
      el('syncError').textContent = error.message + ' Reload to sync.'
      el('syncError').hidden = false
    }
  } finally {
    desired = null
    saving = false
    controls()
  }
}

function confirmCity() {
  return !draft.trim() ||
    window.confirm('Changing cities clears your custom evidence. Continue?')
}
city.onchange = () => {
  const value = city.value
  city.value = campaign.city
  if (!confirmCity()) return
  if (value) return change(value, desired?.persona || campaign.persona)
  el('cityError').textContent = el('cityInput').value = ''
  el('custom').showModal()
}
el('dismiss').onclick = () => el('custom').close()
el('customForm').onsubmit = event => {
  event.preventDefault()
  const value = el('cityInput').value.trim().normalize('NFC')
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
    showResult(el('result'), data, performance.now() - start)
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
  if (draft.trim()) {
    event.preventDefault()
    event.returnValue = true
  }
})
