import {calculate,business} from './plan.mjs'
import {endpoint,siteKey} from './settings.mjs'
const $ = id => document.getElementById(id)
const form = document.querySelector('form')
const copy = [...document.querySelectorAll('[data-en]')]
copy.forEach(el => el.dataset.de = el.textContent)
let updateProof = () => {}
let en = false, plan, days, busy = false, receipt = '', widget, timer
const t = (de,eng) => en ? eng : de
const rows = [75,120,105,90,60].map((n,i) => {
  const row = document.querySelector('tbody').insertRow()
  row.innerHTML = '<th scope="row"></th><td><input required type="number" min="0"></td><td><input type="checkbox"></td><td><input type="checkbox"></td><td></td>'
  const [count,on,covered] = row.querySelectorAll('input')
  const meter = document.createElement('meter')
  meter.setAttribute('aria-hidden','true')
  count.after(meter)
  count.value = n
  on.checked = i === 1
  count.oninput = () => { count.dataset.edited = 'yes' }
  for(const box of [on,covered]) {
    const label = document.createElement('label')
    box.replaceWith(label)
    label.append(box)
  }
  return {row,count,on,covered,meter,defaultCount:n}
})
function language() {
  document.documentElement.lang = en ? 'en':'de'
  $('lang').lang = en ? 'de':'en'
  $('lang').textContent = t('English','Deutsch')
  copy.forEach(el => el.textContent = el.dataset[en?'en':'de'])
  days = t(['Mo','Di','Mi','Do','Fr'],['Mon','Tue','Wed','Thu','Fri'])
  const names = t(['Montag','Dienstag','Mittwoch','Donnerstag','Freitag'],['Monday','Tuesday','Wednesday','Thursday','Friday'])
  rows.forEach(({row,count,on,covered},i) => {
    row.cells[0].textContent = days[i]
    ;[count,on,covered].forEach((el,j) => el.setAttribute('aria-label', names[i]+' '+document.querySelectorAll('thead th')[j+1].textContent))
  })
  $('slide').ariaLabel = t('Teilnahme','Participation')
  render()
  updateProof()
  if (receipt) confirmed()
}
const attr = {}
const params = new URLSearchParams(location.search)
for (const key of ['source','medium','campaign','creative']) {
  const value = params.get('utm_'+(key==='creative'?'content':key))
  attr[key] = value && /^[a-zA-Z0-9_-]{1,48}$/.test(value) ? value : ''
}
function compare(plan,money) {
  const format = new Intl.NumberFormat(t('de-DE','en-IE'),{style:'percent',maximumFractionDigits:2})
  const rates = new Set([Math.max(0,plan.bps-1000),plan.bps,Math.min(10000,plan.bps+1000)])
  $('variants').replaceChildren()
  for (const bps of rates) {
    const scenario = calculate({...plan,bps})
    const row = $('variants').insertRow()
    const label = document.createElement('th')
    label.scope = 'row'
    label.textContent = format.format(bps/10000)
    if (bps === plan.bps) {
      row.className = 'active'
      label.textContent += t(' · aktuell',' · current')
    }
    row.append(label)
    row.insertCell().textContent = scenario.meals
    row.insertCell().textContent = money(scenario.employer)
  }
}
function render() {
  const city = $('city').value.trim()
  const weeks = $('weeks').valueAsNumber
  const people = $('people').valueAsNumber
  const out = $('result')
  clearTimeout(timer)
  $('issue').textContent = ''
  $('jump').textContent = ''
  out.replaceChildren()
  $('period').textContent = t('Ihre Schätzung','Your estimate')
  if ($('context')) $('context').textContent = ''
  plan = null
  const inputs = rows.map(({count,on,covered,row,meter}) => {
    row.className = covered.checked ? 'covered' : on.checked ? 'active' : ''
    meter.max = people || 1
    meter.value = count.valueAsNumber || 0
    count.max = people
    row.cells[4].textContent = '–'
    return {attendance:count.valueAsNumber,selected:on.checked,covered:covered.checked}
  })
  try {
    if ($('controls').querySelector(':invalid')) throw Error()
    const candidate = {people,weeks,days:inputs,bps:Math.round($('rate').valueAsNumber*100),cents:Math.round($('sub').valueAsNumber*100)}
    const r = calculate(candidate)
    plan = candidate
    const fmt = new Intl.NumberFormat(t('de-DE','en-IE'),{style:'currency',currency:'EUR'})
    const money = n => fmt.format(n/100)
    $('compare').hidden = !inputs.some(d=>d.selected && !d.covered && d.attendance>0)
    compare(plan,money)
    const range = a => a.map(money).join(' – ')
    const names = indexes => indexes.map(i=>days[i]).join(', ')
    const add = (label,value,cls='row') => {
      const div = document.createElement('div')
      div.className = cls
      div.textContent = label
      if (value !== undefined) {
        const b = document.createElement('b')
        b.textContent = value
        div.append(b)
      }
      out.append(div)
    }
    rows.forEach(({row},i) => row.cells[4].textContent = r.daily[i])
    $('period').textContent = city+' · '+weeks+t(weeks===1?' Woche':' Wochen',weeks===1?' week':' weeks')
    if ($('context')) $('context').textContent = $('period').textContent+' · '+people+t(' Mitarbeitende',' people')
    add(money(r.employer),undefined,'total')
    add(t('Arbeitgeberzuschuss insgesamt','Total employer contribution'),undefined,'caption')
    add(t('Essen pro Woche','Meals per week'),r.weekly)
    add(t('Essen insgesamt','Total meals'),r.meals)
    add(t('Gesamtwert','Gross meal value'),range(r.gross))
    add(t('Eigenanteil pro Essen','Employee per meal'),range(r.perMeal))
    add(t('Eigenanteil insgesamt','Employee total'),range(r.employee))
    const gaps = inputs.flatMap((d,i)=>d.selected&&!d.covered?[i]:[])
    if (gaps.length) add(t('Noch unversorgt','Uncovered days'),names(gaps))
    const best = r.pilots[0]
    const full = t(['Montag','Dienstag','Mittwoch','Donnerstag','Freitag'],['Monday','Tuesday','Wednesday','Thursday','Friday'])
    const top = r.pilots.filter(i=>r.daily[i]===r.daily[best]).map(i=>full[i]).join(t(' oder ',' or '))
    const message = best !== undefined ?
      t('Testtag mit dem größten Bedarf: ','Highest demand for a pilot: ')+top+' · '+r.daily[best]+t(' Essen.',' meals.') :
      !inputs.some(d=>d.selected) ? t('Wählen Sie einen Liefertag.','Select a delivery day.') :
      !gaps.length ? t('Alle gewählten Tage sind versorgt. Behalten Sie Ihre Lösung bei.','All selected days are covered. Keep your current arrangement.') :
      t('Keine Portionen erwartet. Prüfen Sie Anwesenheit und Teilnahme.','No meals expected. Check attendance and participation.')
    add(message,undefined,'tip')
    const summary = r.meals+t(' Essen · ',' meals · ')+money(r.employer)+t(' Zuschuss',' subsidy')
    $('jump').textContent = summary
    const link = document.createElement('span')
    link.textContent = t('Ergebnis ansehen','View result')+' · '+weeks+t(weeks===1?' Woche':' Wochen',weeks===1?' week':' weeks')
    $('jump').append(link)
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)
      out.querySelector('.total').animate([{opacity:.7,transform:'translateY(3px)'},{opacity:1,transform:'none'}],180)
    timer = setTimeout(()=> $('announce').textContent = summary,350)
  } catch {
    $('compare').hidden = true
    const day = rows.findIndex(({count})=>count.validity.rangeOverflow)
    $('issue').textContent = out.textContent = day < 0 ?
      t('Bitte Stadt und Zahlen prüfen.','Check your city and numbers.') :
      days[day]+t(' · höchstens ',' · at most ')+people+t(' Personen vor Ort.',' people on site.')
  }
  if ($('cta')) $('cta').disabled = !plan
}
$('controls').oninput = e => {
  if(e.target === $('people') && e.target.validity.valid) {
    for (const {count,defaultCount} of rows) {
      if (!count.dataset.edited) count.value = Math.round(defaultCount*e.target.valueAsNumber/120)
    }
  }
  if(e.target === $('slide')) $('rate').value = e.target.value
  if(e.target === $('rate')) $('slide').value = e.target.value
  if(receipt) {
    receipt = ''
    form.reset()
    form.hidden = false
    if(siteKey) { verified=false; tokenState='expired' }
    $('request').hidden = true
    $('notice').textContent = ''
  }
  render()
}
$('lang').onclick = () => { en = !en; language() }
// Submission module
let verified = !siteKey, loading = false, tokenState = '', generation = 0, proofTimer
const messages = {
  loading:['Prüfung wird geladen…','Loading verification…'],
  pending:['Bitte Sicherheitsprüfung abschließen.','Complete the security check.'],
  ready:['Prüfung abgeschlossen.','Verification complete.'],
  expired:['Prüfung abgelaufen. Bitte erneut prüfen.','Verification expired. Try again.'],
  failed:['Prüfung fehlgeschlagen. Bitte erneut versuchen.','Verification failed. Try again.'],
  blocked:['Prüfung blockiert oder nicht verfügbar. Verbindung prüfen und erneut versuchen.','Verification blocked or unavailable. Check your connection and retry.']
}
updateProof = () => {
  $('proofStatus').textContent = tokenState ? t(...messages[tokenState]) : ''
  $('retryProof').hidden = !['expired','blocked','failed'].includes(tokenState)
  $('send').disabled = busy || !verified
}
function startProof() {
  const instance = ++generation
  clearTimeout(proofTimer)
  if (widget !== undefined) window.turnstile.remove(widget)
  widget = undefined
  function state(next) {
    if (instance !== generation) return
    tokenState = next
    verified = next === 'ready'
    loading = next === 'loading'
    if (!loading) clearTimeout(proofTimer)
    updateProof()
  }
  state('loading')
  proofTimer = setTimeout(()=>state('blocked'),10000)
  function show() {
    if(instance !== generation || !loading) return
    state('pending')
    try {
      widget = window.turnstile.render('#challenge',{
        sitekey:siteKey, action:'planner', retry:'never', 'refresh-expired':'never',
        callback:()=>state('ready'), 'expired-callback':()=>state('expired'),
        'timeout-callback':()=>state('expired'), 'error-callback':()=>state('failed')
      })
    } catch { state('failed') }
  }
  if(window.turnstile) return show()
  $('loader')?.remove()
  const script = document.createElement('script')
  script.id = 'loader'
  script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
  script.onload = show
  script.onerror = () => state('blocked')
  document.head.append(script)
}
$('retryProof').onclick = startProof
$('cta').onclick = () => {
  $('request').hidden = false
  $('request').querySelector('h2').focus()
  $('request').scrollIntoView()
  if (siteKey && widget === undefined && !loading) startProof()
  updateProof()
}
$('sample').onclick = () => {
  form.elements.person.value = 'Lena Beispiel'
  form.elements.company.value = 'Musterwiese Demo'
  form.elements.email.value = 'lena@example.org'
}
function confirmed() {
  form.hidden = true
  $('notice').textContent = t('Demo gespeichert. Interne Aufgabe erstellt. Referenz ','Demo saved. Internal task created. Reference ')+receipt
}
// Remember only a random unresolved key. Never persist contact fields or the plan.
function pending(id) {
  try {
    if (id === null) sessionStorage.removeItem('planner-pending')
    else if (id) sessionStorage.setItem('planner-pending',id)
    else return sessionStorage.getItem('planner-pending')
  } catch { /* Active-page retries still work when storage is disabled. */ }
}
let attempt
form.onsubmit = async event => {
  event.preventDefault()
  if (busy || receipt || !verified) return
  const {company,email,person,website} = form.elements
  let body
  try {
    if(!plan) throw Error()
    body = business({company:company.value,person:person.value,email:email.value,city:$('city').value,plan,attribution:attr})
  } catch {
    $('notice').textContent = t('Bitte Stadt, Zahlen, Namen und Beispieladresse prüfen.','Check city, numbers, names and example email.')
    $('notice').focus()
    return
  }
  busy = true
  $('controls').inert = form.inert = true
  $('send').disabled = true
  $('notice').textContent = t('Wird gespeichert…','Saving…')
  try {
    const key = JSON.stringify(body)
    if (!attempt) attempt = {key,id:pending() || crypto.randomUUID()}
    if (attempt.key !== key) attempt = {key,id:crypto.randomUUID()}
    pending(attempt.id)
    const proof = siteKey ? window.turnstile.getResponse(widget) : ''
    const res = await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:attempt.id,body,proof,website:website.value}),signal:AbortSignal.timeout(15000)})
    if(!res.ok) throw res.status
    const data = await res.json()
    if(!/^[a-f0-9-]{36}$/.test(data.receipt)) throw Error()
    receipt = data.receipt
    pending(null)
    confirmed()
  } catch(status) {
    if (status===409) { pending(null); attempt = undefined }
    $('notice').textContent = status===409 ? t('Andere Angaben wurden bereits gespeichert. Erneutes Senden erstellt eine neue Anfrage.','Different details were already saved. Sending again creates a new enquiry.') :
      status===429 ? t('Bitte in einer Minute erneut versuchen.','Try again in one minute.') :
      status===403 ? t('Prüfung wiederholen und erneut senden.','Repeat verification and retry.') :
      t('Speicherung nicht bestätigt. Bitte mit denselben Daten erneut versuchen.','Save unconfirmed. Retry with the same details.')
  } finally {
    busy = false
    $('controls').inert = form.inert = false
    $('send').disabled = !!siteKey
    $('notice').focus()
    if(siteKey && !receipt) startProof()
  }
}
language()
