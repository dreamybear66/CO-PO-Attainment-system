import type { ReactNode } from 'react'
import { Icon, type IconName } from './Icon'

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="error-box" role="alert">
      <span>{message}</span>
      {onRetry && <button className="btn small" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}

/** Loading: the final layout's rows as flat grey bars at their real size. */
export function SkeletonRows({ rows = 4, height = 20 }: { rows?: number; height?: number }) {
  return (
    <div className="rows" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div className="row" key={i}><div className="skeleton" style={{ height, width: `${Math.max(30, 80 - i * 9)}%` }} /></div>
      ))}
    </div>
  )
}

export function Pill({ kind = 'neutral', children, title }: { kind?: 'pos' | 'neg' | 'warn' | 'accent' | 'neutral'; children: ReactNode; title?: string }) {
  return <span className={`pill ${kind === 'neutral' ? '' : kind}`} title={title}>{children}</span>
}

/** A strip across the top of a step: locked, needs recompute, read-only. */
export function Banner({ icon, kind, title, children, action }: {
  icon: IconName; kind?: 'warn' | 'ok'; title: ReactNode; children?: ReactNode; action?: ReactNode
}) {
  return (
    <div className={`banner ${kind ?? ''}`} role="status">
      <Icon name={icon} />
      <div className="grow"><b>{title}</b>{children && <span className="sub">{children}</span>}</div>
      {action}
    </div>
  )
}
