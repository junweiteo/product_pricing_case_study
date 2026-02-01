export const apiBase = '/api'

export async function getJson(path: string) {
  const res = await fetch(`${apiBase}${path}`)
  if (!res.ok) throw new Error(await res.text())
  return await res.json()
}

export async function postJson(path: string, body?: any) {
  const res = await fetch(`${apiBase}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined
  })
  if (!res.ok) throw new Error(await res.text())
  return await res.json()
}

export async function postFile(path: string, file: File, field = 'file') {
  const form = new FormData()
  form.append(field, file)
  const res = await fetch(`${apiBase}${path}`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(await res.text())
  return await res.json()
}
