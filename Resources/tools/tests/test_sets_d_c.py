"""sets_d, group C: systemd, studyplan-pro-cpp, studyplan-dsa, testing-handbook.

Per fixture (fixtures/sets_d/<set>__<case>.*) test_sets_d_base.make_tests
generates selector / words / chrome / universal / golden tests. The classes
below add targeted asserts for rules that a golden diff alone would bury.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import util  # noqa: E402
import test_sets_d_base as base  # noqa: E402


def fences(md):
    """[(language label, [body lines])] for every fenced block."""
    out, cur = [], None
    for line in md.split("\n"):
        m = re.match(r"^\s*(`{3,}|~{3,})\s*(.*)$", line)
        if m and cur is None:
            cur = (m.group(2).strip(), [])
        elif m and cur is not None and not m.group(2).strip():
            out.append(cur)
            cur = None
        elif cur is not None:
            cur[1].append(line)
    return out


def headings(md):
    return [(len(m.group(1)), m.group(2)) for _n, l in util.prose_lines(md)
            for m in [re.match(r"^(#{1,6}) (.*)$", l)] if m]


class Systemd(unittest.TestCase):
    """systemd.io (Jekyll + Rouge, div.container), 0pointer.de/.net (Pelican,
    article) and the freedesktop.org DocBook man index (div.refentry)."""
    maxDiff = None

    def test_rouge_languages_kept(self):
        _m, _h, md, _g = base.run("systemd__network_online")
        self.assertEqual(["ini", "console", "ini"], [l for l, _b in fences(md)])
        _m, _h, md, _g = base.run("systemd__appstream_bundle")
        self.assertEqual(["xml", "xml", "xml"], [l for l, _b in fences(md)])

    def test_tab_indentation_survives(self):
        _m, _h, md, _g = base.run("systemd__appstream_bundle")
        body = fences(md)[0][1]
        self.assertEqual("\t<id>com.example.Devel</id>", body[1])
        self.assertEqual("\t\t<binary>gcc</binary>", body[6])

    def test_inline_code_with_markup_chars(self):
        _m, _h, md, _g = base.run("systemd__appstream_bundle")
        self.assertIn('`<bundle type="systemd" class="extension">foobar</bundle>`', md)

    def test_tables_keep_every_row(self):
        _m, _h, md, _g = base.run("systemd__boot")
        rows = [l for l in md.split("\n") if l.startswith("|")]
        # 5 tables: 2+7+9+5+8 body rows, each with a header and a rule line
        self.assertEqual(2 + 7 + 9 + 5 + 8 + 10, len(rows))
        self.assertIn("![systemd-boot menu](https://systemd.io/assets/systemd-boot-menu.png)", md)

    def test_bare_pre_is_fenced_not_indented(self):
        for case in ("systemd__0pointer_inetd", "systemd__0pointer_xxi"):
            _m, _h, md, _g = base.run(case)
            self.assertEqual([], [l for _n, l in util.prose_lines(md)
                                  if l.startswith("    ")], case)
        _m, _h, md, _g = base.run("systemd__0pointer_inetd")
        self.assertEqual(7, len(fences(md)))
        self.assertIn("\t  Loaded: loaded (/etc/systemd/system/sshd.socket; enabled)", md)

    def test_blog_title_is_the_level_1_heading(self):
        for case in ("systemd__0pointer_inetd", "systemd__0pointer_xxi"):
            _m, _h, md, _g = base.run(case)
            hs = headings(md)
            self.assertEqual(1, hs[0][0], "%s starts at h%d: %r" % (case, hs[0][0], hs[0][1]))
            self.assertNotIn("](", hs[0][1], "title is a self-link")
            self.assertEqual(2, hs[1][0])

    def test_man_index_links_absolute_one_per_line(self):
        _m, _h, md, _g = base.run("systemd__man_index")
        entries = [l for l in md.split("\n") if l.startswith("[")]
        self.assertEqual(1 + 4 + 8 + 1, len(entries))
        for l in entries:
            self.assertRegex(l, r"^\[[^\]]+\(\d\)\]\(https://www\.freedesktop\.org/software/systemd/man/latest/[^)]+\.html#\)")

    def test_man_index_no_trailing_space_at_paragraph_end(self):
        _m, _h, md, _g = base.run("systemd__man_index")
        self.assertEqual([], re.findall(r"[^\n]*[ \t]+\n\n", md))


base.make_tests(Systemd, ["systemd"])

SP_CASES = base.set_cases(["studyplan-pro-cpp", "studyplan-dsa"])


def mdx_fence_kinds(html):
    """The language each code block of a studyplan lesson really has, read from
    the lesson's own MDX source, which every page embeds in
    script#__NEXT_DATA__ (props.pageProps.lesson.content). The site labels
    nearly every fence ```c++ and says what it really is with a first-line
    marker; the DOM carries no language class at all."""
    import json
    from bs4 import BeautifulSoup
    nd = BeautifulSoup(html, "lxml").find("script", id="__NEXT_DATA__")
    src = json.loads(nd.string)["props"]["pageProps"]["lesson"]["content"]
    kinds, cur = [], None
    for line in src.split("\n"):
        m = re.match(r"^```(.*)$", line)
        if m and cur is None:
            cur = [m.group(1).strip(), None]
        elif m:
            kinds.append(cur)
            cur = None
        elif cur is not None and cur[1] is None:
            cur[1] = line.strip()
    out = []
    for lang, first in kinds:
        if first in ("//<o>", "//<oe>", "//<nh>") or lang == "plain text":
            out.append("text")
        elif first == "//<ti>":
            out.append("sh")
        elif first == "#<cmake>":
            out.append("cmake")
        else:
            out.append({"c++": "cpp"}.get(lang, lang))
    return out


