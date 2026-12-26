import os
import shutil
import tempfile
import unittest

from streamhdr import look
from streamhdr.look import Look

NEUTRAL = Look(50, 50, 50, 200)


def parse(text):
    lines = text.strip().splitlines()
    size = int(lines[1].split()[1])
    rows = [[float(v) for v in line.split()] for line in lines[2:]]
    return size, rows


def cell(rows, size, red, green, blue):
    return rows[(blue * size + green) * size + red]


class LutTests(unittest.TestCase):
    def test_header_and_size(self):
        text = look.lut_text(1.0)
        self.assertIn("LUT_3D_SIZE 17", text)
        size, rows = parse(text)
        self.assertEqual(size, 17)
        self.assertEqual(len(rows), 17 ** 3)

    def test_identity_lut_matches_grid(self):
        size, rows = parse(look.lut_text(1.0))
        worst = 0.0
        for blue in range(size):
            for green in range(size):
                for red in range(size):
                    got = cell(rows, size, red, green, blue)
                    for value, want in zip(got, (red / 16, green / 16, blue / 16)):
                        worst = max(worst, abs(value - want))
        self.assertLess(worst, 1e-5)

    def test_zero_saturation_is_gray(self):
        _, rows = parse(look.lut_text(0.0))
        for row in rows:
            self.assertAlmostEqual(row[0], row[1], places=5)
            self.assertAlmostEqual(row[1], row[2], places=5)

    def test_gray_axis_is_unchanged_at_any_saturation(self):
        size, rows = parse(look.lut_text(1.5))
        for index in range(size):
            for value in cell(rows, size, index, index, index):
                self.assertAlmostEqual(value, index / 16, places=4)

    def test_boost_keeps_luminance_and_increases_chroma(self):
        # A mildly colored cell (9, 8, 7): boosting it does not push any channel below zero,
        # so luminance must be unchanged. Strongly colored cells clip at zero by design.
        size, base = parse(look.lut_text(1.0))
        _, boosted = parse(look.lut_text(1.5))
        before, after = cell(base, size, 9, 8, 7), cell(boosted, size, 9, 8, 7)
        luma = lambda rgb: look.luminance([look.decode_pq(v) for v in rgb])
        self.assertAlmostEqual(luma(after) / luma(before), 1.0, places=3)
        self.assertGreater(max(after) - min(after), max(before) - min(before))

    def test_values_stay_in_range_at_extremes(self):
        for kwargs in (
            dict(saturation=2.0, contrast=2.0, gamma=0.5),
            dict(saturation=2.0, contrast=0.0, gamma=2.0),
            dict(saturation=0.0, contrast=2.0, gamma=2.0),
        ):
            _, rows = parse(look.lut_text(**kwargs))
            for row in rows:
                for value in row:
                    self.assertGreaterEqual(value, 0.0)
                    self.assertLessEqual(value, 1.0)


