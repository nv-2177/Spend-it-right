import React from 'react'
import { short } from './api.js'

/* Low to high range per creator with the expected value marked. Log scale, so small creators stay readable. */
export default function Ranges({ rows, open }) {
  const lo = Math.log(Math.max(1, Math.min(...rows.map(r => r.views[0])))), hi = Math.log(Math.max(...rows.map(r => r.views[2]), 2))
  const at = v => (Math.log(Math.max(v, 1)) - lo) / (hi - lo || 1) * 100
  return <>
    <div className="bars">{rows.map(r => <React.Fragment key={r.id}>
      <button onClick={() => open(r.id)}>{r.alias}</button>
      <div className="track" aria-hidden="true">
        <div className="band" style={{ left: at(r.views[0]) + '%', width: at(r.views[2]) - at(r.views[0]) + '%' }} />
        <div className="dot" style={{ left: at(r.views[1]) + '%' }} />
      </div>
      <span>{short(r.views[1])} ({short(r.views[0])} to {short(r.views[2])})</span>
    </React.Fragment>)}</div>
    <p className="muted">Band: low to high. Dot: expected. Log scale.</p>
  </>
}
