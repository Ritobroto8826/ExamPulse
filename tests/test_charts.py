"""Chart colours must match their legends (dashboard "Score performance")."""
import unittest

import pandas as pd

from charts import score_bar_chart, student_comparison_chart
from theme import palette


class StudentComparisonLabelTests(unittest.TestCase):
    def test_names_are_axis_labels_in_full_contrast_ink(self):
        # Regression: names were plot annotations floating on the bar tops,
        # where muted-on-teal (~2.5:1) swallowed them. They must render as
        # y-axis gutter labels in full-contrast ink, with no annotations left
        # to land on a bar.
        df = pd.DataFrame([
            {"student_id": 1, "student_name": "Asha Verma",
             "batch": "Class X", "score": 92.5},
            {"student_id": 2, "student_name": "Rohit Sen",
             "batch": "Class X", "score": 74.0},
        ])
        for theme in ("light", "dark"):
            fig = student_comparison_chart(df, student_id=2, theme=theme)
            p = palette(theme)
            yaxis = fig.layout.yaxis
            self.assertTrue(yaxis.showticklabels, f"{theme}: names must show")
            self.assertEqual(list(yaxis.tickvals),
                             ["student-1", "student-2"], theme)
            self.assertEqual(
                list(yaxis.ticktext),
                ["Asha Verma · Class X", "Rohit Sen · Class X (You)"],
                theme,
            )
            self.assertEqual(yaxis.tickfont.color.upper(), p["ink"].upper(),
                             f"{theme}: names must use full-contrast ink")
            self.assertFalse(fig.layout.annotations,
                             f"{theme}: no floating annotations on the bars")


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
