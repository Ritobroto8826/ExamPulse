"""Score-card builder: focus chapters, class position and a standalone HTML report.

Pure functions only — no Streamlit imports — so the logic is unit-testable
without AppTest. Charts are built elsewhere (charts.py) and handed in as
already-rendered Plotly HTML fragments.

Visual language: academic navy + muted gold — restrained, document-like,
and identical between the in-app view and the downloadable file.
"""
from __future__ import annotations

import html
from datetime import date

import pandas as pd

from curriculum import class_label

FOCUS_THRESHOLD_DEFAULT = 70

# Report palette (shared with styles.css and charts.py).
NAVY = "#1E3A5F"
NAVY_SOFT = "#2D5280"
GOLD = "#B8860B"


# ---------------------------------------------------------------------------
# Focus topics
# ---------------------------------------------------------------------------

def focus_chapters(student_df: pd.DataFrame, threshold: int) -> list[dict]:
    """Chapters scored below the mastery threshold, weakest first.

    Only chapters the student has actually attempted are considered.
    Curriculum topics with no score yet are deliberately excluded — a report
    card lists what to improve, not a syllabus.
    """
    if student_df.empty:
        return []
    g = (student_df.groupby(["subject", "topic"])["score"]
         .agg(avg="mean", n="count").reset_index())
    weak = [{"subject": str(row.subject), "topic": str(row.topic),
             "avg": round(float(row.avg), 1), "n": int(row.n)}
            for row in g.itertuples(index=False)
            if row.avg < threshold]
    weak.sort(key=lambda w: (w["avg"], w["topic"]))
    return weak


def group_by_subject(weak: list[dict],
                     subject_avgs: dict[str, float] | None = None) -> list[dict]:
    """Group weak chapters under their subject, weakest subject first.

    ``subject_avgs`` carries each subject's overall average across *all* of
    the student's scores, so a block reads "Mathematics 62%" rather than the
    average of only the topics that happened to be weak.
    """
    avgs = subject_avgs or {}
    buckets: dict[str, list[dict]] = {}
    for w in weak:
        buckets.setdefault(str(w["subject"]), []).append(
            {"topic": str(w["topic"]), "avg": float(w["avg"]), "n": int(w["n"])})

    blocks: list[dict] = []
    for subject, topics in buckets.items():
        topics.sort(key=lambda t: (t["avg"], t["topic"]))
        avg = avgs.get(subject)
        blocks.append({"subject": subject,
                       "avg": round(float(avg), 1) if avg is not None else None,
                       "topics": topics})
    blocks.sort(key=lambda b: (b["avg"] is None,
                               b["avg"] if b["avg"] is not None else 0.0))
    return blocks


def _band(avg: float, threshold: int) -> tuple[str, str]:
    """(label, css class) for a topic's severity chip."""
    if avg < 40:
        return "Priority", "chip-priority"
    if avg < 60:
        return "Needs work", "chip-work"
    if avg < threshold:
        return "Below target", "chip-target"
    return "On track", "chip-ok"


def subject_cards_html(subjects: list[dict], threshold: int) -> str:
    """Nested subject → topic blocks, shared by the app view and the HTML file."""
    esc = html.escape
    if not subjects:
        return '<p class="muted">No chapter is below the threshold 🎉</p>'

    cards = []
    for block in subjects:
        avg = block.get("avg")
        avg_html = (f'<span class="subj-avg">{avg:.0f}%</span>' if avg is not None
                    else '<span class="subj-avg">—</span>')
        rows = []
        for t in block["topics"]:
            label, css = _band(float(t["avg"]), threshold)
            noun = "test" if int(t["n"]) == 1 else "tests"
            rows.append(
                '<div class="topic-row">'
                f'<span class="topic-name">{esc(t["topic"])}</span>'
                f'<span class="topic-meta">{t["avg"]:.0f}% · {t["n"]} {noun}</span>'
                f'<span class="chip {css}">{label}</span>'
                "</div>")
        cards.append(
            '<div class="subj-card">'
            '<div class="subj-head">'
            f'<span class="subj-name">{esc(block["subject"])}</span>'
            f"{avg_html}"
            "</div>"
            + "".join(rows) +
            "</div>")
    return "".join(cards)


