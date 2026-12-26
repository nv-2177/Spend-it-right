import React, { useState } from 'react'

/* One icon set: 16px, 2px stroke. Icons are decoration; the text beside them carries the meaning. */
const PATHS = {
  brief: 'M4 4h16v16H4zM8 9h8M8 13h8M8 17h4', plan: 'M12 3a9 9 0 1 0 9 9h-9zM15 3v6h6', creators: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M2 21a7 7 0 0 1 14 0M17 5a3 3 0 0 1 0 6M22 21a6 6 0 0 0-4-6',
  compare: 'M5 21V9M12 21V3M19 21v-8', history: 'M3 12a9 9 0 1 0 3-7L3 8M3 3v5h5M12 7v5l4 2', data: 'M12 8h.01M12 12v4M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18',
  info: 'M12 8h.01M12 12v4M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18', warn: 'M12 4 2 20h20zM12 10v4M12 17h.01', check: 'M4 12l5 5L20 6',
  close: 'M6 6l12 12M18 6 6 18', up: 'M12 19V5M6 11l6-6 6 6', down: 'M12 5v14M6 13l6 6 6-6', flat: 'M5 12h14', question: 'M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2M12 18h.01',
  pin: 'M9 3h6l-1 6 3 4H7l3-4zM12 13v8', ban: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M6 6l12 12', undo: 'M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3', download: 'M12 4v12M7 11l5 5 5-5M5 20h14', lock: 'M6 11h12v9H6zM9 11V7a3 3 0 0 1 6 0v4',
}
export function Icon({ name }) {
  return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
}

/* A short label with the full warning in a tooltip (hover, focus or tap). */
export function Badge({ label, detail, tone = '' }) {
  const [open, setOpen] = useState(false)
  const id = 'tip-' + label.replace(/\W+/g, '-')
  return <span className={`badge ${tone} ${open ? 'open' : ''}`}>
    <button type="button" aria-describedby={id} aria-expanded={open} onClick={() => setOpen(!open)} onBlur={() => setOpen(false)}
      onKeyDown={e => e.key === 'Escape' && (setOpen(false), e.currentTarget.blur())}><Icon name="info" />{label}</button>
    <span role="tooltip" id={id}>{detail}</span>
  </span>
}

export function Note({ kind = '', icon = 'info', children, ...rest }) {
  return <div className={'note ' + kind} {...rest}><Icon name={icon} /><div>{children}</div></div>
}

export function Loading({ children }) {
  return <p className="row muted" role="status"><span className="spinner" aria-hidden="true" />{children}</p>
}

const RISK = { low: ['check', 'Low'], medium: ['warn', 'Medium'], high: ['warn', 'High, review'], uncertain: ['question', 'Uncertain'] }
export function Risk({ level }) {
  const [icon, label] = RISK[level]
  return <span className={'tag ' + level}><Icon name={icon} />{label}</span>
}
