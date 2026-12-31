import './rail.js'
const market=document.querySelector('.calculator').dataset
const url=new URL(location.href)
const originCity=url.searchParams.get('local_city')
if(!url.searchParams.has('utm_campaign')){
  url.searchParams.set('utm_campaign','local_'+market.campaign)
  const original=location.href
  history.replaceState(null,'',url)
  try{await import('/planner/planner.mjs')}finally{history.replaceState(null,'',original)}
}else await import('/planner/planner.mjs')
import {keep,restore} from './state.js'

// Calculator controls only. Never copy the contact form, proof or submission into storage.
const notice=document.querySelector('#notice')
const link=document.createElement('a')
link.href='/crm'
link.className='receipt-link'
link.hidden=true
notice.after(link)
new MutationObserver(()=>{
  const receipt=notice.textContent.match(/[a-f0-9-]{36}$/)?.[0]
  link.hidden=!receipt || !document.querySelector('form').hidden
  if(!link.hidden){
    link.textContent=document.documentElement.lang==='en'?'Open enquiry in CRM →':'Anfrage im CRM öffnen →'
    keep('inbox',{page:0,filters:{},current:receipt})
    keep('voiceView',false)
    document.querySelector('#rail a[href^="/crm"]').href='/crm'
  }
}).observe(notice,{childList:true})
const controls = document.querySelector('#controls')
const inputs = [...controls.querySelectorAll('input')]
const previous = restore('estimate:'+market.campaign)
if(previous?.inputs.length===inputs.length){
  inputs.forEach((field,i)=>{
    const saved=previous.inputs[i]
    if(field.type==='checkbox')field.checked=saved.value
    else field.value=saved.value
    if(saved.edited)field.dataset.edited='yes'
  })
  controls.dispatchEvent(new Event('input'))
  if(previous.en)document.querySelector('#lang').click()
}
const city=document.querySelector('#city')
if(city&&(!previous||originCity)){
  city.value=originCity&&/^[\p{L} -]{2,48}$/u.test(originCity)?originCity:market.city
  city.dispatchEvent(new Event('input',{bubbles:true}))
}
window.addEventListener('pagehide',()=>keep('estimate:'+market.campaign,{
  en:document.documentElement.lang==='en',
  inputs:inputs.map(field=>({value:field.type==='checkbox'?field.checked:field.value,edited:field.dataset.edited}))
}))
