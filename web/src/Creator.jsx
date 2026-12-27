import React, { useEffect, useRef } from 'react'
import { short, useApi } from './api.js'
import { History, Followers } from './charts.jsx'
import { Icon, Loading, Note, Risk } from './ui.jsx'

/* Side panel. A native modal dialog gives focus trapping and Escape to close. */
export default function Creator({ plan, id, onClose }) {
  const d = useApi(`/api/plans/${plan.plan_id}/creators/${id}`)
  const ref = useRef(null)
  useEffect(() => { if (!ref.current.open) ref.current.showModal() }, [])

  return <dialog ref={ref} onClose={onClose} aria-label="Creator details">
    <div className="pagehead">
      <div><h1>{d?.alias || 'Creator'}</h1>{d?.ok && <small>{d.category}</small>}</div>
      <div className="row">{d?.ok && <Risk level={d.risk} />}<button className="ghost" onClick={() => ref.current.close()}><Icon name="close" />Close</button></div>
    </div>
    <p className="tag medium">Simulated data</p>
    {!d ? <Loading>Loading creator</Loading> : !d.ok ? <Note kind="error" icon="warn">{d.why}</Note> : <>
      <h2>{d.selected ? `In the plan: ${d.selected} ${d.selected > 1 ? 'posts' : 'post'}` : 'Why not selected?'}</h2>
      {!d.selected && <Note>{d.not_selected}</Note>}
      <ul>{d.why.map(w => <li key={w}>{w}</li>)}</ul>
      <h3>Expected per post</h3>
      <table><tbody>{['views', 'likes', 'comments'].map(k => <tr key={k}><td>{k}</td><td>{short(d.predicted[k][1])}</td><td>{short(d.predicted[k][0])} to {short(d.predicted[k][2])}</td></tr>)}</tbody></table>
      <h3>This could prove wrong if</h3>
      <ul>{d.wrong.map(w => <li key={w}>{w}</li>)}</ul>
      <h3>Views: last {d.history.length} posts, then the expected next one</h3>
      <History history={d.history} predicted={d.predicted.views} />
      <h3>Followers over the past year</h3>
      {d.followers.length ? <Followers data={d.followers} /> : <p className="muted">No follower history.</p>}
      <h3>Risk evidence</h3>
      <table><tbody>{d.checklist.map(c => <tr key={c.parameter}><td>{c.parameter}<small>{c.value}</small></td>
        <td><span className={'tag ' + (c.status === 'review' ? 'medium' : '')}>{c.status}</span></td></tr>)}</tbody></table>
      {d.flags.length > 0 && <ul>{d.flags.map(f => <li key={f}>{f}</li>)}</ul>}
      {d.unsafe.length > 0 && <Note kind="warn" icon="warn">Recurring topics to check for brand safety: {d.unsafe.join(', ')}.</Note>}
    </>}
  </dialog>
}
