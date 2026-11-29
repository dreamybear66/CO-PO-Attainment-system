import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, errorText } from '../../api'
import { Icon } from '../../components/Icon'
import { Spinner } from '../../components/motion'
import { Empty, ErrorBox, Pill, SkeletonRows } from '../../components/States'
import { ago, time, when } from '../../format'
import { useApi } from '../../hooks'
import type { Activity, AuditCheck, Schema, TriggerInfo } from '../../types'
import { ErDiagram } from './ErDiagram'
import { GROUPS, groupColor } from './groups'
import { buildTrace, hitsOf, isRefused, type TraceStep } from './trace'

const POLL_MS = 3000
const STEP_MS = 1400

/** For evaluators: the database schema as an ER diagram, and a live feed of what the database did
 *  for each action a faculty member took, replayed step by step on the diagram. */
export function HowItWorks() {
  const schema = useApi<Schema>('/api/system/schema')
  const triggers = useApi<TriggerInfo[]>('/api/system/triggers')
  const feed = useActivityFeed()
  const [txid, setTxid] = useState<number | null>(null)
  const [follow, setFollow] = useState(true)
  const [cursor, setCursor] = useState<number | null>(null)
  const [playing, setPlaying] = useState(false)
  const [table, setTable] = useState<string | null>(null)
  const [zoom, setZoom] = useState(1)

  const trigMap = useMemo(() => new Map((triggers.data ?? []).map((t) => [t.name, t])), [triggers.data])
  const selected = feed.items.find((a) => a.txid === txid) ?? null
  const steps = useMemo(() => (selected ? buildTrace(selected, trigMap) : []), [selected, trigMap])
  const shownUpTo = cursor ?? steps.length - 1
  const hits = useMemo(() => hitsOf(steps, shownUpTo), [steps, shownUpTo])
  const now = useMemo(() => new Set(cursor !== null ? steps[cursor]?.tables ?? [] : []), [steps, cursor])

  const replay = useCallback(() => { setCursor(0); setPlaying(true) }, [])
  const select = (a: Activity) => { setTxid(a.txid); setCursor(0); setPlaying(true) }

  // Follow the newest action: when one arrives, select it and replay it.
  const newest = feed.items[0]?.txid ?? null
  const seen = useRef<number | null>(null)
  useEffect(() => {
    if (newest === null) return
    if (seen.current === null) { seen.current = newest; if (txid === null) { setTxid(newest); setCursor(null) } return }
    if (newest !== seen.current) {
      seen.current = newest
      if (follow) { setTxid(newest); replay() }
    }
  }, [newest, follow, txid, replay])

  // Play: advance one step at a time, stop at the last.
  useEffect(() => {
    if (!playing) return
    if (cursor !== null && cursor >= steps.length - 1) { setPlaying(false); return }
    const t = setTimeout(() => setCursor((c) => (c === null ? 0 : c + 1)), STEP_MS)
    return () => clearTimeout(t)
  }, [playing, cursor, steps.length])

  const tableInfo = schema.data?.tables.find((t) => t.name === table) ?? null

  return (
    <>
      <div className="title-row">
        <div>
          <h1>How the system works</h1>
          <p className="sub">
            Do something on a class in another tab — for example save marks or lock CIE 1 — and watch what the database does.
            Each action appears on the right; select it to see, on the diagram, which tables it changed, which triggers and
            procedures checked it, and the entry it left in the tamper-evident audit log.
          </p>
        </div>
      </div>

      <div className="how-layout">
        <div className="stack">
          <section className="panel" aria-labelledby="t-er">
            <header>
              <div className="hgroup">
                <h2 id="t-er">Database tables and how they connect</h2>
                <p className="desc">
                  {schema.data ? `${schema.data.tables.length} PostgreSQL tables, ${schema.data.relationships.length} foreign-key relationships. ` : ''}
                  Click a table to see its columns.
                </p>
              </div>
              <div className="er-tools">
                <button className="btn icon small" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.2).toFixed(1)))}><Icon name="zoomOut" /></button>
                <span className="small muted num" style={{ minWidth: 40, textAlign: 'center' }}>{Math.round(zoom * 100)}%</span>
                <button className="btn icon small" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(2.4, +(z + 0.2).toFixed(1)))}><Icon name="zoomIn" /></button>
              </div>
            </header>
            <div className="legend" style={{ marginBottom: 10 }}>
              {GROUPS.map((g) => <span key={g.key}><i style={{ background: groupColor(g.key) }} />{g.label}</span>)}
            </div>
            <div className="legend" style={{ marginBottom: 12 }}>
              <span><Pill kind="pos">+N</Pill> rows inserted</span>
              <span><Pill kind="accent">~N</Pill> rows updated</span>
              <span><Pill kind="warn">−N</Pill> rows deleted</span>
              <span><Pill kind="neg">refused</Pill> a rule rejected the change</span>
              <span>Crow's foot = many, bar = one</span>
            </div>
            {schema.error && !schema.data ? <ErrorBox message={schema.error} onRetry={schema.reload} />
              : !schema.data ? <SkeletonRows rows={8} height={28} />
              : schema.data.tables.length === 0 ? <Empty>The schema is empty.</Empty>
              : (
                <div className="er-scroll">
                  <ErDiagram schema={schema.data} hits={hits} now={now} selected={table} zoom={zoom}
                             onSelect={(n) => setTable((t) => (t === n ? null : n))} />
                </div>
              )}
            {tableInfo && (
              <div className="er-detail">
                <div className="filters" style={{ marginBottom: 8 }}>
                  <h3><span className="id">{tableInfo.name}</span></h3>
                  <span className="small muted">{tableInfo.rows.toLocaleString('en-IN')} rows · {GROUPS.find((g) => g.key === tableInfo.group)?.label ?? tableInfo.group}</span>
                  <span className="spacer" />
                  <button className="btn ghost small" onClick={() => setTable(null)}>Close</button>
                </div>
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Column</th><th>Type</th><th>Key</th><th>Can be empty</th></tr></thead>
                    <tbody>
                      {tableInfo.columns.map((c) => (
                        <tr key={c.name}>
                          <td><span className="id">{c.name}</span></td>
                          <td className="small">{c.type}</td>
                          <td>
                            <div className="pill-list">
                              {c.pk && <Pill kind="accent">PK</Pill>}
                              {c.fk && <button className="link small" onClick={() => setTable(c.fk!.split('.')[0])}>FK → {c.fk}</button>}
                              {!c.pk && !c.fk && <span className="dash">—</span>}
                            </div>
                          </td>
                          <td className="small">{c.nullable ? 'yes' : 'no'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </section>

          <TracePanel activity={selected} steps={steps} cursor={cursor} playing={playing}
                      onPrev={() => { setPlaying(false); setCursor((c) => Math.max(0, (c ?? steps.length - 1) - 1)) }}
                      onNext={() => { setPlaying(false); setCursor((c) => (c === null ? null : c + 1 >= steps.length ? null : c + 1)) }}
                      onPlay={() => { if (playing) setPlaying(false); else if (cursor === null || cursor >= steps.length - 1) replay(); else setPlaying(true) }}
                      onShowAll={() => { setPlaying(false); setCursor(null) }} />

          <TriggerList triggers={triggers.data} error={triggers.error} />
        </div>

        <div className="stack">
          <section className="panel" aria-labelledby="t-feed">
            <header>
              <h2 id="t-feed">Live activity</h2>
              <span className={`live ${feed.live ? '' : 'off'}`}><i />{feed.live ? 'Updating every 3 s' : 'Paused'}</span>
            </header>
            <div className="filters" style={{ marginBottom: 10 }}>
              <label className="check small"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />Follow new actions</label>
              <span className="spacer" />
              <button className="btn ghost small" onClick={() => feed.setLive(!feed.live)}>{feed.live ? 'Pause' : 'Resume'}</button>
            </div>
            {feed.error && <div className="error-box" role="alert" style={{ marginBottom: 10 }}>{feed.error}</div>}
            {!feed.loaded ? <SkeletonRows rows={5} /> : feed.items.length === 0 ? (
              <Empty>
                <b>No actions yet.</b>
                <span>Open one of your classes in another tab and save marks, lock a CIE or compute results. It will appear here within a few seconds.</span>
              </Empty>
            ) : (
              <div className="feed" role="list" aria-label="Your recent actions">
                <AnimatePresence initial={false}>
                  {feed.items.map((a) => {
                    const refused = isRefused(a)
                    return (
                      <motion.button key={a.txid} layout role="listitem" className="feed-item" aria-pressed={a.txid === txid} onClick={() => select(a)}
                                     initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>
                        <i className={`dot ${refused ? 'refused' : ''}`} aria-hidden="true" />
                        <div style={{ minWidth: 0 }}>
                          <b>{a.action}</b>
                          <span>{time(a.ts)} · {ago(a.ts)}{refused ? ' · refused' : ''} · {a.changes.reduce((n, c) => n + c.rows, 0)} rows</span>
                        </div>
                      </motion.button>
                    )
                  })}
                </AnimatePresence>
              </div>
            )}
          </section>
          <AuditCard />
        </div>
      </div>
    </>
  )
}

function useActivityFeed() {
  const [items, setItems] = useState<Activity[]>([])
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [live, setLive] = useState(true)
  useEffect(() => {
    if (!live) return
    let alive = true
    const load = () => {
      if (document.hidden) return
      api<Activity[]>('/api/system/activity?limit=20')
        .then((d) => { if (alive) { setItems(d); setError(null) } })
        .catch((e) => { if (alive) setError(errorText(e)) })
        .finally(() => { if (alive) setLoaded(true) })
    }
    load()
    const t = setInterval(load, POLL_MS)
    return () => { alive = false; clearInterval(t) }
  }, [live])
  return { items, loaded, error, live, setLive }
}

function TracePanel({ activity, steps, cursor, playing, onPrev, onNext, onPlay, onShowAll }: {
  activity: Activity | null; steps: TraceStep[]; cursor: number | null; playing: boolean
  onPrev: () => void; onNext: () => void; onPlay: () => void; onShowAll: () => void
}) {
  return (
    <section className="panel" aria-labelledby="t-trace">
      <header>
        <div className="hgroup">
          <h2 id="t-trace">What the database did</h2>
          {activity && <p className="desc">{activity.action} · {when(activity.ts)} · transaction {activity.txid}</p>}
        </div>
        {activity && (
          <div className="replay" role="group" aria-label="Replay">
            <button className="btn icon small" aria-label="Previous step" onClick={onPrev} disabled={cursor === 0}><Icon name="chevronLeft" /></button>
            <button className="btn small" onClick={onPlay} aria-label={playing ? 'Pause replay' : 'Play replay'}>
              <Icon name={playing ? 'pause' : 'play'} />{playing ? 'Pause' : 'Replay'}
            </button>
            <button className="btn icon small" aria-label="Next step" onClick={onNext} disabled={cursor === null}><Icon name="chevronRight" /></button>
            <span className="small muted num" style={{ minWidth: 56, textAlign: 'center' }}>{cursor === null ? `All ${steps.length}` : `${cursor + 1} / ${steps.length}`}</span>
            {cursor !== null && <button className="btn ghost small" onClick={onShowAll}>Show all</button>}
          </div>
        )}
      </header>
      {!activity ? <Empty>Select an action in the live activity list to see its steps here.</Empty> : (
        <ol className="trace" aria-live="polite">
          {steps.map((s, i) => {
            const state = cursor === null ? '' : i === cursor ? 'now' : i > cursor ? 'later' : ''
            return (
              <li key={i} className={`${state} ${s.refused ? 'refused' : ''}`} aria-current={i === cursor ? 'step' : undefined}>
                <span className="step-no" aria-hidden="true">{i + 1}</span>
                <div style={{ minWidth: 0 }}>
                  <div className="kind">{KIND[s.kind]}</div>
                  <div className="what">{s.title}</div>
                  {s.why && <div className="why">{s.why}</div>}
                  {s.change?.sample && <Sample change={s.change} />}
                </div>
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

const KIND: Record<TraceStep['kind'], string> = {
  action: 'Faculty action', trigger: 'Trigger', procedure: 'Stored procedure', rejected: 'Rule refused the change',
  change: 'Rows changed', audit: 'Audit log',
}

const show = (v: unknown) => (v === null || v === undefined ? '∅' : typeof v === 'object' ? JSON.stringify(v) : String(v))

/** One sample row of a change, before and after, with the changed fields marked. */
function Sample({ change }: { change: NonNullable<TraceStep['change']> }) {
  const s = change.sample!
  const before = s.before ?? {}
  const after = s.after ?? {}
  const cols = [...new Set([...Object.keys(before), ...Object.keys(after)])]
  const differs = (k: string) => show(before[k]) !== show(after[k])
  const shownCols = change.op === 'UPDATE' ? cols.filter(differs).concat(cols.filter((k) => !differs(k)).slice(0, 2)) : cols.slice(0, 8)
  return (
    <div className="sample">
      <div className="small muted">Sample row {change.rows > 1 ? `(1 of ${change.rows})` : ''} · key <span className="id">{show(s.key)}</span></div>
      {shownCols.length > 0 && (
        <div className="table-wrap" style={{ marginTop: 4 }}>
          <table>
            <thead><tr><th>Column</th>{s.before && <th>Before</th>}{s.after && <th>After</th>}</tr></thead>
            <tbody>
              {shownCols.map((k) => (
                <tr key={k}>
                  <td><span className="id">{k}</span></td>
                  {s.before && <td className="id">{show(before[k])}</td>}
                  {s.after && <td className={`id ${s.before && differs(k) ? 'changed' : ''}`}>{show(after[k])}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function TriggerList({ triggers, error }: { triggers: TriggerInfo[] | null; error: string | null }) {
  return (
    <details className="panel">
      <summary>
        <div>
          <h2>Integrity rules in the database</h2>
          <p className="desc">{triggers ? `${triggers.length} triggers and procedures` : 'Triggers and procedures'} that keep the data consistent and refuse invalid changes.</p>
        </div>
        <span className="chev" aria-hidden="true"><Icon name="chevronRight" /></span>
      </summary>
      {error ? <ErrorBox message={error} /> : !triggers ? <SkeletonRows rows={4} /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Name</th><th>Table</th><th>When</th><th>Purpose</th></tr></thead>
            <tbody>
              {triggers.map((t) => (
                <tr key={`${t.name}-${t.table}`}>
                  <td><span className="id">{t.name}</span></td>
                  <td><span className="id">{t.table || '—'}</span></td>
                  <td className="small">{[t.timing, Array.isArray(t.events) ? t.events.join(' / ') : t.events].filter(Boolean).join(' ')}</td>
                  <td className="small wrap-text">{t.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  )
}

function AuditCard() {
  const [data, setData] = useState<AuditCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const check = useCallback(async () => {
    setBusy(true); setError(null)
    try { setData(await api<AuditCheck>('/api/system/audit')) } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }, [])
  useEffect(() => { check() }, [check])
  const last = data?.anchors.length ? data.anchors[data.anchors.length - 1] : null
  return (
    <section className="panel" aria-labelledby="t-audit">
      <header>
        <h2 id="t-audit">Audit log check</h2>
        <button className="btn small" onClick={check} disabled={busy}>{busy ? <><Spinner />Checking…</> : 'Check now'}</button>
      </header>
      <p className="desc" style={{ marginBottom: 12 }}>
        Every change is copied to a hash-chained log in MongoDB. The check recomputes each hash and compares the chain head with the copy anchored in PostgreSQL.
      </p>
      {error && <ErrorBox message={error} onRetry={check} />}
      {!data && !error && <SkeletonRows rows={2} />}
      {data && (
        <div className="stack" style={{ gap: 10 }}>
          {data.ok ? (
            <div className="banner ok"><Icon name="shield" /><div className="grow"><b>OK: the audit log is intact</b><span className="sub">{data.checked.toLocaleString('en-IN')} entries checked.</span></div></div>
          ) : (
            <div className="banner warn" style={{ borderColor: 'var(--neg-border)', background: 'var(--pill-negative-bg)' }}>
              <Icon name="warn" />
              <div className="grow"><b className="below">Tampered</b><span className="sub">The chain breaks at entry #{data.first_bad_seq ?? '?'}. {data.checked.toLocaleString('en-IN')} entries checked.</span></div>
            </div>
          )}
          <dl className="small" style={{ display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '4px 12px' }}>
            {data.head && <><dt className="muted">Chain head</dt><dd>#{data.head.seq} <span className="hash">{data.head.hash.slice(0, 16)}…</span></dd></>}
            <dt className="muted">Waiting to be copied</dt><dd>{data.pending.toLocaleString('en-IN')}</dd>
            <dt className="muted">Anchors</dt><dd>{data.anchors.length}{last ? `, last ${when(last.anchored_at)}` : ''}</dd>
          </dl>
        </div>
      )}
    </section>
  )
}
