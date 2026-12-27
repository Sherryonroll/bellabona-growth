export function check(value) {
  if (!value) throw new RangeError('Invalid planner input')
}
export function shape(value, keys) {
  check(value && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).sort().join(' ') === keys && Object.keys(value).length === keys.split(' ').length)
}
function integer(n, max, min = 0) {
  check(Number.isSafeInteger(n) && n >= min && n <= max)
}
export function calculate(plan) {
  shape(plan, 'bps cents days people weeks')
  const { people, days, bps, cents, weeks } = plan
  integer(people, 100000, 1)
  integer(bps, 10000)
  integer(cents, 790)
  integer(weeks, 52, 1)
  check(Array.isArray(days) && days.length === 5)
  const daily = days.map(day => {
    shape(day, 'attendance covered selected')
    integer(day.attendance, people)
    check(typeof day.selected === 'boolean' && typeof day.covered === 'boolean')
    // Round half up once per service day, then repeat whole meals.
    return day.selected && !day.covered ? Math.floor((day.attendance * bps + 5000) / 10000) : 0
  })
  const weekly = daily.reduce((a,b) => a+b, 0)
  const meals = weekly * weeks
  const prices = [790,1040]
  const perMeal = prices.map(p => p - cents)
  const pilots = daily.map((_,i) => i).filter(i => daily[i]).sort((a,b) => daily[b]-daily[a])
  return { daily, weekly, meals, prices, employer: meals*cents, perMeal,
    gross: prices.map(p => p*meals), employee: perMeal.map(p => p*meals), pilots }
}

export function business(data) {
  shape(data,'attribution city company email person plan')
  const clean = (s,max) => {
    check(typeof s === 'string' && !/\p{C}/u.test(s))
    s = s.normalize('NFC').trim().replace(/\s+/gu,' ')
    check(s.length >= 2 && s.length <= max && /^\p{L}[\p{L}\p{M}0-9 &.,'’()-]+$/u.test(s))
    return s
  }
  const person = clean(data.person,90)
  check(/^[\p{L}\p{M}.'’-]+( \p{L}[\p{L}\p{M}.'’-]*)+$/u.test(person))
  check(typeof data.email === 'string')
  const email = data.email.trim().toLowerCase()
  check(/^[a-z0-9](?:[a-z0-9_+.-]{0,62}[a-z0-9])?@example\.(com|net|org)$/.test(email) && !email.includes('..'))
  shape(data.attribution,'campaign creative medium source')
  for (const x of Object.values(data.attribution)) check(typeof x === 'string' && /^[a-zA-Z0-9_-]{0,48}$/.test(x))
  return {person,email,company:clean(data.company,120),city:clean(data.city,64),plan:data.plan,attribution:data.attribution}
}
