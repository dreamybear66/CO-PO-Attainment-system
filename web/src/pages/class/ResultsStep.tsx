import { useState } from 'react'
import { api, errorText } from '../../api'
import { CoLadder } from '../../components/CoLadder'
import { CoPoMatrix } from '../../components/CoPoMatrix'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Banner, Empty, ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { level, mark, num, pct, plural, when } from '../../format'
import { useApi } from '../../hooks'
import type { Catalog, LikelyCause, Results, ResultCo, Rules, WhatIf } from '../../types'
import type { StepProps } from './ClassPage'
import { StepHead } from './common'

const PARTS = [
  { key: 'cie1', label: 'CIE 1' }, { key: 'cie2', label: 'CIE 2' }, { key: 'cie3', label: 'CIE 3' },
  { key: 'see', label: 'SEE' }, { key: 'el', label: 'EL' },
] as const

const linkWord = (r: number) => (r >= 0.5 ? 'strong link' : r >= 0.3 ? 'moderate link' : 'weak link')

/** The percentage of the class a level needs, for the target level in the rules (e.g. level 2 → 60%). */
function needFor(rules: Rules): number | null {
  const t = Math.ceil(num(rules.co_target_level) ?? 2)
  return num(t >= 3 ? rules.l3_pct : t === 2 ? rules.l2_pct : rules.l1_pct)
}

