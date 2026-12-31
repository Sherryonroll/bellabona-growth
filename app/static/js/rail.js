import {product,keep,restore} from './state.js'
const el = id => document.getElementById(id)
let pendingMarket
export function trackMarket(promise){
  if(!product)return
  pendingMarket=promise
  const clear=()=>{if(pendingMarket===promise)pendingMarket=null}
  promise.then(clear,clear)
}
if(product){
  // Native navigation must not cancel an in-flight market save on blur.
  document.getElementById('rail').addEventListener('click',event=>{
    const a=event.target.closest('a')
    if(!a || !pendingMarket)return
    event.preventDefault()
    const saved=pendingMarket
    saved.then(ok=>{if(ok && (!pendingMarket || pendingMarket===saved))location.assign(a.href)})
  })
  // A restored document can carry an expired revision from an earlier market.
  window.addEventListener('pageshow', event=>{if(event.persisted)location.reload()})
  document.body.classList.toggle('fold',!!restore('fold'))
  const outreach=document.querySelector('#rail a[href="/outreach"]')
  if(location.pathname==='/outreach')keep('workspace',location.search==='?practice=1')
  if(restore('workspace'))outreach.href='/outreach?practice=1'
  const crm=document.querySelector('#rail a[href="/crm"]')
  if(location.pathname==='/crm')keep('voiceView',new URLSearchParams(location.search).get('view')==='voice')
  if(restore('voiceView'))crm.href='/crm?view=voice'
  // Source links are for inspection only. Keep the operator inside the local product.
  document.addEventListener('click',e=>{
    const a=e.target.closest('a[href]')
    if(!a || new URL(a.href).origin===location.origin || a.download)return
    e.preventDefault()
    let note=a.nextElementSibling
    if(!note?.classList.contains('source-note')){
      note=document.createElement('p');note.className='source-note'
      a.after(note)
    }
    note.textContent='External browsing is off. Source · '+a.href
  },true)
}
const compact = matchMedia('(max-width: 900px)')
export function drawer(open) {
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
  keep('fold',document.body.classList.contains('fold'))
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

if(product){
  const expires=Date.now()+Number(el('rail').dataset.seconds)*1000
  const reminder=document.createElement('aside')
  reminder.className='expiry'
  reminder.setAttribute('role','alert')
  document.body.append(reminder)
  function checkTime(){
    const left=expires-Date.now()
    reminder.hidden=left>300000
    if(left>0){
      reminder.textContent='Session ends in '+Math.ceil(left/60000)+' min. Save drafts before restarting.'
      setTimeout(checkTime,Math.min(left,30000))
    }else{
      reminder.textContent='Private session ended. Copy unsaved text first. Close this window and restart Start-GrowthOS.ps1 in PowerShell.'
    }
  }
  checkTime()
  const original=window.fetch.bind(window)
  window.fetch=async(...args)=>{
    const response=await original(...args)
    if(response.status===401 && ['/api/','/attended/api/'].some(path=>response.url.startsWith(location.origin+path))){
      reminder.hidden=false
      reminder.textContent='Session expired. Copy unsaved text, close the window and restart Start-GrowthOS.ps1 in PowerShell.'
    }
    return response
  }
}
