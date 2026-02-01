export function rowsToCsv(rows: any[]): string {
  if (!rows || rows.length === 0) return ''
  const headers = Array.from(new Set(rows.flatMap(r => Object.keys(r))))
  const escape = (v: any) => {
    if (v === null || v === undefined) return ''
    const s = String(v)
    if (/[",\n]/.test(s)) return `"${s.replace(/"/g, '""')}"`
    return s
  }
  const lines = [
    headers.join(','),
    ...rows.map(r => headers.map(h => escape(r[h])).join(',')),
  ]
  return lines.join('\n')
}

export function rowsToCsvFile(rows: any[], filename: string): File {
  const csv = rowsToCsv(rows)
  const blob = new Blob([csv], { type: 'text/csv' })
  return new File([blob], filename, { type: 'text/csv' })
}
