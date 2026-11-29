"""Course file as a PDF: what a faculty member files for one class at the end of the term.

Built only from what the database holds, in this order: a cover block (course, code, section, term,
faculty), the course outcomes with their Bloom levels, the CO-PO map, CO attainment (level against
target), PO attainment, the COs below target with their likely reasons, and a summary of the final
marks (students per band). Drawn with PyMuPDF (already used for OCR) in one font family, FiraGO, an
open-licence Unicode font from pymupdf-fonts embedded in the PDF, so CO statements and names with
symbols (>=), curly quotes or Devanagari come out as written; a character FiraGO lacks is shown as
"?". Every page carries the course and a page number.
"""

from datetime import datetime, timezone

import fitz

A4_W, A4_H = 595.0, 842.0
MARGIN = 48.0
INK, MUTED, RULE = (0.07, 0.08, 0.09), (0.36, 0.37, 0.38), (0.85, 0.86, 0.87)
ACCENT, WARN, LIGHT = (0.106, 0.424, 0.502), (0.77, 0.40, 0.18), (0.94, 0.95, 0.96)
FONT, BOLD = "figo", "figbo"              # FiraGO regular and bold (pymupdf-fonts), embedded per page
_FONTS: dict[str, fitz.Font] = {}


def _font(name: str) -> fitz.Font:
    if name not in _FONTS:
        _FONTS[name] = fitz.Font(name)
    return _FONTS[name]


def _clean(text, font: str = FONT) -> str:
    """The text with any character the font cannot draw replaced by '?' (instead of a blank box)."""
    f = _font(font)
    return "".join(ch if ch in "\n " or f.has_glyph(ord(ch)) else "?" for ch in str(text))


def _length(text: str, font: str, size: float) -> float:
    return _font(font).text_length(text, fontsize=size)


class NoResults(ValueError):
    """The class has no computed attainment to report."""


# ---------------------------------------------------------------- data

TYPE_LABEL = {"QUIZ": "quiz", "TEST": "test", "SEE": "SEE"}
BANDS = ((90, "90-100"), (80, "80-89"), (70, "70-79"), (60, "60-69"), (50, "50-59"), (40, "40-49"),
         (0, "Below 40"))


def gather(conn, offering_id: int) -> dict:
    """Everything the report shows, read through the caller's session (row-level security applies)."""
    from api.services import results as res

    head = conn.execute("""
        SELECT o.offering_id, c.code, c.title, c.semester, c.credits, o.academic_year, o.term, o.section,
               f.name AS faculty, f.designation, d.name AS department,
               (SELECT count(*) FROM enrollment e WHERE e.offering_id = o.offering_id) AS enrolled
        FROM course_offering o JOIN course c USING (course_id)
        JOIN faculty f ON f.faculty_id = o.faculty_id JOIN department d ON d.dept_id = f.dept_id
        WHERE o.offering_id = %s""", (offering_id,)).fetchone()
    if not head:
        raise LookupError("Class not found")
    att = res.results(conn, offering_id)
    if not att["computed"]:
        raise NoResults("Compute the results first; the course file reports the computed results.")
    rules = att["rules"]
    below_target = {r["co_id"]: r["n"] for r in conn.execute("""
        SELECT s.co_id, count(*) FILTER (WHERE s.pct < %s) AS n
        FROM student_co_score_by_config s WHERE s.offering_id = %s AND s.config_id = %s GROUP BY s.co_id""",
                                                             (rules["target_pct"], offering_id, rules["config_id"]))}
    return {"head": head, "rules": rules, "cos": att["cos"], "pos": att["pos"], "map": att["map"],
            "weak": [c for c in att["cos"] if not c["met"]], "below_target": below_target,
            "computed_at": att["computed_at"], "bands": bands(res.final_marks(conn, offering_id)),
            "generated": datetime.now(timezone.utc)}


def bands(final: list[dict]) -> dict:
    """Students per band of the final total (as a % of the marks counted so far)."""
    counts = {label: 0 for _, label in BANDS}
    for st in final:
        if st["total"] is None or not st["out_of"]:
            continue
        pct = 100 * float(st["total"]) / float(st["out_of"])
        counts[next(label for low, label in BANDS if pct >= low)] += 1
    complete = all(st["out_of"] is not None and float(st["out_of"]) >= 100 for st in final)
    return {"counts": counts, "students": sum(counts.values()), "complete": complete}


# ---------------------------------------------------------------- layout