# ---------------------------------------------------------------------------
# Marks grid, personal best, grades
# ---------------------------------------------------------------------------

GRADE_BANDS = ((90, "A+"), (80, "A"), (70, "B"), (60, "C"))


def grade(score: float | None) -> str:
    """Letter grade for a percentage. A+ ≥90 · A ≥80 · B ≥70 · C ≥60 · D <60."""
    if score is None or (isinstance(score, float) and pd.isna(score)):
        return "—"
    for floor, letter in GRADE_BANDS:
        if score >= floor:
            return letter
    return "D"


def marks_grid(student_df: pd.DataFrame) -> dict:
    """One row per test: date, name, kind, per-subject average, test average.

    Also carries the per-subject and overall averages so a single dict gives
    the renderer everything it needs — cells, gold "best" highlighting and
    the grade footer — without recomputing from the raw frame.
    """
    empty = {"subjects": [], "rows": [], "best": {},
             "subject_avgs": {}, "overall": None}
    if student_df is None or student_df.empty:
        return empty

    d = student_df.copy()
    d["exam_date"] = pd.to_datetime(d["exam_date"])
    by = ["exam_id", "exam_date"]
    for col in ("exam_name", "exam_kind"):
        if col in d.columns:
            by.append(col)

    subjects = sorted(str(s) for s in d["subject"].unique())
    cell = d.groupby(by + ["subject"])["score"].mean()
    overall = d.groupby(by)["score"].mean()

    rows: list[dict] = []
    for key, avg in overall.items():
        key = key if isinstance(key, tuple) else (key,)
        meta = dict(zip(by, key))
        scores: dict[str, float] = {}
        for subject in subjects:
            try:
                scores[subject] = round(float(cell.loc[key + (subject,)]), 1)
            except KeyError:
                continue                      # subject not tested in this exam
        rows.append({"exam_id": meta.get("exam_id"),
                     "date": pd.to_datetime(meta["exam_date"]),
                     "name": str(meta.get("exam_name") or ""),
                     "kind": str(meta.get("exam_kind") or ""),
                     "scores": scores,
                     "avg": round(float(avg), 1)})
    rows.sort(key=lambda r: (r["date"], r["exam_id"] or 0))

    best = {}
    for subject in subjects:
        values = [r["scores"][subject] for r in rows if subject in r["scores"]]
        if values:
            best[subject] = max(values)

    subject_avgs = {s: round(float(v), 1)
                    for s, v in d.groupby("subject")["score"].mean().items()}
    return {"subjects": subjects, "rows": rows, "best": best,
            "subject_avgs": subject_avgs,
            "overall": round(float(d["score"].mean()), 1)}


def personal_best(grid: dict) -> dict | None:
    """The single highest subject score in a test — the standout of the term."""
    best: dict | None = None
    for row in grid.get("rows", []):
        for subject, value in row["scores"].items():
            if best is None or value > best["score"]:
                best = {"score": value, "subject": subject,
                        "name": row.get("name") or "", "date": row["date"]}
    return best


def _stamp(value) -> str:
    return value.strftime("%d %b %Y") if hasattr(value, "strftime") else str(value)


