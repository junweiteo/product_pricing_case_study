import React, { useState } from 'react'
import FileUpload from '../../components/FileUpload'
import { upsertPricingFile } from '../../services/pricing'

const EnrichProduct: React.FC = () => {
  const [file, setFile] = useState<File | null>(null)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')

  return (
    <div>
      <div className="row" style={{marginBottom: 8}}>
        <FileUpload onFile={setFile} />
        <button className="btn" onClick={async ()=>{
          if (!file) return
          setSaving(true)
          setMessage('')
          try {
            await upsertPricingFile(file)
            setMessage('Upsert submitted. The uploaded CSV has been sent to the server.')
          } catch (e) {
            console.error(e)
            alert('Failed to upsert')
          } finally {
            setSaving(false)
          }
        }} disabled={!file || saving}>
          {saving ? 'Upserting...' : 'Upsert'}
        </button>
      </div>
      {message ? <div style={{marginTop: 8}}>{message}</div> : null}
    </div>
  )
}
export default EnrichProduct
