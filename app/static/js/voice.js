import './rail.js'
import {confirmWithdrawal} from './withdrawal.js'
import {paintCity} from './city.js'

paintCity(document.getElementById('scenarioMarket')?.dataset.city||'Nuremberg')

const el = id => document.getElementById(id)
const csrf = document.querySelector('meta[name=csrf]').content
const focus = {
  'Office Manager': 'Which office days are busiest, and who coordinates lunch?',
  'HR Manager': 'Which food preferences and subsidy options matter to employees?',
  'Finance Manager': 'How would uncertain participation affect the monthly budget?',
  'Facilities Manager': 'Does the canteen stay open for colleagues on the late shift?',
  'Managing Director': 'Is the remaining gap important enough to justify a tasting?'
}
const consentFields = ['microphone', 'recording', 'hosted']
const attendance=el('attendedInfo')
const canvas=el('wave')
function level(samples){
  if(!canvas)return
  const ctx=canvas.getContext('2d')
  ctx.clearRect(0,0,250,42)
  ctx.fillStyle='#387659'
  for(let i=0;i<35;i++){
    const start=Math.floor(i*(samples?.length||0)/35)
    const v=Math.abs(samples?.[start]||0)
    const h=3+Math.min(37,Math.round(v*180))
    ctx.fillRect(4+i*7,21-h/2,4,h)
  }
}
level()
let permitTimer, historyMode=false, canPermit=false
const inline=el('permit95')
function resetPermit(){
  if(!inline)return
  el('prepaid95').value=''
  el('billing95').checked=el('authorize95').checked=false
  el('review').disabled=!canPermit
  enabled=false
}
if(inline)el('fresh95').onclick=()=>{
  if(inProgress||finishing)return
  if(review&&!el('recap').hidden&&!confirm('Begin a fresh authorization? The existing review stays in Interactive history.'))return
  history.replaceState(null,'','/voice?talk=1#new')
  location.reload()
}
let review, client, timer, joinTimer, enabled = false, inProgress = false
let meter, captions, captionStart, playback, scenario, origin, finishing, refused = false
const sourceLabel = () => origin === 'synthetic' ? 'Synthetic simulation' :
  origin === 'live' ? 'Live assessment' : 'Simulation only'

async function request(path, body, signal) {
  const options = body ? {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
    body:JSON.stringify(body)} : {}
  const response = await fetch('/api/v1/voice' + path, { ...options, signal, cache:'no-store', redirect:'error' })
  if (!response.ok) {
    const problem = (await response.json()).error
    if (path === '/sessions') throw new StartError(problem?.code)
    throw new Error(problem?.message || 'Reload the private workspace.')
  }
  return response
}

class StartError extends Error {
  constructor(code) {
    super('Voice start failed')
    this.code = code
  }
}

function startMessage(code) {
  const messages = {
    sdk:'Voice SDK failed to load.', device:'Microphone or WebRTC is unavailable in this browser.',
    policy:'Browser policy blocks microphone access.', NotAllowedError:'Microphone permission denied.',
    NotFoundError:'No microphone found.', NotReadableError:'Microphone unavailable or in use.',
    OverconstrainedError:'Microphone settings unsupported.', SecurityError:'Browser blocked capture.',
    session:'No valid response from the local session service.', permit:'Session authorization expired.',
    review:'Review expired or changed.', scope:'Session expired or unavailable.', disabled:'Live start is disabled.',
    recheck:'Emma configuration recheck failed.', storage:'Private checkpoint failed.',
    reservation:'Budget reservation failed.', quota:'Insufficient available budget.',
    create_timeout:'Retell call creation timed out.', create_unavailable:'Retell creation could not be confirmed.',
    create_response:'Invalid call creation response.', attach_failed:'Call reference could not be saved.',
    join_ice:'Join blocked by ICE server validation.', join_id:'Invalid call identifier.',
    join_transport:'Unsupported gateway transport.', join_token:'Invalid temporary join token.',
    expiry_missing:'Retell creation response omitted the expiry.',
    expiry_malformed:'Retell creation response had an invalid expiry type.',
    expiry_units:'Retell creation response did not use Unix milliseconds.',
    expiry_elapsed:'Temporary join expired on the server before handoff.',
    browser_expiry:'Browser received an invalid join timestamp.',
    browser_elapsed:'Temporary join expired before browser connection.',
    playback:'Browser could not play the remote audio.', join:'Invalid session credentials.',
    client:'Voice SDK initialization failed.', rtc_start:'WebRTC or gateway setup failed.',
    disconnected:'Gateway disconnected before connection.', active:'Voice connection failed during the session.'
  }
  if (code==='create_http_402') return 'Retell declined billing. Check prepaid credit without changing the limit.'
  if (code==='create_http_401'||code==='create_http_403') return 'Retell denied access. Check the operator account and agent.'
  if (typeof code === 'string' && /^create_http_[1-5][0-9]{2}$/.test(code)) return 'Retell call creation HTTP ' + code.slice(-3) + '.'
  if (typeof code === 'string' && /^gateway_[1-5][0-9]{2}$/.test(code)) return 'Gateway HTTP ' + code.slice(-3) + '.'
  return typeof code === 'string' && Object.hasOwn(messages, code) ? messages[code] : messages.session
}

