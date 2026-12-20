import { useLayoutEffect, useRef, useState, useEffect, type ReactNode } from 'react'
import type { Rows } from './data'
import { downloadChart } from './export'
import { colors, Icon } from './ui'

export type Graph = { w: number; rows: Rows }

// Reserve space for neighboring figures. Each mark keeps the full name in its tooltip.
export function shortLabel(label: string, width: number) {
  const letters = Array.from(label)
  let used = 0
  for (const [i, char] of letters.entries()) {
    used += /[ilI .-]/.test(char) ? 5 : /[MW@]|[^ -~]/.test(char) ? 15 : 9
    if (used > width) return letters.slice(0, Math.max(0, i - 2)).join('') + '…'
  }
  return label
}

type ChartProps = {
  id: string
  title: string
  subtitle: string
  preview: boolean
  children: (width: number) => ReactNode
  icon?: 'logs' | 'watch' | 'tree'
}

export function Chart({ id, title, subtitle, preview, children, icon }: ChartProps) {
  const area = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(520)
  const [status, setStatus] = useState('')
  const [link, setLink] = useState('')
  useLayoutEffect(() => {
    const target = area.current!
    if (target.clientWidth) setWidth(target.clientWidth)
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width) setWidth(Math.floor(entry.contentRect.width))
    })
    observer.observe(target)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    if (!status || status === 'Preparing image…') return
    const handle = setTimeout(() => setStatus(''), 2400)
    return () => clearTimeout(handle)
  }, [status])
  async function copy() {
    const url = new URL(location.href)
    url.hash = id
    try {
      await navigator.clipboard.writeText(url.href)
      setStatus('Link copied')
    } catch {
      setLink(url.href)
    }
  }
  async function download() {
    const svg = area.current?.querySelector('svg')
    if (!svg) return
    setStatus('Preparing image…')
    try {
      await downloadChart(svg, { id, title, subtitle, preview })
      setStatus('PNG ready')
    } catch {
      setStatus('Couldn’t save image. Try copying the link.')
    }
  }
  return (
    <article
      id={id}
      className={'panel chart' + (icon ? ' scenario' : '')}
      aria-labelledby={id + '-title'}
    >
      <div className="chart-heading">
        {icon && <Icon name={icon} size={20} />}
        <h2 id={id + '-title'}>{title}</h2>
        <div className="chart-actions">
          <button
            className="icon-button"
            disabled={status === 'Preparing image…'}
            onClick={copy}
            data-tip="Copy chart link"
            aria-label={'Copy link to ' + title}
          >
            <Icon name={status === 'Link copied' ? 'check' : 'link'} />
          </button>
          <button
            className="icon-button"
            disabled={status === 'Preparing image…'}
            onClick={download}
            data-tip="Download PNG"
            aria-label={'Download ' + title + ' as PNG'}
          >
            <Icon name="download" />
          </button>
          <span className="feedback" role="status">
            {status}
          </span>
        </div>
      </div>
      <p>{subtitle}</p>
      {link && (
        <input
          readOnly
          className="copy-link"
          aria-label="Select and copy chart link"
          value={link}
          autoFocus
          onFocus={(e) => e.target.select()}
          onBlur={() => setLink('')}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setLink('')
          }}
        />
      )}
      <div className="plot" ref={area}>
        {children(width)}
      </div>
    </article>
  )
}

export function Plot({
  w,
  h,
  label,
  children,
}: {
  w: number
  h: number
  label: string
  children: ReactNode
}) {
  return (
    <svg
      viewBox={'0 0 ' + w + ' ' + h}
      width="100%"
      height={h}
      role="group"
      aria-label={label}
      fill={colors.ink}
      fontSize={13}
      fontWeight={500}
      fontFamily="Inter Variable, system-ui, sans-serif"
    >
      {children}
    </svg>
  )
}

export function Mark({
  tip,
  children,
  onClick,
}: {
  tip: string
  children: ReactNode
  onClick?: () => void
}) {
  return (
    <g
      className="mark"
      data-tip={tip}
      aria-label={tip}
      tabIndex={0}
      role={onClick ? 'button' : 'img'}
      onClick={onClick}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onClick()
              }
            }
          : undefined
      }
    >
      {children}
    </g>
  )
}
