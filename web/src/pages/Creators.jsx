import React, { useMemo, useState } from 'react'
import { rupees, short, useApi } from '../api.js'
import { Icon, Risk, Loading, Note } from '../ui.jsx'
import { PlanHead } from './common.jsx'

const RISK_ORDER = { low: 0, uncertain: 1, medium: 2, high: 3 }
const COLUMNS = [['rank', 'Rank'], ['alias', 'Creator'], ['posts', 'Posts'], ['price', 'Price per post'], ['views', 'Views per post'], ['fit', 'Brand fit'], ['risk', 'Risk']]
const value = { rank: c => c.rank ?? 1e9, alias: c => c.alias, posts: c => c.posts, price: c => c.price, views: c => c.views[1], fit: c => c.fit, risk: c => RISK_ORDER[c.risk] }

export default function Creators(props) {
  const { plan, openCreator, replan, canEdit } = props
  const data = useApi(`/api/plans/${plan.plan_id}/creators`)
  const [search, setSearch] = useState('')
  const [risk, setRisk] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('plan')
  const [sort, setSort] = useState({ by: 'posts', down: true })
  const [shown, setShown] = useState(50)

  const rows = useMemo(() => {
    if (!data?.ok) return []
    const keep = { all: () => true, plan: c => c.posts > 0, out: c => !c.posts, pinned: c => c.pinned, excluded: c => c.excluded }[status]
    return data.creators.filter(c => keep(c) && (!risk || c.risk === risk) && (!category || c.category === category) && c.alias.toLowerCase().includes(search.trim().toLowerCase()))
      .sort((a, b) => { const x = value[sort.by](a), y = value[sort.by](b); return (x < y ? -1 : x > y ? 1 : 0) * (sort.down ? -1 : 1) })
  }, [data, search, risk, category, status, sort])

  const by = key => setSort(s => ({ by: key, down: s.by === key ? !s.down : !['alias', 'rank'].includes(key) }))
  function toggle(c, key) {
    if (!canEdit) return
    const con = plan.constraints, on = !c[key], other = key === 'pinned' ? 'excluded' : 'pinned'
    const list = on ? [...con[key], c.id] : con[key].filter(i => i !== c.id)
    replan({ [key]: list, [other]: on ? con[other].filter(i => i !== c.id) : con[other] })
  }

  return <>
    <PlanHead title="Creators" {...props} />
    <section className="card">
      <div className="row">
        <input className="grow" type="search" aria-label="Search creators" placeholder="Search by creator number" value={search} onChange={e => setSearch(e.target.value)} />
        <select aria-label="Show" value={status} onChange={e => setStatus(e.target.value)}>
          <option value="plan">In the plan</option><option value="all">All eligible</option><option value="out">Not in the plan</option><option value="pinned">Pinned</option><option value="excluded">Excluded</option>
        </select>
        <select aria-label="Risk" value={risk} onChange={e => setRisk(e.target.value)}><option value="">Any risk</option>{Object.keys(RISK_ORDER).map(r => <option key={r}>{r}</option>)}</select>
        <select aria-label="Category" value={category} onChange={e => setCategory(e.target.value)}><option value="">Any category</option>{plan.categories.map(r => <option key={r}>{r}</option>)}</select>
        <select aria-label="Sort by" value={sort.by} onChange={e => by(e.target.value)}>{COLUMNS.map(([k, l]) => <option key={k} value={k}>Sort: {l}</option>)}</select>
      </div>
    </section>
    {!data ? <Loading>Loading creators</Loading> : !data.ok ? <Note kind="error" icon="warn">{data.why}</Note> :
      rows.length === 0 ? <section className="card empty"><p className="muted">No creator matches these filters.</p>
        <button className="ghost" onClick={() => { setSearch(''); setRisk(''); setCategory(''); setStatus('all') }}>Clear filters</button></section> :
      <section className="card scroll">
        <p className="muted">{rows.length} creators</p>
        <table className="stack">
          <thead><tr>{COLUMNS.map(([k, l]) => <th key={k} aria-sort={sort.by === k ? (sort.down ? 'descending' : 'ascending') : 'none'}>
            <button onClick={() => by(k)}>{l}{sort.by === k && <Icon name={sort.down ? 'down' : 'up'} />}</button></th>)}<th>Actions</th></tr></thead>
          <tbody>{rows.slice(0, shown).map(c => <tr key={c.id} className={c.excluded ? 'excluded' : ''}>
            <td data-label="Rank">{c.rank ?? <small>not eligible</small>}</td>
            <td data-label="Creator"><b>{c.alias}</b><small>{c.category}, {short(c.followers)} followers</small></td>
            <td data-label="Posts">{c.posts ? <span className="tag in">{c.posts}</span> : '0'}</td>
            <td data-label="Price (simulated)">{rupees(c.price)}</td>
            <td data-label="Views per post">{short(c.views[1])}<small>{short(c.views[0])} to {short(c.views[2])}, engagement {(c.engagement_rate * 100).toFixed(1)}%</small></td>
            <td data-label="Brand fit">{c.fit.toFixed(2)}</td>
            <td data-label="Risk"><Risk level={c.risk} /></td>
            <td><div className="row">
              <button className="ghost small" onClick={() => openCreator(c.id)}>Details</button>
              <button className="ghost small" aria-pressed={c.pinned} aria-disabled={!canEdit} aria-label={`Pin ${c.alias}`} onClick={() => toggle(c, 'pinned')}><Icon name="pin" />{c.pinned ? 'Pinned' : 'Pin'}</button>
              <button className="ghost small" aria-pressed={c.excluded} aria-disabled={!canEdit} aria-label={`Exclude ${c.alias}`} onClick={() => toggle(c, 'excluded')}><Icon name="ban" />{c.excluded ? 'Excluded' : 'Exclude'}</button>
            </div></td>
          </tr>)}</tbody>
        </table>
        {rows.length > shown && <button className="ghost" onClick={() => setShown(shown + 50)}>Show more</button>}
      </section>}
  </>
}
