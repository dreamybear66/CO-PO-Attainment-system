import { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react'
import { Link } from 'react-router-dom'
import { Mark } from '../../components/Shell'
import { CauseFragment, CoPoMapFragment, CourseFileFragment, OcrFragment, ResultsFragment, RiskFragment, WhatIfFragment } from './fragments'
import { MarksLedger } from './MarksLedger'
import './landing.css'

// The public page signed-out visitors see at "/". Loaded on its own (React.lazy in App.tsx), so the
// signed-in app does not carry it. Pictures: public/landing (credits in public/landing/credits.json).

const P = '/landing/'
const FONT_HREF = 'https://api.fontshare.com/v2/css?f[]=switzer@400,500,600&display=swap'
const i = (n: number) => ({ '--i': n }) as CSSProperties

const SHOTS = [
  { src: `${P}rv-college-admin-block.jpg`, alt: 'The administrative block of RV College of Engineering, behind a lawn and palms',
    fact: 'Administrative block, RV College of Engineering', at: { left: '66%', top: '56%' } },
  { src: `${P}rv-college-campus.jpg`, alt: 'A path between palms past the teaching blocks of the RVCE campus',
    fact: 'The campus on Mysuru Road, Bengaluru', at: { left: '56%', top: '36%' } },
]

const STEPS: [string, string][] = [
  ['Setup', 'Course outcomes with their Bloom levels, the CO-PO map and the class list, pasted from a spreadsheet.'],
  ['CIE 1', 'Scan the quiz and test paper, check what was read, save and lock.'],
  ['CIE 2', 'The same for the second sitting.'],
  ['CIE 3', 'The same again. Only the best two CIEs count.'],
  ['SEE + EL', 'Scan the SEE paper and type in each student’s EL mark.'],
  ['Results', 'CO and PO attainment, the likely reason for any CO below target, and a what-if.'],
  ['Students', 'Final marks, students weak in a CO and the early warning.'],
  ['Course file', 'One PDF for the class, ready to print.'],
]

// The board: one photograph cut across 24 squares; five squares are ink. [row, col, span]
type Ink = { at: [number, number, number]; kind: 'title' | 'fact' | 'action'; text?: string }
const FACTS = [
  'Upload one PDF per sitting: the question paper, then a cover page for each student.',
  'USNs and marks are read for you and matched to your class list.',
  'Unsure values are highlighted. Nothing is saved until you confirm it.',
]
const DESK: Ink[] = [
  { at: [0, 0, 2], kind: 'title' }, { at: [0, 5, 1], kind: 'action' },
  { at: [1, 3, 1], kind: 'fact', text: FACTS[0] }, { at: [2, 1, 1], kind: 'fact', text: FACTS[1] }, { at: [3, 4, 1], kind: 'fact', text: FACTS[2] },
]
const PHONE: Ink[] = [
  { at: [0, 0, 3], kind: 'title' }, { at: [2, 0, 3], kind: 'fact', text: FACTS[0] }, { at: [4, 0, 3], kind: 'fact', text: FACTS[1] },
  { at: [6, 0, 3], kind: 'fact', text: FACTS[2] }, { at: [7, 0, 2], kind: 'action' },
]

function Board({ cols, rows, inks, variant }: { cols: number; rows: number; inks: Ink[]; variant: 'desk' | 'phone' }) {
  const taken = new Set<string>()
  inks.forEach(({ at: [r, c, s] }) => { for (let k = 0; k < s; k++) taken.add(`${r}-${c + k}`) })
  const cells = []
  let n = 0
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const ink = inks.find((x) => x.at[0] === r && x.at[1] === c)
      const pos = { gridRow: r + 1, gridColumn: `${c + 1} / span ${ink ? ink.at[2] : 1}` }
      if (ink) {
        cells.push(
          <div key={`${r}-${c}`} className="lp-tile lp-tile--ink" style={{ ...pos, ...i(n++) }} data-reveal>
            {ink.kind === 'title' && <h2 id={variant === 'desk' ? 'scan-title' : undefined}>Reads the answer sheets</h2>}
            {ink.kind === 'title' && <p>The first of three new ideas in the app.</p>}
            {ink.kind === 'fact' && <p>{ink.text}</p>}
            {ink.kind === 'action' && <><p>Try it on your own class.</p><Link className="lp-btn" to="/login">Sign in <span className="arr" aria-hidden="true">→</span></Link></>}
          </div>,
        )
      } else if (!taken.has(`${r}-${c}`)) {
        const x = cols > 1 ? (c / (cols - 1)) * 100 : 0
        const y = rows > 1 ? (r / (rows - 1)) * 100 : 0
        cells.push(
          <div key={`${r}-${c}`} className="lp-tile" style={{ ...pos, ...i(n++) }} data-reveal aria-hidden="true">
            <div className="lp-tile__pic" style={{ backgroundPosition: `${x}% ${y}%` }} />
          </div>,
        )
      }
    }
  }
  return <div className={`lp-board lp-board--${variant}`}>{cells}</div>
}

