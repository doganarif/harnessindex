import { pct } from './data'
import { Mark, Plot, shortLabel, type Graph } from './plot'
import { stackColor } from './series'
import { colors as c, count, speed, usd } from './ui'

type Position = { x: number; y: number }

// Try the true location first for numbered markers. Otherwise use the nearest
// free label slot, leaving every data point at its measured coordinates.
function placeLabels(
  points: Position[],
  slots: Position[],
  width: number,
  height: number,
  numbered: boolean,
) {
  const placed: Position[] = []
  const overlaps = (a: Position, b: Position, w: number, h: number) =>
    Math.abs(a.x - b.x) < w && Math.abs(a.y - b.y) < h
  for (const point of points) {
    const free = (slot: Position) =>
      !placed.some((label) => overlaps(slot, label, width, height)) &&
      !points.some((other) => {
        if (slot === point && other === point) return false
        return overlaps(slot, other, width / 2 + 5, height / 2 + 5)
      })
    if (numbered && free(point)) {
      placed.push(point)
      continue
    }
    let best: Position | undefined
    let nearest = Infinity
    for (const slot of slots) {
      const distance = (slot.x - point.x) ** 2 + (slot.y - point.y) ** 2
      if (distance < nearest && free(slot)) {
        nearest = distance
        best = slot
      }
    }
    if (!best) return null
    placed.push(best)
  }
  return placed
}

function tickLabel(price: number) {
  if (!price) return '$0'
  if (price >= 1000) return '$' + Number((price / 1000).toPrecision(3)) + 'k'
  return price < 0.00001 ? '$' + price.toExponential(1) : usd(price, price < 0.1 ? 6 : 3)
}