def _fmt(v, digits=2) -> str:
    return "-" if v is None else f"{float(v):.{digits}f}"


def _wrap(text: str, width: float, size: float, font: str = FONT) -> list[str]:
    lines, line = [], ""
    for word in _clean(text, font).split():
        trial = f"{line} {word}".strip()
        if _length(trial, font, size) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


class _Writer:
    def __init__(self, title: str):
        self.doc = fitz.open()
        self.title = title
        self.page = None
        self.y = 0.0
        self._new_page()

    def _new_page(self):
        self.page = self.doc.new_page(width=A4_W, height=A4_H)
        for name in (FONT, BOLD):
            self.page.insert_font(fontname=name, fontbuffer=_font(name).buffer)
        self.y = MARGIN

    def need(self, h: float):
        if self.y + h > A4_H - MARGIN - 18:
            self._new_page()

    def text(self, s: str, size=10.0, font=FONT, color=INK, gap=4.0, width=None, x=MARGIN):
        lines = _wrap(s, width or (A4_W - 2 * MARGIN), size, font)
        for ln in lines:
            self.need(size * 1.35)
            self.page.insert_text((x, self.y + size), ln, fontsize=size, fontname=font, color=color)
            self.y += size * 1.35
        self.y += gap

    def heading(self, s: str):
        self.need(40)
        self.y += 8
        self.text(s, 13, BOLD, gap=2)
        self.page.draw_line((MARGIN, self.y), (A4_W - MARGIN, self.y), color=RULE, width=0.6)
        self.y += 8

    def box(self, rows: list[tuple[str, str]], size: float = 10.0):
        """A framed two-column block (label, value), used for the cover."""
        label_w = 130.0
        width = A4_W - 2 * MARGIN
        lines = [_wrap(v, width - label_w - 16, size) or [""] for _, v in rows]
        h = sum(len(ls) for ls in lines) * size * 1.5 + 16
        self.need(h)
        top = self.y
        self.page.draw_rect(fitz.Rect(MARGIN, top, A4_W - MARGIN, top + h), color=RULE, fill=LIGHT, width=0.8)
        y = top + 8
        for (label, _), ls in zip(rows, lines):
            self.page.insert_text((MARGIN + 10, y + size), _clean(label, BOLD), fontsize=size, fontname=BOLD,
                                  color=MUTED)
            for ln in ls:
                self.page.insert_text((MARGIN + label_w, y + size), ln, fontsize=size, fontname=FONT, color=INK)
                y += size * 1.5
        self.y = top + h + 8

    def table(self, cols: list[tuple[str, float, str]], rows: list[list[str]], size=8.5):
        """cols: (header, width share, 'l' or 'r'). Long cells wrap; the header repeats on a new page."""
        total = A4_W - 2 * MARGIN
        widths = [w * total for _, w, _ in cols]

        header = [c for c, _, _ in cols]

        def draw_row(cells, font, fill=None):
            wrapped = [_wrap(c, w - 8, size, font) or [""] for c, w in zip(cells, widths)]
            h = max(len(w) for w in wrapped) * size * 1.3 + 6
            page = self.page
            self.need(h)
            if self.page is not page and cells is not header:   # continued on a new page: header again
                draw_row(header, BOLD, LIGHT)
            if fill:
                self.page.draw_rect(fitz.Rect(MARGIN, self.y, A4_W - MARGIN, self.y + h), color=None, fill=fill)
            x = MARGIN
            for lines, w, (_, _, align) in zip(wrapped, widths, cols):
                for i, ln in enumerate(lines):
                    tx = x + 4 if align == "l" else x + w - 4 - _length(ln, font, size)
                    self.page.insert_text((tx, self.y + 3 + size + i * size * 1.3), ln, fontsize=size,
                                          fontname=font, color=INK)
                x += w
            self.y += h
            self.page.draw_line((MARGIN, self.y), (A4_W - MARGIN, self.y), color=RULE, width=0.4)
            return h

        draw_row(header, BOLD, LIGHT)
        for r in rows:
            draw_row(r, FONT)
        self.y += 8

    def bars(self, items: list[tuple[str, float, float]], top: float = 3.0, caption: str = ""):
        """Horizontal bars (label, value, target) on a 0..top scale, target marked."""
        row, label_w = 16.0, 70.0
        h = len(items) * row + 26
        self.need(h)
        x0 = MARGIN + label_w
        span = A4_W - 2 * MARGIN - label_w - 40
        for t in range(int(top) + 1):
            gx = x0 + span * t / top
            self.page.draw_line((gx, self.y), (gx, self.y + len(items) * row), color=RULE, width=0.4)
            self.page.insert_text((gx - 3, self.y + len(items) * row + 10), str(t), fontsize=7, fontname=FONT, color=MUTED)
        for i, (label, value, target) in enumerate(items):
            y = self.y + i * row
            self.page.insert_text((MARGIN, y + 11), _clean(label), fontsize=8.5, fontname=FONT, color=INK)
            w = span * max(0.0, min(value, top)) / top
            colour = ACCENT if value >= target else WARN
            if w > 0:
                self.page.draw_rect(fitz.Rect(x0, y + 3, x0 + w, y + row - 3), color=None, fill=colour)
            self.page.insert_text((x0 + w + 4, y + 11), f"{value:.2f}", fontsize=8, fontname=FONT, color=INK)
            tx = x0 + span * min(target, top) / top
            self.page.draw_line((tx, y + 1), (tx, y + row - 1), color=INK, width=1.2, dashes="[2 2] 0")
        self.y += len(items) * row + 16
        if caption:
            self.text(caption, 7.5, color=MUTED, gap=6)

    def finish(self) -> bytes:
        n = len(self.doc)
        for i, page in enumerate(self.doc, start=1):
            page.insert_text((MARGIN, A4_H - MARGIN + 18), _clean(self.title), fontsize=7.5, fontname=FONT, color=MUTED)
            label = f"Page {i} of {n}"
            page.insert_text((A4_W - MARGIN - _length(label, FONT, 7.5), A4_H - MARGIN + 18),
                             label, fontsize=7.5, fontname=FONT, color=MUTED)
        self.doc.subset_fonts()           # keep only the glyphs used (about 850 KB down to tens of KB)
        return self.doc.tobytes(deflate=True, garbage=3)