function clearReview() {
  review = null
  finishing = null
  refused = false
  el('recap').hidden = true
  if(el('resolution')){el('resolution').hidden=true;el('resolution').replaceChildren()}
  for (const id of ['facts','objections','appointment','missing','action','opportunity','notes','executive']) el(id).replaceChildren()
  clearAudio()
  el('retry').hidden = el('discard').hidden = el('listen').hidden = el('timer').hidden = true
  display('outcome','')
  display('evidence','')
  el('turns').textContent = 'No conversation recorded.'
  el('download').hidden = true
  display('mute', 'Mute')
  el('focus').textContent = focus[el('persona').value]
  el('decision').textContent = 'Approval applies only to this role-play.'
  el('start').disabled = true
  el('consent').hidden = true
  el('withdrawActive').hidden=true
  consentFields.forEach(id => { el(id).checked = false;el(id).disabled=false })
  el('review').disabled = el('auth').dataset.good !== 'true'
  resetPermit()
}
function display(id, text, good = false) {
  el(id).textContent = text
  el(id).dataset.good = String(good)
}

async function refresh() {
  enabled = false
  display('error', '')
  display('auth', 'Unverified')
  display('credentials', 'Unavailable')
  display('metadata', 'Unverified')
  display('version', 'Unknown')
  display('checked', 'No saved verification')
  display('identity', 'Retell AI · Awaiting verification')
  display('mode','Live testing disabled')
  display('detail','')
  display('config','Requires review')
  display('capture','Not started')
  display('live','Unverified')
  display('conversation','None in session')
  display('assessment','Not started')
  el('openSaved').hidden = true
  el('issues').replaceChildren()
  clearReview()
  el('refresh').disabled = true
  if(attendance?.dataset.armed==='no'){
    display('mode','Offline · operator approval required')
    display('identity','Emma V2 · English (US) · Willa')
    display('credentials','Not accessed')
    display('metadata','Not checked')
    display('budget','No call permit. Attended approval checks prepaid credit and reserves up to $1 for a single attempt.')
    el('refresh').hidden=true
    return
  }
  try {
    const data = await (await request('')).json()
    scenario = data.scenario
    historyMode=!!data.archive_mode
    if(data.development&&el('profileName')){
      display('profileName','Emma S9A.4 Development · Berlin calendar at start')
      display('rolePrivacy','Your notes stay private. Emma receives the role, fictional employer, simulation flag and a Berlin test calendar snapshot.')
    }
    if(el('permitClock')&&!inline){
      clearInterval(permitTimer)
      const expiry=Date.now()+data.permit_seconds*1000
      const update=()=>{
        const seconds=Math.max(0,Math.ceil((expiry-Date.now())/1000))
        display('permitClock',inProgress?'Attempt in use':!data.live_enabled||!enabled?'No unused permit':
          seconds?'Start permit remaining · '+Math.floor(seconds/60)+'m '+seconds%60+'s':'Permit expired. Restart from PowerShell.')
        if(!seconds&&!inProgress&&origin==='live'){enabled=false;el('start').disabled=true}
      }
      permitTimer=setInterval(update,1000)
    }
    origin = data.origin
    display('origin', origin === 'live' ? 'Live test mode · idle' : sourceLabel())
    display('credentials', data.credentials, data.credentials === 'Stored')
    display('auth', data.authenticated ? 'Verified' : 'Unverified', data.authenticated)
    display('metadata', data.details ? 'Verified' : 'Unverified', data.details)
    if (data.authenticated) {
      display('version', (data.published ? 'Published ' : 'Draft ') + 'v' + data.version)
      display('checked', 'Last verified · ' + data.checked)
      display('identity', [data.voice, data.language === 'en-US' ? 'English (US)' : data.language,
        data.model === 'tell-1' ? 'Tell-1' : data.model].join(' · '))
      const seconds = Math.floor(data.duration / 1000)
      const minutes = data.duration ? Math.floor(seconds/60) + 'm ' + seconds%60 + 's' : 'Unknown'
      const memory = data.memory === null ? 'unverified' : data.memory ? 'enabled' : 'off'
      display('detail', ['Limit ' + minutes, data.retention ? data.retention + ' day retention' : 'No automatic deletion reported',
        data.signed ? 'Signed URLs' : 'Check URLs', 'Contact memory ' + memory,
        data.guards.join(' input / ') + ' output filters', data.extraction + ' extraction fields'].join(' · '))
      if (!data.issues.length) display('config','Checks passed',true)
    }
    for (const issue of data.issues) {
      const row = document.createElement('li')
      row.textContent = issue
      el('issues').append(row)
    }
    if (origin === 'synthetic') {
      display('credentials','Fixture')
      display('metadata','Synthetic')
      display('checked','Test configuration · no provider connection')
    }
    enabled = data.live_enabled === true && data.issues.length === 0
    display('mode', origin === 'synthetic' ? 'Offline test · no live audio' : enabled ? 'One test authorized' : 'Live testing disabled')
    display('budget',enabled ? (origin === 'synthetic' ? 'Mock values only. ' : '') +
      'Limit ' + data.duration/1000 + ' seconds. Reserve $' + (data.reserve/100).toFixed(2) +
      ' against $6 and 26 minutes.' + (data.remaining_ms == null ? '' : ' Time left ' + Math.floor(data.remaining_ms/1000) + ' seconds.') :
      'Live testing requires separate approval. Check Billing and account webhooks in Retell.')
    display('callStatus', enabled ? 'Approve the fictional scenario first. Microphone off.' :
      'Live testing is disabled. Your microphone is off.')
    clearReview()
    el('openSaved').hidden = !data.saved_available
    if(historyMode){
      display('mode','Private history · live start disabled')
      display('callStatus','Choose a consented attempt in Interactive history.')
      display('budget','Local review only. No new call or credit reservation.')
      el('start').disabled=el('review').disabled=true
    }
    if(inline){
      display('origin','Attended simulation · credit required')
      canPermit=data.possible
      resetPermit()
      const funds=data.available==null?'Ledger unavailable':('$'+(data.available/100).toFixed(2)+' internal credit · '+Math.floor(data.remaining_ms/1000)+' s remaining')
      display('allowance95',funds+' · 238 s maximum per test. '+(data.calendar?'Berlin test calendar ready. ':'Calendar unavailable. ')+(canPermit?'Stored pin found. Live verification required.':'Check holds, credentials and remaining limits.'))
      display('auth','Awaiting live verification')
      display('metadata','Local snapshot only')
      display('config','Rechecked before start')
      display('budget','Internal ceiling $6 and 26 min · prepaid balance must be checked separately.')
      display('mode','Attended approval required')
      display('callStatus','Review the role and billing first. Microphone off.')
      const permission=await navigator.permissions?.query({name:'microphone'}).catch(()=>null)
      display('deviceState',!navigator.mediaDevices?.getUserMedia?'Microphone API unavailable':'Microphone off · '+(permission?.state||'permission checked at Start'))
    }
    if (data.resume && data.live_verified && !(inline&&location.hash==='#new')) {
      if(inline){
        historyMode=true
        canPermit=false
      }
      review = data.resume
      origin = 'live'
      display('origin','Saved conversation · live assessment')
      display('mode','Private review · microphone off')
      el('review').disabled = el('persona').disabled = true
      await finish()
    }
  } catch (error) { display('error', error.message) }
  finally { el('refresh').disabled = false }
}

