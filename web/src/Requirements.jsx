import React, { useEffect, useRef, useState } from 'react'
import { rupees } from './api.js'
import { budgetSource } from './pages/common.jsx'

/* Commit a typed number on Enter or when leaving the field, and only if it changed. */
function NumberChip({ label, value, min, max, step = 1, disabled, onCommit }) {
  const commit = e => {
    const n = Number(e.target.value)
    if (e.target.value === '' || n < min || n > max) e.target.value = value
    else if (n !== value) onCommit(n)
  }
  return <label className="chip">{label}
    <input key={value} type="number" defaultValue={value} min={min} max={max} step={step} disabled={disabled}
      onBlur={commit} onKeyDown={e => e.key === 'Enter' && commit(e)} />
  </label>
}

/* Moving the slider replans after a short pause. It waits while a plan is being calculated. */
function BudgetSlider({ budget, disabled, busy, replan }) {
  const [value, setValue] = useState(budget)
  const sent = useRef(budget)
  useEffect(() => {
    if (disabled || busy || value === sent.current) return
    const t = setTimeout(() => { sent.current = value; replan({ budget: value }) }, 500)
    return () => clearTimeout(t)
  }, [value, busy, disabled])
  return <label style={{ display: 'block', marginTop: 16 }}>
    <span>Budget: {rupees(value)}</span>
    <input type="range" aria-label="Budget slider" min="10000" max={Math.max(3000000, budget * 2)} step="10000" value={value} disabled={disabled} onChange={e => setValue(Number(e.target.value))} />
  </label>
}

export default function Requirements({ plan, info, busy, canEdit, failed, replan }) {
  const q = plan.requirements, c = plan.constraints, off = !canEdit
  const weights = [...new Set([0.2, 0.5, 0.8, c.engagement])].sort()
  return <section className="card" aria-label="Understood as">
    <h2>Understood as</h2>
    <div className="chips">
      <label className="chip">Product
        <select value={q.product} disabled={off} onChange={e => replan({ product: e.target.value })}>{(info?.products || [q.product]).map(p => <option key={p}>{p}</option>)}</select>
      </label>
      <NumberChip label="Budget ₹" value={plan.budget} min={1} max={1e10} step={1000} disabled={off} onCommit={n => replan({ budget: n })} />
      <label className="chip">Goal
        <select value={c.engagement} disabled={off} onChange={e => replan({ engagement: Number(e.target.value) })}>
          {weights.map(w => <option key={w} value={w}>{Math.round(w * 100)}% engagement, {Math.round(100 - w * 100)}% reach</option>)}
        </select>
      </label>
      <NumberChip label="Max creators" value={c.max_creators} min={1} max={30} disabled={off} onCommit={n => replan({ max_creators: n })} />
      <NumberChip label="Reserve %" value={Math.round(c.reserve * 100)} min={0} max={50} disabled={off} onCommit={n => replan({ reserve: n / 100 })} />
      <label className="chip"><input type="checkbox" checked={c.emerging} disabled={off} onChange={e => replan({ emerging: e.target.checked })} />Favour emerging</label>
      <label className="chip"><input type="checkbox" checked={c.low_risk_only} disabled={off} onChange={e => replan({ low_risk_only: e.target.checked })} />Low risk only</label>
      {q.audience_age && <span className="chip plain">Age {q.audience_age.join('–')}, not verifiable</span>}
      <span className="chip plain">{plan.categories.join(', ')}</span>
    </div>
    <BudgetSlider key={`${plan.plan_id}-${!!failed}`} budget={plan.budget} busy={busy} disabled={plan.approved} replan={replan} />
    <p className="muted" data-testid="budget-source">Budget used: {budgetSource(plan)}</p>
  </section>
}