function useLandingPage(root: RefObject<HTMLDivElement>) {
  // The typeface for this page only, and the page title.
  useEffect(() => {
    if (!document.getElementById('lp-font')) {
      const l = document.createElement('link')
      l.id = 'lp-font'; l.rel = 'stylesheet'; l.href = FONT_HREF
      document.head.appendChild(l)
    }
    const before = document.title
    document.title = 'CO-PO Attainment · Dept. of ISE, RVCE'
    return () => { document.title = before }
  }, [])

  // Entrances: each part of a section rises once as it comes into view. Without the observer
  // (or under reduced motion) everything is simply shown.
  useEffect(() => {
    const el = root.current
    if (!el) return
    el.classList.add('js')
    const items = el.querySelectorAll('[data-reveal]')
    if (!('IntersectionObserver' in window)) { items.forEach((x) => x.classList.add('is-in')); return }
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target) }
    }, { rootMargin: '0px 0px -10% 0px', threshold: 0.08 })
    items.forEach((x) => io.observe(x))
    return () => io.disconnect()
  }, [root])

  // In-page links glide to their section (a jump under reduced motion) and move focus there.
  useEffect(() => {
    const el = root.current
    if (!el) return
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element).closest('a[href^="#"]')
      const target = a && document.getElementById(a.getAttribute('href')!.slice(1))
      if (!target) return
      e.preventDefault()
      const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      target.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })
      if (!target.hasAttribute('tabindex')) target.setAttribute('tabindex', '-1')
      target.focus({ preventScroll: true })
      history.replaceState(null, '', a.getAttribute('href'))
    }
    el.addEventListener('click', onClick)
    return () => el.removeEventListener('click', onClick)
  }, [root])
}

function useCrossfade(count: number) {
  const [on, setOn] = useState(0)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let t: number | undefined
    const start = () => { if (t === undefined) t = window.setInterval(() => setOn((k) => (k + 1) % count), 6500) }
    const stop = () => { window.clearInterval(t); t = undefined }
    const vis = () => (document.hidden ? stop() : start())
    start()
    document.addEventListener('visibilitychange', vis)
    return () => { stop(); document.removeEventListener('visibilitychange', vis) }
  }, [count])
  return on
}

function ScanClip() {
  const ref = useRef<HTMLVideoElement>(null)
  useEffect(() => {
    const v = ref.current
    if (!v) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { v.pause(); return }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) v.play().catch(() => {}); else v.pause() })
    io.observe(v)
    return () => io.disconnect()
  }, [])
  return (
    <video ref={ref} muted loop playsInline preload="metadata" width={854} height={480} aria-hidden="true"
           poster={`${P}document-scanning-action-video-with-document-scanner-poster.jpg`}>
      <source src={`${P}document-scanning-action-video-with-document-scanner.webm`} type="video/webm" />
    </video>
  )
}

