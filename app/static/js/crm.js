import './rail.js'
const $ = id => document.getElementById(id)
const form = document.querySelector('form')
const date = v => new Date(v).toLocaleString('en-GB',{timeZone:'Europe/Berlin'}) + ' Berlin'
const euro = n => new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'}).format(n/100)
let page = 0, filters = {}, current
function add(root, tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  root.append(node)
  return node
}
async function post(path,body) {
  const res = await fetch('/api/v1/crm/'+path,{method:'POST',body:JSON.stringify(body),
    signal:AbortSignal.timeout(9000),headers:{'Content-Type':'application/json',
    'X-CSRF-Token':document.querySelector('[name=csrf]').content}})
  if(!res.ok) throw res.status
  return res.json()
}
const weekdays = ['Monday','Tuesday','Wednesday','Thursday','Friday']
function metrics(node,fields) {
  node.replaceChildren()
  for (const [label,value] of fields) {
    const group = add(node,'div','')
    add(group,'dt',label)
    add(group,'dd',value)
  }
}
function recommend({plan,estimate}) {
  const best = estimate.pilots.filter(i=>estimate.daily[i]===estimate.daily[estimate.pilots[0]])
  const covered = weekdays.filter((_,i)=>plan.days[i].covered)
  const list = names => new Intl.ListFormat('en').format(names)
  if(!best.length) {
    const selected = plan.days.filter(d=>d.selected)
    if(!selected.length) return 'No delivery days selected. Review the weekly schedule.'
    if(selected.every(d=>d.covered)) return 'Every selected day has catering. Keep the current arrangement.'
    return 'No meals expected. Check attendance and participation before considering a pilot.'
  }
  const demand = best.map(i=>weekdays[i]+' ('+plan.days[i].attendance+' on site)')
  return 'Review '+list(demand)+'. Expect about '+estimate.daily[best[0]]+
    (best.length>1?' meals on each of these days.':' meals that day.')+
    (covered.length?' Existing catering covers '+list(covered)+'.':'')
}
function detail(item,focus=false) {
  current = item.receipt
  for(const node of $('list').children) node.setAttribute('aria-pressed',String(node.dataset.id===current))
  const root = $('record')
  root.hidden = false
  root.replaceChildren()
  const {plan,estimate,attribution} = item
  const back = add(root,'a','Back to enquiries')
  back.href = '#inbox'
  const head = add(root,'div','')
  head.className = 'heading'
  add(head,'h2',item.company)
  add(head,'span',item.stage).className='badge'
  add(root,'p',item.city+' · '+item.person+' · '+item.email)
  const stats = add(root,'dl','')
  stats.className = 'metrics'
  metrics(stats,[['Office size',item.people],['Meals / week',estimate.weekly],
    ['Meals · '+plan.weeks+(plan.weeks===1?' week':' weeks'),estimate.meals],['Employer total',euro(estimate.employer)]])
  add(root,'p','Gross meal value '+estimate.gross.map(euro).join(' – ')+' · Before subsidy, not revenue')
  const action = add(root,'div','')
  action.className = 'suggestion'
  const copy = add(action,'div','')
  add(copy,'h3',item.stage==='Completed'?'Internal review complete':item.title)
  add(copy,'p',recommend(item))
  add(copy,'small',item.assigned_to+(item.stage==='Completed'?' · Closed':' · Due '+date(item.due)))
  if(item.stage!=='Completed') {
    const target = item.stage==='Pending'?'In review':'Completed'
    add(action,'button',target==='Completed'?'Complete task':'Start review').onclick = () =>
      load({task:item.task,expected:item.stage,target})
  }
  add(root,'h3','Office week'+' · '+plan.bps/100+'% participation')
  const table = add(root,'table','')
  const tr = table.createTHead().insertRow()
  for (const name of ['Day','On site','Delivery','Meals']) add(tr,'th',name).scope='col'
  const body = table.createTBody()
  plan.days.forEach((d,i)=>{
    const row = body.insertRow()
    add(row,'th',weekdays[i]).scope='row'
    const track = row.insertCell()
    const meter = add(track,'meter','')
    meter.max=item.people
    meter.value=d.attendance
    meter.setAttribute('aria-label',weekdays[i]+' attendance')
    add(track,'span',d.attendance)
    row.insertCell().textContent = d.covered ? (d.selected?'Selected · Covered':'Off · Covered') : d.selected?'Selected':'Off'
    row.insertCell().textContent = estimate.daily[i]
    if(d.selected && !d.covered) row.className='chosen'
  })
  const info=add(root,'details','')
  add(info,'summary','Demo receipt & attribution · '+(attribution.source||'Direct').replaceAll('_',' '))
  add(info,'p',current+' · '+date(item.created))
  add(info,'p',[item.version,attribution.source,attribution.medium,attribution.campaign,attribution.creative].filter(Boolean).join(' / '))
  add(info,'p',euro(plan.cents)+' subsidy per meal')
  add(root,'h3','Task history')
  const ol = add(root,'ol','')
  for(const event of item.history) {
    const li=add(ol,'li',event.stage)
    add(li,'small',date(event.created))
  }
  if(focus) root.focus()
}
async function load(change) {
  const identity = change ? $('record').querySelector('h2').textContent+' · '+current.slice(-8) : ''
  let saved = ''
  $('feedback').textContent = change?'Updating…':'Loading enquiries…'
  form.inert = $('refresh').disabled = true
  $('paging').hidden = true
  $('counts').replaceChildren()
  $('record').hidden = true
  $('list').replaceChildren()
  $('next').disabled = $('prev').disabled = true
  $('refresh').textContent = 'Refresh'
  try {
    if(change) {
      await post('move',change)
      saved = identity+' · '+change.target+' saved. '
    }
    const {items,more,counts} = await post('search',{...filters,page})
    metrics($('counts'),[['Enquiries',counts.total],['Pending',counts.pending],['In review',counts.reviewing],['Completed',counts.completed]])
    $('paging').hidden = !page && !more
    $('feedback').textContent = saved+(items.length?'':'No enquiries here. Check your filters or submit a fictional plan.')
    for(const item of items) {
      const row = add($('list'),'button','')
      row.dataset.id = item.receipt
      add(row,'b',item.company+' · '+item.city)
      add(row,'small',date(item.created).split(',')[0]+' · '+item.estimate.weekly+' meals/week')
      add(row,'span',item.stage+' · '+item.receipt.slice(-8))
      row.onclick = () => detail(item,true)
    }
    $('page').textContent = String(page+1)
    $('next').disabled = !more
    $('prev').disabled = page===0
    const match = items.find(x=>x.receipt===current)
    if(change && !match) {
      if(items.length) $('feedback').textContent += 'Choose another enquiry to continue.'
      $('inbox').focus()
    } else if(items.length) detail(match||items[0],!!change)
  } catch(status) {
    $('feedback').textContent = saved+(status===401?'Session expired. Reopen the private launcher.':
      status===409?'Task changed. Refresh to see the latest status.':'CRM unavailable. Check storage and retry.')
    $('refresh').textContent = 'Retry'
  } finally { form.inert = $('refresh').disabled = false }
}
$('refresh').onclick = () => load()
$('prev').onclick = () => {page--;load()}
$('next').onclick = () => {page++;load()}
const mobile = matchMedia('(max-width:760px)')
mobile.onchange = () => { $('filters').open = !mobile.matches }
mobile.onchange()
form.onreset = () => {filters={};page=0;load()}
form.onsubmit = event => {
  event.preventDefault()
  if(mobile.matches) $('filters').open = false
  filters = Object.fromEntries(new FormData(form))
  if(!filters.stage) delete filters.stage
  page = 0
  load()
}
load()
