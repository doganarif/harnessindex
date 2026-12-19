type ChartInfo = {
  id: string
  title: string
  subtitle: string
  preview: boolean
}

const ink = '#131d33'
const muted = '#53617a'
const family = '"Inter Variable", system-ui, sans-serif'

export async function downloadChart(
  svg: SVGSVGElement,
  { id, title, subtitle, preview }: ChartInfo,
): Promise<void> {
  const { width, height } = svg.viewBox.baseVal
  if (!width || !height) throw Error('Chart is not ready.')
  const pad = Math.round(Math.min(40, Math.max(16, width * 0.05)))
  const size = width + 2 * pad
  const scale = Math.max(2, 1200 / size)
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!ctx) throw Error('Image export is unavailable.')

  // Give the SVG intrinsic pixel dimensions so the plot rasterizes at export resolution.
  const plot = svg.cloneNode(true) as SVGSVGElement
  plot.setAttribute('width', String(width * scale))
  plot.setAttribute('height', String(height * scale))
  plot.style.fontFamily = family
  plot.style.fontVariantNumeric = 'tabular-nums'
  const image = new Image()
  image.src =
    'data:image/svg+xml;charset=utf-8,' +
    encodeURIComponent(new XMLSerializer().serializeToString(plot))
  await Promise.all([image.decode(), document.fonts.ready])

  const compact = width < 440
  const heading = `700 ${compact ? 17 : 23}px ${family}`
  const body = `400 ${compact ? 12 : 14}px ${family}`
  const lines: { text: string; font: string; color: string; y: number }[] = []
  let y = pad
  const wrap = (text: string, font: string, color: string, lineHeight: number) => {
    ctx.font = font
    let line = ''
    for (const word of text.split(/\s+/)) {
      const next = line ? line + ' ' + word : word
      if (line && ctx.measureText(next).width > width) {
        lines.push({ text: line, font, color, y })
        y += lineHeight
        line = word
      } else line = next
    }
    if (line) {
      lines.push({ text: line, font, color, y })
      y += lineHeight
    }
  }
  wrap(title, heading, ink, compact ? 22 : 29)
  y += 6
  wrap(subtitle, body, muted, compact ? 17 : 20)
  const chartTop = y + pad
  const divider = chartTop + height + pad / 2
  canvas.width = Math.ceil(size * scale)
  canvas.height = Math.ceil((divider + pad * 2 + 16) * scale)
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.scale(scale, scale)
  ctx.textBaseline = 'top'
  for (const line of lines) {
    ctx.font = line.font
    ctx.fillStyle = line.color
    ctx.fillText(line.text, pad, line.y, width)
  }
  ctx.drawImage(image, pad, chartTop, width, height)
  ctx.fillStyle = '#e1e6ef'
  ctx.fillRect(pad, divider, width, 1)
  ctx.font = `700 ${compact ? 13 : 16}px ${family}`
  ctx.fillStyle = ink
  ctx.fillText('harnessindex', pad, divider + pad)
  ctx.fillStyle = '#245cf2'
  ctx.fillText('.dev', pad + ctx.measureText('harnessindex').width, divider + pad)
  if (preview) {
    ctx.textAlign = 'right'
    ctx.font = body
    ctx.fillStyle = muted
    ctx.fillText('Preview Data', pad + width, divider + pad + 1)
  }

  const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve))
  if (!png) throw Error('Could not create the PNG.')
  const link = document.createElement('a')
  link.download = `harnessindex-${id}.png`
  link.href = URL.createObjectURL(png)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
}
