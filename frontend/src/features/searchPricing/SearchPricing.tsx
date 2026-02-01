import React, { useState } from 'react'
import DataTable from '../../components/DataTable'
import { getJson } from '../../services/apiClient'

const SearchPricing: React.FC = () => {
  const [recordId, setRecordId] = useState<string>('')
  const [partnerName, setPartnerName] = useState<string>('')
  const [country, setCountry] = useState<string>('')
  const [harmonisedLike, setHarmonisedLike] = useState<string>('')
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(false)

  const buildQs = () => {
    const qs = new URLSearchParams()
    if (recordId) qs.set('record_id', recordId)
    if (partnerName) qs.set('partner_name', partnerName)
    if (country) qs.set('country', country)
    if (harmonisedLike) qs.set('harmonised_like', harmonisedLike)
    if (startDate) qs.set('start_date', startDate)
    if (endDate) qs.set('end_date', endDate)
    return qs.toString()
  }

  const onSearch = async () => {
    setLoading(true)
    try {
      const res = await getJson(`/pricing-records/search?${buildQs()}`)
      setRows(res.rows ?? [])
    } catch (e) {
      console.error(e)
      alert('Failed to search')
    } finally {
      setLoading(false)
    }
  }

  const exportUrl = `/api/pricing-records/export?${buildQs()}`

  return (
    <div>
      <div className="row" style={{gap: 8, marginBottom: 8, flexWrap: 'wrap'}}>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Record ID</span>
          <input className="input" placeholder="uuid" value={recordId} onChange={e=>setRecordId(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Partner Name</span>
          <input className="input" placeholder="contains..." value={partnerName} onChange={e=>setPartnerName(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Country Code</span>
          <input className="input" placeholder="e.g., AU" value={country} onChange={e=>setCountry(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Harmonised Name (like)</span>
          <input className="input" placeholder="contains..." value={harmonisedLike} onChange={e=>setHarmonisedLike(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Start Date</span>
          <input className="input" type="date" value={startDate} onChange={e=>setStartDate(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>End Date</span>
          <input className="input" type="date" value={endDate} onChange={e=>setEndDate(e.target.value)} />
        </label>
        <button className="btn" onClick={onSearch} disabled={loading}>{loading ? 'Searching...' : 'Search'}</button>
        <a className="btn" title="Download CSV" style={{textDecoration: 'none'}} href={exportUrl}>⭳</a>
      </div>
      <DataTable rows={rows} limit={rows.length || 10} onLimitChange={()=>{}} />
    </div>
  )
}

export default SearchPricing