export function ResultsStep({ cls, onChanged, notify }: StepProps) {
  const res = useApi<Results>(`/api/offerings/${cls.offering_id}/results`)
  const catalog = useApi<Catalog>('/api/catalog')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const missing: string[] = []
  if (cls.steps.setup !== 'done') missing.push('Finish Setup: course outcomes, CO-PO map and class list')
  PARTS.forEach((p) => {
    const st = cls.steps[p.key]
    if (st !== 'locked') missing.push(`${p.label}: ${st === 'saved' ? 'saved but not locked' : 'not entered yet'}`)
  })
  const ready = missing.length === 0
  const stale = cls.steps.results === 'stale'

  async function compute() {
    setBusy(true); setError(null)
    try {
      res.setData(await api<Results>(`/api/offerings/${cls.offering_id}/compute`, { method: 'POST' }))
      onChanged()
      notify('Attainment computed.')
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  const r = res.data
  const statements = new Map((catalog.data?.pos ?? []).map((p) => [p.code, p.statement]))
  const pos = (r?.pos ?? []).map((p) => ({ ...p, statement: p.statement ?? statements.get(p.code) }))
  const below = (r?.cos ?? []).filter((c) => !c.met)

  return (
    <div className="stack">
      <StepHead title="Step 6 · Results"
                sub="CO and PO attainment of this class, computed from the locked marks."
                actions={
                  <button className="btn primary" onClick={compute} disabled={!ready || busy} title={ready ? undefined : 'Lock every paper first'}>
                    {busy ? <><Spinner />Computing…</> : r?.computed ? 'Compute again' : 'Compute attainment'}
                  </button>
                } />
      {error && <ErrorBox message={error} />}
      {!ready && (
        <Banner icon="info" kind="warn" title="Results can be computed once every paper is locked">
          Still to do: {missing.join(' · ')}
        </Banner>
      )}
      {ready && stale && (
        <Banner icon="refresh" kind="warn" title="Marks changed since the results were last computed"
                action={<button className="btn primary" onClick={compute} disabled={busy}>Compute again</button>}>
          Every paper is locked again. Compute attainment to bring the results up to date.
        </Banner>
      )}

      {res.error && !r ? <ErrorBox message={res.error} onRetry={res.reload} />
        : !r ? <SkeletonRows rows={6} />
        : !r.computed ? (
          <Empty>
            <b>Results have not been computed yet.</b>
            <span>{ready ? 'Every paper is locked. Compute attainment to see the CO and PO levels.' : 'Lock CIE 1, CIE 2, CIE 3, SEE and EL first.'}</span>
            {ready && <button className="btn primary" onClick={compute} disabled={busy}>{busy ? <><Spinner />Computing…</> : 'Compute attainment'}</button>}
          </Empty>
        ) : (
          <>
            <div className="kpis">
              <div className="kpi"><div className="kpi-label">COs at target</div><div className="kpi-value">{r.cos.filter((c) => c.met).length}<small>of {r.cos.length}</small></div></div>
              <div className="kpi"><div className="kpi-label">POs at target</div><div className="kpi-value">{pos.filter((p) => p.met).length}<small>of {pos.length}</small></div></div>
              <div className="kpi"><div className="kpi-label">Students counted</div><div className="kpi-value">{r.cos[0]?.students ?? cls.students}</div></div>
              <div className="kpi"><div className="kpi-label">Computed</div><div className="kpi-value" style={{ fontSize: 16, lineHeight: '30px' }}>{when(r.computed_at)}</div></div>
            </div>

            <section className="panel" aria-labelledby="t-co">
              <header>
                <div className="hgroup">
                  <h2 id="t-co">Course outcomes</h2>
                  <p className="desc">
                    A student reaches a CO when they score at least {pct(r.rules.target_pct)} in its questions.
                    The CO is at level 3 when {pct(r.rules.l3_pct)} or more of the class reach it, level 2 at {pct(r.rules.l2_pct)}, level 1 at {pct(r.rules.l1_pct)}, otherwise 0.
                    The target is level {mark(r.rules.co_target_level ?? r.cos[0]?.target)}.
                  </p>
                </div>
              </header>
              <CoLadder cos={r.cos} needPct={needFor(r.rules)} />
            </section>

            {below.length > 0 && <LikelyReasons cos={below} />}

            <section className="panel" aria-labelledby="t-po">
              <header>
                <div className="hgroup">
                  <h2 id="t-po">Program outcomes</h2>
                  <p className="desc">Each PO's value comes from the levels of the COs linked to it, weighted by how strongly they are linked.</p>
                </div>
              </header>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>PO</th><th>Statement</th><th className="n">Attainment</th><th className="n">Target</th><th className="n">Status</th></tr></thead>
                  <tbody>
                    {pos.map((p) => (
                      <tr key={p.po_id}>
                        <td><span className="id">{p.code}</span></td>
                        <td className="wrap-text small muted">{p.statement ?? '—'}</td>
                        <td className={`n num ${p.met ? '' : 'below'}`}><b>{level(p.attainment)}</b></td>
                        <td className="n num">{level(p.target)}</td>
                        <td className="n"><Pill kind={p.met ? 'pos' : 'neg'}>{p.met ? 'Met' : 'Below'}</Pill></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="panel" aria-labelledby="t-mx">
              <header><h2 id="t-mx">CO-PO matrix</h2></header>
              <CoPoMatrix cos={r.cos} pos={pos} map={r.map} />
            </section>

            <WhatIfPanel offeringId={cls.offering_id} rules={r.rules} />
          </>
        )}
    </div>
  )
}

function LikelyReasons({ cos }: { cos: ResultCo[] }) {
  return (
    <section className="panel" aria-labelledby="t-why">
      <header>
        <div className="hgroup">
          <h2 id="t-why">Likely reasons for COs below target</h2>
          <p className="desc">Earlier course outcomes where the same students also did poorly. A link here is a hint to look into, not proof of a cause.</p>
        </div>
      </header>
      <div className="stack" style={{ gap: 20 }}>
        {cos.map((c) => (
          <div key={c.co_id}>
            <h3 style={{ marginBottom: 8 }}><span className="id">CO{c.co_number}</span> · {pct(c.pct_attained)} of the class at target <span className="muted small">(level {c.level})</span></h3>
            {c.likely_causes.length === 0 ? (
              <p className="small muted">No earlier course outcome stands out for this CO. Look at the questions for CO{c.co_number} in the Students step to see where marks were lost.</p>
            ) : [...c.likely_causes].sort((a, b) => a.rank - b.rank).map((k) => <Cause key={`${k.course_code}-${k.co_number}`} k={k} />)}
          </div>
        ))}
      </div>
    </section>
  )
}

function Cause({ k }: { k: LikelyCause }) {
  const r = num(k.correlation) ?? 0
  return (
    <div className="cause">
      <p>Students who scored low in <b className="id">{k.course_code} CO{k.co_number}</b> also scored low here <span className="muted">({linkWord(r)}, {plural(k.n, 'student')})</span>.</p>
      {k.statement && <p className="small muted">{k.course_code} CO{k.co_number}: {k.statement}</p>}
    </div>
  )
}

// ---------------------------------------------------------------- what-if

const FIELDS = [
  { key: 'target_pct', label: 'Target score %', hint: 'A student reaches a CO at this score' },
  { key: 'l3_pct', label: 'Level 3 at % of class', hint: '' },
  { key: 'l2_pct', label: 'Level 2 at % of class', hint: '' },
  { key: 'l1_pct', label: 'Level 1 at % of class', hint: '' },
] as const
type FieldKey = (typeof FIELDS)[number]['key']

function WhatIfPanel({ offeringId, rules }: { offeringId: number; rules: Rules }) {
  const [vals, setVals] = useState<Record<FieldKey, string>>(() => ({
    target_pct: mark(rules.target_pct), l3_pct: mark(rules.l3_pct), l2_pct: mark(rules.l2_pct), l1_pct: mark(rules.l1_pct),
  }))
  const [out, setOut] = useState<WhatIf | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const n = (k: FieldKey) => num(vals[k])
  const range = FIELDS.every((f) => { const v = n(f.key); return v !== null && v >= 0 && v <= 100 })
  const order = range && n('l3_pct')! >= n('l2_pct')! && n('l2_pct')! >= n('l1_pct')!
  const problem = !range ? 'Each value must be from 0 to 100.' : !order ? 'Level 3 needs the highest share of the class, then level 2, then level 1.' : null

  async function run() {
    setBusy(true); setError(null)
    try {
      setOut(await api<WhatIf>(`/api/offerings/${offeringId}/whatif`, {
        body: Object.fromEntries(FIELDS.map((f) => [f.key, String(n(f.key))])),
      }))
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }

  const delta = (a: unknown, b: unknown) => {
    const d = (num(b as string) ?? 0) - (num(a as string) ?? 0)
    if (Math.abs(d) < 0.005) return <span className="muted">same</span>
    return <span className={d > 0 ? 'change-up' : 'change-down'}>{d > 0 ? '▲ +' : '▼ −'}{level(Math.abs(d))}</span>
  }

  return (
    <details className="panel">
      <summary>
        <div>
          <h2>Try other thresholds (what-if)</h2>
          <p className="desc">See how the levels would change under different thresholds. The official results do not change.</p>
        </div>
        <span className="chev" aria-hidden="true"><Icon name="chevronRight" /></span>
      </summary>
      <form className="whatif-inputs" onSubmit={(e) => { e.preventDefault(); if (!problem) run() }}>
        {FIELDS.map((f) => (
          <div className="field" key={f.key}>
            <label htmlFor={`wi-${f.key}`}>{f.label}</label>
            <input id={`wi-${f.key}`} className="input" inputMode="decimal" value={vals[f.key]}
                   onChange={(e) => setVals((v) => ({ ...v, [f.key]: e.target.value }))} />
          </div>
        ))}
        <button className="btn primary" disabled={busy || !!problem} style={{ height: 38 }}>{busy ? <><Spinner />Running…</> : 'Run'}</button>
      </form>
      {problem && <p className="small below" style={{ marginTop: 8 }}>{problem}</p>}
      {error && <div className="error-box" role="alert" style={{ marginTop: 12 }}>{error}</div>}
      {out && (
        <div className="stack" style={{ marginTop: 20, gap: 16 }}>
          <div className="note info"><b>Preview only.</b> The official results above are unchanged; nothing was saved.</div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>CO</th><th className="n">Official<span className="sub">% of class · level</span></th><th className="n">What-if<span className="sub">% of class · level</span></th><th className="n">Change in level</th></tr>
              </thead>
              <tbody>
                {out.cos.map((c) => (
                  <tr key={c.co_number}>
                    <td><span className="id">CO{c.co_number}</span></td>
                    <td className="n num">{pct(c.official_pct)} · <b>{mark(c.official_level)}</b></td>
                    <td className="n num">{pct(c.whatif_pct)} · <b>{mark(c.whatif_level)}</b></td>
                    <td className="n num">{delta(c.official_level, c.whatif_level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>PO</th><th className="n">Official</th><th className="n">What-if</th><th className="n">Change</th></tr></thead>
              <tbody>
                {out.pos.map((p) => (
                  <tr key={p.code}>
                    <td><span className="id">{p.code}</span></td>
                    <td className="n num">{level(p.official)}</td>
                    <td className="n num">{level(p.whatif)}</td>
                    <td className="n num">{delta(p.official, p.whatif)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </details>
  )
}
