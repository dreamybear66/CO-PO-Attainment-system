import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Icon } from './Icon'

/** A modal dialog (native <dialog>: focus stays inside, Escape closes, the page behind is inert).
 *  Mount it to open it, unmount it to close it; focus returns to whatever had it before.
 *  `variant="drawer"` slides in from the right as a side panel. */
export function Dialog({ title, sub, children, footer, onClose, variant, busy }: {
  title: ReactNode; sub?: ReactNode; children: ReactNode; footer?: ReactNode
  onClose: () => void; variant?: 'wide' | 'drawer'; busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  const close = useRef(onClose)
  close.current = onClose
  const busyRef = useRef(busy)
  busyRef.current = busy

  useEffect(() => {
    const d = ref.current
    const before = document.activeElement as HTMLElement | null
    if (d && !d.open) d.showModal()
    return () => { before?.focus?.() }
  }, [])

  return (
    <dialog ref={ref} className={`dialog ${variant ?? ''}`} aria-labelledby={`${id}-t`}
            onCancel={(e) => { e.preventDefault(); if (!busyRef.current) close.current() }}
            onMouseDown={(e) => { if (e.target === ref.current && !busyRef.current) close.current() }}>
      <div className="dialog-inner">
        <div className="dialog-head">
          <h2 id={`${id}-t`}>{title}{sub && <span className="sub">{sub}</span>}</h2>
          <button className="btn ghost icon" aria-label="Close" onClick={onClose} disabled={busy}><Icon name="x" /></button>
        </div>
        <div className="dialog-body">{children}</div>
        {footer && <div className="dialog-foot">{footer}</div>}
      </div>
    </dialog>
  )
}
