// The only allowed operations here use the server's fictional provider.
import {keep,restore} from './state.js'
const el=id=>document.getElementById(id)
let version,epoch=0,timer,order,busy=false
const inputs=()=>el('simulation').elements
const values=()=>({area:inputs().area.value,coverage:inputs().coverage.value,
  target:inputs().target.valueAsNumber,allowance:inputs().allowance.valueAsNumber})
function estimate(){
  const v=values(),cost=(v.coverage==='extended'?2:1)*v.target
  el('estimateUnits').textContent=Number.isFinite(cost)?
    'Estimate · '+cost+' simulated units · '+(cost>v.allowance?'Above your limit':'0 live credits'):'Enter a target.'
}
function paint(){
  const phase=order?.phase, review=phase==='Review', running=phase==='Running'
  el('simulation').inert=busy||running||review
  el('approvePlan').hidden=!review
  el('approvePlan').disabled=busy||!review||order.estimate>order.plan.allowance
  el('stopPlan').hidden=!review&&!running
  el('stopPlan').disabled=busy
  el('stopPlan').textContent=review?'Revise order':'Cancel remaining work'
  const box=el('sampleResults')
  box.replaceChildren()
  el('orderStatus').textContent=''
  if(!order)return
  const {plan,rows}=order
  if(running||review)el('demoOptions').open=true
  el('orderStatus').textContent=[phase,order.city,order.buyer,
    order.towns.length?'Includes '+order.towns.join(', '):'City only',
    review?plan.target+' fictional workplaces':rows.length+' of '+plan.target+' workplaces',
    (review?order.estimate+' estimated':order.used+' used')+' / '+plan.allowance+' simulated units',
    '0 live credits'].join(' · ')
  if(review&&order.estimate>plan.allowance)el('orderProblem').textContent='Revise the target or the unit limit before approving.'
  if(rows.length&&!running&&!review){
    const button=document.createElement('button')
    button.type='button'
    button.textContent='Open fictional results in Practice drafts pipeline'
    button.onclick=()=>window.dispatchEvent(new CustomEvent('sample95'))
    box.append(button)
  }
  for(const row of rows){
    const detail=document.createElement('details')
    const summary=document.createElement('summary')
    summary.textContent='Fictional · '+row.company+' · '+row.score+'/100 · '+row.stage
    const text=document.createElement('p')
    text.textContent=[row.address,'Workforce '+row.staff,'Canteen · '+row.canteen,'Fixture pages · '+row.sources.join(', ')].join(' · ')
    detail.append(summary,text)
    box.append(detail)
  }
}
async function request(path='',data){
  const turn=++epoch
  clearTimeout(timer)
  busy=!!path
  el('orderProblem').textContent=''
  if(path)paint()
  try{
    const res=await fetch('/api/v1/simulation'+path,{method:path?'POST':'GET',
      headers:{'X-CSRF-Token':document.querySelector('[name=csrf]').content,'Content-Type':'application/json'},
      signal:AbortSignal.timeout(6000),body:data?JSON.stringify({...data,revision:version}):undefined})
    const state=await res.json()
    if(turn!==epoch)return
    if(!res.ok)throw Error(state.error.message)
    order=state
    if(order?.phase==='Review'||order?.phase==='Running'){
      for(const [k,v] of Object.entries(order.plan))if(inputs()[k])inputs()[k].value=v
      estimate()
    }
    if(order?.phase==='Running')timer=setTimeout(()=>request(),450)
  }catch(error){
    if(turn===epoch)el('orderProblem').textContent=error.message+' Refresh to check the latest state.'
  }finally{if(turn===epoch){busy=false;paint()}}
}
export function showOrder(data,revision){
  const city=el('settings').elements.city.value
  const exists=!!data.run
  el('rehearsal').hidden=false
  el('marketMode').textContent=exists?'Saved research · '+city:'Offline practice · '+city
  el('marketReason').textContent=(exists?'Open Leads for saved evidence. ':'No saved run for this selection. ')+
    'Validate the city in Discover. Live research requires a separate authorized order.'
  el('demoOptions').hidden=false
  if(version===revision){
    if(!busy)request()
    return
  }
  version=revision
  ++epoch
  clearTimeout(timer)
  order=null
  busy=false
  paint()
  el('demoOptions').open=false
  const form=el('simulation')
  form.reset()
  const key='sim:'+city+':'+el('settings').elements.persona.value
  const saved=restore(key)
  if(saved)for(const [k,v] of Object.entries(saved))if(inputs()[k])inputs()[k].value=v
  inputs().area.options[1].disabled=city!=='Nuremberg'
  if(city!=='Nuremberg')inputs().area.value='city'
  form.oninput=()=>{estimate();if(form.checkValidity())keep(key,values())}
  form.onsubmit=e=>{e.preventDefault();if(!busy)request('/plan',values())}
  for(const [id,action] of [['approvePlan','approve'],['stopPlan','cancel']]){
    el(id).onclick=()=>{if(!busy&&order)request('/decision',{ticket:order.ticket,action})}
  }
  estimate()
  request()
}