class Studyplan(unittest.TestCase):
    """studyplan.dev (Next.js + MDX, react-syntax-highlighter): div.prose with
    the studyplan opt. The lesson's MDX source rides along in __NEXT_DATA__."""
    maxDiff = None

    def test_goldens_carry_the_mdx_languages(self):
        # guards the goldens themselves: one fence per MDX fence, same kinds
        for case in SP_CASES:
            meta, html, _md, gold = base.run(case)
            self.assertEqual(mdx_fence_kinds(html), [l for l, _b in fences(gold)], case)

    def test_every_fence_has_a_language(self):
        for case in SP_CASES:
            with self.subTest(case=case):
                _meta, html, md, _g = base.run(case)
                self.assertEqual(mdx_fence_kinds(html), [l for l, _b in fences(md)])

    def test_hidden_line_numbers_dropped(self):
        for case in SP_CASES:
            _meta, _html, md, _g = base.run(case)
            for _lang, body in fences(md):
                self.assertFalse(len(body) > 2 and all(
                    re.match(r"^%d\D" % (i + 1), l) or l == str(i + 1)
                    for i, l in enumerate(body)), (case, body[:3]))

    def test_lesson_title_and_lead(self):
        from bs4 import BeautifulSoup
        for case in SP_CASES:
            with self.subTest(case=case):
                _meta, html, md, _g = base.run(case)
                h1 = BeautifulSoup(html, "lxml").select_one("main h1")
                title = h1.get_text(" ", strip=True)
                self.assertTrue(md.startswith("# " + title + "\n"), md[:80])

    def test_no_inline_svg_icons(self):
        for case in SP_CASES:
            with self.subTest(case=case):
                _meta, _html, md, _g = base.run(case)
                self.assertEqual(0, md.count("data:image/svg+xml"))

    def test_collapsed_regions_expanded(self):
        for case, needle in (("studyplan-pro-cpp__views", "  std::string GetName() const { return mName; }"),
                             ("studyplan-pro-cpp__multiple_inheritance", "  Human() : Character(8){}")):
            with self.subTest(case=case):
                _meta, _html, md, _g = base.run(case)
                self.assertNotRegex(md, r"\|Show")
                self.assertIn(needle, md)

    def test_codeviewer_files_all_present(self):
        _meta, _html, md, _g = base.run("studyplan-dsa__cmake_build_systems")
        self.assertNotIn("Select a file to view its content", md)
        for needle in ("target_include_directories(dsa_core PUBLIC include)",
                       "  void push_back(int value);",
                       "void MyVector::push_back(int value) {"):
            self.assertIn(needle, md)

    def test_file_name_is_a_caption_not_a_heading(self):
        for case in ("studyplan-dsa__cmake_build_systems", "studyplan-dsa__big_o_logarithmic"):
            _meta, _html, md, _g = base.run(case)
            bad = [h for _lvl, h in headings(md) if re.search(r"\.(txt|json|cpp|h)$", h)]
            self.assertEqual([], bad, case)

    def test_heading_named_comments_survives(self):
        # div#comments wraps the lesson's "## Comments" heading; the
        # unconditional "#comments" comment-thread rule deletes it
        _meta, _html, md, _g = base.run("studyplan-pro-cpp__variables_and_types")
        self.assertIn("\n## Comments\n", md)

    def test_course_promo_dropped_lesson_promo_not_a_heading(self):
        _meta, _html, md, _g = base.run("studyplan-pro-cpp__variables_and_types")
        self.assertNotIn("Recommended Course", md)
        for case in ("studyplan-pro-cpp__mutable", "studyplan-pro-cpp__views"):
            _meta, _html, md, _g = base.run(case)
            i = md.index("[View Related Lesson](")
            card = md[:i].rstrip().split("\n\n")[-2:]
            self.assertFalse(any(p.startswith("#") for p in card), (case, card))

    @unittest.expectedFailure  # out of scope (owner's :Docs list, 2026-12): studyplan
    def test_katex(self):
        _meta, _html, md, _g = base.run("studyplan-dsa__big_o_logarithmic")
        self.assertIn("algorithms like $`O(n)`$ and $`O(n^2)`$.", md)
        self.assertIn("we almost always mean $`\\log_2 n`$,", md)
        self.assertNotRegex(md, r"\( n n n \)")          # table header cell
        _meta, _html, md, _g = base.run("studyplan-pro-cpp__views")
        self.assertNotIn("\\$", md)                       # raw $..$ text escaped
        self.assertNotIn("`$\\iota$`", md)

    def test_no_trailing_space_where_a_marker_was(self):
        for case in SP_CASES:
            with self.subTest(case=case):
                _meta, _html, md, _g = base.run(case)
                bad = [l for _lang, body in fences(md) for l in body
                       if l != l.rstrip() and l.strip()]
                self.assertEqual([], bad)

    def test_quote_attribution(self):
        _meta, _html, md, _g = base.run("studyplan-pro-cpp__multiple_inheritance")
        self.assertIn("> Multiple inheritance is permitted, but multiple implementation "
                      "inheritance is strongly discouraged.\n>\n> — [Google Style Guide]"
                      "(https://google.github.io/styleguide/cppguide.html)", md)

    def test_images_absolute_with_alt(self):
        _meta, _html, md, _g = base.run("studyplan-pro-cpp__multiple_inheritance")
        self.assertEqual(2, len(re.findall(
            r"^!\[Diagram illustrating [^\]]+\]\(https://www\.studyplan\.dev/_next/image\?url=[^)\s]+\)$",
            md, re.M)))