def marks_grid_html(grid: dict) -> str:
    """Marks table shared by the app view and the downloadable file."""
    esc = html.escape
    rows = grid.get("rows", [])
    if not rows:
        return '<p class="muted">No tests recorded in this scope.</p>'

    subjects = grid["subjects"]
    best = grid.get("best", {})
    avgs = grid.get("subject_avgs", {})

    head = "".join(f"<th>{esc(s)}</th>" for s in subjects)
    body = []
    for row in rows:
        label = esc(row["name"]) or "Test"
        kind = (f'<span class="mg-kind">{esc(row["kind"])}</span>'
                if row.get("kind") else "")
        cells = []
        for subject in subjects:
            value = row["scores"].get(subject)
            if value is None:
                cells.append('<td class="mg-num mg-empty">—</td>')
            else:
                css = "mg-num mg-best" if best.get(subject) == value else "mg-num"
                cells.append(f'<td class="{css}">{value:.0f}</td>')
        body.append(
            "<tr>"
            f'<td class="mg-date">{esc(_stamp(row["date"]))}</td>'
            f'<td class="mg-name">{label}{kind}</td>'
            + "".join(cells)
            + f'<td class="mg-num mg-avg">{row["avg"]:.0f}</td>'
            "</tr>")

    foot = "".join(f'<td class="mg-num mg-grade">{grade(avgs.get(s))}</td>'
                   for s in subjects)
    overall = grid.get("overall")

    return (
        '<div class="mg-wrap"><table class="mg">'
        '<thead><tr><th class="mg-date">Date</th><th class="mg-name">Test</th>'
        f'{head}<th class="mg-num">Avg</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        '<tfoot><tr><td class="mg-date" colspan="2">Subject grade</td>'
        f'{foot}<td class="mg-num mg-grade">{grade(overall)}</td></tr></tfoot>'
        "</table></div>"
    )


def personal_best_html(best: dict | None) -> str:
    """One-line highlight above the marks grid."""
    if not best:
        return ""
    esc = html.escape
    name = esc(best.get("name") or "Test")
    return (
        '<div class="pb-strip">'
        '<span class="pb-tag">Personal best</span>'
        f'<span class="pb-score">{best["score"]:.0f}%</span>'
        f'<span class="pb-meta">{esc(best["subject"])} · {name} · '
        f'{esc(_stamp(best["date"]))}</span>'
        "</div>"
    )


def position_in_class(class_df: pd.DataFrame, student_id: int) -> tuple[int | None, int]:
    """(rank, class_size) by average score — highest average ranks first.

    Returns (None, 0) when the student has no scores in the scoped data.
    """
    if class_df.empty:
        return None, 0
    g = (class_df.groupby("student_id")["score"].mean()
         .sort_values(ascending=False))
    if int(student_id) not in g.index:
        return None, int(g.size)
    rank = int(g.index.get_loc(int(student_id))) + 1
    return rank, int(g.size)


def figures_to_html(figures: list, include_js: bool = False) -> str:
    """Render Plotly figures to HTML fragments (CDN plotly.js — no kaleido)."""
    from plotly.utils import PlotlyJSONEncoder  # noqa: F401  (import guard)
    parts = []
    for fig in figures:
        parts.append(fig.to_html(
            include_plotlyjs="cdn" if include_js and not parts else False,
            full_html=False,
            config={"displayModeBar": False, "responsive": True},
        ))
    return "\n".join(parts)


