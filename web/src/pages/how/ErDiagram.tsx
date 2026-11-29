import { useMemo, type KeyboardEvent } from 'react'
import type { Schema, SchemaTable } from '../../types'
import { groupColor, groupLabel } from './groups'

// ER diagram drawn from GET /api/system/schema: tables grouped into coloured zones, foreign-key
// relationships as curves with crow's-foot (many) and bar (one) ends.


const BW = 168, BH = 40, GX = 18, GY = 12, PAD = 14, HEAD = 30, ZGAP = 30, PER_COL = 6
const ROWS = [['structure', 'outcomes', 'marks'], ['results', 'innovation', 'integrity']]

type Box = { x: number; y: number; t: SchemaTable }
type Zone = { key: string; x: number; y: number; w: number; h: number }

function layout(tables: SchemaTable[]) {
  const byGroup = new Map<string, SchemaTable[]>()
  tables.forEach((t) => byGroup.set(t.group, [...(byGroup.get(t.group) ?? []), t]))
  const known = new Set(ROWS.flat())
  const rows = ROWS.map((r) => [...r])
  ;[...byGroup.keys()].filter((g) => !known.has(g)).forEach((g) => rows[1].push(g))
  const boxes = new Map<string, Box>()
  const zones: Zone[] = []
  let y = 0
  let width = 0
  for (const row of rows) {
    let x = 0
    let rowH = 0
    for (const g of row) {
      const ts = byGroup.get(g)
      if (!ts?.length) continue
      const cols = Math.ceil(ts.length / PER_COL)
      const per = Math.ceil(ts.length / cols)
      const w = PAD * 2 + cols * BW + (cols - 1) * GX
      const h = HEAD + per * BH + (per - 1) * GY + PAD
      ts.forEach((t, i) => {
        const c = Math.floor(i / per), r = i % per
        boxes.set(t.name, { x: x + PAD + c * (BW + GX), y: y + HEAD + r * (BH + GY), t })
      })
      zones.push({ key: g, x, y, w, h })
      x += w + ZGAP
      rowH = Math.max(rowH, h)
    }
    width = Math.max(width, x - ZGAP)
    if (rowH) y += rowH + ZGAP
  }
  return { boxes, zones, width: Math.max(width, 200), height: Math.max(y - ZGAP, 100) }
}

const tableOf = (ref: string) => ref.split('.')[0]
/** "N:1", "1:N", "many-to-one", ... → is each end "many"? Default: many rows point to one. */
function ends(card: string): [boolean, boolean] {
  const parts = card.toLowerCase().replace(/\s+/g, '').split(/:|-to-|–|→|->|-/).filter(Boolean)
  if (parts.length !== 2) return [true, false]
  const many = (p: string) => /n|m|\*|many/.test(p)
  return [many(parts[0]), many(parts[1])]
}

function path(a: Box, b: Box) {
  const ax = a.x + BW / 2, ay = a.y + BH / 2, bx = b.x + BW / 2, by = b.y + BH / 2
  if (Math.abs(ax - bx) > BW * 0.6) {
    const s = bx > ax ? 1 : -1
    const x1 = ax + (s * BW) / 2, x2 = bx - (s * BW) / 2
    const d = Math.max(30, Math.abs(x2 - x1) / 2) * s
    return { d: `M${x1},${ay} C${x1 + d},${ay} ${x2 - d},${by} ${x2},${by}`, mx: (x1 + x2) / 2, my: (ay + by) / 2 }
  }
  if (Math.abs(ay - by) < 1) return null
  const s = by > ay ? 1 : -1
  const y1 = ay + (s * BH) / 2, y2 = by - (s * BH) / 2
  // same column: bow out to the right so the curve does not run through the boxes in between
  const bow = Math.abs(by - ay) > BH + GY + 1 ? BW * 0.45 : 0
  const d = Math.max(16, Math.abs(y2 - y1) / 2) * s
  return { d: `M${ax + bow * 0.2},${y1} C${ax + bow},${y1 + d} ${bx + bow},${y2 - d} ${bx + bow * 0.2},${y2}`, mx: ax + bow, my: (ay + by) / 2 }
}

export type Hit = { ins: number; upd: number; del: number; refused: boolean; touched: boolean }