base.make_tests(Studyplan, ["studyplan-pro-cpp", "studyplan-dsa"])


class TestingHandbook(unittest.TestCase):
    """appsec.guide (Hugo Book theme): article.book-article, chroma,abs."""
    maxDiff = None

    def test_chroma_languages(self):
        _meta, _html, md, _g = base.run("testing-handbook__coverage_analysis")
        self.assertEqual(["rust", "shell", "shell", "shell", "sh", "shell", "shell", "shell"],
                         [l for l, _b in fences(md)])
        _meta, _html, md, _g = base.run("testing-handbook__memory_zeroization")
        self.assertEqual(["rust"] * 4, [l for l, _b in fences(md)])

    def test_heredoc_body_intact(self):
        _meta, _html, md, _g = base.run("testing-handbook__coverage_analysis")
        body = fences(md)[4][1]
        self.assertEqual("cat <<'EOF' > ./generate_html", body[0])
        self.assertEqual("TARGET=$(rustc -vV | sed -n 's|host: ||p')", body[10])
        self.assertEqual("chmod +x ./generate_html", body[-1])

    def test_heading_anchor_glyph_dropped(self):
        for case in base.set_cases(["testing-handbook"]):
            _meta, _html, md, _g = base.run(case)
            self.assertEqual([], [h for _l, h in headings(md) if "#" in h or "](" in h], case)

    def test_hints_are_typed_callouts(self):
        _meta, _html, md, _g = base.run("testing-handbook__memory_zeroization")
        self.assertIn("> [!NOTE]\n> If you have implemented", md)
        self.assertIn("> [!CAUTION]\n> `Drop`-based zeroization", md)

    def test_table_cells_keep_inline_markup(self):
        _meta, _html, md, _g = base.run("testing-handbook__memory_zeroization")
        self.assertIn("| **1** | Provides concrete coding rules", md)
        _meta, _html, md, _g = base.run("testing-handbook__coverage_analysis")
        self.assertIn("> | [`-show-line-counts-or-regions`](https://releases.llvm.org/", md)
        self.assertIn("> | `cargo +nightly cov --` | Invokes the llvm-cov tool", md)

    def test_table_cell_markup_minimal(self):
        # the smallest reproduction of the flatten_tables loss
        html = ('<article class="markdown book-article"><table><thead><tr><th>A</th>'
                '<th>B</th></tr></thead><tbody><tr><td><strong>Guarantee</strong>: x</td>'
                '<td>run <code>make</code>, then <em>wait</em>.</td></tr></tbody></table></article>')
        md, _ = util.convert(html, "content", "article.book-article", "https://x/", "chroma,abs")
        self.assertIn("| **Guarantee**: x | run `make`, then *wait*. |", md)


base.make_tests(TestingHandbook, ["testing-handbook"])

if __name__ == "__main__":
    unittest.main()
