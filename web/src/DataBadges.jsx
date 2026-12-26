import React from 'react'
import { Badge } from './ui.jsx'
import { num } from './api.js'

export default function DataBadges({ info }) {
  if (!info?.source) return null
  const s = info.source
  return <div className="badges">
    {s.synthetic && <Badge label="Made-up data" detail="Nothing here describes real creators." />}
    {!s.synthetic && <Badge tone="sky" label={`${num(info.creators)} creators`} detail={`${s.name}. English-language YouTube, not specific to India. Names are hidden.`} />}
    {s.window && <Badge label="Data ends 2019" detail="Posts end in August 2019. Counts were recorded after publication." />}
    <Badge label="Simulated prices" detail="No real price data exists here. Prices are generated from follower bands." />
    <Badge label="Audience unknown" detail="Audience age and location are not in the data, so they cannot be matched or checked." />
  </div>
}
