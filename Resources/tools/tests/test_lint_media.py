"""docs_lint's missing_image check and the media= pictures of frozen sets.

A page converted with the webextract clean opt media=SET references its
pictures as "media/<hash>.<ext>"; the viewer resolves that against the set's
directory (Resources/docs/<set>/media/), not the page's (.webcache/). During a
docsbuild update the pictures wait in the staging pool (DOCS_MEDIA_ROOT) until
the set is promoted. docs_lint must find them in either place, and must still
report a picture that exists nowhere."""
import importlib
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


class LintMedia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lint-media-")
        self.root = os.path.join(self.tmp, "docs")
        self.pool = os.path.join(self.tmp, "pool")
        os.makedirs(os.path.join(self.root, ".webcache"))
        os.makedirs(os.path.join(self.root, "someset", "media"))
        os.makedirs(os.path.join(self.pool, "otherset", "media"))
        open(os.path.join(self.root, "someset", "media", "aaaa.png"), "wb").write(b"x")
        open(os.path.join(self.pool, "otherset", "media", "bbbb.png"), "wb").write(b"x")
        self.env = {k: os.environ.get(k) for k in ("NVIM_DOCS_FROZEN", "DOCS_MEDIA_ROOT")}
        os.environ["NVIM_DOCS_FROZEN"] = self.root
        os.environ["DOCS_MEDIA_ROOT"] = self.pool
        import docs_lint
        self.L = importlib.reload(docs_lint)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import docs_lint
        importlib.reload(docs_lint)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def missing(self, src):
        page = os.path.join(self.root, ".webcache", "0" * 64 + ".txt")
        counts = self.L.lint_text("# T\n\n![a figure](%s)\n" % src, page)[0]
        return counts.get("missing_image", 0)

    def test_promoted_picture_found(self):
        self.assertEqual(self.missing("media/aaaa.png"), 0)

    def test_staged_picture_found(self):
        self.assertEqual(self.missing("media/bbbb.png"), 0)

    def test_absent_picture_reported(self):
        self.assertEqual(self.missing("media/cccc.png"), 1)

    def test_other_relative_path_unchanged(self):
        self.assertEqual(self.missing("img/aaaa.png"), 1)


if __name__ == "__main__":
    unittest.main()