class ToneTests(unittest.TestCase):
    PIVOT = 200.0

    def test_neutral_values_change_nothing(self):
        for nits in (0.5, 50.0, 200.0, 1000.0):
            self.assertAlmostEqual(look.tone(nits, 1.0, 1.0, self.PIVOT), nits)

    def test_contrast_keeps_black_the_mid_tone_and_the_peak(self):
        middle = self.PIVOT * look.CONTRAST_PIVOT_RATIO
        for contrast in (0.5, 1.5, 2.0):
            for nits in (middle, 1100.0, 3000.0):
                self.assertAlmostEqual(look.tone(nits, contrast, 1.0, self.PIVOT, 1100.0), nits, places=2)
            self.assertEqual(look.tone(0.0, contrast, 1.0, self.PIVOT, 1100.0), 0.0)

    def test_contrast_darkens_below_and_brightens_above_the_mid_tone(self):
        for nits in (2.0, 10.0):
            self.assertLess(look.tone(nits, 1.5, 1.0, self.PIVOT), nits)
            self.assertGreater(look.tone(nits, 0.5, 1.0, self.PIVOT), nits)
        for nits in (60.0, self.PIVOT, 600.0):
            self.assertGreater(look.tone(nits, 1.5, 1.0, self.PIVOT), nits)
            self.assertLess(look.tone(nits, 0.5, 1.0, self.PIVOT), nits)

    def test_full_contrast_is_strong(self):
        self.assertLess(look.tone(10.0, 2.0, 1.0, self.PIVOT, 1100.0), 2.0)
        self.assertGreater(look.tone(200.0, 2.0, 1.0, self.PIVOT, 1100.0), 600.0)

    def test_every_contrast_step_changes_the_picture_by_about_the_same_amount(self):
        low, high = look.encode_pq(0.5), look.encode_pq(400.0)
        tones = [look.decode_pq(low + (high - low) * i / 100) for i in range(101)]

        def change(setting):
            return sum(abs(look.encode_pq(look.tone(n, setting / 50.0, 1.0, self.PIVOT, 1107.0)) - look.encode_pq(n)) for n in tones) / len(tones)

        step = change(0) / 50
        for setting in range(0, 101):
            self.assertAlmostEqual(change(setting) / step, abs(setting - 50), delta=1.0, msg=str(setting))

    def test_contrast_stays_in_order_up_to_the_peak(self):
        for contrast in (0.05, 0.5, 1.5, 2.0):
            values = [look.tone(n, contrast, 1.0, self.PIVOT, 1100.0) for n in (0.1, 1, 10, 26, 100, 400, 1000, 1100)]
            rounded = [round(value, 3) for value in values]
            self.assertEqual(rounded, sorted(rounded))
            self.assertLessEqual(values[-1], 1100.01)

    def test_zero_contrast_collapses_to_the_pivot(self):
        self.assertAlmostEqual(look.tone(30.0, 0.0, 1.0, self.PIVOT), self.PIVOT * look.CONTRAST_PIVOT_RATIO, places=2)

    def test_gamma_above_one_brightens_and_below_one_darkens(self):
        for nits in (5.0, 40.0, self.PIVOT, 600.0):
            self.assertGreater(look.tone(nits, 1.0, 1.5, self.PIVOT, 1100.0), nits)
            self.assertLess(look.tone(nits, 1.0, 0.7, self.PIVOT, 1100.0), nits)

    def test_gamma_is_the_midtone_gamma_of_a_levels_tool(self):
        top = look.encode_pq(1100.0)
        self.assertAlmostEqual(look.encode_pq(look.tone(40.0, 1.0, 2.0, self.PIVOT, 1100.0)) / top,
                               (look.encode_pq(40.0) / top) ** 0.5, places=6)

    def test_the_gamma_setting_moves_the_middle_by_equal_steps(self):
        self.assertEqual(look.gamma_exponent(50), 1.0)
        for setting, middle in ((0, 0.25), (25, 0.375), (75, 0.625), (100, 0.75)):
            self.assertAlmostEqual(0.5 ** (1.0 / look.gamma_exponent(setting)), middle)

    def test_gamma_keeps_black_the_peak_and_order(self):
        for gamma in (look.gamma_exponent(0), look.gamma_exponent(100)):
            self.assertEqual(look.tone(0.0, 1.0, gamma, self.PIVOT, 1100.0), 0.0)
            for nits in (1100.0, 3000.0):
                self.assertAlmostEqual(look.tone(nits, 1.0, gamma, self.PIVOT, 1100.0), nits, places=2)
            values = [look.tone(n, 1.0, gamma, self.PIVOT, 1100.0) for n in (1, 10, 50, 150, 200, 300, 600, 1000, 1100, 3000)]
            rounded = [round(value, 3) for value in values]
            self.assertEqual(rounded, sorted(rounded))

    def test_lut_keeps_hue_for_tone_changes(self):
        # A tone change scales all channels by the same factor, so channel ratios stay the same.
        size, base = parse(look.lut_text(1.0))
        _, dark = parse(look.lut_text(1.0, gamma=1.5))
        before = [look.decode_pq(v) for v in cell(base, size, 12, 9, 6)]
        after = [look.decode_pq(v) for v in cell(dark, size, 12, 9, 6)]
        self.assertAlmostEqual(after[0] / after[1], before[0] / before[1], places=2)
        self.assertAlmostEqual(after[2] / after[1], before[2] / before[1], places=2)


class ValueTests(unittest.TestCase):
    def test_neutral(self):
        self.assertTrue(NEUTRAL.is_neutral)
        self.assertTrue(Look(50, 50, 50, 300).is_neutral)  # the pivot does not matter then
        self.assertFalse(Look(55, 50, 50, 200).is_neutral)
        self.assertFalse(Look(50, 49, 50, 200).is_neutral)
        self.assertFalse(Look(50, 50, 51, 200).is_neutral)

    def test_the_settings_become_the_factors_of_the_table(self):
        self.assertEqual(look.lut_text_for(Look(75, 25, 50, 200)), look.lut_text(1.5, contrast=0.5, peak=1000.0))

    def test_filename_has_one_file_per_setting(self):
        self.assertEqual(look.lut_filename(Look(75, 50, 50, 200)), "look_pq_v5_s075_c050_g050_p200_b100_m01000.cube")
        self.assertNotEqual(look.lut_filename(Look(70, 50, 50, 200)), look.lut_filename(Look(75, 50, 50, 200)))
        self.assertNotEqual(look.lut_filename(Look(50, 50, 40, 200)), look.lut_filename(NEUTRAL))


class EnsureLutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_creates_and_reuses_file(self):
        luts = os.path.join(self.tmp, "luts")
        setting = Look(75, 60, 45, 200)
        path = look.ensure_lut(luts, setting)
        self.assertTrue(os.path.isfile(path))
        mtime = os.path.getmtime(path)
        self.assertEqual(look.ensure_lut(luts, setting), path)
        self.assertEqual(os.path.getmtime(path), mtime)
        self.assertFalse(os.path.exists(path + ".tmp"))

    def test_prune_keeps_only_the_given_file(self):
        luts = os.path.join(self.tmp, "luts")
        first = look.ensure_lut(luts, Look(75, 50, 50, 200))
        second = look.ensure_lut(luts, Look(80, 50, 50, 200))
        look.prune(luts, second)
        self.assertFalse(os.path.exists(first))
        self.assertTrue(os.path.exists(second))


if __name__ == "__main__":
    unittest.main()
