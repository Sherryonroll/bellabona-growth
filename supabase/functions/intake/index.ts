import postgres from 'npm:postgres@3.4.7'
import { intake } from './handler.mjs'
import { connection } from './connection.mjs'
import ca from './database-ca.mjs'

const env = Deno.env
const origin = env.get('BB_ORIGIN') || ''
const {local,options} = connection(env.get('BB_DATABASE_URL'), origin,
  env.get('BB_LOCAL'), env.get('DENO_DEPLOYMENT_ID'), ca)
const sql = postgres(options)
type JsonValue = Parameters<typeof sql.json>[0]
const handler = intake({
  local, origin, secret: env.get('BB_TURNSTILE_SECRET'),
  save: async (id:string, body:JsonValue, result:JsonValue, source:string|null) =>
    (await sql`select crm.intake(${id}::uuid,${sql.json(body)}::jsonb,${sql.json(result)}::jsonb,${source}) as outcome`)[0].outcome
})
if (local) {
  Deno.serve({port:8080}, req => new URL(req.url).pathname === '/functions/v1/intake'
    ? handler(req) : new Response(null,{status:404}))
} else Deno.serve(handler)
