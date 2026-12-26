import React, { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Icon, Note, Loading } from './ui.jsx'
import Brief, { EXAMPLES } from './pages/Brief.jsx'
import Plan from './pages/Plan.jsx'
import Creators from './pages/Creators.jsx'
import Compare from './pages/Compare.jsx'
import History from './pages/History.jsx'
import Evidence from './pages/Evidence.jsx'
import Creator from './Creator.jsx'
import DataBadges from './DataBadges.jsx'

const PAGES = [['brief', 'Brief'], ['plan', 'Plan'], ['creators', 'Creators'], ['compare', 'Compare'], ['history', 'History']]
const pageFromHash = () => location.hash.slice(1) || 'brief'

export default function App() {
  const [info, setInfo] = useState(null)
  const [page, setPage] = useState(pageFromHash)
  const [text, setText] = useState(EXAMPLES[0].text)
  const [budget, setBudget] = useState('')
  const [plan, setPlan] = useState(null)
  const latest = useRef(0)                      // answers to older requests are ignored
  const [made, setMade] = useState(null)        // brief and budget the plan was made from
  const [failed, setFailed] = useState(null)    // why the last change produced no plan
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(null)        // creator shown in the side panel

  useEffect(() => { api('/api/info').then(r => r.source ? setInfo(r) : setMsg({ kind: 'error', text: r.why })) }, [])
  useEffect(() => {
    const on = () => setPage(pageFromHash())
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  const go = p => { location.hash = p; setPage(p); window.scrollTo(0, 0) }

  const edited = !!(plan && made && (text !== made.text || budget !== made.budget))
  const stale = !!plan && (edited || !!failed || busy)

  function take(r) {
    setPlan(r)
    setFailed(null)
  }
  async function create() {
    setBusy(true); setMsg(null); go('plan')
    const ticket = ++latest.current
    const r = await api('/api/plan', { brief: text, budget: budget ? Number(budget) : null })
    if (ticket !== latest.current) return
    setBusy(false)
    if (r.ok) { take(r); setMade({ text, budget }) }
    else { setPlan(null); setOpen(null); setMsg({ kind: 'error', text: r.why }); go('brief') }
  }
  async function request(url, body) {
    setBusy(true); setMsg(null)
    const ticket = ++latest.current
    const r = await api(url, body)
    if (ticket !== latest.current) return
    setBusy(false)
    if (!r.ok) {
      if (!r.unchanged) setFailed(r.why)
      setMsg({ kind: 'error', text: r.why, min: r.min_budget })
    } else if (r.answer) setMsg({ kind: '', text: r.answer })
    else { take(r); setOpen(null) }
    return r
  }
  const revise = t => t.trim() ? request('/api/revise', { plan_id: plan.plan_id, text: t }) : null
  const replan = changes => request('/api/replan', { plan_id: plan.plan_id, changes })

  /* Show a saved version, with the brief it came from. */
  function show(v) {
    const q = v.requirements, from = { text: q.brief_text, budget: q.budget_box ? String(q.budget_box) : '' }
    setText(from.text); setBudget(from.budget); setMade(from); take(v); setMsg(null); setOpen(null)
  }
  async function openVersion(id) {
    const r = await api(`/api/plans/${id}`)
    if (r.plan_id) show(r)
    else setMsg({ kind: 'error', text: r.why })
    return r
  }
  async function approve() {
    const r = await api('/api/approve', { plan_id: plan.plan_id })
    if (!r.ok) return setMsg({ kind: 'error', text: r.why })
    take({ ...plan, approved: true })
  }

  const locked = !!plan?.approved
  const canEdit = !!plan && !busy && !edited && !locked
  const ctx = { info, plan, stale, edited, failed, busy, locked, canEdit, text, setText, budget, setBudget, create, revise, replan, approve, go,
    openCreator: setOpen, openVersion, undo: () => openVersion(plan.parent), restore: () => { setFailed(null); setMsg(null) } }
  const View = { brief: Brief, plan: Plan, creators: Creators, compare: Compare, history: History, data: Evidence }[page] || Brief
  const needsPlan = ['plan', 'creators', 'compare'].includes(page)

  return <div className="shell">
    <aside className="side">
      <div className="brand">Spend It Right</div>
      <nav aria-label="Sections">
        {PAGES.map(([id, label]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => go(id)}><Icon name={id} />{label}</button>)}
      </nav>
      <nav className="foot" aria-label="About the data">
        <button aria-current={page === 'data' ? 'page' : undefined} onClick={() => go('data')}><Icon name="data" />Data and accuracy</button>
      </nav>
    </aside>
    <main>
      <DataBadges info={info} />
      {msg && page !== 'data' && <Note kind={msg.kind} icon={msg.kind ? 'warn' : 'info'} role={msg.kind ? 'alert' : 'status'}>
        {msg.text}
        {msg.min && canEdit && <div><button className="small" onClick={() => replan({ budget: msg.min })}>Use the smallest budget</button></div>}
      </Note>}
      {needsPlan && !plan ? (busy
        ? <section className="card empty"><Loading>Building the plan. The first one for a product takes a few seconds.</Loading></section>
        : <section className="card empty"><h1>No plan yet</h1><p className="muted">Describe the campaign to see creators and budgets.</p><button onClick={() => go('brief')}>Write a brief</button></section>)
        : <View {...ctx} />}
      {open !== null && plan && <Creator plan={plan} id={open} onClose={() => setOpen(null)} />}
    </main>
  </div>
}
