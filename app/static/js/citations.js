// An incomplete scrape stays verbatim under the disclosure. Never complete its missing words.
export function excerpt(raw, fallback='See original evidence below.'){
  const text=String(raw||'').trim().replace(/\s+/g,' ')
  const sentences=text.match(/(?:^|(?<=[.!?])\s+)[A-ZÄÖÜẞ][^.!?]{16,220}[.!?](?=\s|$)/gu)||[]
  return [...new Set(sentences.map(s=>s.trim()))].slice(0,1).join(' ')||fallback
}
export function question(value,role=''){
  const q=String(value||'').match(/(?:^|[.!]\s+)([^.!?\n]{5,240}\?)/u)
  if(q)return q[1].trim()
  if(role.includes('Finance'))return 'How would you assess a lunch budget at different levels of participation?'
  if(role.includes('HR'))return 'What would help colleagues join a shared lunch?'
  if(role.includes('Workplace'))return 'Which breaks, if any, fall outside existing meal service?'
  return 'How is lunch organised on days when colleagues are on site?'
}
export function cite(parent,label,item){
  const block=document.createElement('details')
  block.className='citation'
  for(const [tag,value] of [['summary',label+' · observed '+(item.observed||'date unknown')],['p',item.fact],['small',item.url]]){
    const child=document.createElement(tag)
    child.textContent=value
    block.append(child)
  }
  parent.append(block)
}
