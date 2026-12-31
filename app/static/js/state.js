// The non-secret tab namespace changes on authentication. No credentials in storage.
const rail = document.getElementById('rail')
export const product = !!rail?.dataset.tab
export const area = rail?.dataset.area
const prefix = 'growth:'+rail?.dataset.tab+':'
export function restore(name) {
  if (!product) return
  try { return JSON.parse(sessionStorage.getItem(prefix+name)) } catch { return null }
}
export function keep(name, data) {
  if (!product) return
  try { sessionStorage.setItem(prefix+name,JSON.stringify(data)) } catch { /* Optional, tab-only preferences. */ }
}
