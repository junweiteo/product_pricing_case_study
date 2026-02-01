import React, { useState } from 'react'
import DataTable from '../../components/DataTable'
import { getJson } from '../../services/apiClient'
import { downloadBadCsvUrl } from '../../services/dq'

const ExportBadRecords: React.FC = () => {
  const [dqId, setDqId] = useState<string>('')
  const [rows, setRows] = useState<any[]>([])
  const [limit, setLimit] = useState<number>(10)
  const [loading, setLoading] = useState(false)
  const [enriching] = useState(false)
  const [upserting] = useState(false)
  const onFetch = async () => {
    if (!dqId) return
    setLoading(true)
    try {
      const res = await getJson(`/dq/bad-records?dq_id=${encodeURIComponent(dqId)}&limit=${limit}`)
      setRows(res.rows ?? [])
    } catch (e) {
      console.error(e)
      alert('Failed to fetch bad records')
    } finally {
      setLoading(false)
    }
  }
  // Enrich and Upsert actions removed per requirements
  return (
    <div>
      <div className="row" style={{marginBottom: 8, justifyContent: 'space-between'}}>
        <div className="row" style={{marginBottom: 0}}>
          <input className="input" placeholder="dq_id" value={dqId} onChange={e=>setDqId(e.target.value)} />
          <button className="btn" onClick={onFetch} disabled={!dqId || loading}>{loading ? 'Loading...' : 'Fetch'}</button>
          {/* Enrich Product IDs and Upsert buttons removed */}
        </div>
        <div>
          {dqId ? <a className="btn" title="Download CSV" style={{textDecoration: 'none'}} href={downloadBadCsvUrl(dqId)}>⭳</a> : null}
        </div>
      </div>
      <DataTable rows={rows} limit={limit} onLimitChange={async (n)=>{
        setLimit(n)
        try {
          const res = await getJson(`/dq/bad-records?dq_id=${encodeURIComponent(dqId)}&limit=${n}`)
          setRows(res.rows ?? [])
        } catch (e) {
          console.error(e)
        }
      }} />
    </div>
  )
}
export default ExportBadRecords