export function ErDiagram({ schema, hits, now, selected, onSelect, zoom }: {
  schema: Schema; hits: Map<string, Hit>; now: Set<string>; selected: string | null
  onSelect: (name: string) => void; zoom: number
}) {
  const { boxes, zones, width, height } = useMemo(() => layout(schema.tables), [schema.tables])
  const active = hits.size > 0
  const W = width + 40, H = height + 24

  const badges = (name: string, b: Box) => {
    const h = hits.get(name)
    if (!h) return null
    const items: { text: string; color: string }[] = []
    if (h.ins) items.push({ text: `+${h.ins}`, color: 'var(--positive)' })
    if (h.upd) items.push({ text: `~${h.upd}`, color: 'var(--accent)' })
    if (h.del) items.push({ text: `−${h.del}`, color: 'var(--warning)' })
    if (h.refused) items.push({ text: 'refused', color: 'var(--negative)' })
    let x = b.x + BW + 4
    return items.reverse().map((it) => {
      const w = it.text.length * 6.4 + 12
      x -= w + 3
      return (
        <g className="er-badge" key={it.text} transform={`translate(${x},${b.y - 9})`}>
          <rect width={w} height={18} rx={9} fill={it.color} />
          <text x={w / 2} y={12.5} textAnchor="middle" style={{ fill: 'var(--surface)' }}>{it.text}</text>
        </g>
      )
    })
  }

  const key = (e: KeyboardEvent, name: string) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(name) } }

  return (
    <svg viewBox={`-12 -12 ${W} ${H}`} role="group" aria-label={`Entity-relationship diagram: ${schema.tables.length} tables, ${schema.relationships.length} relationships`}
         style={{ width: `${zoom * 100}%`, height: 'auto' }}>
      <defs>
        {['n', 'on'].map((v) => (
          <g key={v}>
            <marker id={`many-${v}`} viewBox="-12 -8 14 16" refX={0} refY={0} markerWidth={14} markerHeight={16} markerUnits="userSpaceOnUse" orient="auto-start-reverse">
              <path d="M-10,0 L0,-6 M-10,0 L0,0 M-10,0 L0,6" fill="none" stroke={v === 'on' ? 'var(--accent)' : 'var(--control-hover)'} strokeWidth={1.4} />
            </marker>
            <marker id={`one-${v}`} viewBox="-12 -8 14 16" refX={0} refY={0} markerWidth={14} markerHeight={16} markerUnits="userSpaceOnUse" orient="auto-start-reverse">
              <path d="M-6,-6 L-6,6" fill="none" stroke={v === 'on' ? 'var(--accent)' : 'var(--control-hover)'} strokeWidth={1.6} />
            </marker>
          </g>
        ))}
      </defs>

      {zones.map((z) => (
        <g key={z.key}>
          <rect className="er-zone-bg" x={z.x} y={z.y} width={z.w} height={z.h} rx={10} style={{ stroke: groupColor(z.key) }} strokeOpacity={0.45} />
          <text className="er-zone-title" x={z.x + PAD} y={z.y + 20} style={{ fill: groupColor(z.key) }}>{groupLabel(z.key)}</text>
        </g>
      ))}

      {schema.relationships.map((r, i) => {
        const a = boxes.get(tableOf(r.from)), b = boxes.get(tableOf(r.to))
        if (!a || !b || a === b) return null
        const p = path(a, b)
        if (!p) return null
        const on = active && (hits.has(a.t.name) || hits.has(b.t.name)) || selected === a.t.name || selected === b.t.name
        const [fromMany, toMany] = ends(r.cardinality)
        const v = on ? 'on' : 'n'
        return (
          <path key={i} d={p.d} className={`er-line ${on ? 'on' : active || selected ? 'dim' : ''}`}
                markerStart={`url(#${fromMany ? 'many' : 'one'}-${v})`} markerEnd={`url(#${toMany ? 'many' : 'one'}-${v})`}>
            <title>{`${r.from} → ${r.to} (${r.cardinality})${r.label ? `: ${r.label}` : ''}`}</title>
          </path>
        )
      })}

      {[...boxes.entries()].map(([name, b]) => {
        const h = hits.get(name)
        const cls = ['er-box', selected === name ? 'sel' : '', h?.refused ? 'refused' : h ? 'hit' : '', now.has(name) ? 'now' : '', active && !h ? 'dim' : ''].join(' ')
        return (
          <g key={name} className={cls} tabIndex={0} role="button" aria-pressed={selected === name}
             aria-label={`Table ${name}, ${b.t.rows} rows${h ? `, changed by this action` : ''}. Show columns.`}
             onClick={() => onSelect(name)} onKeyDown={(e) => key(e, name)}>
            <rect className="body" x={b.x} y={b.y} width={BW} height={BH} rx={6} />
            <rect className="band" x={b.x} y={b.y} width={5} height={BH} rx={2} style={{ fill: groupColor(b.t.group) }} />
            <text x={b.x + 13} y={b.y + 17}>{name.length > 22 ? `${name.slice(0, 21)}…` : name}</text>
            <text className="rows" x={b.x + 13} y={b.y + 31}>{b.t.rows.toLocaleString('en-IN')} rows · {b.t.columns.length} cols</text>
            {badges(name, b)}
          </g>
        )
      })}
    </svg>
  )
}
