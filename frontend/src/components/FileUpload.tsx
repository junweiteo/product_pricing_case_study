import React, { useRef } from 'react'

const FileUpload: React.FC<{ onFile: (f: File) => void }> = ({ onFile }) => {
  const inputRef = useRef<HTMLInputElement>(null)
  return (
    <div className="row">
      <input ref={inputRef} className="input" type="file" onChange={(e) => {
        const f = e.target.files?.[0]
        if (f) onFile(f)
      }} />
    </div>
  )
}
export default FileUpload
