import React from 'react'
import { Bar, BarChart, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { short } from './api.js'
import { Icon } from './ui.jsx'

const axis = { stroke: 'var(--muted)', fontSize: 12, tickLine: false }
const tip = { contentStyle: { background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 8, color: 'var(--text)' }, itemStyle: { color: 'var(--text)' } }
const pct = v => (v * 100).toFixed(1) + '%'

const ICON = { rising: 'up', declining: 'down', stable: 'flat', saturated: 'flat' }

export function TrendCard({ t }) {
  const h = t.history.length
  const data = [...t.history.map((v, i) => ({ week: i - h + 1, past: v, next: i === h - 1 ? v : null })),
    ...t.forecast.map((v, i) => ({ week: i + 1, next: v }))]
  return <div className="trend">
    <b>#{t.tag}</b> <span className={'tag ' + t.label}><Icon name={ICON[t.label]} />{t.label}</span>
    <small>{pct(t.share_now)} of creators now, {pct(t.share_next)} expected · {t.confidence} confidence</small>
    <ResponsiveContainer width="100%" height={90}>
      <LineChart data={data} margin={{ top: 6, right: 4, left: 4, bottom: 0 }}>
        <XAxis dataKey="week" hide /><YAxis hide domain={[0, 'auto']} />
        <Tooltip {...tip} formatter={(v, n) => [pct(v), n === 'past' ? 'observed' : 'forecast']} labelFormatter={w => w > 0 ? `${w} weeks ahead` : `${-w} weeks ago`} />
        <Line dataKey="past" stroke="var(--primary)" strokeWidth={2} dot={false} isAnimationActive={false} />
        <Line dataKey="next" stroke="var(--accent)" strokeWidth={2} strokeDasharray="5 3" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  </div>
}

export function History({ history, predicted }) {
  const data = [...history.map(h => ({ name: h.date, views: h.views })), { name: 'Next (expected)', views: predicted[1], next: true }]
  return <ResponsiveContainer width="100%" height={160}>
    <BarChart data={data}>
      <XAxis dataKey="name" hide />
      <YAxis {...axis} tickFormatter={short} width={48} axisLine={false} />
      <Tooltip {...tip} formatter={v => [short(v), 'Views']} cursor={{ fill: 'var(--line)', opacity: 0.4 }} />
      <Bar dataKey="views" radius={[4, 4, 0, 0]} isAnimationActive={false}>
        {data.map((d, i) => <Cell key={i} fill={d.next ? 'var(--accent)' : 'var(--primary)'} />)}
      </Bar>
    </BarChart>
  </ResponsiveContainer>
}

export function Followers({ data }) {
  return <ResponsiveContainer width="100%" height={160}>
    <LineChart data={data}>
      <XAxis dataKey="week" {...axis} minTickGap={60} />
      <YAxis {...axis} tickFormatter={short} width={48} axisLine={false} domain={['auto', 'auto']} />
      <Tooltip {...tip} formatter={v => [short(v), 'Followers']} />
      <Line dataKey="followers" stroke="var(--primary)" strokeWidth={2} dot={false} isAnimationActive={false} />
    </LineChart>
  </ResponsiveContainer>
}
