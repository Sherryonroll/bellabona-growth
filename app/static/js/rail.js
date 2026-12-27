const el = id => document.getElementById(id)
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
