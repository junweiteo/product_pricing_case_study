import React, { useState } from 'react'
import FileUpload from '../../components/FileUpload'
import DataTable from '../../components/DataTable'
import { loadData, getTopPricing, getLoadJob } from '../../services/pricing'

const LoadPartnerData: React.FC = () => {
  const [file, setFile] = useState<File | null>(null)
  const [rows, setRows] = useState<any[]>([])
  const [loading, setLoading] = useState(false)
  const [loadedMsg, setLoadedMsg] = useState<string>('')
  const [limit, setLimit] = useState<number>(10)
  const onLoad = async () => {
    if (!file) return
    setLoading(true)
    setLoadedMsg('')
    try {
      const resLoad = await loadData(file)
      // New async mode: job_id returned
      if (resLoad?.job_id) {
        const jobId = String(resLoad.job_id)
        setLoadedMsg(`Upload accepted. Job: ${jobId}. Processing...`)
        // Poll until completed/failed
        let done = false
        while (!done) {
          await new Promise(r => setTimeout(r, 1000))
          try {
            const st = await getLoadJob(jobId)
            const chunks = st?.chunks ?? 0
            const lr = st?.loaded_rows ?? 0
            const status = String(st?.status ?? '')
            setLoadedMsg(`Job ${jobId}: ${status} — chunks: ${chunks}, loaded_rows: ${lr}`)
            if (status === 'completed') {
              done = true
              const preview = st?.preview_rows ?? []
              if (Array.isArray(preview) && preview.length) {
                setRows(preview)
              } else {
                const res = await getTopPricing(limit)
                setRows(res.rows ?? [])
              }
            } else if (status === 'failed') {
              done = true
              alert(`Load failed: ${st?.error || 'unknown error'}`)
            }
          } catch (e) {
            console.error(e)
            // keep polling for transient errors
          }
        }
      } else {
        // Legacy immediate mode
        const res = await getTopPricing(limit)
        setRows(res.rows ?? [])
        setLoadedMsg(`Data loaded into the database.`)
      }
    } catch (e) {
      console.error(e)
      alert('Failed to load data')
    } finally {
      setLoading(false)
    }
  }
  return (
    <div>
      <div className="row" style={{marginBottom: 8}}>
        <FileUpload onFile={setFile} />
        <button className="btn" disabled={!file || loading} onClick={onLoad}>
          {loading ? 'Loading...' : 'Load'}
        </button>
      </div>
      {loading ? <div className="progress"><div className="progressBar" /></div> : null}
      {loadedMsg ? <div style={{marginTop: 8}}>{loadedMsg}</div> : null}
      <DataTable rows={rows} limit={limit} onLimitChange={async (n) => {
        setLimit(n)
        try {
          const res = await getTopPricing(n)
          setRows(res.rows ?? [])
        } catch (e) {
          console.error(e)
        }
      }} />
    </div>
  )
}
export default LoadPartnerData
