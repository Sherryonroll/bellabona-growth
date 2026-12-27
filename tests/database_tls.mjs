// Explicit Deno integration probe. Never run as part of a public request.
import postgres from 'npm:postgres@3.4.7'
import {connection} from '../supabase/functions/intake/connection.mjs'
import ca from '../supabase/functions/intake/database-ca.mjs'

const origin = 'https://bellabona-lunch-planner.pages.dev'
const deployment = 'ksfgaolfkfsrhaswmrra_probe'
const host = 'aws-1-eu-west-1.pooler.supabase.com'
const fixture = 'postgresql://bb_intake.ksfgaolfkfsrhaswmrra:fixture@' + host + ':6543/postgres'
const {options} = connection(fixture, origin, undefined, deployment, ca)

async function check(client, expectedError) {
  const sql = postgres(client)
  try {
    // Deno can emit secureConnect before peer validation. Require a real response.
    const [row] = await sql`select current_user, session_user, current_database() as db,
      current_setting('statement_timeout') as timeout`
    if (expectedError || row.current_user !== 'bb_intake' || row.session_user !== 'bb_intake' ||
        row.db !== 'postgres' || row.timeout !== '4s') throw Error('Unexpected database result')
  } catch (error) {
    if (!expectedError?.test(String(error.code) + ' ' + error.message))
      throw Error('Database TLS check failed')
  } finally {
    await sql.end({timeout:1})
  }
}

for (const key of ['SSL_CERT_FILE','SSL_CERT_DIR','DENO_CERT','NODE_EXTRA_CA_CERTS',
  'NODE_TLS_REJECT_UNAUTHORIZED','DENO_TLS_CA_STORE']) {
  if (Deno.env.has(key)) throw Error('Run without trust overrides')
}
if (Deno.args[0] === 'authenticated') {
  const url = (await new Response(Deno.stdin.readable).text()).trim()
  await check(connection(url, origin, undefined, deployment, ca).options)
  console.log('PASS verified transaction pooler query, intake role, database and timeout')
} else if (Deno.args[0] === 'negative') {
  // Test driver failure modes without real credentials. Production never drops the CA.
  await check({...options,ssl:{rejectUnauthorized:true,servername:host}}, /UnknownIssuer|unknown issuer/i)
  console.log('PASS default trust rejects issuer')
  await check({...options,ssl:{...options.ssl,servername:'wrong.invalid'}}, /not valid for name|hostname mismatch/i)
  console.log('PASS incorrect hostname rejected')
} else if (Deno.args[0] === 'timeout') {
  const server = Deno.listen({hostname:'127.0.0.1',port:0})
  const start = performance.now()
  const pending = server.accept()
  try {
    await check({...options,host:'127.0.0.1',port:server.addr.port}, /CONNECT_TIMEOUT/)
    const elapsed = performance.now() - start
    if (elapsed < 3500 || elapsed > 7000) throw Error('Unexpected timeout duration')
    console.log('PASS stalled local peer timed out in',Math.round(elapsed),'ms')
  } finally {
    server.close()
    ;(await pending).close()
  }
} else throw Error('Select timeout, negative or authenticated')
