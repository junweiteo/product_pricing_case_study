import { getJson, postFile } from './apiClient'
import { rowsToCsvFile } from '../utils/csv'

export const loadData = (file: File) => postFile('/load-data', file)
export const getTopPricing = (limit = 10) => getJson(`/pricing-records?limit=${limit}`)
export const getLoadJob = (jobId: string) => getJson(`/load-jobs/${encodeURIComponent(jobId)}`)
export const fillProductIds = (file: File) => postFile('/fill-product-ids', file)
export const upsertPricingRecords = (rows: any[]) => {
  const file = rowsToCsvFile(rows, 'enriched_pricing.csv')
  return postFile('/upsert-pricing-records', file)
}
export const upsertPricingFile = (file: File) => postFile('/upsert-pricing-records', file)