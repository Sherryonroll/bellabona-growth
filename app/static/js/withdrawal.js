// No destructive default. Escape and closing this dialog preserve the existing record.
export function confirmWithdrawal(active=false, description='this conversation') {
  return new Promise(resolve=>{
    const dialog=document.createElement('dialog')
    dialog.className='voiceWithdrawal'
    dialog.setAttribute('aria-labelledby','withdrawTitle')
    dialog.setAttribute('aria-describedby','withdrawDetail')
    const add=(tag,text)=>{
      const child=document.createElement(tag)
      child.textContent=text
      dialog.append(child)
      return child
    }
    add('h2','Withdraw consent?').id='withdrawTitle'
    add('p',(active?'Audio has stopped. ':'')+'This permanently removes the local transcript, recording, review, CRM decision, task and any simulated booking for '+description+'.').id='withdrawDetail'
    add('p','The financial receipt remains. Provider retention and any downloaded copies are separate.')
    const keep=add('button',active?'End and keep review':'Keep review')
    keep.autofocus=true
    keep.onclick=()=>dialog.close('keep')
    const remove=add('button','Withdraw consent and delete')
    remove.className='secondary'
    remove.onclick=()=>dialog.close('delete')
    dialog.addEventListener('close',()=>{
      dialog.remove()
      resolve(dialog.returnValue==='delete')
    },{once:true})
    document.body.append(dialog)
    dialog.showModal()
  })
}
