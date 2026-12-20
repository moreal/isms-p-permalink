"""sources.json에 적힌 공식 게시글에서 PDF를 내려받아 pdfs/<버전>.pdf로 저장합니다.

게시판의 다운로드 주소는 토큰이 바뀔 수 있어서, 매번 게시글 페이지를 읽고
첨부파일 링크를 새로 찾습니다. 표준 라이브러리만 씁니다.

sources.json 예시
[
  {
    "version": "2023-10-31",
    "title": "ISMS-P 인증기준 안내서(2023.11)",
    "page": "https://www.privacy.go.kr/front/bbs/bbsView.do?bbsNo=...&bbscttNo=...",
    "attachment": "인증기준 안내서"     # 첨부파일 이름에 들어 있는 글자
  }
]
"""

from __future__ import annotations

import html
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

UA = "Mozilla/5.0 (compatible; isms-p-permalink/1.0; +https://github.com/moreal/isms-p-permalink)"
LINK_RE = re.compile(r'<a\b[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<text>.*?)</a>', re.S | re.I)


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def find_attachment(page_url: str, needle: str) -> str:
    page = get(page_url).decode("utf-8", errors="replace")
    for m in LINK_RE.finditer(page):
        text = html.unescape(re.sub(r"<[^>]+>", "", m["text"])).strip()
        href = html.unescape(m["href"])
        if needle in text and text.lower().endswith(".pdf") and not href.startswith("javascript"):
            return urljoin(page_url, href)
    raise SystemExit(f"{page_url} 에서 '{needle}' PDF 첨부파일 링크를 찾지 못했습니다.")


def fetch_all(sources: Path, pdf_dir: Path, force: bool = False) -> list[Path]:
    got = []
    pdf_dir.mkdir(exist_ok=True)
    for s in json.loads(sources.read_text(encoding="utf-8")):
        out = pdf_dir / f"{s['version']}.pdf"
        if out.exists() and not force:
            print(f"{out} 있음, 건너뜀")
            continue
        url = find_attachment(s["page"], s["attachment"])
        data = get(url)
        if not data.startswith(b"%PDF"):
            raise SystemExit(f"{url} 이 PDF가 아닙니다 (앞부분: {data[:40]!r})")
        out.write_bytes(data)
        print(f"{s['title']} -> {out} ({len(data):,} bytes)")
        got.append(out)
    return got


def main(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m isms_p fetch")
    ap.add_argument("--sources", type=Path, default=Path("sources.json"))
    ap.add_argument("--out", type=Path, default=Path("pdfs"))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    fetch_all(a.sources, a.out, a.force)
    return 0
