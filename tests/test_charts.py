"""Chart colours must match their legends (dashboard "Score performance")."""
import unittest

import pandas as pd

from charts import score_bar_chart, student_comparison_chart
from theme import palette


def _contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two hex colours."""
    def lum(h: str) -> float:
        h = h.lstrip("#")
        vals = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        vals = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
                for v in vals]
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class StudentComparisonLabelTests(unittest.TestCase):
    def test_names_sit_inside_bars_with_auto_contrast_text(self):
        # Names render INSIDE their bars (owner request) in per-bar
        # auto-contrast text — the original bug was low-contrast text
        # against the bar colour, so lock the ratio at >= 4.5:1.
        df = pd.DataFrame([
            {"student_id": 1, "student_name": "Asha Verma",
             "batch": "Class X", "score": 92.5},
            {"student_id": 2, "student_name": "Rohit Sen",
             "batch": "Class X", "score": 74.0},
        ])
        for theme in ("light", "dark"):
            fig = student_comparison_chart(df, student_id=2, theme=theme)
            yaxis = fig.layout.yaxis
            self.assertFalse(yaxis.showticklabels,
                             f"{theme}: names moved into the bars, not the gutter")
            anns = list(fig.layout.annotations or [])
            self.assertEqual(len(anns), 2, f"{theme}: one label per bar")
            self.assertEqual([a.text for a in anns],
                             ["Asha Verma", "Rohit Sen (You)"], theme)
            self.assertEqual([a.y for a in anns],
                             ["student-1", "student-2"], theme)
            bar_colors = list(fig.data[0].marker.color)
            for ann, bar in zip(anns, bar_colors):
                self.assertEqual(ann.valign, "middle", theme)
                self.assertGreaterEqual(ann.x, 0, theme)
                self.assertLess(ann.x, 5, f"{theme}: label starts inside the bar")
                self.assertGreaterEqual(
                    _contrast(ann.font.color, bar), 4.5,
                    f"{theme}: {ann.font.color} on {bar} must stay readable",
                )
            # Hover still carries the batch context.
            self.assertIn("Class X", fig.data[0].customdata[0], theme)


class ScoreBarColorTests(unittest.TestCase):
    def test_mastery_bars_are_green_and_weak_bars_red(self):
        # The dashboard legend promises green = at mastery, red = below;
        # bars that render violet break that contract (regression from the
        # lively-palette pass, which recoloured the legend dot only).
        df = pd.DataFrame([
            {"exam_date": "2026-11-23", "score": 40.0},
            {"exam_date": "2026-11-30", "score": 76.0},
        ])
        for theme in ("light", "dark"):
            fig = score_bar_chart(df, "Weekly", threshold=70, theme=theme)
            p = palette(theme)
            by_value = dict(zip(fig.data[0].y, fig.data[0].marker.color))
            self.assertEqual(by_value[76.0], p["green"],
                             f"{theme}: at-mastery bar must match the green legend dot")
            self.assertEqual(by_value[40.0], p["coral"],
                             f"{theme}: below-mastery bar must match the red legend dot")


if __name__ == "__main__":
    unittest.main()
