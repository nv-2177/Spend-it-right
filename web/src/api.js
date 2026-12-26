export async function api(url, body) {
  try {
    const r = await fetch(url, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const json = await r.json()
    return r.ok ? json : { ok: false, why: json.why || 'The request could not be processed.' }
  } catch {
    return { ok: false, why: 'The server did not answer. Check that it is running.' }
  }
}

export const num = x => Number(x).toLocaleString('en-IN')
export const rupees = x => '₹' + num(x)
export const short = x => x >= 1e7 ? (x / 1e7).toFixed(1) + ' cr' : x >= 1e5 ? (x / 1e5).toFixed(1) + ' L'
  : x >= 1e3 ? (x / 1e3).toFixed(1) + 'k' : String(Math.round(x))
