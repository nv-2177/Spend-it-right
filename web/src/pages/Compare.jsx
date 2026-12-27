import React from 'react'
import { rupees, short, useApi } from '../api.js'
import { Note, Loading } from '../ui.jsx'
import { PlanHead } from './common.jsx'

const same = (a, b) => JSON.stringify(a.map(r => [r.id, r.posts])) === JSON.stringify(b.map(r => [r.id, r.posts]))

export default function Compare(props) {
  const { plan, canEdit, replan, openCreator } = props
  const d = useApi(`/api/plans/${plan.plan_id}/scenarios`)
  return <>
    <PlanHead title="Compare" {...props} />
    {!d ? <Loading>Simulating scenarios</Loading> : !d.ok ? <Note kind="error" icon="warn">{d.why}</Note> : <>
      <div className="grid three">{d.scenarios.map(s => <section className="card" key={s.name} aria-label={s.name}>
        <h2>{s.name}</h2>
        {s.failed ? <Note kind="warn" icon="warn">{s.failed}</Note> : <>
          {s.name === 'Reach first' && d.scenarios[0].views && s.views[1] < d.scenarios[0].views[1] &&
            <Note>Fewer raw views than Balanced, because creators are still discounted for weak brand fit and risk.</Note>}
          {s.name === 'Engagement first' && d.scenarios[0].likes && s.likes[1] + s.comments[1] < d.scenarios[0].likes[1] + d.scenarios[0].comments[1] &&
            <Note>Fewer raw likes and comments than Balanced, because creators are still discounted for weak brand fit and risk.</Note>}
          {s.same_as && <Note>Same creators and posts as {s.same_as}: that choice is also best for this aim.</Note>}
          <div><small>Spend</small><b>{rupees(s.spend)}</b><small>{s.creators} creators, {s.posts} posts, {s.medium_risk} medium risk</small></div>
          {['views', 'likes', 'comments'].map(k => <div key={k}><small>Expected {k}</small><b>{short(s[k][1])}</b><small>{short(s[k][0])} to {short(s[k][2])}</small></div>)}
          <ul>{s.rows.map(r => <li key={r.id}><button className="ghost small" onClick={() => openCreator(r.id)}>{r.alias}</button> {r.posts} {r.posts > 1 ? 'posts' : 'post'}, {rupees(r.spend)}</li>)}</ul>
          {same(s.rows, plan.rows) ? <span className="tag in">Matches the current plan</span>
            : <button disabled={!canEdit} onClick={() => replan(s.changes)}>Use this scenario</button>}
        </>}
      </section>)}</div>
      <p className="muted" style={{ marginTop: 16 }}>For reference, buying the most-followed creators with the same budget: {short(d.reference.views[1])} expected views ({short(d.reference.views[0])} to {short(d.reference.views[2])}). All are model estimates. Every scenario discounts creators for weak brand fit and risk. Reach first and Engagement first count every repeat post in full; the others count it at 75%, which spreads the money.</p>
    </>}
  </>
}