el('openRecording').onclick = async () => {
  const code = el('savedCode').value.trim()
  el('savedCode').value = ''
  el('openRecording').disabled = true
  try {
    await request('/saved',{code})
    await refresh()
  } catch { display('error','Could not open this saved conversation. Check the code and current operator session.') }
  finally { el('openRecording').disabled = false }
}
el('refresh').onclick = refresh
if(el('setupRole'))el('setupRole').onclick=()=>el('persona').focus()
el('persona').onchange = async () => {
  const prior = review
  const unused = !inProgress && !finishing && el('recap').hidden && el('retry').hidden
  clearReview()
  if (prior && unused) {
    el('review').disabled = true
    try { await request('/cancel',{review:prior}) }
    catch { display('error','Could not invalidate approval. Reopen the private workspace.'); return }
    el('review').disabled = false
  }
}
el('review').onclick = async () => {
  el('review').disabled = el('persona').disabled = el('refresh').disabled = true
  display('error', '')
  try {
    let grant={}
    if(inline){
      grant={prepaid:Number(el('prepaid95').value),billing:el('billing95').checked,authorize:el('authorize95').checked}
      if(!canPermit||!grant.billing||!grant.authorize||!Number.isInteger(grant.prepaid)||grant.prepaid<100||grant.prepaid>1000)
        throw new Error('Confirm both checks and enter 100–1000 whole prepaid cents.')
      display('decision','Verifying Retell draft and remaining allowance…')
    }
    const response = await request(inline?'/authorize':'/review', {...grant,revision:el('main').dataset.revision,
      persona:el('persona').value, scenario, approved:true})
    const data = await response.json()
    if (data.scenario !== scenario || data.variables.persona !== el('persona').value ||
        data.variables.company !== 'Lindenwerk Demo GmbH' || data.variables.simulation !== 'true') throw new Error('Review the scenario again.')
    if(inline){
      el('consent').hidden=true
      consentFields.forEach(id=>el(id).checked=false)
      el('start').disabled=true
      resetPermit()
      display('origin','Attended simulation · one permit')
      origin='live'
      enabled=data.live_enabled
      display('decision','Verified')
      display('auth','Verified',true)
      display('metadata','Verified',true)
      display('config','Development pin verified',true)
      el('issues').replaceChildren()
      display('mode','One attended attempt')
      const until=Date.now()+data.permit_seconds*1000
      clearInterval(permitTimer)
      permitTimer=setInterval(()=>{
        const left=Math.ceil((until-Date.now())/1000)
        display('permitClock',inProgress?'Attempt in use':left>0?'Start within '+left+' s':'Expired · authorize again')
        if(left<=0&&!inProgress){enabled=false;el('start').disabled=true;clearInterval(permitTimer)}
      },1000)
    }
    review = data.review
    el('consent').hidden = !(enabled && data.live_enabled === true)
    if(attendance && !el('consent').hidden)el('microphone').focus()
    display('decision',enabled?'Scenario approved. Review all three permissions, then start when ready.':'Scenario approved. A live permit is required.')
  } catch (error) {
    clearReview()
    display('error', error.message)
  } finally { el('persona').disabled = el('refresh').disabled = false }
}

