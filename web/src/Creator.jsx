import React, { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { History, Followers } from './charts.jsx'
import { Icon, Loading, Note, Risk } from './ui.jsx'

/* Side panel. A native modal dialog gives focus trapping and Escape to close. */
export default function Creator({ plan, id, onClose }) {
  const [d, setD] = useState(null)
  const [comments, setComments] = useState('')
  const [result, setResult] = useState(null)
  const ref = useRef(null)
  useEffect(() => { if (!ref.current.open) ref.current.showModal() }, [])
  useEffect(() => { setD(null); api(`/api/plans/${plan.plan_id}/creators/${id}`).then(setD) }, [plan.plan_id, id])

  return <dialog ref={ref} onClose={onClose} aria-label="Creator details">
    <div className="pagehead">
      <div><h1>{d?.alias || 'Creator'}</h1>{d?.ok && <small>{d.category}</small>}</div>
      <div className="row">{d?.ok && <Risk level={d.risk} />}<button className="ghost" onClick={() => ref.current.close()}><Icon name="close" />Close</button></div>
    </div>
    {!d ? <Loading>Loading creator</Loading> : !d.ok ? <Note kind="error" icon="warn">{d.why}</Note> : <>
      <h2>{d.selected ? `In the plan: ${d.selected} ${d.selected > 1 ? 'posts' : 'post'}` : 'Why not selected?'}</h2>
      {!d.selected && <Note>{d.not_selected}</Note>}
      <ul>{d.why.map(w => <li key={w}>{w}</li>)}</ul>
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
      <h3>Check comments</h3>
      <textarea rows="3" aria-label="Comments to check" value={comments} onChange={e => setComments(e.target.value)} placeholder="Paste at least 10 comments, one per line" />
      <button className="ghost" onClick={() => api('/api/comments', { comments }).then(setResult)}>Check for repeated or generic text</button>
      {result && <Note>{result.status === 'uncertain' || !result.ok ? result.why :
        `${result.status}: ${Math.round(result.repeated * 100)}% repeated, ${Math.round(result.generic * 100)}% generic, out of ${result.n}.`}</Note>}
    </>}
  </dialog>
}
