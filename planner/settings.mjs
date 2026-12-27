// Deployment replaces only these public settings and the CSP connect-src.
export const endpoint = location.origin === 'http://127.0.0.1:8787'
  ? 'http://127.0.0.1:54321/functions/v1/intake' : 'https://PROJECT.supabase.co/functions/v1/intake'
export const siteKey = ''