function consented() {
  return enabled && review && !el('consent').hidden && consentFields.every(id => el(id).checked)
}
el('consent').onchange = () => {
  el('start').disabled = inProgress || !consented()
  if (inProgress && !consented()) askWithdrawal()
}

function clearAudio() {
  const audio = el('audio')
  el('playbackSource').hidden = true
  display('played','Not checked')
  display('mediaStatus','')
  audio.pause()
  audio.removeAttribute('src')
  audio.hidden = true
  if (playback) URL.revokeObjectURL(playback)
  playback = null
}

function stop() {
  if (!inProgress) return
  const connected = Boolean(meter)
  inProgress = enabled = false
  clearTimeout(timer)
  clearTimeout(joinTimer)
  clearTimeout(captions)
  if(el('localCue')){el('localCue').hidden=true;el('localCue').textContent=''}
  clearInterval(meter)
  meter = null
  level()
  if(attendance)display("deviceState","Microphone off")
  const current = client
  client = null
  try { current?.mute() } catch {}
  try { current?.stopCall() } catch { display('error','Close this tab and verify capture stopped.') }
  el('consent').hidden = true
  el('mute').disabled = el('end').disabled = true
  display('connection', 'Disconnected')
  display('mic', 'Off')
  display('mode','Session closed')
  display('origin', sourceLabel() + (connected ? ' · ended' : ' · not connected'))
  display('capture',connected ? 'Checking' : 'Not started')
  display('callStatus', 'Session closed. Checking for results…')
  el('persona').disabled = el('refresh').disabled = false
}

function renderTurns(turns) {
  const rows = turns.map((turn,i) => {
    const p = document.createElement('p')
    const stamp = Number.isFinite(turn.start_sec) ? ' (' + turn.start_sec.toFixed(1) + 's)' : ''
    p.textContent = (i+1) + stamp + '. ' + (turn.role === 'agent' ? 'Emma · ' : 'Prospect · ') + turn.content
    return p
  })
  el('turns').replaceChildren(...rows)
  el('turns').scrollTop = el('turns').scrollHeight
}

