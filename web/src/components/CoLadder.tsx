import { useRef } from 'react'
import { level, mark, num, pct } from '../format'
import type { ResultCo } from '../types'
import { gsap, reducedMotion, useGSAP } from './gsap'
import { Pill } from './States'

/** One row per CO: its statement, the share of the class that reached it as a bar (with a tick
 *  where the target level starts), and its level against the target, marked met or below. */
export function CoLadder({ cos, needPct }: { cos: ResultCo[]; needPct?: number | null }) {
  const ref = useRef<HTMLDivElement>(null)
  useGSAP(() => {
    if (reducedMotion()) return
    const q = gsap.utils.selector(ref)
    gsap.timeline()
      .from(q('.fill'), { scaleX: 0, transformOrigin: 'left center', stagger: 0.06, duration: 0.9, ease: 'expo.out', clearProps: 'transform' })
      .from(q('.level'), { opacity: 0, x: 6, stagger: 0.06, duration: 0.35 }, 0.3)
  }, { scope: ref, dependencies: [cos] })
  return (
    <div ref={ref}>
      <div className="ladder-head" aria-hidden="true"><span>CO</span><span className="stmt-h">Statement</span><span><span className="hide-phone">% of class at target</span><span className="show-phone">% at target</span></span><span>Level / target</span></div>
      <div className="ladder" role="list">
        {cos.map((c) => {
          const p = num(c.pct_attained) ?? 0
          return (
            <div className="ladder-row" role="listitem" key={c.co_id}
                 aria-label={`CO${c.co_number}: ${pct(p)} of the class at target, level ${c.level} against target ${level(c.target)}, ${c.met ? 'met' : 'below target'}`}>
              <span className="co">CO{c.co_number}</span>
              <div style={{ minWidth: 0 }}>
                <div className="stmt">{c.statement}</div>
                <div className="track">
                  <div className={`fill ${c.met ? '' : 'miss'}`} style={{ width: `${Math.min(100, Math.max(0, p))}%` }} />
                  {needPct != null && <span className="mark" style={{ left: `${Math.min(100, needPct)}%` }} title={`${needPct}% of the class needed for the target level`} />}
                </div>
              </div>
              <span className="num pct">{pct(p)}</span>
              <span className="level">
                <span className="num">{c.level}<span className="muted small"> / {mark(c.target)}</span></span>
                <Pill kind={c.met ? 'pos' : 'neg'}>{c.met ? 'Met' : 'Below'}</Pill>
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
