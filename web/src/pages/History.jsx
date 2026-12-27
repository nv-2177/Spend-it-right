import React, { useEffect, useState } from 'react'
import { api, rupees, short } from '../api.js'
import { Loading, Note } from '../ui.jsx'

const posts = n => `${n} ${n === 1 ? 'post' : 'posts'}`

export default function History({ plan, openVersion, go }) {
  const [d, setD] = useState(null)
  const [diff, setDiff] = useState(null)
  useEffect(() => { api('/api/plans').then(setD); setDiff(null) }, [plan?.plan_id, plan?.approved])
  async function open(id) { if ((await openVersion(id)).plan_id) go('plan') }
  async function compare(before) { setDiff({ before, ...await api(`/api/diff?before=${before}&after=${plan.plan_id}`) }) }
  return <>
    <div className="pagehead"><h1>History</h1></div>
    {diff && (diff.ok ? <section className="card scroll">
      <h2>Version {diff.before} to version {plan.plan_id}</h2>
      <table><thead><tr><th></th><th>Version {diff.before}</th><th>Version {plan.plan_id}</th></tr></thead>
        <tbody>{['budget', 'spend', 'views', 'likes', 'comments'].map(k => <tr key={k}><td>{['budget', 'spend'].includes(k) ? k : 'expected ' + k}</td>
          {diff[k].map((v, i) => <td key={i}>{['budget', 'spend'].includes(k) ? rupees(v) : short(v)}</td>)}</tr>)}
          {diff.creators.map(c => <tr key={c.alias}><td>{c.alias}</td><td>{posts(c.before)}, {rupees(c.spend_before)}</td><td>{posts(c.after)}, {rupees(c.spend_after)}</td></tr>)}</tbody></table>
      {diff.creators.length === 0 && <p className="muted">Same creators and post counts.</p>}
    </section> : <Note kind="error" icon="warn">{diff.why}</Note>)}
    {!d ? <Loading>Loading versions</Loading> : !d.ok ? <Note kind="error" icon="warn">{d.why}</Note> :
      d.plans.length === 0 ? <section className="card empty"><p className="muted">No saved versions yet.</p><button onClick={() => go('brief')}>Write a brief</button></section> :
      <section className="card scroll">
        <table className="stack"><thead><tr><th>Version</th><th>Product</th><th>Budget</th><th>Spend</th><th>Expected views</th><th>Status</th><th>Saved</th><th></th></tr></thead>
          <tbody>{d.plans.map(v => <tr key={v.plan_id}>
            <td data-label="Version">{v.plan_id}{v.parent ? <small>from {v.parent}</small> : null}</td>
            <td data-label="Product">{v.product === 'other' ? 'other product' : v.product}</td><td data-label="Budget">{rupees(v.budget)}</td><td data-label="Spend">{rupees(v.spend)}</td>
            <td data-label="Expected views">{short(v.views)}</td>
            <td data-label="Status">{v.approved ? <span className="tag low">Approved</span> : 'Draft'}{v.plan_id === plan?.plan_id && <small>shown now</small>}</td>
            <td data-label="Saved">{new Date(v.created).toLocaleString()}</td>
            <td><div className="row"><button className="ghost small" onClick={() => open(v.plan_id)}>Open</button>
              {plan && v.plan_id !== plan.plan_id && <button className="ghost small" onClick={() => compare(v.plan_id)}>Differences</button>}</div></td>
          </tr>)}</tbody></table>
      </section>}
  </>
}