function renderReview(result) {
  const e = result.evidence, c = result.commercial
  const ref = n => {
    const at = result.transcript[n-1]?.start_sec
    return n ? ' · turn ' + n + (Number.isFinite(at) ? ' at ' + at.toFixed(1) + 's' : '') : ''
  }
  const add = (id, value) => {
    const row = document.createElement('p')
    row.textContent = value
    el(id).append(row)
  }
  for (const id of ['facts','objections','appointment']) el(id).replaceChildren()
  display('source',sourceLabel() + ' · Human review required')
  display('executive',result.persona + ' · ' + c.summary)
  add('facts','Employees ' + (e.facts?.employees?.approx?'≈ ':'') + (e.employees ?? 'unknown') + ref(e.employee_turn))
  add('facts','On site ' + (e.facts?.attendance?.approx?'≈ ':'') + (e.attendance ?? 'unknown') + ref(e.attendance_turn))
  if (e.location) add('facts',e.location + ref(e.location_turn))
  add('facts',e.participation ? e.participation + ' meal participants' + ref(e.participation_turn) : 'Meal participation unknown')
  if (e.canteen) add('facts','Existing canteen' + ref(e.canteen))
  else if (e.possible_canteen) add('facts','Likely canteen · verify wording in audio' + ref(e.possible_canteen))
  if (e.closing) add('facts','Closes at ' + e.closing + (/AM|PM/.test(e.closing) ? '' : ' · AM/PM unconfirmed') + ref(e.closing_turn))
  if (e.later) add('facts','Late shifts' + ref(e.later) + (e.infrequent ? ' · infrequent' + ref(e.infrequent) : ''))
  if (e.restaurants) add('facts','Shift meals from restaurants' + ref(e.restaurants))
  if (e.cook) add('facts','Employees prepare food' + ref(e.cook))
  if (e.home) add('facts','Food brought from home' + ref(e.home))
  if (!e.canteen && !e.possible_canteen && !e.home && !e.restaurants && !e.facts?.provider && !e.facts?.arrangement) add('facts','Meal arrangements unknown')
  for (const [k,v] of Object.entries(e.facts||{})) {
    if (!['employees','attendance'].includes(k)) add('facts',k.replace('_',' ')+' · '+(v.approx?'≈ ':'')+(v.value===true?'reported':v.value)+ref(v.turns.at(-1)))
  }
  if (e.gap) add('facts','Uncovered meal hours' + ref(e.gap))
  if (e.interest) add('facts','Interest expressed' + ref(e.interest) + (e.uncertain_interest ? ' · verify tasting wording' : ''))
  if (e.stopped) add('facts','Refusal · conversation stopped' + ref(e.refused))
  e.corrections.forEach(text => add('facts',text))
  const citedResponses = new Set()
  for (const [k,label] of [['canteen','Canteen'],['price','Cost concern'],['contribution','Employer contribution']]) {
    const key = k==='canteen' && e.canteen_objection ? 'canteen_objection' : k
    if (!e[key]) {
      add('objections',k==='price' && e.facts?.price ? 'Affordability requirement · check payer' : label + (k==='contribution' ? ' · not established' : ' · not raised'))
      continue
    }
    const detail = key==='canteen_objection' ? ' · challenged need' : k==='canteen' ? ' · mentioned' : ' · raised'
    add('objections',label + detail + ref(e[key]))
    const n = e.responses[key]
    if (!n) add('objections','No response captured')
    else if (citedResponses.has(n)) add('objections','Same response · turn ' + n)
    else {
      add('objections','Emma · turn ' + n + ' · ' + result.transcript[n-1].content)
      citedResponses.add(n)
    }
  }
  if (!el('objections').childElementCount) add('objections','No objection identified')
  add('appointment',e.tasting ? 'Tasting' + ref(e.tasting) : e.demo ? 'Demo' + ref(e.demo) : 'No type proposed')
  if (e.date) {
    const year=e.year?(String(e.date).includes(String(e.year))?'':' · '+e.year):' · year not stated'
    add('appointment',e.date+ref(e.date_turn)+year)
  }
  if (e.clock) add('appointment',e.clock + (e.berlin_turn ? ' Berlin time' : ' · timezone unknown') + ref(e.time_turn))
  add('appointment',(e.accepted ? 'Assent heard' + ref(e.accepted) : 'No clear assent') + ' · Original conversation only')
  display('opportunity',c.opportunity)
  display('missing',c.missing.join(' · ') || 'Verify details against the transcript.')
  display('action',c.action)
  display('question',c.question || '')
  display('notes',[e.flagged.length && 'Check ambiguous or untrusted turns ' + e.flagged.join(', '),
    e.persona_change && 'Check role against approval' + ref(e.persona_change),
    'Assessment only. No qualified lead or external action.'].filter(Boolean).join(' · '))
  el('recap').hidden = false
}

async function liveText(ticket) {
  if (!inProgress || ticket !== review) return
  try {
    const packet = await (await request('/captions',{review:ticket}, AbortSignal.timeout(3500))).json()
    if (!inProgress || ticket !== review) return
    if (packet.turns.length) renderTurns(packet.turns)
    if(el('localCue')){
      el('localCue').hidden=!packet.cue
      el('localCue').textContent=packet.cue?'Local suggestion · provisional · '+packet.cue:''
    }
    if (el('signals')) window.dispatchEvent(new CustomEvent('booking-captions',{detail:packet.turns}))
    const userTurns = packet.turns.filter(t => t.role === 'user')
    if (packet.status === 'withdraw') return discard('spoken')
    if (userTurns.some(t => /\b(?:stop (?:the )?recording|withdraw (?:my )?consent|do not record|don['’]t record|delete (?:this |the |my )?recording|i (?:do not|don['’]t) consent|no more recording)\b/i.test(t.content))) return askWithdrawal()
    if (packet.status === 'refuse' || userTurns.some(t => /^\s*stop[.! ]*$|\b(?:no[ ,]+(?:thanks|thank you)|please stop|not interested|end (?:this |the )?call|stop calling|goodbye|leave me alone|i decline)\b/i.test(t.content))) {
      refused = true
      return finish()
    }
    if (packet.status === 'ended') return finish()
    if (packet.status === 'unavailable' || (packet.status === 'connecting' && performance.now()-captionStart > 6000)) throw new Error()
    captions = setTimeout(() => liveText(ticket), 300)
  } catch {
    if (inProgress && review === ticket && origin === 'live') {
      refused = true
      finish()
      display('error','Caption monitoring unavailable. Audio stopped for safety.')
    }
  }
}

