import {createHash} from 'node:crypto'

// Pin the entire PEM, including its final newline. Reject appended trust anchors.
const pemSha256 = '700723581420dd1ac98fd7e9ac529f0ef210eadcaf87fc868a3ad7d114c2f3b7'
const pooler = 'aws-1-eu-west-1.pooler.supabase.com'

export function connection(raw, origin, mode, deployment, ca) {
  const invalid = () => { throw Error('Invalid intake configuration') }
  let u, password
  try {
    u = new URL(raw)
    password = decodeURIComponent(u.password)
  } catch { invalid() }
  if (!password || password.includes('\0') ||
      raw !== `postgresql://${u.username}:${u.password}@${u.hostname}:${u.port}/postgres`) invalid()
  const local = mode === 'compose' && origin === 'http://127.0.0.1:8787' && deployment === undefined &&
    u.hostname === 'db' && u.port === '5432' && u.username === 'bb_intake'
  if (!local && (mode !== undefined || !/^ksfgaolfkfsrhaswmrra_.+$/.test(deployment) ||
    origin !== 'https://bellabona-lunch-planner.pages.dev' || u.username !== 'bb_intake.ksfgaolfkfsrhaswmrra' ||
    u.hostname !== pooler || u.port !== '6543' || typeof ca !== 'string' ||
    createHash('sha256').update(ca).digest('hex') !== pemSha256)) invalid()
  return {local, options:{host:u.hostname,port:Number(u.port),database:'postgres',username:u.username,
    password,max:2,connect_timeout:4,idle_timeout:10,prepare:false,
    ssl:local ? false : {ca,rejectUnauthorized:true,servername:u.hostname},onnotice:()=>{}}}
}
