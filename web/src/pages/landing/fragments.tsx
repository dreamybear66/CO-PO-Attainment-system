// Pieces of the app's own screens, drawn at true size for the landing page. The figures are the demo
// data's (IS352IA DBMS, sections A and B); the early-warning rows are an illustration of that screen.
// Each root carries data-ui: it is an interface fragment, not page chrome.

const MAP: [string, Record<string, number>][] = [
  ['CO1', { PO1: 3, PO3: 2, PSO1: 2 }],
  ['CO2', { PO1: 2, PO2: 2, PO5: 3, PSO1: 3 }],
  ['CO3', { PO2: 3, PO3: 3, PSO1: 3 }],
  ['CO4', { PO2: 2, PO4: 2, PSO1: 2 }],
  ['CO5', { PO1: 2, PO3: 1, PSO2: 2 }],
]
const MAP_COLS = ['PO1', 'PO2', 'PO3', 'PO4', 'PO5', 'PSO1', 'PSO2']

export function CoPoMapFragment() {
  return (
    <div className="ui" data-ui>
      <div className="ui-head"><b>CO-PO map</b><span>IS352IA Database Management Systems · strength 1 to 3</span></div>
      <div className="ui-body">
        <table className="ui-map">
          <thead><tr><th scope="col">CO</th>{MAP_COLS.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
          <tbody>
            {MAP.map(([co, row]) => (
              <tr key={co}>
                <td>{co}</td>
                {MAP_COLS.map((c) => <td key={c} className={row[c] ? `s${row[c]}` : undefined}>{row[c] ?? ''}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

type OcrRow = { usn: string; usnFlag?: boolean; quiz: number; q: (number | [number])[] }
const OCR: OcrRow[] = [
  { usn: '1RV24IS061', quiz: 8, q: [9, 7, 8, 6, 9] },
  { usn: '1RV24IS062', quiz: 6, q: [7, [4], 6, 8, 5] },
  { usn: '1RV24IS064', usnFlag: true, quiz: 9, q: [10, 9, 7, 9, 8] },
  { usn: '1RV24IS065', quiz: 7, q: [6, 8, 5, [7], 6] },
]

export function OcrFragment() {
  return (
    <div className="ui" data-ui>
      <div className="ui-head"><b>Check what the scan read · CIE 3</b><span>IS352IA DBMS, section B · 60 cover pages · 3 values to check</span></div>
      <div className="ui-body">
        <table>
          <thead>
            <tr><th scope="col">USN</th><th scope="col">Quiz /10</th>{[6, 7, 8, 9, 10].map((n) => <th key={n} scope="col">Q{n}</th>)}<th scope="col">/60</th></tr>
          </thead>
          <tbody>
            {OCR.map((r) => {
              const marks = r.q.map((v) => (Array.isArray(v) ? v[0] : v))
              return (
                <tr key={r.usn}>
                  <td><span className={r.usnFlag ? 'flag' : undefined} style={{ padding: '1px 4px' }}>{r.usn}</span></td>
                  <td>{r.quiz}</td>
                  {r.q.map((v, i) => <td key={i}><span className={Array.isArray(v) ? 'flag' : undefined} style={{ padding: '1px 5px' }}>{Array.isArray(v) ? v[0] : v}</span></td>)}
                  <td><b>{r.quiz + marks.reduce((a, b) => a + b, 0)}</b></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="ui-foot">
        <span className="ui-check"><i aria-hidden="true"><svg viewBox="0 0 12 12" width="10" height="10"><path d="M2.5 6.2 5 8.5l4.5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg></i>I checked the highlighted values</span>
        <span className="ui-btn">Save marks</span>
      </div>
    </div>
  )
}

const COS = [
  { co: 'CO1', st: 'Describe database system concepts and model data with ER diagrams', pct: 75.0, level: 3 },
  { co: 'CO2', st: 'Write relational algebra expressions and SQL queries', pct: 63.33, level: 2 },
  { co: 'CO3', st: 'Apply functional dependencies and normal forms to design schemas', pct: 46.67, level: 0 },
  { co: 'CO4', st: 'Analyse file organisation, indexing and query processing', pct: 66.67, level: 2 },
  { co: 'CO5', st: 'Explain transactions, concurrency control and recovery', pct: 68.33, level: 2 },
]
const POS: [string, number][] = [['PO1', 2.43], ['PO2', 1.14], ['PO3', 1.33], ['PO4', 2.0], ['PO5', 2.0], ['PO8', 2.0], ['PO10', 2.0], ['PSO1', 1.6], ['PSO2', 2.0]]

export function ResultsFragment() {
  return (
    <div className="ui" data-ui>
      <div className="ui-head"><b>Results · IS352IA DBMS, section A</b><span>Share of the class at the 60% target, and the level it earns · 60 students</span></div>
      <div className="ui-body">
        <div>
          {COS.map((c) => (
            <div className="ui-co" key={c.co}>
              <b>{c.co}</b>
              <div style={{ minWidth: 0 }}>
                <div className="st">{c.st}</div>
                <div className={`ui-bar ${c.level < 2 ? 'neg' : ''}`}><i style={{ width: `${c.pct}%` }} /></div>
              </div>
              <span className="pct">{c.pct.toFixed(2)}%</span>
              <span className={`ui-pill ${c.level < 2 ? 'neg' : 'pos'}`}>Level {c.level}</span>
            </div>
          ))}
        </div>
        <div className="ui-cause">
          <b>Why CO3 fell short</b>
          <span>Likely reason: MA231TC Discrete Mathematics, CO2 (set theory, relations and functions). The same students were weak there: r = 0.75 over 60 students.</span>
        </div>
        <div className="ui-pos" aria-label="PO attainment, target 2.0">
          {POS.map(([p, v]) => <span key={p} className={v < 2 ? 'below' : undefined}>{p}<b>{v.toFixed(2)}</b></span>)}
        </div>
      </div>
    </div>
  )
}

export function RiskFragment() {
  const rows = [
    { usn: '1RV24IS072', co: 'CO3', p: 71, why: 'CO3 marks so far 38% (typical 61%)' },
    { usn: '1RV24IS088', co: 'CO3', p: 54, why: 'Prerequisite CO scores 41% (typical 63%)' },
    { usn: '1RV24IS093', co: 'CO4', p: 39, why: 'CO4 marks so far 47% (typical 64%)' },
  ]
  return (
    <div className="ui ui-portrait" data-ui>
      <div className="ui-head"><b>Early warning</b><span>Example · after CIE 2 · chance of missing a CO</span></div>
      <div className="ui-body">
        {rows.map((r) => (
          <div className="ui-risk" key={r.usn}>
            <div className="top"><b>{r.usn}</b><span className="ui-pill neg">{r.co} · {r.p}%</span></div>
            <span className="ui-muted">{r.why}</span>
          </div>
        ))}
      </div>
      <div className="ui-foot"><span className="ui-muted">Advice only. Results are not changed.</span></div>
    </div>
  )
}

export function CauseFragment() {
  return (
    <div className="ui ui-portrait" data-ui>
      <div className="ui-head"><b>CO3 · level 0</b><span>46.67% of the class at target</span></div>
      <div className="ui-body">
        <div className="ui-cause">
          <b>MA231TC CO2</b>
          <span>Discrete Mathematics: set theory, relations and functions</span>
          <span>Same students weak: r = 0.75, 60 students</span>
        </div>
        <div className="ui-cause" style={{ background: 'transparent', padding: '0 2px' }}>
          <b>MA231TC CO1</b>
          <span className="ui-muted">Declared as a prerequisite, but the marks show no link. Not listed as a reason.</span>
        </div>
      </div>
    </div>
  )
}

export function WhatIfFragment() {
  const rows: [string, number, number][] = [['CO1', 3, 3], ['CO2', 2, 3], ['CO3', 0, 1], ['CO4', 2, 3], ['CO5', 2, 3]]
  return (
    <div className="ui ui-portrait" data-ui>
      <div className="ui-head"><b>What if</b><span>Target 55% instead of 60%</span></div>
      <div className="ui-body">
        <div>
          <div className="ui-muted">Target</div>
          <div className="ui-range" aria-hidden="true"><i /><b /></div>
        </div>
        <div>
          {rows.map(([co, a, b]) => (
            <div className="ui-level" key={co}>
              <span className="lv">{co}</span>
              <span className="ui-muted">Level {a}</span>
              <span className={b > a ? 'up' : undefined}>{b > a ? `to ${b}` : 'same'}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="ui-foot"><span className="ui-muted">Official results unchanged</span></div>
    </div>
  )
}

export function CourseFileFragment() {
  return (
    <div className="ui ui-portrait" data-ui>
      <div className="ui-page">
        <span className="t">Course file</span>
        <span className="s">IS352IA Database Management Systems · Section A · 2026-27</span>
        <ol>
          <li>How the levels are worked out</li>
          <li>Course outcomes and CO-PO map</li>
          <li>CO and PO attainment</li>
          <li>COs below target and why</li>
          <li>Final marks by band</li>
        </ol>
        <span className="s">CO3 below target: 32 of 60 students fell short. Likely reason: MA231TC CO2.</span>
      </div>
    </div>
  )
}