async function finish() {
  const ticket = review
  if (!ticket || finishing === ticket) return
  finishing = ticket
  try { await collect(ticket) }
  finally { if (finishing === ticket) finishing = null }
}

async function collect(ticket) {
  stop()
  display('callStatus',historyMode?'Opening saved transcript…':'Conversation ended. Retrieving your transcript…')
  el('retry').hidden = true
  display('error','')
  for (const delay of [0,1500,3000,5000]) {
    if (delay) await new Promise(resolve => setTimeout(resolve,delay))
    if (ticket !== review) return
    try {
      const result = await (await request('/finish', {review:ticket,refused})).json()
      if (ticket !== review) return
      if (result.withdrawn) return discard('spoken')
      if (result.unjoined) {
        display('capture','Not started')
        display('callStatus','Retell confirmed no join. Zero charge. Reservation settled.')
        return
      }
      if (result.origin !== origin) throw new Error('Unexpected session origin.')
      renderTurns(result.transcript)
      renderReview(result)
      if(el('resolution')){
        const box=el('resolution'),d=result.preference,g=result.guidance
        box.replaceChildren()
        box.hidden=!d&&!g
        const line=(tag,text)=>{const a=document.createElement(tag);a.textContent=text;box.append(a)}
        if(d){
          line('h3',d.status==='Declined'?'Declined · no follow-up':'Buyer preference · separate from booking approval')
          line('p',[d.kind,d.weekday,d.date,d.time,d.timezone].filter(Boolean).join(' · '))
          line('p',[d.status,...d.issues].join(' · '))
          if(d.alternatives.length)line('p','Alternatives at check only · '+d.alternatives.join(' or '))
          line('small',[...Object.entries(d.turns).map(([k,v])=>k+' T'+v),...(d.changes||[])].join(' · '))
        }
        if(g&&d?.status!=='Withdrawn preference'){
          line('p',g.action)
          for(const [name,refs] of Object.entries(g.repeats))line('small','Repeated topic · '+name+' · turns '+refs.join(', '))
        }
      }
      const both = ['user','agent'].every(role=>result.transcript.some(t=>t.role===role))
      const completed = result.duration_ms>0 && both
      const verified = result.origin==='live' && completed
      display('live',verified ? 'Verified' : origin==='synthetic' ? 'Synthetic' : 'Unverified',verified)
      display('conversation',completed ? (verified?'Completed':'Mock completed') : 'Incomplete',verified)
      display('assessment',historyMode?'See saved decision':'Human review pending')
      if (verified) el('persona').value = result.persona
      el('withdrawActive').hidden=true
      el('discard').hidden = false
      display('capture',result.recording_available ? 'Ready to load' : 'Pending')
      display('outcome',(origin === 'synthetic' ? 'Mock cost $' : 'Reported cost $') + Number((result.cost_cents/100).toFixed(10)).toString() + ' · ' +
        Math.ceil(result.duration_ms/1000) + ' seconds. ' + result.review_flags.join(' '))
      const e = result.evidence
      display('evidence', ['Review against the transcript', 'Employees ' + (e.employees ?? 'unknown'),
        'On site ' + (e.attendance ?? 'unknown'), e.canteen && 'Canteen · turn ' + e.canteen,
        e.price && 'Price · turn ' + e.price, e.refused && 'Refusal · turn ' + e.refused,
        e.tasting && 'Tasting mentioned', e.demo && 'Demo mentioned'].filter(Boolean).join(' · '))
      display('callStatus',historyMode?'Saved conversation opened. Check the CRM decision and transcript.':
        verified?'Conversation saved. Awaiting human review. Check appointment evidence below.':
        completed?'Mock completed. No booking.':'Incomplete transcript. Check results again.')
      if (el('s7')&&verified) window.dispatchEvent(new CustomEvent('booking-review',{detail:ticket}))
      if (result.recording_available) {
        el('listen').hidden = false
        if (!playback) await loadAudio()
      } else display('mediaStatus','No recording available yet. Check results again.')
      if (historyMode || result.recording_available && result.transcript.length) return
    } catch (error) {
      if (ticket !== review) return
      if (delay === 5000) display('error', error.message)
    }
  }
  if (review === ticket) {
    display('callStatus','Results incomplete. Check again here or use -History to check the original receipt. Do not start another call.')
    el('retry').hidden = false
  }
}

