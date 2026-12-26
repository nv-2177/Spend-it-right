import React from 'react'
import { num } from '../api.js'

export default function Evidence({ info }) {
  const metrics = info?.metrics
  if (!metrics) return <section className="card"><p>No evaluation yet. Run <code>python -m sir.evaluate</code>.</p></section>
  const a = metrics.accuracy, t = metrics.trends, p = metrics.portfolio, det = metrics.detection
  const signed = x => (x >= 0 ? '+' : '') + Math.round(x * 100) + '%'
  const share = x => Math.round(x * 100) + '%'
  return <><div className="pagehead"><h1>Data and accuracy</h1></div><section className="card scroll">
    <h2>Measured on simulated data</h2>
    <p className="muted">These tests show the models recover patterns the app generated itself. They say nothing about accuracy on real creators. Test posts are from {a.test_from} onwards, unseen in training. Error is the mean absolute error of the logarithm; lower is better.</p>
    <table>
      <thead><tr><th>Predicting</th><th>Test posts</th><th>Model error</th><th>Recent average</th><th>Recent median</th><th>Actuals inside the 80% range</th></tr></thead>
      <tbody>{['views', 'likes', 'comments'].map(k => <tr key={k}><td>{k}</td><td>{num(a[k].test_posts)}</td><td><b>{a[k].mae_model.toFixed(3)}</b></td>
        <td>{a[k].mae_recent_mean.toFixed(3)}</td><td>{a[k].mae_recent_median.toFixed(3)}</td><td>{share(a[k].coverage_80)}</td></tr>)}</tbody>
    </table>
    {metrics.llm_baseline.status === 'run' && <p>LLM baseline error {metrics.llm_baseline.mae_llm.toFixed(3)} against {metrics.llm_baseline.mae_model.toFixed(3)} for the model.</p>}
    <h3>Results per rupee against simple strategies ({p.runs} campaigns)</h3>
    <table>
      <thead><tr><th>Compared with</th><th>Views: median difference</th><th>Views: ahead in</th><th>Engagement: median difference</th><th>Engagement: ahead in</th></tr></thead>
      <tbody>{Object.keys(p.views).map(k => <tr key={k}><td>{k.replace('_', ' ')}</td><td>{signed(p.views[k].median_lift)}</td><td>{share(p.views[k].win_rate)}</td>
        <td>{signed(p.engagement[k].median_lift)}</td><td>{share(p.engagement[k].win_rate)}</td></tr>)}</tbody>
    </table>
    <h3>Planted suspicious accounts</h3>
    <p>{det.planted} were planted. The auditor flagged {share(det.recall)} of them; {share(det.precision)} of its {det.flagged} flags were planted ones.</p>
    <table><tbody>{Object.entries(det.by_kind).map(([k, v]) => <tr key={k}><td>{k.replaceAll('_', ' ')}</td><td>{share(v)} flagged</td></tr>)}</tbody></table>
    <h3>Trend forecast backtest</h3>
    <p>Error over {t.horizon_weeks} held-out weeks on {t.tags} tags: ARIMA {(t.mae.arima * 100).toFixed(3)} points, last week repeated {(t.mae.last_week * 100).toFixed(3)}, 8-week average {(t.mae.mean_8_weeks * 100).toFixed(3)}.</p>
    <p className="muted">Risk flags are reasons to review. They do not prove bots or fake followers.</p>
  </section></>
}
