// Turns one entry of GET /api/system/activity into the numbered story the page replays:
// the action, the triggers and procedures that ran, the rows changed, and the audit-log entry.
import type { Activity, ActivityChange, TriggerInfo } from '../../types'
import type { Hit } from './ErDiagram'

export type TraceStep = {
  kind: 'action' | 'trigger' | 'procedure' | 'rejected' | 'change' | 'audit'
  title: string
  why?: string
  tables: string[]
  change?: ActivityChange
  refused?: boolean
}

const rowsWord = (n: number) => `${n.toLocaleString('en-IN')} row${n === 1 ? '' : 's'}`

function detailMessage(d: unknown): string | undefined {
  if (!d || typeof d !== 'object') return typeof d === 'string' && d ? d : undefined
  const o = d as Record<string, unknown>
  for (const k of ['message', 'purpose', 'note']) if (typeof o[k] === 'string' && o[k]) return o[k] as string
  return undefined
}

export function isRefused(a: Activity) {
  return a.steps.some((s) => s.kind === 'rejected') || a.changes.some((c) => c.op === 'DENIED')
}

export function buildTrace(a: Activity, triggers: Map<string, TriggerInfo>): TraceStep[] {
  const out: TraceStep[] = [{ kind: 'action', title: a.action, why: detailMessage(a.detail) ?? 'The faculty member\'s request reaches the database as one transaction.', tables: [] }]
  for (const s of a.steps) {
    const on = s.table ? ` on ${s.table}` : ''
    if (s.kind === 'rejected') {
      out.push({ kind: 'rejected', title: `Refused by ${s.name}${on}`, why: detailMessage(s.detail) ?? triggers.get(s.name)?.purpose, tables: s.table ? [s.table] : [], refused: true })
    } else {
      const label = s.kind === 'procedure' ? 'Procedure' : 'Trigger'
      out.push({
        kind: s.kind === 'procedure' ? 'procedure' : 'trigger',
        title: `${label} ${s.name}${on} ran${s.runs > 1 ? ` ${s.runs.toLocaleString('en-IN')} times` : ''}`,
        why: triggers.get(s.name)?.purpose ?? detailMessage(s.detail),
        tables: s.table ? [s.table] : [],
      })
    }
  }
  for (const c of a.changes) {
    const verb = { INSERT: 'inserted into', UPDATE: 'updated in', DELETE: 'deleted from', TRUNCATE: 'cleared from', DENIED: 'refused in' }[c.op] ?? `${c.op.toLowerCase()} in`
    out.push({ kind: 'change', title: `${rowsWord(c.rows)} ${verb} ${c.table}`, tables: [c.table], change: c, refused: c.op === 'DENIED' })
  }
  const chained = a.changes.filter((c) => c.chain_seq !== null && c.chain_seq !== undefined)
  if (chained.length) {
    const last = chained.reduce((m, c) => ((c.chain_seq ?? 0) > (m.chain_seq ?? 0) ? c : m))
    out.push({
      kind: 'audit',
      title: `Added to the tamper-evident audit log #${last.chain_seq} (hash ${(last.chain_hash ?? '').slice(0, 10)}…)`,
      why: 'Each audit entry stores the hash of the one before it, so changing any old entry breaks the chain.',
      tables: ['audit_outbox'],
    })
  }
  return out
}

/** Which tables the steps up to `upTo` touched, with +inserted / ~updated / −deleted counts. */
export function hitsOf(steps: TraceStep[], upTo: number): Map<string, Hit> {
  const m = new Map<string, Hit>()
  const get = (t: string) => {
    if (!m.has(t)) m.set(t, { ins: 0, upd: 0, del: 0, refused: false, touched: true })
    return m.get(t)!
  }
  steps.slice(0, upTo + 1).forEach((s) => {
    if (s.kind === 'audit') return
    s.tables.forEach((t) => {
      const h = get(t)
      if (s.refused) h.refused = true
      const c = s.change
      if (!c) return
      if (c.op === 'INSERT') h.ins += c.rows
      else if (c.op === 'UPDATE') h.upd += c.rows
      else if (c.op === 'DELETE' || c.op === 'TRUNCATE') h.del += c.rows
    })
  })
  return m
}