async function askWithdrawal(){
  const ticket=review, active=inProgress
  if(!ticket||document.querySelector('.voiceWithdrawal'))return
  // Stop capture first. Neither dismissing the dialog nor End issues a withdrawal.
  if(active)stop()
  const confirmed=await confirmWithdrawal(active)
  if(ticket!==review)return
  if(confirmed)return discard('withdraw-and-delete')
  if(active)return finish()
}

async function discard(confirmation) {
  const ticket = review
  if (!ticket) return
  stop()
  clearReview()
  window.dispatchEvent(new Event('booking-discard'))
  display('callStatus','Capture stopped. Retell retains its copy according to the agent settings.')
  display('capture','Stopped')
  try {
    await request('/discard',{review:ticket,confirmation})
    window.dispatchEvent(new Event('booking-removed'))
    display('outcome','Local copy deleted. Delete any downloads separately.')
  } catch { display('error','Could not verify local deletion. Check the private archive.') }
}

el('start').onclick = async () => {
  if (inProgress || !consented()) return
  const ticket = review
  inProgress = true
  consentFields.forEach(id=>{el(id).disabled=true})
  el('withdrawActive').hidden=false
  el('start').disabled = el('persona').disabled = el('refresh').disabled = true
  el('end').disabled = false
  display('callStatus','Verifying settings before connecting…')
  let stage = 'sdk', issued = false
  function fail(code) {
    if (ticket !== review || !inProgress) return
    const connected = Boolean(meter)
    stop()
    el('retry').hidden = !issued
    display('capture', connected ? 'Unconfirmed' : 'Not started')
    display('callStatus', connected ? 'Disconnected. Check this session only.' : 'No connection confirmed.')
    display('error',startMessage(code) + (issued || !['sdk','device','policy','NotAllowedError','NotReadableError','NotFoundError'].includes(code)
      ? ' Check the existing reservation. Do not start again.' : ' No call requested.'))
  }
  try {
    const {RetellWebClient} = await import('/api/v1/voice/sdk/client.js')
    if (!inProgress || ticket !== review || !consented()) return
    if (origin === 'live') {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) return fail('device')
      const policy = document.permissionsPolicy || document.featurePolicy
      if (policy?.allowsFeature && !policy.allowsFeature('microphone')) return fail('policy')
      const permission = await navigator.permissions?.query({name:'microphone'}).catch(() => null)
      if (permission?.state === 'denied') return fail('NotAllowedError')
      if(attendance && inProgress && ticket===review && consented()){
        display('deviceState','Checking microphone permission before requesting a session…')
        try{
          const test=await navigator.mediaDevices.getUserMedia({audio:true,video:false})
          test.getTracks().forEach(t=>t.stop())
          if(inProgress)display('deviceState','Microphone ready · waiting for connection')
        }catch(e){return fail(['NotAllowedError','NotFoundError','NotReadableError'].includes(e.name)?e.name:'device')}
      }
      if (!inProgress || ticket !== review || !consented()) return
    }
    stage = 'session'
    const requestStart = performance.now()
    const wallStart = Date.now()
    const auth = await (await request('/sessions', {review, microphone:true, recording:true, hosted:true})).json()
    if (!inProgress || ticket !== review || !consented()) return
    issued = true
    const epochMs = value => Number.isSafeInteger(value) && value >= 1e12 && value < 1e13
    if (!epochMs(auth.expires_at) || !epochMs(auth.server_time_ms)) return fail('browser_expiry')
    // Use the server clock even when the browser clock has a fixed offset. Count the
    // full round trip conservatively, including time spent suspended or awaiting permission.
    const remaining = () => auth.expires_at - auth.server_time_ms -
      Math.max(performance.now()-requestStart, Date.now()-wallStart)
    if (remaining() <= 0) return fail('browser_elapsed')
    if (auth.origin !== origin || !auth.call_id || !auth.access_token || auth.transport !== 'gateway' ||
        !Array.isArray(auth.ice_servers) || !Number.isInteger(auth.duration_ms) ||
        auth.duration_ms <= 0 || auth.duration_ms > 240000) return fail('join')
    stage = 'client'
    client = new RetellWebClient()
    if(canvas)client.on('audio',samples=>{if(inProgress && review===ticket)level(samples)})
    client.on('call_started', () => {
      if (!inProgress || ticket !== review) return
      if (meter) return
      if (remaining() <= 0) return fail('browser_elapsed')
      clearTimeout(joinTimer)
      display('origin',sourceLabel())
      display('conversation',origin==='live' ? 'In progress' : 'Simulated')
      display('connection',origin === 'synthetic' ? 'Mock connected' : 'Joining audio')
      display('callStatus',origin === 'synthetic' ? 'Mock session · no audio or microphone.' : 'Gateway accepted. Waiting for remote audio. End stops capture.')
      display('mic',origin === 'synthetic' ? 'Simulated' : 'On')
      if(attendance)display('deviceState',origin==='synthetic'?'Mock · microphone off':'Microphone on · End stops capture')
      display('capture','Requested')
      el('mute').disabled = el('timer').hidden = false
      const start = captionStart = performance.now()
      meter = setInterval(() => {
        const sec = Math.floor((performance.now()-start)/1000)
        display('timer', [Math.floor(sec/60),sec%60].map(x => String(x).padStart(2,'0')).join(':'))
      }, 500)
      liveText(ticket)
    })
    client.on('call_ready', async () => {
      if (!inProgress || ticket !== review) return
      try {
        await client.startAudioPlayback()
        if (inProgress && ticket === review && origin === 'live') {
          display('connection','Connected')
          display('callStatus','Simulation in progress. End stops capture.')
        }
      } catch { fail('playback') }
    })
    client.on('call_ended', () => {
      if (inProgress && review === ticket) meter ? finish() : fail('disconnected')
    })
    client.on('error', err => fail(meter ? 'active' : (typeof err === 'string' ? err : err?.name || 'rtc_start')))
    stage = 'rtc_start'
    const ttl = remaining()
    if (ttl <= 0) return fail('browser_elapsed')
    if (ttl < auth.duration_ms) joinTimer = setTimeout(() => {
      if (!meter) fail('browser_elapsed')
    }, ttl)
    timer = setTimeout(() => meter ? finish() : fail('disconnected'), auth.duration_ms)
    await client.startCall({callId:auth.call_id, accessToken:auth.access_token,
      iceServers:auth.ice_servers, transport:auth.transport,emitRawAudioSamples:Boolean(canvas)})
  } catch (error) {
    fail(error instanceof StartError ? error.code : stage === 'rtc_start' && error instanceof DOMException ? error.name : stage)
  }
}
el('mute').onclick = () => {
  if (!client) return
  const mute = el('mute').textContent === 'Mute'
  if (mute) client.mute()
  else client.unmute()
  if(attendance&&origin==='live')display('deviceState',mute?'Microphone muted':'Microphone on')
  display('mute', mute ? 'Unmute' : 'Mute')
  display('mic', mute ? 'Muted' : origin === 'synthetic' ? 'Simulated' : 'On')
}
async function loadAudio() {
  const ticket = review
  if (!ticket || el('listen').disabled) return
  el('listen').disabled = true
  display('mediaStatus','Loading the two-channel recording…')
  display('listen','Loading…')
  try {
    const response = await request('/recording', {review:ticket})
    if (response.headers.get('X-Voice-Origin') !== origin) throw new Error('Unexpected recording origin.')
    const blob = await response.blob()
    if (ticket !== review) return
    clearAudio()
    display('playbackSource','Saved playback · ' + sourceLabel())
    el('playbackSource').hidden = false
    if (!blob.size || blob.type!=='audio/wav') throw new Error()
    playback = URL.createObjectURL(blob)
    el('audio').src = playback
    el('audio').hidden = el('download').hidden = false
    el('listen').hidden = true
    display('capture','Two channels')
    display('played','Ready to play')
    display('mediaStatus','Recording loaded. Play to verify. Downloads are unencrypted.')
    display('error','')
  } catch {
    if (ticket === review) {
      display('capture','Load failed')
      display('mediaStatus','Could not load the recording. Retry playback for this conversation.')
      el('listen').hidden = false
    }
  } finally {
    display('listen','Load playback')
    el('listen').disabled = false
  }
}
el('audio').onplaying = () => {
  if (!playback) return
  display('played','Playback started',true)
  display('mediaStatus','Playing the saved recording. Check both voices.')
}
el('audio').onended = () => {
  if (playback) display('played','Playback ended',true)
}
el('audio').onerror = () => {
  if (!playback) return
  clearAudio()
  display('capture','Decode failed')
  display('mediaStatus','Audio decoding failed. Load playback again.')
  el('listen').hidden = false
}
el('end').onclick = el('retry').onclick = finish
el('listen').onclick = loadAudio
el('discard').onclick = el('withdrawActive').onclick = askWithdrawal
el('download').onclick = () => {
  if (!playback) return
  const link = document.createElement('a')
  link.href = playback
  link.download = origin + '-simulation.wav'
  link.click()
  display('mediaStatus','Download requested. Check your private downloads folder for the WAV file.')
}
if(attendance)window.addEventListener('beforeunload',event=>{
  if(inProgress||finishing){event.preventDefault();event.returnValue=true}
})
window.addEventListener('pagehide', () => { stop(); clearReview() })
refresh()
