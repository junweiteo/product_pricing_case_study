import React, { useEffect, useRef, useState } from 'react'
import DataTable from '../../components/DataTable'
import { computePricingAnomalies } from '../../services/anomaly'

const Anomaly: React.FC = () => {
  const [partnerName, setPartnerName] = useState<string>('')
  const [country, setCountry] = useState<string>('')
  const [paymentFreq, setPaymentFreq] = useState<string>('')
  const [harmonisedLike, setHarmonisedLike] = useState<string>('')
  const [startDate, setStartDate] = useState<string>('')
  const [endDate, setEndDate] = useState<string>('')
  const [minPoints, setMinPoints] = useState<number>(10)
  const [loading, setLoading] = useState(false)
  const [rows, setRows] = useState<any[]>([])
  const [series, setSeries] = useState<{x: string[], y: number[], anomaly_indices: {MEDIUM: number[], HIGH: number[]}} | null>(null)
  const [summary, setSummary] = useState<any>(null)
  const plotRef = useRef<HTMLDivElement>(null)

  const onCompute = async () => {
    setLoading(true)
    try {
      const res = await computePricingAnomalies({
        partner_name: partnerName || undefined,
        country: country || undefined,
        payment_freq: paymentFreq || undefined,
        harmonised_like: harmonisedLike || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        min_points: minPoints,
      })
      ;(window as any).__lastAnomalyResponse = res
      setRows((res.anomalies ?? []).map((r: any)=>({
        record_id: r.record_id,
        price: r.price,
        z: r.z,
        severity: r.severity,
      })))
      setSeries(res.series ?? null)
      setSummary(res.summary ?? null)
    } catch (e) {
      console.error(e)
      alert('Failed to compute anomalies')
    } finally {
      setLoading(false)
    }
  }

  useEffect(()=>{
    // Render Plotly if available
    const Plotly = (window as any).Plotly
    if (!Plotly || !plotRef.current) return
    // Prefer backend Plotly Express figure if available
    const root: any = (window as any)
    const res: any = (root.__lastAnomalyResponse || null)
    if (res && res.fig_json) {
      try {
        const fig = JSON.parse(res.fig_json)
        Plotly.newPlot(plotRef.current, fig.data, fig.layout, { responsive: true })
        return
      } catch {}
    }
    // Fallback to client-built scatter using series
    if (!series) return
    const x = series.x
    const y = series.y
    const medIdx = new Set(series.anomaly_indices?.MEDIUM ?? [])
    const highIdx = new Set(series.anomaly_indices?.HIGH ?? [])
    const sizes = y.map((_, i)=> highIdx.has(i) ? 22 : (medIdx.has(i) ? 14 : 6))
    const colors = y.map((_, i)=> highIdx.has(i) ? '#d9534f' : (medIdx.has(i) ? '#f0ad4e' : '#9da9b5'))
    Plotly.newPlot(plotRef.current, [{
      x, y, type: 'scatter', mode: 'markers', name: 'total_price',
      marker: { color: colors, size: sizes, sizemode: 'area', sizeref: 2, opacity: 0.9 }
    }], {
      title: 'Total price (tenure × price) over time',
      xaxis: { title: 'valid_from' }, yaxis: { title: 'total_price' },
      margin: { t: 40, r: 20, l: 45, b: 40 }, showlegend: false,
    }, { responsive: true })
  }, [series])

  return (
    <div>
      <div className="row" style={{gap: 8, marginBottom: 8, flexWrap: 'wrap'}}>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Partner Name</span>
          <input className="input" placeholder="contains..." value={partnerName} onChange={e=>setPartnerName(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Country Code</span>
          <input className="input" placeholder="e.g., AU" value={country} onChange={e=>setCountry(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Payment Freq</span>
          <input className="input" placeholder="once | monthly" value={paymentFreq} onChange={e=>setPaymentFreq(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Harmonised Name (like)</span>
          <input className="input" placeholder="contains..." value={harmonisedLike} onChange={e=>setHarmonisedLike(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Start Date</span>
          <input className="input" type="date" value={startDate} onChange={e=>setStartDate(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>End Date</span>
          <input className="input" type="date" value={endDate} onChange={e=>setEndDate(e.target.value)} />
        </label>
        <label className="row" style={{gap: 6}}>
          <span style={{minWidth: 110}}>Minimum points</span>
          <input className="input" placeholder="default 10" value={minPoints} onChange={e=>setMinPoints(Number(e.target.value || 0))} />
        </label>
        <button className="btn" onClick={onCompute} disabled={loading}>{loading ? 'Computing...' : 'Compute Anomalies'}</button>
      </div>
      {summary ? <div style={{marginBottom: 8, fontSize: 12}}>
        Method: {summary.method}, center: {String(summary.center)}, scale: {String(summary.scale)} | Counts:
        LOW {summary.counts?.LOW ?? 0}, MEDIUM {summary.counts?.MEDIUM ?? 0}, HIGH {summary.counts?.HIGH ?? 0}
      </div> : null}
      <div ref={plotRef} style={{width: '100%', minHeight: 300}} />
      <div style={{marginTop: 8}}>
        <DataTable rows={rows} limit={rows.length || 10} onLimitChange={()=>{}} />
      </div>
    </div>
  )
}

export default Anomaly
