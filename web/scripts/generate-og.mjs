// Run pnpm generate:og with Node 22.18+, rsvg-convert (librsvg) and Inter installed.
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { rankedRows, pct } from '../src/data.ts'
import { stackColor } from '../src/series.ts'

const asset = (name) => new URL('../public/' + name, import.meta.url)
const data = JSON.parse(readFileSync(asset('data/results.json'), 'utf8'))
const rows = rankedRows(data)
const leaders = rows.slice(0, 2)
const context = [
  data.meta.isExampleData && 'Preview data',
  rows.length > 2 && `Top 2 of ${rows.length} agents`,
  `${data.meta.totalRuns} runs`,
]
  .filter(Boolean)
  .join(' · ')

const ink = '#131d33'
const blue = '#2056d8'
const muted = '#53617a'
const escape = (s) =>
  s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const text = (x, y, value, size, weight = 700, fill = ink, anchor = 'start') =>
  `<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}"
    text-anchor="${anchor}" letter-spacing="${-size * (size >= 60 ? 0.039 : 0.025)}">${escape(value)}</text>`
const rule = (y) => `<path d="M56 ${y}H1144" stroke="#dce3ee" stroke-width="2"/>`
const bar = (x, y, rate, color) => `
  ${text(x, y, pct(rate), 42)}
  <rect x="${x}" y="${y + 15}" width="164" height="12" rx="4" fill="#e8edf6"/>
  ${rate ? `<rect x="${x}" y="${y + 15}" width="${164 * rate}" height="12" rx="4" fill="${color}"/>` : ''}`

function row({ id, label, stats: s }, index) {
  const y = leaders.length === 1 ? 486 : 428 + index * 118
  const color = stackColor(id)
  const name = label.length > 18 ? label.slice(0, 17) + '…' : label
  const price = s.costPerVerifiedFixUsd
  const cost = price === null ? 'N/A' : '$' + price.toFixed(price < 0.001 ? 6 : 4)
  const time = s.avgDurationSec === null ? 'N/A' : Number(s.avgDurationSec.toFixed(2)) + 's'
  return `
    <circle cx="68" cy="${y - 7}" r="11" fill="${color}"/>
    ${text(96, y + 5, name, Math.min(34, 385 / name.length))}
    ${bar(358, y, s.cleanAPassRate, color)}
    ${bar(576, y, s.stressedPassRate, color)}
    ${text(958, y + 4, cost, Math.min(40, 298 / cost.length), 700, ink, 'end')}
    ${text(1144, y + 4, time, Math.min(40, 230 / time.length), 700, ink, 'end')}`
}

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" font-family="Inter, sans-serif">
  <rect width="1200" height="630" fill="white"/>
  <g transform="translate(56 38) scale(1.3)">
    <path d="M1 15h7v15H1z" fill="#80a5ff"/>
    <path d="M12 8h7v22h-7z" fill="#4579ff"/>
    <path d="M23 1h7v29h-7z" fill="#194fea"/>
  </g>
  <text x="109" y="72" font-size="35" font-weight="700" letter-spacing="-1.3" fill="${ink}">harnessindex<tspan fill="${blue}" font-weight="600">.dev</tspan></text>
  ${text(1144, 70, context, 26, 500, muted, 'end')}
  ${text(53, 166, 'Which coding agent actually', 76)}
  ${text(53, 247, 'fixes broken repos?', 76, 700, blue)}
  <rect y="292" width="1200" height="64" fill="#f5f7fb"/>
  ${text(56, 334, 'Agent', 26, 600, muted)}
  ${text(358, 334, 'Clean repo', 26, 600, muted)}
  ${text(576, 334, 'Messy repo', 26, 600, muted)}
  ${text(958, 334, 'Cost per fix', 26, 600, muted, 'end')}
  ${text(1144, 334, 'Avg. time', 26, 600, muted, 'end')}
  ${leaders.map(row).join('')}
  ${leaders.length > 1 ? rule(478) : ''}
</svg>`

const png = execFileSync('rsvg-convert', ['--format=png'], { input: svg })
writeFileSync(asset('og.png'), png)