def _weights(r: dict) -> str:
    order = list(TYPE_LABEL)
    w = r["component_weights"] or {}
    ranked = sorted(w.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order))
    return ", ".join(f"{TYPE_LABEL.get(k, k)} {v}%" for k, v in ranked)


def _cover(w: _Writer, d: dict) -> None:
    h = d["head"]
    rows = [("Course", f"{h['title']} ({h['code']})"),
            ("Semester and credits", f"Semester {h['semester']}, {_fmt(h['credits'], 1)} credits"),
            ("Term", f"{h['academic_year']}, {h['term']} term, section {h['section']}"),
            ("Faculty", f"{h['faculty']}, {h['designation']}"),
            ("Department", h["department"]),
            ("Students", str(h["enrolled"]))]
    w.text("Course file", 20, BOLD, color=ACCENT, gap=2)
    w.text(f"{h['code']} {h['title']}", 13, BOLD, gap=8)
    w.box(rows)
    w.text(f"Results computed on {d['computed_at']:%d %b %Y}. Prepared on {d['generated']:%d %b %Y}.",
           8.5, color=MUTED, gap=6)


def _rules(w: _Writer, r: dict) -> None:
    w.heading("How the levels are worked out")
    w.text(f"A student attains a CO with a score of at least {_fmt(r['target_pct'], 0)}% on the questions that test it "
           f"(weights: {_weights(r)}; each student's best {r['cie_best_of']} CIEs count). A CO is at level 3 when at "
           f"least {_fmt(r['l3_pct'], 0)}% of the class attains it, level 2 at {_fmt(r['l2_pct'], 0)}%, level 1 at "
           f"{_fmt(r['l1_pct'], 0)}%, otherwise 0. A PO's value is the average of its COs' levels weighted by the "
           f"CO-PO strength. Targets: level {_fmt(r['co_target_level'])} for a CO and {_fmt(r['po_target_level'])} "
           "for a PO.", 9.5)


def _outcomes(w: _Writer, cos: list[dict]) -> None:
    w.heading("Course outcomes")
    w.table([("CO", 0.08, "l"), ("Statement", 0.74, "l"), ("Bloom level", 0.18, "r")],
            [[f"CO{c['co_number']}", c["statement"], f"L{c['bloom_level']}"] for c in cos])


def _co_po_map(w: _Writer, cos: list[dict], co_map: list[dict]) -> None:
    w.heading("CO-PO map")
    codes = list(dict.fromkeys(m["code"] for m in co_map))
    if not codes:
        w.text("No CO is mapped to a PO.", 9.5)
        return
    cell = {(m["co_number"], m["code"]): str(m["strength"]) for m in co_map}
    share = 0.9 / len(codes)
    w.table([("CO", 0.1, "l")] + [(code, share, "r") for code in codes],
            [[f"CO{c['co_number']}"] + [cell.get((c["co_number"], code), "-") for code in codes] for c in cos])
    w.text("3 = strong, 2 = moderate, 1 = slight link; - = not mapped.", 7.5, color=MUTED, gap=6)


