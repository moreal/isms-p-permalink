"""저장소에 들어 있는 실제 PDF로 추출 결과를 확인합니다. PDF가 없으면 건너뜁니다."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from isms_p.extract import extract  # noqa: E402

PDF = ROOT / "pdfs" / "2023-10-31.pdf"


@unittest.skipUnless(PDF.exists(), "pdfs/2023-10-31.pdf 없음")
class RealGuide2023(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = extract(PDF, "2023-10-31")
        cls.items = {it["id"]: it for dom in cls.d["domains"] for s in dom["sections"] for it in s["items"]}

    def test_counts_match_official_site(self):
        # isms-p.or.kr 제도소개: 관리체계 16, 보호대책 64, 개인정보 처리단계 21
        counts = {dom["id"]: sum(len(s["items"]) for s in dom["sections"]) for dom in self.d["domains"]}
        self.assertEqual(counts, {"1": 16, "2": 64, "3": 21})

    def test_every_item_has_core_fields(self):
        for iid, it in self.items.items():
            with self.subTest(iid):
                self.assertTrue(it["title"])
                self.assertNotRegex(it["title"], r"\d\.\d")
                self.assertTrue(it["criteria"].endswith("."))
                self.assertTrue(it["checks"])
                self.assertTrue(it["defects"])

    def test_titles(self):
        self.assertEqual(self.d["domains"][2]["title"], "개인정보 처리 단계별 요구사항")
        self.assertEqual(self.items["2.5.1"]["title"], "사용자 계정 관리")
