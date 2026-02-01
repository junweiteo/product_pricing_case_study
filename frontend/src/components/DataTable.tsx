import React from 'react'

type Column = { key: string, label: string }

const inferColumns = (rows: any[], maxCols = 12): Column[] => {
  if (!rows || rows.length === 0) return []
  const keys = Object.keys(rows[0]).slice(0, maxCols)
  return keys.map(k => ({ key: k, label: k }))
}

const DataTable: React.FC<{
  rows: any[],
  columns?: Column[],
  limit?: number,
  onLimitChange?: (n: number) => void
}> = ({ rows, columns, limit = 10, onLimitChange }) => {
  const cols = columns || inferColumns(rows)
  const display = Array.isArray(rows) ? rows.slice(0, limit) : []
  return (
    <>
      <div className="tableWrap">
        <table>
          <thead>
            <tr>
              {cols.map(c => <th key={c.key}>{c.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {display.map((r, i) => (
              <tr key={i}>
                {cols.map(c => <td key={c.key}>{String(r?.[c.key] ?? '')}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="tableFooter" style={{justifyContent: 'flex-end'}}>
        <div className="limitBox">
          <label htmlFor="limitInput">Limit</label>
          <input
            id="limitInput"
            className="input"
            style={{ width: 80 }}
            type="number"
            min={1}
            value={limit}
            onChange={e => onLimitChange?.(Math.max(1, parseInt(e.target.value || '1', 10)))}
          />
        </div>
      </div>
    </>
  )
}
export default DataTable
