import React from 'react'
import { api, rupees } from '../api.js'
import { Icon, Note, Loading } from '../ui.jsx'

/* Title, status, undo, approve and export. Shown on every page that displays a plan. */
export function PlanHead({ title, plan, stale, edited, failed, busy, approve, undo, restore, locked, replan }) {
  const link = kind => stale ? undefined : `/api/plans/${plan.plan_id}/export.${kind}`
  return <>
    <div className="pagehead">
      <div><h1>{title}</h1><small>Version {plan.plan_id} · {plan.approved ? 'approved and locked' : 'draft'} · {plan.requirements.product}</small></div>
      <div className="row">
        {failed ? <button className="ghost" onClick={restore}><Icon name="undo" />Restore last plan</button>
          : <button className="ghost" onClick={undo} disabled={!plan.parent || busy}><Icon name="undo" />Undo</button>}
        <button onClick={approve} disabled={plan.approved || stale}><Icon name={plan.approved ? 'lock' : 'check'} />{plan.approved ? 'Approved' : 'Approve'}</button>
        {['pdf', 'csv'].map(k => <a key={k} className="button ghost" aria-disabled={stale} href={link(k)}><Icon name="download" />Export {k.toUpperCase()}</a>)}
      </div>
    </div>
    {busy && <Loading>Recalculating</Loading>}
    {stale && !busy && <Note kind="warn" icon="warn" data-testid="stale" role="alert">
      <b>Out of date.</b> {edited ? 'The brief or budget changed after this plan was made.' : 'Your last change did not produce a plan. These results are from before it.'}
    </Note>}
    {locked && !stale && <Note icon="lock">This version is locked. <button className="ghost small" onClick={() => replan({})}>Start a new draft</button></Note>}
  </>
}

export function budgetSource(plan) {
  const q = plan.requirements
  return q.budget_from === 'the budget box' && q.brief_budget && q.brief_budget !== plan.budget
    ? `${rupees(plan.budget)} from the budget box, overriding ${rupees(q.brief_budget)} in the brief.`
    : `${rupees(plan.budget)} from ${q.budget_from}.`
}
