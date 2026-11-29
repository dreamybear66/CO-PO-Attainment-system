// Figures: fixed decimals per metric and a grey dash for what is missing.
import type { Num, Term } from './types'

const nf2 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const nf1 = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const nfMark = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
const nf0 = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

type V = Num | undefined
export const num = (v: V): number | null => (v === null || v === undefined || v === '' || Number.isNaN(Number(v)) ? null : Number(v))

export const level = (v: V) => { const x = num(v); return x === null ? '—' : nf2.format(x) }
export const pct = (v: V) => { const x = num(v); return x === null ? '—' : `${nf1.format(x)}%` }
export const int = (v: V) => { const x = num(v); return x === null ? '—' : nf0.format(x) }
/** A mark as written on a sheet: 7, 7.5, 7.25 — no trailing zeros. */
export const mark = (v: V) => { const x = num(v); return x === null ? '—' : nfMark.format(x) }
export const one = (v: V) => { const x = num(v); return x === null ? '—' : nf1.format(x) }

export function when(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
export function time(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}
/** "just now", "5 min ago", "3 h ago", else the date. */
export function ago(iso: string | null | undefined): string {
  if (!iso) return '—'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return when(iso)
}

export const termName = (t: Term | string) => (t === 'odd' ? 'Odd term' : t === 'even' ? 'Even term' : t)
export const termLabel = (year: string, t: Term | string) => `${termName(t)} ${year}`

export const BLOOM: Record<number, string> = {
  1: 'Remember', 2: 'Understand', 3: 'Apply', 4: 'Analyse', 5: 'Evaluate', 6: 'Create',
}
export const bloomLabel = (n: number | null | undefined) => (n ? `L${n} ${BLOOM[n] ?? ''}`.trim() : '—')

export const plural = (n: number, one: string, many = `${one}s`) => `${nf0.format(n)} ${n === 1 ? one : many}`

/** A mark as typed in a cell: a number, blank, or AB for absent. */
export const parseMark = (t: string): { absent: boolean; value: number | null; ok: boolean } => {
  const s = t.trim().toUpperCase()
  if (s === '') return { absent: false, value: null, ok: true }
  if (s === 'AB' || s === 'A') return { absent: true, value: null, ok: true }
  const v = Number(s)
  return { absent: false, value: Number.isFinite(v) ? v : null, ok: Number.isFinite(v) && v >= 0 }
}
