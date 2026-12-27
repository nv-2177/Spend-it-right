import React, { useState } from 'react'
import { rupees, short } from '../api.js'
import { TrendCard } from '../charts.jsx'
import { Risk } from '../ui.jsx'
import { PlanHead } from './common.jsx'
import Requirements from '../Requirements.jsx'
import Ranges from '../Ranges.jsx'

const QUICK = ['Prioritise engagement', 'Prioritise reach', 'Favour emerging creators', 'At most 6 creators', 'How confident are you?',
  'What could prove this plan wrong?', 'What alternatives were sacrificed?']
const AGENTS = { trend_scout: 'Trend Scout', influencer_intel: 'Influencer Intel', auditor: 'Campaign Auditor', optimiser: 'Budget Optimizer' }

/* Only creators that are on the page: from the plan and its left-out list. */
function suggestions(plan) {
  const last = plan.rows[plan.rows.length - 1]
  return [`Why was ${plan.rows[0].alias} selected?`, `Why was ${last.alias} given a lower budget?`, plan.sacrificed[0] && `Why was ${plan.sacrificed[0].alias} not selected?`,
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

    <section className="card scroll">
      <h2>Creators in the plan</h2>
      <p className="muted">Rank is by the value of one post: predicted performance, brand fit, trend and risk. Figures are expected per post.</p>
      <table className="stack" data-testid="plan-creators">
        <thead><tr><th>Rank</th><th>Creator</th><th>Posts</th><th>Budget</th><th>Views</th><th>Likes</th><th>Comments</th><th>Engagement rate</th><th>Risk</th></tr></thead>
        <tbody>{[...plan.rows].sort((a, b) => (a.rank || 0) - (b.rank || 0)).map(r => <tr key={r.id}>
          <td data-label="Rank">{r.rank ?? '–'}</td>
          <td data-label="Creator"><button className="ghost small" onClick={() => openCreator(r.id)}>{r.alias}</button></td>
          <td data-label="Posts">{r.posts}</td><td data-label="Budget">{rupees(r.spend)}</td>
          <td data-label="Views">{short(r.views[1])}</td><td data-label="Likes">{short(r.likes[1])}</td><td data-label="Comments">{short(r.comments[1])}</td>
          <td data-label="Engagement rate">{r.engagement_rate === undefined ? '–' : `${(r.engagement_rate * 100).toFixed(1)}%`}</td>
          <td data-label="Risk"><Risk level={r.risk} /></td>
        </tr>)}</tbody>
      </table>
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

    {plan.category_facts && <section className="card scroll">
      <h2>Content categories</h2>
      <table><thead><tr><th>Category</th><th>Creators chosen</th><th>Budget</th><th>Median views, last 8 weeks against the 8 before</th></tr></thead>
        <tbody>{plan.category_facts.map(k => <tr key={k.name}><td>{k.name}</td><td>{k.creators}</td><td>{rupees(k.spend)}</td>
          <td>{k.views_change >= 0 ? '+' : ''}{(k.views_change * 100).toFixed(0)}%</td></tr>)}</tbody></table>
    </section>}

    <section className="card">
      <h2>Content themes</h2>
      <p>{plan.themes.length ? <><b>Rising and related to the product:</b> {plan.themes.join(', ')}</> : 'No rising tag is related to this product.'}</p>
      {plan.other_rising?.length > 0 && <p className="muted">Also rising in these categories, not about the product: {plan.other_rising.join(', ')}</p>}
      <details><summary>Tag trends and 8-week forecasts</summary>
        <div className="grid" style={{ marginTop: 16 }}>{plan.trends.map(t => <TrendCard key={t.tag} t={t} />)}</div>
      </details>
    </section>

    <section className="card">
      <details><summary>How the agents worked</summary>
        <ul>{Object.entries(plan.agents).map(([k, v]) => <li key={k}><b>{AGENTS[k] || k}:</b> {v}</li>)}</ul>
      </details>
      {plan.unavailable && <details data-testid="unavailable"><summary>What this data cannot tell you</summary>
        <table><tbody>{plan.unavailable.map(u => <tr key={u.what}><td>{u.what}</td><td><span className="tag medium">Unavailable</span></td><td>{u.why}</td></tr>)}</tbody></table>
      </details>}
    </section>
  </div>
}
