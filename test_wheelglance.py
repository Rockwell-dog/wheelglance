"""Small, synthetic archives for the reader and CLI. No network required."""
import io
import json
import tempfile
import unittest
import warnings
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import wheelglance as wg


def fixture(directory, version, name="toy", files=("toy/__init__.py",),
            requires="", python=">=3.9", entry="", tag="py3-none-any"):
    path = Path(directory) / f"toy-{version}-py3-none-any.whl"
    root = f"toy-{version}.dist-info/"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(root + "METADATA", f"Metadata-Version: 2.1\nName: {name}\n"
                         f"Version: {version}\nRequires-Python: {python}\n{requires}\n")
        archive.writestr(root + "WHEEL", f"Wheel-Version: 1.0\nTag: {tag}\n")
        if entry:
            archive.writestr(root + "entry_points.txt", entry)
        for file in files:
            archive.writestr(file, "raise RuntimeError('never import me')")
    return path


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = fixture(temp.name, "1")
        self.new = lambda **opts: fixture(temp.name, "2", **opts)

    def cli(self, candidate, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = wg.main([str(self.base), str(candidate), *args])
        self.assertEqual(bool(err.getvalue()), code == 2)
        return code, out.getvalue()

    def test_version_only(self):
        self.assertEqual(self.cli(self.new(), "--fail-on", "any")[0], 0)

    def test_name_normalization(self):
        self.assertEqual(wg.canonical("Toy__Box.EXT"), "toy-box-ext")

    def test_mismatched_name(self):
        self.assertEqual(self.cli(self.new(name="other"))[0], 2)

    def test_missing_module(self):
        code, body = self.cli(self.new(files=[]), "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(body)["changes"][0]["key"], "toy/__init__.py")

    def test_never(self):
        self.assertEqual(self.cli(self.new(files=[]), "--fail-on", "never")[0], 0)

    def test_additions(self):
        new = self.new(files=["toy/__init__.py", "toy/py.typed"])
        self.assertEqual(self.cli(new, "--fail-on", "review")[0], 0)
        self.assertEqual(self.cli(new, "--fail-on", "any")[0], 1)

    def test_changed_requirements(self):
        new = self.new(requires='Requires-Dist: a; extra == "doc"\nRequires-Dist: b')
        self.assertEqual(self.cli(new)[0], 0)
        code, body = self.cli(new, "--json", "--fail-on", "review")
        self.assertEqual(code, 1)
        self.assertEqual(len(json.loads(body)["changes"]), 2)

    def test_tag_and_python(self):
        code, body = self.cli(self.new(tag="py3-none-win32", python=">=3.12"),
                              "--fail-on", "review")
        self.assertEqual(code, 1)
        self.assertIn(">=3.12", body)
        self.assertIn("win32", body)

    def test_entry_case_and_removal(self):
        new = self.new(entry="[console_scripts]\nRun = toy:main\nrun = toy:other")
        self.base, new = new, self.base
        code, body = self.cli(new)
        self.assertEqual(code, 1)
        self.assertIn("Run", body)
        self.assertIn("run", body)

    def test_redirect_plugin(self):
        self.base = self.new(entry="[plugins]\nrun=toy:a")
        new = fixture(self.base.parent, "3", entry="[plugins]\nrun=toy:b")
        self.assertEqual(self.cli(new, "--fail-on", "review")[0], 1)
        self.assertIn('"toy:a" -> "toy:b"', self.cli(new)[1])

    def test_data_directory(self):
        self.base = self.new(files=["toy-2.data/scripts/hello"])
        new = fixture(self.base.parent, "3", files=["toy-3.data/scripts/hello"])
        self.assertEqual(self.cli(new, "--fail-on", "any")[0], 0)

    def test_malformed_archive(self):
        new = self.new()
        new.write_bytes(b"bad zip")
        self.assertEqual(self.cli(new, "--fail-on", "never"), (2, ""))

    def test_duplicate(self):
        new = self.new()
        with zipfile.ZipFile(new, "a") as archive, warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            archive.writestr("toy/__init__.py", "")
        self.assertEqual(self.cli(new)[0], 2)

    def test_size_limit(self):
        new = self.new(entry="x" * (wg.MAX_METADATA + 1))
        self.assertEqual(self.cli(new)[0], 2)

    def test_terminal_control_characters(self):
        _, body = self.cli(self.new(files=["toy/\x1b[31m.py"]))
        self.assertNotIn("\x1b", body)

    def test_missing_file(self):
        self.assertEqual(self.cli(self.base.parent / "missing")[0], 2)


if __name__ == "__main__":
    unittest.main()
