import React, { useEffect, useRef, useState } from 'react'
import { api, rupees } from './api.js'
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
  const [brand, setBrand] = useState('')
  const [cats, setCats] = useState([])          // creator categories, for a product without a preset
  const [plan, setPlan] = useState(null)
  const latest = useRef(0)                      // answers to older requests are ignored
  const [made, setMade] = useState(null)        // brief and budget the plan was made from
  const [failed, setFailed] = useState(null)    // why the last change produced no plan
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(null)        // creator shown in the side panel
  const [check, setCheck] = useState(null)      // what the server reads from the brief and budget box
  const [ask, setAsk] = useState(null)          // two different budgets: ask which
  const fromBrief = useRef(null)                // budget last read from the brief

  useEffect(() => { api('/api/info').then(r => r.source ? setInfo(r) : setMsg({ kind: 'error', text: r.why })) }, [])
  useEffect(() => {
    const on = () => setPage(pageFromHash())
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  /* While typing: read the brief, keep the box in step with it, and validate. */
  useEffect(() => {
    setAsk(null)
    let current = true
    const timer = setTimeout(async () => {
      const r = await api('/api/check', { brief: text, budget: budget ? Math.round(Number(budget)) : null })
      if (!current || !r.ok) return
      const before = fromBrief.current
      fromBrief.current = r.brief_budget
      // The box follows the brief unless the manager typed something different into it.
      if (r.brief_budget !== before && (budget === '' || budget === String(before))) setBudget(r.brief_budget ? String(r.brief_budget) : '')
      setCheck(r)
    }, 300)
    return () => { current = false; clearTimeout(timer) }
  }, [text, budget])
  const go = p => { location.hash = p; setPage(p); window.scrollTo(0, 0) }
  const visit = p => { if (!failed && !msg?.min) setMsg(null); go(p) }   // old answers go; an error that offers a fix stays

  const edited = !!(plan && made && (text !== made.text || budget !== made.budget))
  const stale = !!plan && (edited || !!failed || busy)

  function take(r) {
    // One budget everywhere: the brief and the box show what this plan uses.
    const q = r.requirements, inputs = { text: q.brief_text, budget: String(q.budget_box) }
    fromBrief.current = q.brief_budget ?? null   // so that editing the brief moves the box again
    setText(inputs.text); setBudget(inputs.budget); setMade(inputs)
    setPlan(r)
    setFailed(null)
  }
  /* choice: which budget the manager picked, when there was something to pick. */
  async function create(choice, value) {
    setBusy(true); setMsg(null); setAsk(null)
    const ticket = ++latest.current
    const box = value ?? (budget ? Math.round(Number(budget)) : null)
    if (value !== undefined) setBudget(String(value))
    const r = await api('/api/plan', { brief: text, budget: box, budget_from: choice || null, brand, categories: cats.length ? cats : null })
    if (ticket !== latest.current) return
    setBusy(false)
    if (r.ok) { take(r); go('plan'); return }
    // Nothing from an earlier request may look current.
    setPlan(null); setOpen(null); go('brief')
    if (r.conflict) setAsk(r)
    else setMsg({ kind: 'error', text: r.why, min: r.min_budget, fresh: true })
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

  function show(v) { take(v); setMsg(null); setOpen(null) }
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
  const ctx = { info, brand, setBrand, cats, setCats, plan, stale, edited, failed, busy, locked, canEdit, text, setText, budget, setBudget, check, ask, create: (c, v) => create(c, v), revise, replan, approve, go,
    openCreator: setOpen, openVersion, undo: () => openVersion(plan.parent), restore: () => { setFailed(null); setMsg(null) } }
  const View = { brief: Brief, plan: Plan, creators: Creators, compare: Compare, history: History, data: Evidence }[page] || Brief
  const needsPlan = ['plan', 'creators', 'compare'].includes(page)

  return <div className="shell">
    <aside className="side">
      <div className="brand">Spend It Right</div>
      <nav aria-label="Sections">
        {PAGES.map(([id, label]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => visit(id)}><Icon name={id} />{label}</button>)}
      </nav>
      <nav className="foot" aria-label="About the data">
        <button aria-current={page === 'data' ? 'page' : undefined} onClick={() => visit('data')}><Icon name="data" />Data and accuracy</button>
      </nav>
    </aside>
    <main>
      <DataBadges info={info} />
      {msg && page !== 'data' && <Note kind={msg.kind} icon={msg.kind ? 'warn' : 'info'} role={msg.kind ? 'alert' : 'status'}>
        {msg.text}
        <button className="ghost small dismiss" onClick={() => setMsg(null)}>Dismiss</button>
        {msg.min && (msg.fresh || canEdit) && <div className="row">
          {check?.brief_budget && <button className="small ghost" disabled={check.brief_budget < msg.min} title={check.brief_budget < msg.min ? 'Below the smallest workable budget' : undefined}
            onClick={() => msg.fresh ? create('brief', check.brief_budget) : replan({ budget: check.brief_budget })}>Use {rupees(check.brief_budget)} from brief</button>}
          <button className="small" onClick={() => msg.fresh ? create('minimum', msg.min) : replan({ budget: msg.min })}>Use minimum budget {rupees(msg.min)}</button>
        </div>}
      </Note>}
      {needsPlan && !plan ? (busy
        ? <section className="card empty"><Loading>Building the plan. The first one for a product takes a few seconds.</Loading></section>
        : <section className="card empty"><h1>No plan yet</h1><p className="muted">Describe the campaign to see creators and budgets.</p><button onClick={() => go('brief')}>Write a brief</button></section>)
        : <View {...ctx} />}
      {open !== null && plan && <Creator plan={plan} id={open} onClose={() => setOpen(null)} />}
    </main>
  </div>
}
