import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { stackColor } from './series'
import type { Rate, Stack } from './schema'

export const colors = {
  ink: '#152039',
  muted: '#586782',
  grid: '#dce3ee',
  track: '#eef2f8',
  red: '#d7374a',
}

export function usd(amount: Rate, precision = 4) {
  if (amount === null) return 'N/A'
  const digits = amount > 0 && amount < 0.001 ? 6 : precision
  return amount.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: digits,
  })
}
export const count = (value: Rate) =>
  value === null ? 'N/A' : Math.round(value).toLocaleString('en-US')
export const speed = (value: Rate) =>
  value === null
    ? 'N/A'
    : value > 0 && value < 0.01
      ? '<0.01s'
      : Number(value.toFixed(2)) + 's'

export function Brand() {
  return (
    <a className="brand" href="#overview" aria-label="harnessindex.dev home">
      <svg aria-hidden="true" width="31" height="31" viewBox="0 0 32 32" fill="currentColor">
        <path d="M1 15h7v15H1z" fill="#80a5ff" />
        <path d="M12 8h7v22h-7z" fill="#4579ff" />
        <path d="M23 1h7v29h-7z" fill="#194fea" />
      </svg>
      harnessindex<span>.dev</span>
    </a>
  )
}

// The CLI marks identify each series even when its color is hard to distinguish.
export function AgentMark({ stack, size = 34 }: { stack: Stack; size?: number }) {
  if (stack === 'claude')
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 32 32"
        fill={stackColor(stack)}
        aria-hidden="true"
      >
        <path d="M14.4 1.1 16.9.6l.3 10.1 5.3-8.5 2.2 1.2-4.3 9.1L29 7.3l1.5 2.4-8.2 5.4 9.2.7-.2 2.7-9.9-.3 8.3 5.7-1.6 2.4-8.5-5.8 3.8 9.5-2.6.9-4.4-9.5-1.7 10.1-3-.6 2-10.1-7.9 7-1.9-2.1 7.2-7.2-9.7 3.1-.9-2.8 10.2-3-9.5-3.3.8-2.7 10.4 3.1L6.1 5l2.2-1.7 6.7 8.2z" />
      </svg>
    )
  if (stack !== 'codex') {
    const initials = Array.from(stack).slice(0, 2).join('').toUpperCase()
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill={stackColor(stack)} />
        <text
          x="16"
          y="22"
          textAnchor="middle"
          fill="white"
          fontWeight="700"
          fontSize={initials.length > 1 ? 14 : 18}
        >
          {initials}
        </text>
      </svg>
    )
  }
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      stroke={stackColor(stack)}
      strokeWidth="2.25"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {Array.from({ length: 6 }, (_, i) => (
        <path
          key={i}
          transform={'rotate(' + i * 60 + ' 18 18)'}
          d="M12.5 21.18V10.9l8.75-5.05a8.6 8.6 0 0 1 12.59 10.06"
        />
      ))}
    </svg>
  )
}

const paths = {
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  up: 'M12 20V4m-7 7 7-7 7 7',
  link: 'M10 13.8a5 5 0 0 0 7.6.5l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7M14 10.2a5 5 0 0 0-7.6-.5l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  menu: 'M3 6h18M3 12h18M3 18h18',
  close: 'm6 6 12 12M6 18 18 6',
  check: 'm4 12 5 5L20 6',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.4',
  logs: 'M3 4h18v16H3zM6 8l3 3-3 3m6 0h5',
  watch: 'M12 6v6l4 2M21.5 12a9.5 9.5 0 1 1-3.2-7.1M20 2v5h-5',
  tree: 'M6 3v11m3 3a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 17q9 0 9-8',
}
export function Icon({ name, size = 17 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  )
}

type Tip = { x: number; y: number; above: boolean; text: string }

// One viewport-level tooltip keeps plot labels readable at either screen edge.
export function TooltipLayer() {
  const [tip, setTip] = useState<Tip>()
  useEffect(() => {
    function show(event: Event) {
      const target =
        event.target instanceof Element ? event.target.closest('[data-tip]') : null
      const text = target?.getAttribute('data-tip')
      if (!target || !text) return setTip(undefined)
      const box = target.getBoundingClientRect()
      const x = event instanceof PointerEvent ? event.clientX : box.left + box.width / 2
      setTip({
        x: Math.max(130, Math.min(innerWidth - 130, x)),
        above: box.top > 130,
        y: box.top > 130 ? box.top - 9 : box.bottom + 9,
        text,
      })
    }
    function hide() {
      setTip(undefined)
    }
    function clearButtonTip(event: MouseEvent) {
      if (event.target instanceof Element && event.target.closest('button,[role=button]'))
        hide()
    }
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape') hide()
    }
    document.addEventListener('pointerover', show)
    document.addEventListener('pointerdown', show)
    document.addEventListener('click', clearButtonTip)
    document.addEventListener('pointerleave', hide)
    document.addEventListener('focusin', show)
    document.addEventListener('focusout', hide)
    document.addEventListener('keydown', escape)
    window.addEventListener('scroll', hide, true)
    return () => {
      document.removeEventListener('pointerover', show)
      document.removeEventListener('pointerdown', show)
      document.removeEventListener('click', clearButtonTip)
      document.removeEventListener('pointerleave', hide)
      document.removeEventListener('focusin', show)
      document.removeEventListener('focusout', hide)
      document.removeEventListener('keydown', escape)
      window.removeEventListener('scroll', hide, true)
    }
  }, [])
  return (
    tip &&
    createPortal(
      <div
        className="tooltip"
        role="tooltip"
        style={{
          left: tip.x,
          top: tip.y,
          transform: tip.above ? 'translate(-50%, -100%)' : 'translateX(-50%)',
        }}
      >
        {tip.text}
      </div>,
      document.body,
    )
  )
}

export function Explanation({ children, text }: { children: ReactNode; text: string }) {
  return (
    <span className="explainer" tabIndex={0} data-tip={text} aria-description={text}>
      {children}
      <Icon name="info" size={14} />
    </span>
  )
}
