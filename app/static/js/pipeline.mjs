// Count the current run only. A published professional role is not buying authority.
export function pipeline(data) {
  if (!data.run || data.synthetic) return null
  const m = data.engine?.portfolio
  if (m) return {
    labels: ['Candidates','Reviewed sites','Relevant roles','Qualified'],
    values: [m.inventory,m.reviewed,m.professionals,m.qualified],
    status: 'Saved regional review',
    note: m.automatic+' automatic matches. '+m.potential+' sites meet the preliminary size and industry screen. Relevant roles include local managers and functional contacts. Purchasing authority remains unverified.'
  }
  const rows = data.engine?.rows ?? data.rows
  const local = data.engine ? rows.filter(r=>r.local) : rows
  return {
    labels: ['Candidates',data.engine?'Local employers':'Researched','Named roles','Qualified'],
    values: [rows.length,data.engine?local.length:rows.filter(r=>r.researched).length,
      local.filter(r=>data.engine?r.buyer:r.values?.buyer).length,0],
    status: data.engine?'Saved research':'Latest research · '+data.run.state,
    note: 'These figures describe the selected city and buyer. Named roles require further review.'
  }
}