def build_html(*, student_name: str, class_level: int, batch: str,
               email: str | None, year_label: str, threshold: int,
               average: float | None, tests: int, rank: int | None,
               class_size: int, class_average: float | None,
               grid: dict, subjects: list[dict], remark: str,
               figures_html: str, generated_on: date | None = None) -> str:
    """Standalone score-card HTML: opens in any browser, prints to PDF."""
    esc = html.escape
    generated = (generated_on or date.today()).strftime("%d %b %Y")
    pill = ("Offline · no sign-in" if not email else esc(email))

    def kpi(label: str, value: str) -> str:
        return (f'<div class="kpi"><div class="kpi-label">{esc(label)}</div>'
                f'<div class="kpi-value">{value}</div></div>')

    kpis = "".join([
        kpi("Average", f"{average:.1f}%" if average is not None else "—"),
        kpi("Grade", grade(grid.get("overall"))),
        kpi("Tests taken", str(tests)),
        kpi("Position", f"{rank} / {class_size}" if rank else "—"),
        kpi("Class average", f"{class_average:.1f}%" if class_average is not None else "—"),
    ])

    marks_html = marks_grid_html(grid)
    best_html = personal_best_html(personal_best(grid))
    subjects_html = subject_cards_html(subjects, threshold)
    remark_html = (f"<p class='remark-text'>{esc(remark)}</p>" if remark.strip()
                   else "<p class='muted'>No remarks yet.</p>")
    chart_html = (f'<div class="chart">{figures_html}</div>' if figures_html.strip()
                  else '<p class="muted">No test data in this scope.</p>')

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Score Card · {esc(student_name)} · {esc(year_label)}</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
  :root {{
    --navy:#1E3A5F; --navy-soft:#2D5280; --gold:#B8860B;
    --ink:#1A2332; --muted:#64748B; --line:#E2E8F0;
    --soft:#F8FAFC; --bg:#fff;
    --priority-bg:#FEE2E2; --priority-ink:#B91C1C;
    --work-bg:#FEF3C7;    --work-ink:#92400E;
    --target-bg:#E0EAF6;  --target-ink:#1E3A5F;
    --ok-bg:#DCFCE7;      --ok-ink:#15803D;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:28px 20px; background:var(--bg); color:var(--ink);
          font:15px/1.55 "Segoe UI", system-ui, -apple-system, sans-serif; }}
  .card {{ max-width:860px; margin:0 auto; border:1px solid var(--line);
           border-radius:16px; overflow:hidden;
           box-shadow:0 1px 3px rgba(16,24,40,.06); }}
  header {{ padding:24px 28px; color:#fff;
            background:linear-gradient(135deg, var(--navy) 0%, var(--navy-soft) 100%); }}
  header h1 {{ margin:0 0 5px; font-size:25px; letter-spacing:.2px; font-weight:700; }}
  header .meta {{ opacity:.92; font-size:13.5px; }}
  header .pill {{ display:inline-block; margin-top:9px; padding:3px 11px;
                  border-radius:999px; background:rgba(255,255,255,.16);
                  border:1px solid rgba(255,255,255,.28); font-size:12px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(5,1fr); gap:11px;
           padding:20px 28px 6px; }}
  .kpi {{ background:#fff; border:1px solid var(--line); border-top:3px solid var(--gold);
          border-radius:11px; padding:11px 12px; text-align:center; }}
  .kpi-label {{ font-size:11px; text-transform:uppercase; letter-spacing:.7px;
                color:var(--muted); font-weight:600; }}
  .kpi-value {{ font-size:23px; font-weight:700; color:var(--navy); margin-top:3px;
                font-variant-numeric:tabular-nums; }}
  section {{ padding:14px 28px; }}
  h2 {{ font-size:12.5px; text-transform:uppercase; letter-spacing:.9px;
        color:var(--muted); margin:20px 0 10px; font-weight:700;
        border-left:3px solid var(--gold); padding-left:10px; }}
  .mg-wrap {{ border:1px solid var(--line); border-radius:12px; overflow:auto; }}
  .mg {{ width:100%; border-collapse:collapse; font-size:14px; background:#fff; }}
  .mg th, .mg td {{ padding:9px 12px; border-bottom:1px solid var(--line);
                    text-align:left; }}
  .mg thead th {{ background:var(--soft); font-size:11px; text-transform:uppercase;
                  letter-spacing:.6px; color:var(--muted); font-weight:700; }}
  .mg .mg-num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .mg .mg-date {{ color:var(--muted); font-size:13px; white-space:nowrap; }}
  .mg .mg-name {{ font-weight:600; }}
  .mg-kind {{ display:inline-block; margin-left:7px; padding:1px 7px;
              border-radius:999px; background:var(--soft); border:1px solid var(--line);
              color:var(--muted); font-size:10.5px; font-weight:600; }}
  .mg-best {{ background:#FDF6E3; color:#8A6508; font-weight:700; }}
  .mg-avg {{ font-weight:700; color:var(--navy); }}
  .mg-empty {{ color:var(--muted); }}
  .mg tfoot td {{ background:var(--soft); font-weight:700; border-bottom:none;
                  border-top:2px solid var(--navy); }}
  .mg tfoot .mg-grade {{ color:var(--navy); font-size:15px; }}
  .pb-strip {{ display:flex; align-items:center; gap:11px; flex-wrap:wrap;
               margin-top:12px; padding:11px 15px; border:1px solid var(--line);
               border-left:3px solid var(--gold); border-radius:10px;
               background:var(--soft); }}
  .pb-tag {{ font-size:10.5px; font-weight:700; letter-spacing:.8px;
             text-transform:uppercase; color:var(--muted); }}
  .pb-score {{ font-size:22px; font-weight:700; color:var(--gold);
               font-variant-numeric:tabular-nums; }}
  .pb-meta {{ color:var(--muted); font-size:13.5px; }}
  .chart {{ border:1px solid var(--line); border-radius:12px; padding:6px; }}
  .subj-card {{ border:1px solid var(--line); border-radius:12px; overflow:hidden;
                margin-bottom:12px; background:#fff; }}
  .subj-head {{ display:flex; justify-content:space-between; align-items:center;
                gap:10px; padding:10px 15px; color:#fff;
                background:linear-gradient(90deg, var(--navy), var(--navy-soft)); }}
  .subj-name {{ font-weight:650; font-size:14.5px; letter-spacing:.2px; }}
  .subj-avg {{ font-weight:700; font-size:13.5px; white-space:nowrap;
               font-variant-numeric:tabular-nums; background:var(--gold);
               color:#16142B; padding:3px 10px; border-radius:999px; }}
  .topic-row {{ display:flex; align-items:center; gap:12px; padding:10px 15px;
                border-top:1px solid var(--line); font-size:14px; }}
  .topic-name {{ flex:1; color:var(--ink); }}
  .topic-meta {{ color:var(--muted); font-size:13px; white-space:nowrap;
                 font-variant-numeric:tabular-nums; }}
  .chip {{ font-size:11px; font-weight:650; padding:3px 10px; border-radius:999px;
           white-space:nowrap; }}
  .chip-priority {{ background:var(--priority-bg); color:var(--priority-ink); }}
  .chip-work {{ background:var(--work-bg); color:var(--work-ink); }}
  .chip-target {{ background:var(--target-bg); color:var(--target-ink); }}
  .chip-ok {{ background:var(--ok-bg); color:var(--ok-ink); }}
  .remark-box {{ background:var(--soft); border:1px solid var(--line);
                 border-left:3px solid var(--gold); border-radius:12px;
                 padding:15px 17px; min-height:64px; }}
  .remark-text {{ margin:0; white-space:pre-wrap; }}
  .muted {{ color:var(--muted); font-style:italic; }}
  footer {{ padding:14px 28px 22px; color:var(--muted); font-size:12.5px;
            border-top:1px solid var(--line); margin-top:10px; }}
  @media (max-width:700px) {{
    .kpis {{ grid-template-columns:1fr 1fr; }}
    .kpis > :last-child {{ grid-column:span 2; }}
    .topic-row {{ flex-wrap:wrap; gap:7px; }}
    .mg th, .mg td {{ padding:8px 9px; font-size:13px; }}
  }}
  @media print {{
    body {{ padding:0; background:#fff; }}
    .card {{ border:none; border-radius:0; max-width:none; box-shadow:none; }}
    .subj-card, .kpi, .chart {{ break-inside:avoid; }}
    @page {{ margin:12mm; }}
  }}
</style>
</head>
<body>
<div class="card">
  <header>
    <h1>{esc(student_name)}</h1>
    <div class="meta">{esc(class_label(class_level))} · {esc(batch)} ·
      {esc(year_label)} · Report generated {esc(generated)}</div>
    <div class="pill">{pill}</div>
  </header>
  <div class="kpis">{kpis}</div>
  <section>
    <h2>Marks — every test this year</h2>
    {marks_html}
    {best_html}
  </section>
  <section>
    <h2>Test progress</h2>
    {chart_html}
  </section>
  <section>
    <h2>Topics to focus on — below {int(threshold)}% average</h2>
    {subjects_html}
  </section>
  <section>
    <h2>Teacher's remarks</h2>
    <div class="remark-box">{remark_html}</div>
  </section>
  <footer>Generated by ExamPulse · Bright Steps Tuition ·
    mastery threshold {int(threshold)}%</footer>
</div>
</body>
</html>"""
