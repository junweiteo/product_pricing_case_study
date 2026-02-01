import React, { useState } from 'react'
import DataTable from '../../components/DataTable'
import { computeDQ } from '../../services/dq'

const ComputeDQ: React.FC = () => {
  const [partnerName, setPartnerName] = useState<string>('')
  const [country, setCountry] = useState<string>('')
  const [harmonisedLike, setHarmonisedLike] = useState<string>('')
  const [paymentFreq, setPaymentFreq] = useState<string>('')
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [rows, setRows] = useState<any[]>([])
  const [limit, setLimit] = useState<number>(10)
  const [dqId, setDqId] = useState<string>('')
  const [loading, setLoading] = useState(false)
  const copyDqId = async () => {
    try {
      if (dqId) {
        await navigator.clipboard.writeText(dqId)
      }
    } catch {}
  }
  const onRun = async () => {
    setLoading(true)
    try {
      const res = await computeDQ({
        partner_name: partnerName || undefined,
        country: country || undefined,
        harmonised_like: harmonisedLike || undefined,
        payment_freq: paymentFreq || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      })
      setDqId(res.dq_id)
      setRows(res.results ?? [])
    } catch (e) {
      console.error(e)
      alert('Failed to compute DQ')
    } finally {
      setLoading(false)
    }
  }
  return (
    <div>
      <div className="row" style={{marginBottom: 8, gap: 8, flexWrap: 'wrap'}}>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Partner Name</span>
          <input className="input" placeholder="contains..." value={partnerName} onChange={e=>setPartnerName(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Country Code</span>
          <input className="input" placeholder="e.g. AU" value={country} onChange={e=>setCountry(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Harmonised Name (like)</span>
          <input className="input" placeholder="contains..." value={harmonisedLike} onChange={e=>setHarmonisedLike(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Payment Freq</span>
          <input className="input" placeholder="monthly | once" value={paymentFreq} onChange={e=>setPaymentFreq(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>Start Date</span>
          <input className="input" type="date" value={startDate} onChange={e=>setStartDate(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 140}}>End Date</span>
          <input className="input" type="date" value={endDate} onChange={e=>setEndDate(e.target.value)} />
        </label>
        <button className="btn" onClick={onRun} disabled={loading}>{loading ? 'Running...' : 'Run DQ'}</button>
      </div>
      {dqId ? (
        <div className="row" style={{marginBottom: 8}}>
          <span className="badge">dq_id: {dqId}</span>
          <button className="btn" onClick={copyDqId}>Copy dq_id</button>
        </div>
      ) : null}
      <DataTable rows={rows} limit={limit} onLimitChange={(n)=>setLimit(n)} />
    </div>
  )
}
export default ComputeDQ
