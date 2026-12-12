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
               subjects: list[dict], remark: str, figures_html: str,
               generated_on: date | None = None) -> str:
    """Standalone score-card HTML: opens in any browser, prints to PDF."""
    esc = html.escape
    generated = (generated_on or date.today()).strftime("%d %b %Y")
    pill = ("Offline · no sign-in" if not email else esc(email))

    def kpi(label: str, value: str) -> str:
        return (f'<div class="kpi"><div class="kpi-label">{esc(label)}</div>'
                f'<div class="kpi-value">{value}</div></div>')

    kpis = "".join([
        kpi("Average", f"{average:.1f}%" if average is not None else "—"),
        kpi("Tests taken", str(tests)),
        kpi("Position", f"{rank} / {class_size}" if rank else "—"),
        kpi("Class average", f"{class_average:.1f}%" if class_average is not None else "—"),
    ])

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
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:11px;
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
  .chart {{ border:1px solid var(--line); border-radius:12px; padding:6px; }}
  .subj-card {{ border:1px solid var(--line); border-radius:12px; overflow:hidden;
                margin-bottom:12px; background:#fff; }}
  .subj-head {{ display:flex; justify-content:space-between; align-items:center;
                gap:10px; padding:10px 15px; color:#fff;
                background:linear-gradient(90deg, var(--navy), var(--navy-soft)); }}
  .subj-name {{ font-weight:650; font-size:14.5px; letter-spacing:.2px; }}
  .subj-avg {{ font-weight:700; font-size:13.5px; white-space:nowrap;
               font-variant-numeric:tabular-nums; background:var(--gold);
               color:#fff; padding:3px 10px; border-radius:999px; }}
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
    .topic-row {{ flex-wrap:wrap; gap:7px; }}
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
