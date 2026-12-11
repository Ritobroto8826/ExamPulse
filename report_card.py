"""Score-card builder: focus chapters, class position and a standalone HTML report.

Pure functions only — no Streamlit imports — so the logic is unit-testable
without AppTest. Charts are built elsewhere (charts.py) and handed in as
already-rendered Plotly HTML fragments.
"""
from __future__ import annotations

import html
from datetime import date

import pandas as pd

from curriculum import CURRICULUM, chapters_for, class_label

FOCUS_THRESHOLD_DEFAULT = 70


def focus_chapters(student_df: pd.DataFrame, class_level: int,
                   threshold: int) -> dict[str, list[dict]]:
    """Two lists a student should work on:

    - ``weak``: scored chapters averaging below the threshold (weakest first)
    - ``untested``: curriculum chapters for this class with no scores yet
    """
    weak: list[dict] = []
    attempted: set[tuple[str, str]] = set()
    if not student_df.empty:
        g = (student_df.groupby(["subject", "topic"])["score"]
             .agg(avg="mean", n="count")
             .reset_index())
        for row in g.itertuples(index=False):
            attempted.add((row.subject, row.topic))
            if row.avg < threshold:
                weak.append({"subject": row.subject, "topic": row.topic,
                             "avg": round(float(row.avg), 1),
                             "n": int(row.n)})
        weak.sort(key=lambda w: (w["avg"], w["topic"]))
    untested: list[dict] = []
    for subject, chapters in CURRICULUM.get(int(class_level), {}).items():
        for chapter in chapters:
            if (subject, chapter) not in attempted:
                untested.append({"subject": subject, "topic": chapter})
    untested.sort(key=lambda u: (u["subject"], u["topic"]))
    return {"weak": weak, "untested": untested}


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
               weak: list[dict], untested: list[dict],
               remark: str, figures_html: str,
               generated_on: date | None = None) -> str:
    """Standalone score-card HTML: opens in any browser, prints to PDF."""
    esc = html.escape
    generated = (generated_on or date.today()).strftime("%d %b %Y")
    pill = ("Offline · no sign-in" if not email
            else esc(email))

    def kpi(label: str, value: str) -> str:
        return (f'<div class="kpi"><div class="kpi-label">{esc(label)}</div>'
                f'<div class="kpi-value">{value}</div></div>')

    kpis = "".join([
        kpi("Average", f"{average:.1f}%" if average is not None else "—"),
        kpi("Tests taken", str(tests)),
        kpi("Position", f"{rank} / {class_size}" if rank else "—"),
        kpi("Class average", f"{class_average:.1f}%" if class_average else "—"),
    ])

    weak_rows = "".join(
        f"<tr><td>{esc(w['subject'])}</td><td>{esc(w['topic'])}</td>"
        f"<td class='num'>{w['avg']:.1f}%</td><td class='num'>{w['n']}</td></tr>"
        for w in weak
    ) or '<tr><td colspan="4" class="muted">No chapter is below the threshold 🎉</td></tr>'

    untested_items = "".join(
        f"<li><span class='subj'>{esc(u['subject'])}</span> {esc(u['topic'])}</li>"
        for u in untested
    ) or '<li class="muted">Every curriculum chapter has been tested.</li>'

    remark_html = (f"<p class='remark-text'>{esc(remark)}</p>" if remark.strip()
                   else "<p class='muted'>No remarks yet.</p>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Score Card · {esc(student_name)} · {esc(year_label)}</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
  :root {{ --ink:#16142B; --muted:#6b6880; --line:#e6e3f5; --accent:#5b4bd8;
           --soft:#f4f2ff; --warn:#c2410c; --bg:#fff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:28px 20px; background:var(--bg); color:var(--ink);
          font:15px/1.55 "Segoe UI", system-ui, -apple-system, sans-serif; }}
  .card {{ max-width:860px; margin:0 auto; border:1px solid var(--line);
           border-radius:16px; overflow:hidden; }}
  header {{ padding:22px 26px; background:linear-gradient(135deg,#5b4bd8,#7c6cf0);
            color:#fff; }}
  header h1 {{ margin:0 0 4px; font-size:24px; letter-spacing:.2px; }}
  header .meta {{ opacity:.92; font-size:13.5px; }}
  header .pill {{ display:inline-block; margin-top:8px; padding:2px 10px;
           border-radius:999px; background:rgba(255,255,255,.18); font-size:12px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px;
           padding:18px 26px 6px; }}
  .kpi {{ background:var(--soft); border:1px solid var(--line); border-radius:12px;
          padding:10px 12px; text-align:center; }}
  .kpi-label {{ font-size:11.5px; text-transform:uppercase; letter-spacing:.6px;
                color:var(--muted); }}
  .kpi-value {{ font-size:22px; font-weight:700; color:var(--accent); }}
  section {{ padding:14px 26px; }}
  h2 {{ font-size:14px; text-transform:uppercase; letter-spacing:.8px;
        color:var(--muted); margin:18px 0 8px; }}
  .charts {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  .charts > div {{ border:1px solid var(--line); border-radius:12px; padding:6px; }}
  .focus {{ display:grid; grid-template-columns:1.2fr 1fr; gap:16px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ text-align:left; padding:7px 9px; border-bottom:1px solid var(--line); }}
  th {{ font-size:11.5px; text-transform:uppercase; letter-spacing:.5px;
        color:var(--muted); }}
  td.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  td:first-child {{ color:var(--muted); font-size:13px; }}
  ul {{ margin:6px 0; padding-left:18px; }}
  li {{ margin:4px 0; }}
  .subj {{ display:inline-block; min-width:96px; color:var(--muted); font-size:12.5px; }}
  .remark-box {{ background:#fffbea; border:1px solid #f3e3b3; border-radius:12px;
                 padding:14px 16px; min-height:64px; }}
  .remark-text {{ margin:0; white-space:pre-wrap; }}
  .muted {{ color:var(--muted); font-style:italic; }}
  footer {{ padding:12px 26px 20px; color:var(--muted); font-size:12.5px;
            border-top:1px solid var(--line); margin-top:8px; }}
  @media (max-width:700px) {{
    .kpis, .charts, .focus {{ grid-template-columns:1fr 1fr; }}
  }}
  @media print {{
    body {{ padding:0; }}
    .card {{ border:none; border-radius:0; max-width:none; }}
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
    <h2>Performance</h2>
    <div class="charts">{figures_html}</div>
  </section>
  <section>
    <h2>Focus chapters — below {int(threshold)}% average</h2>
    <div class="focus">
      <div>
        <table>
          <thead><tr><th>Subject</th><th>Chapter</th>
            <th class="num">Avg</th><th class="num">Tests</th></tr></thead>
          <tbody>{weak_rows}</tbody>
        </table>
      </div>
      <div>
        <h2 style="margin-top:0">Not yet tested</h2>
        <ul>{untested_items}</ul>
      </div>
    </div>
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
