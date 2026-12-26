import React from 'react'
import { Loading } from '../ui.jsx'

export const EXAMPLES = [
  { name: 'Sunscreen', text: 'We are launching a sunscreen product targeting college students aged 18–24. Our total campaign budget is ₹10,00,000. We want to maximize brand awareness, reach and engagement among young audiences. Prioritize authentic creators with strong engagement rather than just high follower counts.' },
  { name: 'Student phone', text: 'New phone for students, budget ₹6,00,000. Reach matters most.' },
  { name: 'Snack brand', text: 'We have a snack brand and want people talking about it. Budget 3 lakh, engagement first.' },
]

export default function Brief({ text, setText, budget, setBudget, create, busy, plan, edited }) {
  return <>
    <div className="pagehead"><h1>Brief</h1></div>
    <form className="card" onSubmit={e => { e.preventDefault(); create() }}>
      <label><span>Campaign brief</span>
        <textarea rows="5" value={text} onChange={e => setText(e.target.value)} required placeholder="Product, audience, goal and budget" />
      </label>
      <div className="row" style={{ marginTop: 16 }}>
        <label className="grow"><span>Budget in rupees (optional)</span>
          <input type="number" min="1" step="1" value={budget} onChange={e => setBudget(e.target.value)} placeholder="Overrides the brief" />
        </label>
      </div>
      <h3>Examples</h3>
      <div className="row">{EXAMPLES.map(x => <button type="button" key={x.name} className="ghost" aria-pressed={text === x.text} onClick={() => { setText(x.text); setBudget('') }}>{x.name}</button>)}</div>
      <div className="row" style={{ marginTop: 24 }}>
        <button disabled={busy || !text.trim()}>Create plan</button>
        {busy && <Loading>Working</Loading>}
        {plan && edited && <span className="muted">The current plan is out of date.</span>}
      </div>
    </form>
  </>
}
