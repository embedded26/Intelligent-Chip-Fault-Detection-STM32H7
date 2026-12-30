"""Checks training/chips.csv, the list of photographs behind the training with chips."""

import csv
import pathlib
import unittest

TABLE = pathlib.Path(__file__).resolve().parent.parent / "training" / "chips.csv"


class ChipTableTest(unittest.TestCase):
    def setUp(self):
        with open(TABLE, encoding="utf-8") as file:
            self.rows = list(csv.DictReader(file))

    def test_no_photograph_is_in_two_parts(self):
        parts = {}
        for row in self.rows:
            self.assertIn(row["part"], ("train", "val", "test"))
            self.assertEqual(parts.setdefault(row["image"], row["part"]), row["part"], row["image"])

    def test_every_photograph_names_its_author_and_licence(self):
        for row in self.rows:
            self.assertTrue(row["author"], row["image"])
            self.assertTrue(row["page"].startswith("https://www.flickr.com/"), row["image"])
            self.assertEqual(row["license"], "CC BY 2.0")

    def test_corners_go_clockwise_around_the_package(self):
        for row in self.rows:
            values = [float(value) for value in row["corners"].split()]
            self.assertEqual(len(values), 8, row["image"])
            x, y = values[::2], values[1::2]
            area = sum(x[i] * y[(i + 1) % 4] - x[(i + 1) % 4] * y[i] for i in range(4)) / 2
            self.assertGreater(area, 1000, row["image"])
            self.assertLessEqual(set(row["sides"]), set("LTRB"))


if __name__ == "__main__":
    unittest.main()
