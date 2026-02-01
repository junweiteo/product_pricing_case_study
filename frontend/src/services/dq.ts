import { getJson, postJson } from './apiClient'

export const computeDQ = (params: { partner_name?: string, country?: string, harmonised_like?: string, payment_freq?: string, start_date?: string, end_date?: string }) => {
  const qs = new URLSearchParams()
  if (params.partner_name) qs.set('partner_name', params.partner_name)
  if (params.country) qs.set('country', params.country)
  if (params.harmonised_like) qs.set('harmonised_like', params.harmonised_like)
  if (params.payment_freq) qs.set('payment_freq', params.payment_freq)
  if (params.start_date) qs.set('start_date', params.start_date)
  if (params.end_date) qs.set('end_date', params.end_date)
  return postJson(`/compute-dq?${qs.toString()}`)
}

export const getBadRecords = (dq_id: string, limit = 10) => {
  // Reuse CSV export for download separately; for table, we can hit a JSON endpoint if exposed.
  // For now, fetch CSV and parse lightly is possible; otherwise omit.
  return getJson(`/dq/bad-records?dq_id=${dq_id}&limit=${limit}`)
}

export const downloadBadCsvUrl = (dq_id: string) => `/api/dq/export-bad?dq_id=${encodeURIComponent(dq_id)}`

