import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from isms_p.build import build  # noqa: E402
from isms_p.extract import extract  # noqa: E402
import make_fixture  # noqa: E402


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        make_fixture.build(cls.tmp / "2022-04-22.pdf", "old")
        make_fixture.build(cls.tmp / "2023-10-31.pdf", "new")
        cls.data = cls.tmp / "data"
        cls.data.mkdir()
        cls.old = extract(cls.tmp / "2022-04-22.pdf", "2022-04-22")
        cls.new = extract(cls.tmp / "2023-10-31.pdf", "2023-10-31")
        for d in (cls.old, cls.new):
            (cls.data / f"{d['version']}.json").write_text(json.dumps(d, ensure_ascii=False))
        cls.site = cls.tmp / "_site"
        build(cls.data, cls.site)

    def items(self, d):
        return {it["id"]: it for dom in d["domains"] for s in dom["sections"] for it in s["items"]}

    def test_item_ids_ignore_toc_and_mentions(self):
        self.assertEqual(list(self.items(self.old)), ["1.1.1", "1.1.2", "1.2.1", "2.1.1", "2.1.2"])
        self.assertEqual(list(self.items(self.new)), ["1.1.1", "1.1.2", "2.1.1", "2.1.2", "2.1.3"])

    def test_titles(self):
        dom = self.old["domains"][0]
        self.assertEqual(dom["title"], "시험 영역 가")
        self.assertEqual(dom["sections"][0]["title"], "시험 분야 하나")
        self.assertEqual(self.items(self.old)["1.1.1"]["title"], "시험 항목 1-1-1")

    def test_fields(self):
        it = self.items(self.old)["1.1.2"]
        self.assertTrue(it["criteria"].startswith("조직은 시험 항목 1-1-2"))
        self.assertIn("길게 쓴 시험용 문장입니다.", it["criteria"])
        self.assertEqual(len(it["checks"]), 2)
        self.assertEqual(it["laws"], ["시험법 제1조", "시험법 시행령 제2조"])
        self.assertIn("설명 본문", it["details"])
        self.assertEqual(it["defects"], ["절차 문서가 없는 경우", "점검 기록이 없는 경우"])

    def test_site_layout(self):
        for p in ["index.html", "latest/index.html", "2022-04-22/index.html", "2023-10-31/index.html",
                  "versions.json", "assets/style.css", "assets/app.js", "2023-10-31/items.json"]:
            self.assertTrue((self.site / p).exists(), p)
        html = (self.site / "2023-10-31/index.html").read_text()
        self.assertIn('id="2.1.3"', html)
        self.assertIn("이번 버전 신설", html)
        self.assertIn('href="../2022-04-22/#1.1.2"', html)  # 바뀐 항목은 이전 버전으로 연결
        self.assertIn('href="../2022-04-22/#1.2.1"', html)  # 빠진 항목 안내
        latest = (self.site / "latest/index.html").read_text()
        self.assertIn('data-version="2023-10-31"', latest)


if __name__ == "__main__":
    unittest.main()
