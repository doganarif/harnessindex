// Run pnpm generate:og with Node 22.18+, rsvg-convert (librsvg) and Inter installed.
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { rankedRows, pct } from '../src/data.ts'
import { stackColor } from '../src/series.ts'

const asset = (name) => new URL('../public/' + name, import.meta.url)
const data = JSON.parse(readFileSync(asset('data/results.json'), 'utf8'))
const rows = rankedRows(data)
const context = [
  data.meta.isExampleData && 'Preview data',
  `${rows.length} agents`,
  `${data.meta.totalRuns} runs`,
]
  .filter(Boolean)
  .join(' · ')

const tableTop = 182
const rowHeight = (630 - tableTop - 16) / rows.length
const fontSize = Math.min(36, rowHeight * 2 / 3)
const column = { rank: 46, agent: 110, clean: 552, messy: 716, cost: 1004, time: 1164 }
const ink = '#131d33'
const blue = '#2056d8'
const muted = '#53617a'
const escape = (s) =>
  s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const text = (x, y, value, size, weight = 700, fill = ink, anchor = 'start') =>
  `<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${fill}"
    text-anchor="${anchor}" letter-spacing="${-size * 0.025}">${escape(value)}</text>`
const heading = (x, label, anchor = 'end') =>
  text(x, tableTop - 15, label, 30, 600, muted, anchor)

function bar(y, rate, color) {
  if (rate === null) return ''
  const width = 112
  const track = (length, fill) =>
    `<rect x="${column.messy + 20}" y="${y - 7}" width="${length}" height="14" rx="4" fill="${fill}"/>`
  return track(width, '#e1e6ef') + track(width * rate, color)
}

function row({ id, label, stats: s }, index) {
  const top = tableTop + index * rowHeight
  const center = top + rowHeight / 2
  const y = center + fontSize * 0.36
  const color = stackColor(id)
  const price = s.costPerVerifiedFixUsd
  const cost = price === null ? 'N/A' : '$' + price.toFixed(price < 1 ? 3 : 2)
  const time = s.avgDurationSec === null ? 'N/A' : s.avgDurationSec.toFixed(1) + 's'
  return `
    <path d="M36 ${top}H1164" stroke="#dce3ee" stroke-width="2"/>
    ${text(column.rank, y, String(index + 1), fontSize, 600, muted, 'middle')}
    <circle cx="86" cy="${center}" r="10" fill="${color}"/>
    ${text(column.agent, y, label, fontSize)}
    ${text(column.clean, y, pct(s.cleanAPassRate), fontSize, 600, ink, 'end')}
    ${text(column.messy, y, pct(s.stressedPassRate), fontSize, 700, ink, 'end')}
    ${bar(center, s.stressedPassRate, color)}
    ${text(column.cost, y, cost, fontSize, 600, ink, 'end')}
    ${text(column.time, y, time, fontSize, 600, ink, 'end')}`
}

const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" font-family="Inter, sans-serif">
  <rect width="1200" height="630" fill="white"/>
  <g transform="translate(35 18) scale(1.1)">
    <path d="M1 15h7v15H1z" fill="#80a5ff"/>
    <path d="M12 8h7v22h-7z" fill="#4579ff"/>
    <path d="M23 1h7v29h-7z" fill="#194fea"/>
  </g>
  <text x="80" y="47" font-size="34" font-weight="700" letter-spacing="-1.3" fill="${ink}">harnessindex<tspan fill="${blue}" font-weight="600">.dev</tspan></text>
  ${text(column.time, 46, context, 30, 600, muted, 'end')}
  <text x="34" y="109" font-size="62" font-weight="700" letter-spacing="-2.2" fill="${ink}">Which agent wins in <tspan fill="${blue}">messy repos?</tspan></text>
  <rect y="${tableTop - 50}" width="1200" height="50" fill="#f0f4fb"/>
  ${heading(column.rank, '#', 'middle')}
  ${heading(column.agent, 'Agent', 'start')}
  ${heading(column.clean, 'Clean repo')}
  ${heading(column.messy + 12, 'Messy repo', 'middle')}
  ${heading(column.cost, '$/fix')}
  ${heading(column.time, 'Avg. time')}
  ${rows.map(row).join('')}
</svg>`

const png = execFileSync('rsvg-convert', ['--format=png'], { input: svg })
writeFileSync(asset('og.png'), png)