export default function Landing() {
  const root = useRef<HTMLDivElement>(null)
  useLandingPage(root)
  const shot = useCrossfade(SHOTS.length)

  return (
    <div className="lp" ref={root} id="top">
      <a className="lp-skip" href="#how">Skip to how it works</a>
      <header className="lp-bar">
        <a className="lp-word" href="#top" aria-label="CO-PO Attainment, top of the page"><Mark />CO-PO Attainment</a>
        <nav aria-label="Main">
          <a href="#how">How it works</a>
          <a href="#marks">Final marks</a>
          <a href="#team">Team</a>
          <Link className="lp-btn lp-btn--paper" to="/login">Sign in</Link>
        </nav>
      </header>

      <main>
        <section className="lp-hero" aria-labelledby="lp-title">
          <div className="lp-hero__media">
            <div className="lp-hero__frame">
              {SHOTS.map((s, k) => (
                <figure key={s.src} className={`lp-hero__shot lp-duo${k === shot ? ' is-on' : ''}`} aria-hidden={k !== shot}>
                  <img src={s.src} alt={s.alt} width={1600} height={1200} fetchPriority={k === 0 ? 'high' : 'low'} decoding="async" />
                  <figcaption className="lp-fact" style={s.at}><span>{s.fact}</span></figcaption>
                </figure>
              ))}
            </div>
          </div>
          <div className="lp-hero__copy">
            <h1 id="lp-title">
              <span className="line"><span data-line style={i(0)}>From answer sheets</span></span>
              <span className="line"><span data-line style={i(1)}>to attainment</span></span>
            </h1>
            <p className="lp-hero__lead" data-load>
              A web app for faculty of the Dept. of Information Science and Engineering, RVCE. Scan your CIE and SEE
              papers; it works out CO and PO attainment, finds the students who need help and writes the course file.
            </p>
          </div>
          <ul className="lp-hero__cards" data-load style={{ '--d': '520ms' } as CSSProperties}>
            <li>
              <a className="lp-card" href="#how">
                <div className="lp-card__pic lp-duo"><img src={`${P}document-scanning-action-video-with-document-scanner-poster.jpg`} alt="" width={854} height={480} /></div>
                <span className="lp-card__bar">How the system works<span className="arr" aria-hidden="true">→</span></span>
              </a>
            </li>
            <li>
              <a className="lp-card" href="#marks">
                <div className="lp-card__pic lp-duo"><img src={`${P}ncea-exam-papers.jpg`} alt="" width={1600} height={1200} /></div>
                <span className="lp-card__bar">Work out final marks<span className="arr" aria-hidden="true">→</span></span>
              </a>
            </li>
          </ul>
        </section>

        <section id="how" className="lp-sec lp-wrap" aria-labelledby="how-title">
          <div className="lp-grid">
            <div className="lp-how__intro">
              <h2 id="how-title" data-reveal>How the system works</h2>
              <p data-reveal style={i(1)}>Eight steps for each class, in the order you already work through a term. My classes shows how far each class has got and what to do next.</p>
            </div>
            <div className="lp-steps" data-reveal style={i(2)}>
              <h3 className="lp-steps__title" id="steps-title">The eight steps</h3>
              <ol aria-labelledby="steps-title">
                {STEPS.map(([t, d]) => <li key={t}><b>{t}</b><span>{d}</span></li>)}
              </ol>
            </div>
            <div className="lp-calls">
              <div className="lp-ex">
                <p className="lp-ask" data-reveal>First, set up the class.</p>
                <div className="lp-call" data-reveal style={i(1)}>
                  <span className="who">You write each course outcome once</span>
                  <p><b>CO3</b> Apply functional dependencies and normal forms to design relational schemas. Bloom level 3.</p>
                </div>
                <div className="lp-resp" data-reveal style={i(2)}><CoPoMapFragment /></div>
              </div>
              <div className="lp-ex">
                <p className="lp-ask" data-reveal>Then scan each paper.</p>
                <div className="lp-call" data-reveal style={i(1)}>
                  <span className="who">You feed the stack through the department scanner and upload one PDF</span>
                  <ScanClip />
                </div>
                <div className="lp-resp" data-reveal style={i(2)}><OcrFragment /></div>
              </div>
              <div className="lp-ex lp-ex--wide">
                <p className="lp-ask" data-reveal>Last, lock the marks and compute.</p>
                <div className="lp-call" data-reveal style={i(1)}>
                  <span className="who">Locked marks can only be unlocked with a reason, and the unlock is recorded</span>
                  <p><b>Lock marks</b>, then <b>Compute results</b>.</p>
                </div>
                <div className="lp-resp" data-reveal style={i(2)}><ResultsFragment /></div>
              </div>
            </div>
          </div>
        </section>

        <section id="scan" className="lp-wrap" aria-labelledby="scan-title" style={{ ['--img' as string]: `url(${P}ncea-exam-papers.jpg)` }}>
          <p className="vh">The board behind these notes is one photograph of a fanned stack of printed exam booklets.</p>
          <Board cols={6} rows={4} inks={DESK} variant="desk" />
          <Board cols={3} rows={8} inks={PHONE} variant="phone" />
        </section>

        <section id="ideas" className="lp-sec lp-wrap is-field" aria-labelledby="ideas-title" style={{ marginTop: 'var(--gap-sec)' }}>
          <div className="lp-grid">
            <div className="lp-feat__head">
              <h2 id="ideas-title" data-reveal>Beyond the sums</h2>
              <p data-reveal style={i(1)}>Three things here are new: reading the answer sheets, the early warning and the likely reason for a missed CO. The rest does the arithmetic you used to do by hand.</p>
            </div>
            <div className="lp-feat__rows">
              <article className="lp-row">
                <h3 data-reveal>Early warning</h3>
                <div className="lp-row__body">
                  <div className="lp-row__pic" data-reveal style={i(1)}><RiskFragment /></div>
                  <ul data-reveal style={i(2)}>
                    <li>After each CIE is locked, it estimates every student’s chance of missing each CO.</li>
                    <li>It learns from earlier classes of the same course.</li>
                    <li>A student at 35% or more is flagged, with the reason.</li>
                    <li>It is advice only. Official results never change.</li>
                  </ul>
                </div>
              </article>
              <article className="lp-row lp-row--flip">
                <h3 data-reveal>The likely reason</h3>
                <div className="lp-row__body">
                  <div className="lp-row__pic" data-reveal style={i(1)}><CauseFragment /></div>
                  <ul data-reveal style={i(2)}>
                    <li>For every CO below target, it looks back at the prerequisite course outcomes.</li>
                    <li>It checks whether the same students were weak there too.</li>
                    <li>A prerequisite that shows no link is left out.</li>
                    <li>Each student’s earlier score on that outcome is one click away.</li>
                  </ul>
                </div>
              </article>
              <article className="lp-row">
                <h3 data-reveal>What if</h3>
                <div className="lp-row__body">
                  <div className="lp-row__pic" data-reveal style={i(1)}><WhatIfFragment /></div>
                  <ul data-reveal style={i(2)}>
                    <li>Try another target or other level cut-offs.</li>
                    <li>See which COs and POs would change level.</li>
                    <li>Nothing is saved: the official results stay as they are.</li>
                  </ul>
                </div>
              </article>
              <article className="lp-row lp-row--flip">
                <h3 data-reveal>The course file</h3>
                <div className="lp-row__body">
                  <div className="lp-row__pic" data-reveal style={i(1)}><CourseFileFragment /></div>
                  <ul data-reveal style={i(2)}>
                    <li>One PDF per class, ready to print.</li>
                    <li>How the levels are worked out, the course outcomes and the CO-PO map.</li>
                    <li>CO and PO attainment against target.</li>
                    <li>COs below target, how many students fell short, and why.</li>
                    <li>Final marks by band.</li>
                  </ul>
                </div>
              </article>
            </div>
          </div>
        </section>

        <section id="marks" className="lp-sec lp-wrap" aria-labelledby="marks-title">
          <div className="lp-grid"><MarksLedger /></div>
        </section>

        <section id="record" className="lp-sec lp-wrap lp-rec" aria-labelledby="record-title">
          <div className="lp-grid">
            <div className="lp-rec__head">
              <h2 id="record-title" data-reveal>Every change, on record</h2>
              <p data-reveal style={i(1)}>
                Each change goes into an audit log that shows if any entry is altered later. After signing in,
                the <b>How the system works</b> page lets evaluators replay what the database did for each action.
              </p>
            </div>
            <div className="lp-rec__cols" data-reveal style={i(2)}>
              <ul><li>Marks</li><li>Saved from a scan</li><li>Typed in the register</li><li>Locked</li><li>Unlocked, with the reason</li></ul>
              <ul><li>Class</li><li>Course outcomes</li><li>CO-PO map</li><li>Class list</li><li>Class added or removed</li></ul>
              <ul><li>Results</li><li>Computed</li><li>Cleared by an unlock</li></ul>
              <ul><li>For evaluators</li><li>Each action, step by step</li><li>The records it changed</li><li>A check that no entry was altered</li></ul>
            </div>
          </div>
        </section>

        <section id="team" className="lp-sec lp-wrap lp-about" aria-labelledby="team-title">
          <div className="lp-grid">
            <h2 id="team-title" data-reveal>Made at RVCE</h2>
            <p className="lp-about__lead" data-reveal style={i(1)}>
              A course project for Database Management Systems (CD252IA) in the Department of Information Science and
              Engineering, RV College of Engineering, Bengaluru.
            </p>
            <figure className="lp-about__photo" data-reveal style={i(2)}>
              <div className="lp-duo" style={{ height: '100%' }}>
                <img src={`${P}rv-college-campus.jpg`} alt="A path between palms on the RVCE campus" width={1600} height={1200} decoding="async" style={{ height: '100%' }} />
              </div>
              <figcaption className="lp-about__note">Built for the teachers of the department, to take the end-of-term arithmetic off their desks and give the same numbers every time.</figcaption>
            </figure>
            <div className="lp-about__side" data-reveal style={i(3)}>
              <div className="lp-team">
                <h3>The team</h3>
                <ul>
                  <li>Krish Vinay Agarwal<span>1RV24IS059</span></li>
                  <li>Krrish Agarwal<span>1RV24IS060</span></li>
                </ul>
              </div>
              <dl className="lp-facts">
                <div><dt>Course</dt><dd>DBMS (CD252IA)</dd></div>
                <div><dt>Department</dt><dd>Information Science and Engineering</dd></div>
                <div><dt>College</dt><dd>RV College of Engineering, Bengaluru</dd></div>
                <div><dt>Data</dt><dd>Synthetic demo classes</dd></div>
              </dl>
            </div>
          </div>
        </section>

        <section className="lp-cta lp-wrap is-field" aria-labelledby="cta-title">
          <h2 id="cta-title" data-reveal>Less arithmetic, more teaching</h2>
          <div className="lp-cta__foot">
            <p data-reveal style={i(1)}>Sign in with your staff ID to open your classes.</p>
            <Link className="lp-btn" to="/login" data-reveal style={i(2)}>Sign in <span className="arr" aria-hidden="true">→</span></Link>
          </div>
        </section>
      </main>

      <footer className="lp-foot lp-wrap" aria-label="About this page">
        <div className="lp-foot__cols">
          <ul><li>The project</li><li>DBMS (CD252IA) course project</li><li>Dept. of ISE, RV College of Engineering</li><li>Mysuru Road, Bengaluru</li></ul>
          <ul><li>On this page</li><li><a href="#how">How the system works</a></li><li><a href="#ideas">Three new ideas</a></li><li><a href="#marks">Final marks</a></li><li><Link to="/login">Sign in</Link></li></ul>
          <ul><li>Team</li><li>Krish Vinay Agarwal, 1RV24IS059</li><li>Krrish Agarwal, 1RV24IS060</li></ul>
          <ul>
            <li>Pictures, via Wikimedia Commons</li>
            <li><a href="https://commons.wikimedia.org/wiki/File:RV_College_Admin_block.JPG">RV College Admin block</a> and <a href="https://commons.wikimedia.org/wiki/File:RV_College_Campus.JPG">RV College Campus</a> by Rvian00, CC BY-SA 3.0, recoloured</li>
            <li><a href="https://commons.wikimedia.org/wiki/File:NCEA_exam_papers.JPG">NCEA exam papers</a> by Gabriel Pollard, CC BY-SA 2.5, recoloured</li>
            <li><a href="https://commons.wikimedia.org/w/index.php?curid=26984619">Document scanning with a ScanSnap S1500</a> by Ucheniitza, CC BY-SA 3.0, recoloured still</li>
          </ul>
        </div>
        <div>
          <svg className="lp-foot__word lp-foot__word--desk" viewBox="0 0 1000 120" role="img" aria-label="CO-PO Attainment">
            <text x="0" y="104" textLength="1000" lengthAdjust="spacingAndGlyphs" style={{ font: '600 132px var(--lp-font)', letterSpacing: '-0.04em' }}>CO-PO Attainment</text>
          </svg>
          <svg className="lp-foot__word lp-foot__word--phone" viewBox="0 0 1000 380" role="img" aria-label="CO-PO Attainment">
            <text x="0" y="168" textLength="560" lengthAdjust="spacingAndGlyphs" style={{ font: '600 200px var(--lp-font)' }}>CO-PO</text>
            <text x="0" y="360" textLength="1000" lengthAdjust="spacingAndGlyphs" style={{ font: '600 200px var(--lp-font)' }}>Attainment</text>
          </svg>
          <p className="lp-foot__legal">A student project. The demo classes and marks are synthetic; no real student data is used.</p>
        </div>
      </footer>
    </div>
  )
}