def _co_attainment(w: _Writer, cos: list[dict]) -> None:
    w.heading("CO attainment")
    w.table([("CO", 0.1, "l"), ("Students", 0.15, "r"), ("Attained the CO", 0.22, "r"), ("Level", 0.15, "r"),
             ("Target", 0.15, "r"), ("Target met", 0.23, "r")],
            [[f"CO{c['co_number']}", str(c["students"]), f"{_fmt(c['pct_attained'], 1)}%", str(c["level"]),
              _fmt(c["target"]), "Yes" if c["met"] else "No"] for c in cos])
    w.bars([(f"CO{c['co_number']}", float(c["level"]), float(c["target"])) for c in cos],
           caption="CO level (0-3); the dashed mark is the target. Teal meets the target, orange does not.")


def _po_attainment(w: _Writer, pos: list[dict]) -> None:
    w.heading("PO attainment")
    w.table([("PO", 0.1, "l"), ("Statement", 0.52, "l"), ("Value", 0.12, "r"), ("Target", 0.12, "r"),
             ("Target met", 0.14, "r")],
            [[p["code"], p["statement"], _fmt(p["attainment"]), _fmt(p["target"]), "Yes" if p["met"] else "No"]
             for p in pos])
    w.bars([(p["code"], float(p["attainment"]), float(p["target"])) for p in pos],
           caption="PO value for this class (0-3); the dashed mark is the target.")


def _below_target(w: _Writer, d: dict) -> None:
    r = d["rules"]
    w.heading("COs below target")
    if not d["weak"]:
        w.text("Every CO met its target.", 9.5)
        return
    indent = {"x": MARGIN + 12, "width": A4_W - 2 * MARGIN - 12, "gap": 2}
    for c in d["weak"]:
        n = d["below_target"].get(c["co_id"], 0)
        w.text(f"CO{c['co_number']}: level {c['level']} against a target of {_fmt(c['target'])}; "
               f"{n} of {c['students']} students scored below {_fmt(r['target_pct'], 0)}%.", 9.5, BOLD, gap=2)
        for k in c["likely_causes"]:
            w.text(f"Likely reason: weak {k['course_code']} CO{k['co_number']} ({k['statement']}); students who "
                   f"scored low there also scored low here (r = {_fmt(k['correlation'])}, {k['n']} students).",
                   9, **indent)
        if not c["likely_causes"]:
            w.text("No earlier course outcome shows a strong enough link to name a likely reason.", 9,
                   color=MUTED, **indent)
        w.y += 4
    w.text("Likely reasons come from how the same students scored in earlier courses; they are pointers for "
           "review, not proof.", 7.5, color=MUTED, gap=6)


def _final_summary(w: _Writer, d: dict) -> None:
    b, r = d["bands"], d["rules"]
    w.heading("Final marks")
    w.text(f"Final total out of 100: best {r['cie_best_of']} CIEs {_fmt(r['total_cie_weight'], 0)}, EL "
           f"{_fmt(r['total_el_weight'], 0)}, SEE {_fmt(r['total_see_weight'], 0)}. Absent counts as zero.", 9.5)
    if not b["complete"]:
        w.text("Some marks are not in yet, so totals are shown as a share of the marks counted so far.", 8.5,
               color=MUTED)
    total = b["students"] or 1
    w.table([("Final total (%)", 0.4, "l"), ("Students", 0.3, "r"), ("Share of class", 0.3, "r")],
            [[label, str(n), f"{100 * n / total:.0f}%"] for label, n in b["counts"].items()]
            + [["All students", str(b["students"]), "100%" if b["students"] else "-"]])


def render(d: dict) -> bytes:
    h = d["head"]
    w = _Writer(f"{h['code']} {h['title']} - course file - {h['academic_year']} {h['term']} term, section {h['section']}")
    _cover(w, d)
    _rules(w, d["rules"])
    _outcomes(w, d["cos"])
    _co_po_map(w, d["cos"], d["map"])
    _co_attainment(w, d["cos"])
    _po_attainment(w, d["pos"])
    _below_target(w, d)
    _final_summary(w, d)
    return w.finish()
