import { calculate, shape, check, business } from '../_shared/plan.mjs'

async function read(req) {
  const reader = req.body?.getReader()
  const bytes = new Uint8Array(8192)
  let size = 0
  while (reader) {
    const {value,done} = await reader.read()
    if (done) break
    if (value.length > bytes.length-size) { reader.cancel(); return null }
    bytes.set(value,size)
    size += value.length
  }
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size)))
}

export function intake({origin, local, secret, save, verify = fetch}) {
  return async req => {
    const headers = {'Cache-Control':'no-store','Vary':'Origin','Access-Control-Allow-Methods':'POST, OPTIONS',
      'Access-Control-Allow-Headers':'content-type','X-Content-Type-Options':'nosniff'}
    const reply = (status,receipt) => Response.json(receipt ? {receipt} : {status}, {status,headers})
    if (!origin || req.headers.get('origin') !== origin) return reply(403)
    headers['Access-Control-Allow-Origin'] = origin
    if (req.method === 'OPTIONS') return new Response(null,{status:204,headers})
    if (req.method !== 'POST') return reply(405)
    if (!/^application\/json(?:;\s*charset=utf-8)?$/i.test(req.headers.get('content-type') || '')) return reply(415)
    if (Number(req.headers.get('content-length')) > 8192) return reply(413)
    let id, proof, data, result, source = null
    try {
      const raw = await read(req)
      if (!raw) return reply(413)
      shape(raw,'body id proof website')
      ;({ id,proof } = raw)
      check(raw.website === '' && typeof proof === 'string' && proof.length <= 2048)
      check(typeof id === 'string' && /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(id))
      data = business(raw.body)
      result = calculate(data.plan)
    } catch { return reply(422) }
    try {
      if (!local) {
        if (!origin.startsWith('https://') || !secret || /^[123]x0{8}/.test(secret) || !proof) return reply(403)
        const res = await verify('https://challenges.cloudflare.com/turnstile/v0/siteverify',{
          method:'POST', body:new URLSearchParams({secret,response:proof}),signal:AbortSignal.timeout(4500)})
        const verdict = await res.json()
        if (!res.ok || verdict.success !== true || verdict.hostname !== new URL(origin).hostname ||
            verdict.action !== 'planner') return reply(403)
        const device = verdict.metadata?.ephemeral_id
        if (typeof device === 'string' && device.length && device.length <= 128) source = device
      }
      const saved = await save(id,data,result,source)
      if (saved?.limited) {
        headers['Retry-After'] = '60'
        headers['Access-Control-Expose-Headers'] = 'Retry-After'
        return reply(429)
      }
      return saved ? reply(saved.created ? 201 : 200,saved.receipt) : reply(409)
    } catch { return reply(503) }
  }
}
