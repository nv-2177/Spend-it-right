import React from 'react'
import { num } from '../api.js'

export default function Evidence({ info }) {
  const metrics = info?.metrics, source = info?.source
  if (!metrics) return <section className="card"><p>No evaluation yet. Run <code>python -m sir.evaluate</code>.</p></section>
  const a = metrics.accuracy, t = metrics.trends, p = metrics.portfolio
  const signed = x => (x >= 0 ? '+' : '') + Math.round(x * 100) + '%'
  return <><div className="pagehead"><h1>Data and accuracy</h1></div><section className="card scroll">
    <h2>How far to trust this</h2>
    <p className="muted">All tests use posts from {a.test_from} onwards, which training never saw. Error is the mean absolute error of the logarithm; lower is better.</p>
    <table>
      <thead><tr><th>Predicting</th><th>Test posts</th><th>Model error</th><th>Recent average</th><th>Recent median</th><th>Actuals inside the 80% range</th></tr></thead>
      <tbody>{['views', 'likes', 'comments'].map(k => <tr key={k}><td>{k}</td><td>{num(a[k].test_posts)}</td><td><b>{a[k].mae_model.toFixed(3)}</b></td>
        <td>{a[k].mae_recent_mean.toFixed(3)}</td><td>{a[k].mae_recent_median.toFixed(3)}</td><td>{Math.round(a[k].coverage_80 * 100)}%</td></tr>)}</tbody>
    </table>
    <p>LLM baseline: {metrics.llm_baseline.status === 'run' ? `error ${metrics.llm_baseline.mae_llm.toFixed(3)} against ${metrics.llm_baseline.mae_model.toFixed(3)} for the model` : metrics.llm_baseline.status}.</p>
    <h3>Actual results per rupee, against simple strategies ({p.runs} campaigns)</h3>
    <table>
      <thead><tr><th>Compared with</th><th>Views: median difference</th><th>Views: we did better in</th><th>Engagement: median difference</th><th>Engagement: we did better in</th></tr></thead>
      <tbody>{Object.keys(p.views).map(k => <tr key={k}><td>{k.replace('_', ' ')}</td><td>{signed(p.views[k].median_lift)}</td><td>{Math.round(p.views[k].win_rate * 100)}%</td>
        <td>{signed(p.engagement[k].median_lift)}</td><td>{Math.round(p.engagement[k].win_rate * 100)}%</td></tr>)}</tbody>
    </table>
    <h3>Trend forecast backtest</h3>
    <p>Error over {t.horizon_weeks} held-out weeks on {t.tags} tags: ARIMA {(t.mae.arima * 100).toFixed(3)} points, last week repeated {(t.mae.last_week * 100).toFixed(3)}, 8-week average {(t.mae.mean_8_weeks * 100).toFixed(3)}.</p>
    <h3>Limits</h3>
    <ul>
      <li>{source.name}. English-language YouTube up to {source.window?.[1]}, not current and not specific to India.</li>
      <li>Views and likes were recorded when the data was collected (late 2019), after publication, so older videos had longer to gather them.</li>
      <li>Creator prices are simulated. Audience age and location are unknown. Comment text is not available.</li>
      <li>No labelled fraud cases exist in this data, so risk flags cannot be checked for accuracy.</li>
      <li>Risk flags are reasons to review. They do not prove bots or fake followers.</li>
    </ul>
  </section></>
}
