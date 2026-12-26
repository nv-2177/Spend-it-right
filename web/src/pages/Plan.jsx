import React, { useState } from 'react'
import { rupees, short } from '../api.js'
import { TrendCard } from '../charts.jsx'
import { PlanHead } from './common.jsx'
import Requirements from '../Requirements.jsx'
import Ranges from '../Ranges.jsx'

const QUICK = ['Prioritise engagement', 'Prioritise reach', 'Favour emerging creators', 'At most 6 creators']

/* Only creators that are on the page: from the plan and its left-out list. */
function suggestions(plan) {
  const last = plan.rows[plan.rows.length - 1]
  return [`Why was ${plan.rows[0].alias} selected?`, plan.sacrificed[0] && `Why was ${plan.sacrificed[0].alias} not selected?`,
    `Remove ${last.alias}`, `Reduce the budget to ${rupees(Math.round(plan.budget * 0.6))}`].filter(Boolean)
}

export default function Plan(props) {
  const { plan, canEdit, revise, openCreator } = props
  const [change, setChange] = useState('')
  const top = Math.max(plan.reserve, ...plan.rows.map(r => r.spend))
  async function send(t) {
    const r = await revise(t)
    if (r?.ok) setChange('')
  }
  return <div data-testid="results">
    <PlanHead title="Plan" {...props} />

    <Requirements {...props} />

    <div className="tiles">
      <div className="tile"><span>Planned spend</span><b>{rupees(plan.spend)}</b><small>{rupees(plan.reserve)} in reserve</small></div>
      {['views', 'likes', 'comments'].map(k => <div className="tile" key={k}>
        <span>Expected {k}</span><b>{short(plan.totals[k][1])}</b>
        <dl><div><dt>Low</dt><dd>{short(plan.totals[k][0])}</dd></div><div><dt>High</dt><dd>{short(plan.totals[k][2])}</dd></div></dl>
      </div>)}
    </div>

    {plan.changes && <section className="card"><h2>What changed</h2><ul>{plan.changes.map(c => <li key={c}>{c}</li>)}</ul></section>}

    <section className="card">
      <h2>Budget split</h2>
      <div className="bars">
        {plan.rows.map(r => <React.Fragment key={r.id}>
          <button onClick={() => openCreator(r.id)}>{r.alias}</button>
          <div className="track"><div className="fill" style={{ width: `${r.spend / top * 100}%` }} /></div>
          <span>{rupees(r.spend)}, {r.posts} {r.posts > 1 ? 'posts' : 'post'}</span>
        </React.Fragment>)}
        <span>Reserve</span><div className="track"><div className="fill held" style={{ width: `${plan.reserve / top * 100}%` }} /></div><span>{rupees(plan.reserve)}</span>
      </div>
    </section>

    <section className="card">
      <h2>Predicted views per post</h2>
      <Ranges rows={plan.rows} open={openCreator} />
    </section>

    <section className="card">
      <h2>Left out</h2>
      <ul>{plan.sacrificed.map(s => <li key={s.id}><button className="ghost small" onClick={() => openCreator(s.id)}>{s.alias}</button> {s.why}</li>)}</ul>
    </section>

    <section className="card">
      <h2>Ask or change</h2>
      <form className="row" onSubmit={e => { e.preventDefault(); send(change) }}>
        <input className="grow" aria-label="Change or question" value={change} onChange={e => setChange(e.target.value)} placeholder={`Why was ${plan.rows[0].alias} selected?`} />
        <button disabled={!canEdit}>Send</button>
      </form>
      <div className="row" style={{ marginTop: 8 }}>{[...suggestions(plan), ...QUICK].map(s =>
        <button key={s} data-testid="suggestion" className="ghost small" disabled={!canEdit} onClick={() => send(s)}>{s}</button>)}</div>
    </section>

    <section className="card">
      <h2>Content themes</h2>
      <p className="muted">{plan.themes.length ? `Rising: ${plan.themes.join(', ')}` : 'No rising tag in these categories.'}</p>
      <details><summary>Tag trends and 8-week forecasts</summary>
        <div className="grid" style={{ marginTop: 16 }}>{plan.trends.map(t => <TrendCard key={t.tag} t={t} />)}</div>
      </details>
    </section>
  </div>
}
