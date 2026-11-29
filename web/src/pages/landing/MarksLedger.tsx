import { useId, useState, type CSSProperties, type ReactNode } from 'react'

// The landing page's one live thing: type a student's marks and read the final marks the way the app
// works them out (README, "How attainment is calculated", rule 5): the best two of three CIEs → 30,
// EL → 20, SEE → 50. Each CIE is out of 60 (quiz 10 + test 50); ties go to the earlier CIE.

const FIELDS = [
  { key: 'c1', label: 'CIE 1', max: 60 },
  { key: 'c2', label: 'CIE 2', max: 60 },
  { key: 'c3', label: 'CIE 3', max: 60 },
  { key: 'el', label: 'EL', max: 20 },
  { key: 'see', label: 'SEE', max: 100 },
] as const
type Key = (typeof FIELDS)[number]['key']

const START: Record<Key, string> = { c1: '42', c2: '31', c3: '47', el: '16', see: '73' }

function value(raw: string, max: number) {
  const n = Number(raw.replace(',', '.'))
  if (!raw.trim() || !Number.isFinite(n) || n < 0) return 0
  return Math.min(n, max)
}

function Figure({ v, total, children }: { v: number; total?: boolean; children: ReactNode }) {
  const [w, d] = v.toFixed(2).split('.')
  return (
    <div className={`lp-fig${total ? ' lp-fig--total' : ''}`}>
      <dt>{children}</dt>
      <dd className="w"><span className="vh">{v.toFixed(2)}</span><span aria-hidden="true">{w}</span></dd>
      <dd className="d" aria-hidden="true">.{d}</dd>
    </div>
  )
}

export function MarksLedger() {
  const [raw, setRaw] = useState(START)
  const note = useId()
  const v = Object.fromEntries(FIELDS.map((f) => [f.key, value(raw[f.key], f.max)])) as Record<Key, number>

  const cies = [v.c1, v.c2, v.c3].map((m, i) => ({ m, n: i + 1 }))
  const ranked = [...cies].sort((a, b) => b.m - a.m || a.n - b.n)
  const best = ranked.slice(0, 2).sort((a, b) => a.n - b.n)
  const dropped = ranked[2]
  const cie = ((best[0].m + best[1].m) / 120) * 30
  const el = (v.el / 20) * 20
  const see = (v.see / 100) * 50
  const total = Math.round((cie + el + see) * 100) / 100

  return (
    <>
      <div className="lp-ledger__left">
        <h2 id="marks-title" data-reveal><span className="soft">Final marks,</span> worked out</h2>
        <p data-reveal style={{ '--i': 1 } as CSSProperties}>
          Type one student&apos;s marks. The figures on the right follow the same rule the app uses.
        </p>
        <fieldset className="lp-inputs" data-reveal style={{ '--i': 2 } as CSSProperties}>
          <legend className="vh">A student&apos;s marks</legend>
          {FIELDS.map((f) => (
            <label key={f.key}>
              <span><b style={{ color: 'var(--text)', fontWeight: 500 }}>{f.label}</b> of {f.max}</span>
              <input type="number" inputMode="decimal" min={0} max={f.max} step="0.5" value={raw[f.key]} aria-describedby={note}
                     onChange={(e) => setRaw((r) => ({ ...r, [f.key]: e.target.value }))} />
            </label>
          ))}
          <p className="lp-note" id={note}>
            A CIE is the quiz (10) plus the test (50). Absent counts as 0.
          </p>
        </fieldset>
      </div>
      <dl className="lp-figs" aria-live="polite" aria-labelledby="marks-title">
        <Figure v={cie}>From the best two CIEs, out of 30 <span>CIE {best[0].n} and CIE {best[1].n} count; CIE {dropped.n} is dropped</span></Figure>
        <Figure v={el}>Experiential learning, out of 20</Figure>
        <Figure v={see}>Semester end exam, out of 50</Figure>
        <Figure v={total} total>Final marks, out of 100</Figure>
      </dl>
    </>
  )
}
