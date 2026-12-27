import { useEffect, useState } from 'react'

export async function api(url, body) {
  try {
    const r = await fetch(url, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const json = await r.json()
    return r.ok ? json : { ok: false, why: json.why || 'The request could not be processed.' }
  } catch {
    return { ok: false, why: 'The server did not answer. Check that it is running.' }
  }
}

/* Load a URL for a component. A late answer for an older URL is dropped, so it cannot overwrite a newer one. */
export function useApi(url) {
  const [data, setData] = useState(null)
  useEffect(() => {
    let current = true
    setData(null)
    api(url).then(r => current && setData(r))
    return () => { current = false }
  }, [url])
  return data
}

export const num = x => Number(x).toLocaleString('en-IN')
export const rupees = x => '₹' + num(x)
export const short = x => x >= 1e7 ? (x / 1e7).toFixed(1) + ' cr' : x >= 1e5 ? (x / 1e5).toFixed(1) + ' L'
  : x >= 1e3 ? (x / 1e3).toFixed(1) + 'k' : String(Math.round(x))
