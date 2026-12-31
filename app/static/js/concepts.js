import {keep,restore} from './state.js'
const el=id=>document.getElementById(id)
function child(root,tag,text){
  const n=document.createElement(tag)
  n.textContent=text
  root.append(n)
  return n
}
export function concepts(catalogue,request,transfer){
  const form=el('conceptBrief'),fields=form.elements, cards=el('conceptCards'), status=el('conceptStatus')
  for(const city of catalogue.cities)fields.city.add(new Option(city,city))
  fields.city.value='Hamburg'
  for(const cta of catalogue.ctas)fields.cta.add(new Option(catalogue.translations[cta],cta))
  const previous=restore('concepts')
  let result=previous?.result,brief=previous?.brief
  if(previous)for(const [k,v] of Object.entries(previous.inputs))fields.namedItem(k).value=v
  function labels(){
    for(const o of fields.cta.options)o.text=fields.language.value==='de-DE'?o.value:catalogue.translations[o.value]
  }
  labels()
  fields.language.onchange=labels
  fields.buyer.onchange=()=>{
    fields.cta.value=fields.buyer.value==='Finance Manager'?'Lunchbudget berechnen':fields.buyer.value==='HR Manager'?'Teamlunch planen':'Büro-Lunch planen'
  }
  if(!previous)fields.buyer.onchange()
  const inputs=()=>({...Object.fromEntries(new FormData(form)),count:+fields.count.value})
  const save=()=>keep('concepts',{result,brief,inputs:inputs()})
  window.addEventListener('pagehide',save)
  function show(){
    cards.replaceChildren()
    if(!result)return
    status.textContent=brief.name+' · '+brief.city+' · '+brief.industry+' · '+result.model+' · '+result.requests+' model call(s) · '+(result.ms/1000).toFixed(1)+' s · '+result.accepted.length+' for review · '+result.rejected.length+' rejected. '+result.rejected.map(r=>r.angle+' — '+r.reason).join(' ')
    if(!result.accepted.length)status.textContent+=' Change the direction or regenerate. No substitute was used.'
    for(const c of result.accepted){
      const card=child(cards,'article','')
      child(card,'h3',c.angle+' · '+c.format)
      child(card,'p',c.buyer+' · '+c.pain)
      const label=child(card,'label','AI hook · edit before selection')
      const edit=child(label,'textarea','')
      edit.value=c.edit??c.hook
      edit.maxLength=100
      edit.oninput=()=>{c.edit=edit.value;save()}
      child(card,'p',c.copy+' '+c.value)
      child(card,'p',c.cta+' · '+c.visual)
      child(card,'small',c.hypothesis+' '+c.metric)
      const buttons=child(card,'div','')
      const select=child(buttons,'button','Use in editor')
      select.onclick=()=>{
        if(!edit.value.trim().endsWith('?')){status.textContent='Finish the hook with a question. Check the wording before rendering.';return}
        if(!confirm('Replace the matching editor draft with this hook, city, buyer, CTA and visual template? Supporting copy is for review only.'))return
        transfer(brief,c,edit.value.trim())
        el('proposals').open=false
        el('editor').scrollIntoView()
        el('hook').focus({preventScroll:true})
      }
      const reject=child(buttons,'button','Reject')
      reject.className='secondary'
      reject.onclick=()=>{
        result.accepted=result.accepted.filter(v=>v!==c)
        result.rejected.push({angle:c.angle,reason:'Declined by operator'})
        save();show()
      }
    }
    form.querySelector('button').textContent='Regenerate concepts'
  }
  form.onsubmit=async e=>{
    e.preventDefault()
    if(form.inert)return
    const input=inputs()
    form.inert=cards.inert=true
    status.textContent='Writing questions with local Qwen and checking catalogue similarity…'
    try{
      const data=await request('/concepts',input)
      brief=input;result=data
      save();show()
    }catch(error){status.textContent=error.message+' Previous proposals, if shown, are unchanged.'}
    finally{form.inert=cards.inert=false}
  }
  show()
}
