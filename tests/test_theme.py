import unittest

from theme import modern_stylesheet


class ThemeTests(unittest.TestCase):
    def test_brightness_extremes_and_interpolation(self) -> None:
        night = modern_stylesheet(0)
        middle = modern_stylesheet(50)
        light = modern_stylesheet(100)

        self.assertIn("background-color: #111827;", night)
        self.assertIn("color: #FFFFFF;", night)
        self.assertIn("background-color: #F7F5FF;", light)
        self.assertNotEqual(night, middle)
        self.assertNotEqual(middle, light)
        self.assertNotIn("@app_bg@", night)
        self.assertNotIn("@app_bg@", middle)
        self.assertNotIn("@app_bg@", light)


if __name__ == "__main__":
    unittest.main()
