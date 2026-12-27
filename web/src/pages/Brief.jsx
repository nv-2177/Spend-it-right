import React from 'react'
import { rupees } from '../api.js'
import { Loading, Note } from '../ui.jsx'

export const EXAMPLES = [
  { name: 'Sunscreen', text: 'We are launching a sunscreen product targeting college students aged 18–24. Our total campaign budget is ₹10,00,000. We want to maximize brand awareness, reach and engagement among young audiences. Prioritize authentic creators with strong engagement rather than just high follower counts.' },
  { name: 'Student phone', text: 'New phone for students, budget ₹6,00,000. Reach matters most.' },
  { name: 'Snack brand', text: 'We have a snack brand and want people talking about it. Budget 3 lakh, engagement first.' },
]

/* What Create plan will use, and whether it can work. Both come from the server as the manager types. */
function BudgetState({ check }) {
  if (!check) return <span className="muted">Reading the brief</span>
  const source = check.conflict ? null : check.brief_budget === check.budget ? 'from the brief' : 'from the budget box'
  return <div aria-live="polite">
    <b data-testid="active-budget">{!check.budget ? 'No budget yet' : check.conflict
      ? `Two budgets: ${rupees(check.brief_budget)} in the brief, ${rupees(check.budget)} in the box. You will be asked which to use.`
      : `Budget: ${rupees(check.budget)}, ${source}`}</b>
    <small data-testid="budget-check">{!check.product ? 'The smallest workable budget is shown once a product with a preset is named.' : !check.min_budget ? 'No budget works for this product.'
      : check.workable === false ? `Too low. The smallest workable budget for ${check.product} is ${rupees(check.min_budget)}.`
      : `Smallest workable budget for ${check.product}: ${rupees(check.min_budget)}.`}</small>
  </div>
}

export default function Brief({ info, brand, setBrand, cats, setCats, text, setText, budget, setBudget, create, busy, plan, edited, check, ask }) {
  const unknown = check && !check.product && !!text.trim()
  const pick = c => setCats(cats.includes(c) ? cats.filter(x => x !== c) : [...cats, c])
  return <>
    <div className="pagehead"><h1>Brief</h1></div>
    <form className="card" onSubmit={e => { e.preventDefault(); create() }} noValidate>
      <label><span>Campaign brief</span>
        <textarea rows="5" value={text} onChange={e => setText(e.target.value)} required placeholder="Product, audience, goal and budget" />
      </label>
      <div className="row" style={{ marginTop: 16 }}>
        <label className="grow"><span>Budget in rupees</span>
          <input type="number" min="1" step="1" value={budget} onChange={e => setBudget(e.target.value)} />
        </label>
        <label className="grow"><span>Brand name (optional)</span>
          <input type="text" maxLength="80" value={brand} onChange={e => setBrand(e.target.value)} />
        </label>
      </div>
      {unknown && info?.categories && <fieldset className="pick">
        <legend>No preset for this product. Pick the creator categories to search:</legend>
        <div className="chips">{info.categories.map(c => <label key={c} className="chip"><input type="checkbox" checked={cats.includes(c)} onChange={() => pick(c)} />{c}</label>)}</div>
      </fieldset>}
      <h3>Examples</h3>
      <div className="row">{EXAMPLES.map(x => <button type="button" key={x.name} className="ghost" aria-pressed={text === x.text} onClick={() => { setText(x.text); setBudget('') }}>{x.name}</button>)}</div>
      <div className="row" style={{ marginTop: 24 }}>
        <button disabled={busy || !text.trim()}>Create plan</button>
        <BudgetState check={check} />
        {busy && <Loading>Working</Loading>}
        {plan && edited && <span className="muted">The current plan is out of date.</span>}
      </div>
    </form>
    {ask && <Note kind="warn" icon="warn" role="alertdialog" aria-label="Which budget" data-testid="ask-budget">
      <p>The brief says {rupees(ask.brief_budget)} and the budget box says {rupees(ask.box_budget)}. Which should be used?</p>
      <div className="row">
        <button onClick={() => create('brief')}>Use {rupees(ask.brief_budget)} from brief</button>
        <button className="ghost" onClick={() => create('box')}>Use {rupees(ask.box_budget)} from box</button>
      </div>
    </Note>}
  </>
}
