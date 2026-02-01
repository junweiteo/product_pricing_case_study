import { getJson } from './apiClient'

export type PricingAnomalyParams = {
  partner_name?: string
  country?: string
  payment_freq?: string
  harmonised_like?: string
  start_date?: string
  end_date?: string
  min_points?: number
}

export const computePricingAnomalies = (params: PricingAnomalyParams) => {
  const qs = new URLSearchParams()
  if (params.partner_name) qs.set('partner_name', params.partner_name)
  if (params.country) qs.set('country', params.country)
  if (params.payment_freq) qs.set('payment_freq', params.payment_freq)
  if (params.harmonised_like) qs.set('harmonised_like', params.harmonised_like)
  if (params.start_date) qs.set('start_date', params.start_date)
  if (params.end_date) qs.set('end_date', params.end_date)
  if (params.min_points != null) qs.set('min_points', String(params.min_points))
  return getJson(`/pricing-anomalies?${qs.toString()}`)
}
