import contextlib
import io
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_dataset  # noqa: E402

ALL_CLASSES = "".join(f"{number} 0.5 0.5 0.2 0.2\n" for number in range(5))


class DatasetTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        for number, part in enumerate(check_dataset.PARTS):
            self.add(part, f"chip{number}-1", ALL_CLASSES)
            self.add(part, f"chip{number}-2", "")

    def add(self, part, name, label, content=None):
        for kind in ("images", "labels"):
            (self.root / part / kind).mkdir(parents=True, exist_ok=True)
        (self.root / part / "images" / f"{name}.png").write_bytes(content or f"{part}{name}".encode())
        if label is not None:
            (self.root / part / "labels" / f"{name}.txt").write_text(label, encoding="utf-8")

    def problems(self):
        return check_dataset.check_dataset(self.root, check_dataset.read_classes())[0]

    def assert_problem(self, text):
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn(text, found[0])

    def test_complete_dataset(self):
        problems, images, faults = check_dataset.check_dataset(self.root, check_dataset.read_classes())
        self.assertEqual(problems, [])
        self.assertEqual(images["train"], 2)
        self.assertEqual(faults["test"]["crack"], 1)

    def test_wrong_lines(self):
        cases = {
            "0 0.5 0.5 0.2": "4 values instead of 5",
            "x 0.5 0.5 0.2 0.2": "not a number",
            "5 0.5 0.5 0.2 0.2": "class 5 does not exist",
            "-1 0.5 0.5 0.2 0.2": "class -1 does not exist",
            "0 nan 0.5 0.2 0.2": "not a finite number",
            "0 0.5 0.5 0 0.2": "without area",
            "0 0.05 0.5 0.2 0.2": "outside the image",
        }
        for line, text in cases.items():
            with self.subTest(line=line):
                self.add("train", "chip0-1", ALL_CLASSES + line)
                self.assert_problem(text)
                self.assertIn("chip0-1.txt:6:", self.problems()[0])

    def test_box_that_fills_the_image(self):
        self.add("train", "chip0-1", ALL_CLASSES + "0 0.5 0.5 1 1")
        self.assertEqual(self.problems(), [])

    def test_missing_label(self):
        self.add("val", "chip1-3", None)
        self.assert_problem("no label file")

    def test_label_without_image(self):
        (self.root / "val" / "images" / "chip1-2.png").unlink()
        self.assert_problem("no image for this label")

    def test_same_chip_in_two_parts(self):
        self.add("test", "chip0-9", "")
        self.assert_problem("chip chip0: images in test and train")

    def test_same_picture_twice(self):
        self.add("train", "chip0-7", "", b"same")
        self.add("train", "chip0-8", "", b"same")
        self.assert_problem("same content as")

    def test_missing_class(self):
        self.add("val", "chip1-1", ALL_CLASSES.replace("3 0.5", "2 0.5"))
        self.assert_problem("val: no example of crack")

    def test_command(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(check_dataset.main([str(self.root)]), 0)
        self.assertIn("The dataset is complete.", output.getvalue())
        self.add("test", "chip0-9", "")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_dataset.main([str(self.root)]), 1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_dataset.main(["does-not-exist"]), 2)

    def test_same_classes_as_the_firmware(self):
        header = (ROOT / "include" / "cfd" / "cfd.h").read_text(encoding="utf-8")
        listed = re.search(r"typedef enum \{\s*CFD_MISSING_PIN.*?\} cfd_class_t;", header, re.S)
        names = re.findall(r"CFD_(\w+)", listed.group())
        self.assertEqual([name.lower() for name in names[:-1]], check_dataset.read_classes())
        report = (ROOT / "src" / "report.c").read_text(encoding="utf-8")
        for name in check_dataset.read_classes():
            self.assertIn(f'[CFD_{name.upper()}] = "{name}"', report)


if __name__ == "__main__":
    unittest.main()
