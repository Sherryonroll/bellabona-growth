export function connection(raw, origin, mode, deployment) {
  const invalid = () => { throw Error('Invalid intake configuration') }
  let u
  try { u = new URL(raw) } catch { invalid() }
  if (u.protocol !== 'postgresql:' || u.search || u.hash || !u.password || u.pathname !== '/postgres') invalid()
  const local = mode === 'compose' && origin === 'http://127.0.0.1:8787' && !deployment &&
    u.hostname === 'db' && u.port === '5432' && u.username === 'bb_intake'
  if (!local && (mode || !deployment?.startsWith('ksfgaolfkfsrhaswmrra_') ||
    !/^https:\/\/[a-z0-9.-]+$/.test(origin) || u.username !== 'bb_intake.ksfgaolfkfsrhaswmrra' ||
    !/^aws-\d+-eu-west-1\.pooler\.supabase\.com$/.test(u.hostname) || u.port !== '6543')) invalid()
  return {local, options:{host:u.hostname,port:Number(u.port),database:'postgres',username:u.username,
    password:decodeURIComponent(u.password),max:2,connect_timeout:4,idle_timeout:10,prepare:false,
    ssl:local ? false : {rejectUnauthorized:true,servername:u.hostname},onnotice:()=>{}}}
}
