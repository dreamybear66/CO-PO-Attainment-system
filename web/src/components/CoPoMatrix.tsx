import { useRef } from 'react'
import { level } from '../format'
import type { MapEntry, ResultCo, ResultPo } from '../types'
import { gsap, reducedMotion, useGSAP } from './gsap'

/** CO x PO: mapping strength as a one-hue tint, each CO's level at the end of its row and each
 *  PO's attainment along the bottom. */
export function CoPoMatrix({ cos, pos, map }: { cos: ResultCo[]; pos: ResultPo[]; map: MapEntry[] }) {
  const strength = new Map(map.map((m) => [`${m.co_number}:${m.code}`, m.strength]))
  const ref = useRef<HTMLDivElement>(null)
  useGSAP(() => {
    if (reducedMotion()) return
    const q = gsap.utils.selector(ref)
    gsap.from(q('td.cell'), { opacity: 0, scale: 0.6, duration: 0.4, ease: 'back.out(1.6)', stagger: { each: 0.01, grid: 'auto', from: 'start' }, clearProps: 'transform,opacity' })
  }, { scope: ref, dependencies: [cos, pos, map] })
  return (
    <div ref={ref}>
      <div className="table-wrap">
        <table className="matrix">
          <caption className="visually-hidden">CO-PO mapping strengths with each CO's level and each PO's attainment</caption>
          <thead>
            <tr>
              <th scope="col">CO</th>
              {pos.map((p) => <th scope="col" key={p.po_id} title={p.statement}><span className="id">{p.code}</span></th>)}
              <th scope="col" className="n">CO level</th>
            </tr>
          </thead>
          <tbody>
            {cos.map((c) => (
              <tr key={c.co_id}>
                <th scope="row" style={{ fontWeight: 400, color: 'var(--text)', background: 'transparent' }}><span className="id">CO{c.co_number}</span></th>
                {pos.map((p) => {
                  const s = strength.get(`${c.co_number}:${p.code}`)
                  return <td key={p.po_id} className={s ? `cell s${s}` : 'cell'} aria-label={s ? `strength ${s}` : 'not linked'}>{s ?? ''}</td>
                })}
                <td className={`n num ${c.met ? '' : 'below'}`}>{c.level}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td>PO value</td>
              {pos.map((p) => <td key={p.po_id} className={`num ${p.met ? '' : 'below'}`}>{level(p.attainment)}</td>)}
              <td />
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="small muted" style={{ marginTop: 10 }}>
        <span className="key"><i style={{ background: 'var(--accent-1)' }} />1 low</span>
        <span className="key"><i style={{ background: 'var(--accent-2)' }} />2 medium</span>
        <span className="key"><i style={{ background: 'var(--accent-3)' }} />3 high</span>
        <span>Values in red are below target.</span>
      </p>
    </div>
  )
}