export function CostPlot({ w, rows }: Graph) {
  const valid = rows.flatMap(({ id, label, stats }, index) => {
    const { costPerVerifiedFixUsd: price, stressedPassRate: pass } = stats
    if (price === null || pass === null) return []
    return [{ id, label, price, pass, index, stats }]
  })
  const max = Math.max(...valid.map((row) => row.price), 0.00001)
  const unit = 10 ** Math.floor(Math.log10(max / 4))
  const tick =
    ([1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((n) => n * unit * 4 >= max) ?? 10) * unit
  const left = 47
  const right = w - (max < 0.01 || max > 100 ? 37 : 27)
  const top = 38
  const columns = Math.max(1, Math.floor((right - left) / 30))
  const plotHeight = Math.max(
    186,
    Math.min(290, rows.length * 31),
    Math.ceil((valid.length * 3) / columns) * 30,
  )
  const bottom = top + plotHeight
  const points = valid.map((row) => ({
    ...row,
    x: left + ((right - left) * row.price) / (4 * tick),
    y: bottom - plotHeight * row.pass,
  }))
  const slots = (width: number, height: number) => {
    const cells = []
    for (let y = top + height / 2; y <= bottom - height / 2; y += 6)
      for (let x = left + width / 2; x <= right - width / 2; x += 6) cells.push({ x, y })
    return cells
  }
  const crowded =
    points.length > 3 ||
    points.some((p, i) =>
      points.slice(0, i).some((other) => Math.hypot(p.x - other.x, p.y - other.y) < 18),
    )
  const direct =
    !crowded && w >= 420 && valid.length === rows.length
      ? placeLabels(points, slots(150, 48), 150, 48, false)
      : null
  const positions = direct ?? placeLabels(points, slots(24, 24), 24, 24, true)
  const keyTop = points.length ? bottom + 83 : 53
  const h = direct ? bottom + 60 : keyTop + rows.length * 29 + 10
  const sparseTicks = right - left < 255 || (w < 475 && (max >= 100 || max < 0.05))

  return (
    <Plot w={w} h={h} label="Messy repo pass rate against cost per verified fix">
      {points.length ? (
        <>
          <text y="14" fill={c.muted} fontSize="12">
            Messy repo pass rate
          </text>
          {[0, 1, 2, 3, 4].map((t) => {
            const tx = left + ((right - left) * t) / 4
            const ty = bottom - (plotHeight * t) / 4
            return (
              <g key={t} fill={c.muted} fontSize="12">
                <path
                  d={`M${left} ${ty}H${right}`}
                  stroke={c.grid}
                  strokeDasharray={t ? '3 4' : undefined}
                />
                <text x={left - 10} y={ty + 4} textAnchor="end">
                  {t * 25}%
                </text>
                {(!sparseTicks || t % 2 === 0) && (
                  <>
                    <path
                      d={`M${tx} ${top}V${bottom}`}
                      stroke={c.grid}
                      strokeDasharray={t ? '3 4' : undefined}
                    />
                    <text x={tx} y={bottom + 25} textAnchor="middle">
                      {tickLabel(t * tick)}
                    </text>
                  </>
                )}
              </g>
            )
          })}
          <text
            x={(left + right) / 2}
            y={bottom + 51}
            fontSize="12"
            textAnchor="middle"
            fill={c.muted}
          >
            Cost per verified fix
          </text>
          {points.map((point, i) => {
            const at = positions?.[i]
            if (!at || point === at) return null
            return (
              <line
                key={point.id}
                x1={point.x}
                y1={point.y}
                x2={at.x}
                y2={at.y}
                stroke={stackColor(point.id)}
                strokeWidth="1.5"
              />
            )
          })}
          {points.map((point, i) => {
            const { id, label, price, pass, stats, index, x, y } = point
            const color = stackColor(id)
            const at = positions?.[i]
            const tokens =
              stats.tokensPerVerifiedFix === null
                ? 'Tokens unavailable'
                : count(stats.tokensPerVerifiedFix) + ' tokens per fix'
            return (
              <Mark
                key={id}
                tip={`${label} · ${pct(pass)} passed\n${usd(price)} per verified fix\n${tokens} · ${speed(stats.avgDurationSec)} per run`}
              >
                <circle
                  cx={x}
                  cy={y}
                  r={direct ? 7 : 4}
                  fill={color}
                  stroke="white"
                  strokeWidth="1.5"
                />
                {at && (
                  <g transform={`translate(${at.x} ${at.y})`} textAnchor="middle">
                    {direct ? (
                      <>
                        <rect x="-73" y="-21" width="146" height="42" fill="white" />
                        <text y="-4" fontWeight="680">
                          {shortLabel(label, 140)}
                        </text>
                        <text y="14" fontWeight="610" fill={color}>
                          {usd(price)} · {pct(pass)}
                        </text>
                      </>
                    ) : (
                      <>
                        <circle r="11" fill={color} stroke="white" strokeWidth="1.5" />
                        <text y="4" fill="white" fontWeight="670" fontSize="11">
                          {index + 1}
                        </text>
                      </>
                    )}
                  </g>
                )}
              </Mark>
            )
          })}
        </>
      ) : (
        <text y="16" fill={c.muted}>
          No agents have both measurements.
        </text>
      )}
      {!direct && (
        <g transform={`translate(0 ${keyTop})`}>
          <g fontSize="12" fill={c.muted}>
            <text>Agent</text>
            <text x={w - 67} textAnchor="end">
              Cost / fix
            </text>
            <text x={w} textAnchor="end">
              Pass rate
            </text>
          </g>
          {rows.map(({ id, label, stats }, i) => {
            const cost = usd(stats.costPerVerifiedFixUsd)
            const pass = pct(stats.stressedPassRate)
            const plotted =
              stats.costPerVerifiedFixUsd !== null && stats.stressedPassRate !== null
            return (
              <Mark
                key={id}
                tip={`${label} · ${cost} per fix · ${pass} passed${plotted ? '' : '\nNot plotted due to missing data'}`}
              >
                <g transform={`translate(0 ${(i + 1) * 29})`}>
                  <rect y="-19" width={w} height="28" fill="transparent" />
                  <circle cx="11" cy="-5" r="10" fill={plotted ? stackColor(id) : c.track} />
                  <text
                    x="11"
                    y="-1"
                    fontWeight="650"
                    fontSize="11"
                    fill={plotted ? 'white' : c.muted}
                    textAnchor="middle"
                  >
                    {i + 1}
                  </text>
                  <text x="29" fontSize={w < 320 ? 12 : 13} fontWeight="580">
                    {shortLabel(label, w - (cost.length > 7 ? 167 : 143))}
                  </text>
                  <text x={w - 67} textAnchor="end">
                    {cost}
                  </text>
                  <text x={w} textAnchor="end">
                    {pass}
                  </text>
                </g>
              </Mark>
            )
          })}
        </g>
      )}
    </Plot>
  )
}
