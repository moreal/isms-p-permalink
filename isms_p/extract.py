"""ISMS-P 인증기준 PDF -> 구조화된 JSON.

두 가지 방법을 함께 씁니다.

1. 표 추출 (pdfplumber): 'ISMS-P 인증기준 안내서'처럼 항목마다
   `항목 | 인증기준 | 주요 확인사항 | ...` 표가 있는 문서, 또는 고시 별표처럼
   `영역 | 분야 | 항목 | 상세내용` 표로 된 문서를 읽습니다.
2. 본문 텍스트 추출: 표로 잡히지 않은 내용(세부 설명, 증거자료, 결함사례 등)과
   항목 번호/제목을 줄 단위로 찾습니다.

결과 JSON은 저장소에 커밋해 두고, 사이트는 JSON만으로 생성합니다.
추출이 틀린 부분은 JSON을 직접 고치면 됩니다.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ITEM_ID_RE = r"(?P<id>[1-9]\.[0-9]{1,2}\.[0-9]{1,2})"

# 필드 이름 -> PDF에 나오는 라벨들 (공백은 무시하고 비교)
FIELD_LABELS: dict[str, list[str]] = {
    "criteria": ["인증기준", "상세내용", "인증기준상세내용"],
    "checks": ["주요확인사항", "확인사항"],
    "laws": ["관련법규", "관련법령", "관련법규및지침"],
    "details": ["세부설명"],
    "evidence": ["증거자료(예시)", "증거자료예시", "증거자료"],
    "defects": ["결함사례", "결함사례(예시)"],
}
LIST_FIELDS = {"checks", "laws", "evidence", "defects"}
SKIP_LABELS = {"항목", "영역", "분야"}

LABEL_TO_FIELD = {lbl: f for f, lbls in FIELD_LABELS.items() for lbl in lbls}
BULLET_RE = re.compile(r"^\s*(?:[○●◦•∙‣▪■□◆◇▶▷※ㆍ·\-–\x00\uf000-\uf0ff]|[①-⑳]|\(?[0-9]{1,2}[.)](?![0-9]))\s*")
TOC_RE = re.compile(r"(\.{3,}|·{3,}|…{2,}|\s{2,}[0-9]{1,3}\s*$)")
PAGE_NO_RE = re.compile(r"^\s*[-–]?\s*[0-9ivxIVX]{1,4}\s*[-–]?\s*$")


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def id_key(item_id: str) -> tuple[int, ...]:
    return tuple(int(p) for p in item_id.split("."))


def clean_text(s: str) -> str:
    """줄바꿈으로 끊긴 문장을 이어 붙이고 공백을 정리합니다."""
    s = s.replace("\u00a0", " ")
    lines = [ln.strip() for ln in s.splitlines()]
    out: list[str] = []
    for ln in lines:
        if not ln:
            continue
        if out and not BULLET_RE.match(ln):
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
    return "\n".join(re.sub(r"[ \t]{2,}", " ", ln) for ln in out).strip()


def split_list(s: str) -> list[str]:
    """글머리표(○, -, ① 등) 단위로 나눕니다."""
    text = clean_text(s)
    if not text:
        return []
    items = []
    for ln in text.split("\n"):
        ln = BULLET_RE.sub("", ln, count=1).strip()
        if ln:
            items.append(ln)
    return items


def match_label(cell: str) -> str | None:
    key = squash(cell)
    if key in LABEL_TO_FIELD:
        return LABEL_TO_FIELD[key]
    return None


# --------------------------------------------------------------------------
# 1) 페이지 텍스트


def page_texts(pdf: Path) -> list[str]:
    """pdftotext(poppler)가 있으면 그걸, 없으면 pdfplumber를 씁니다."""
    if shutil.which("pdftotext"):
        out = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), "-"],
            check=True,
            capture_output=True,
        ).stdout.decode("utf-8", errors="replace")
        pages = out.split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        return pages
    import pdfplumber

    with pdfplumber.open(pdf) as doc:
        return [p.extract_text(layout=True) or "" for p in doc.pages]


SIDE_TAB_RE = re.compile(r"\s{3,}[가-힣0-9]$")


def strip_side_tab(ln: str) -> str:
    """페이지 오른쪽 끝에 세로로 찍힌 장 탭 글자('관','리','체' ...)를 지웁니다."""
    ln = ln.rstrip()
    if re.fullmatch(r"\s*[가-힣0-9]", ln) and len(ln) - len(ln.lstrip()) > 40:
        return ""
    return SIDE_TAB_RE.sub("", ln)


def strip_running_lines(pages: list[str]) -> list[list[str]]:
    """여러 페이지에 반복되는 머리글/바닥글과 쪽번호를 지웁니다."""
    def norm(ln: str) -> str:
        return re.sub(r"[0-9]+", "#", squash(ln))

    edge = Counter()
    split = [[strip_side_tab(ln) for ln in p.splitlines()] for p in pages]
    for lines in split:
        nonblank = [ln for ln in lines if ln.strip()]
        for ln in set(norm(x) for x in nonblank[:2] + nonblank[-2:]):
            edge[ln] += 1
    threshold = max(3, int(len(pages) * 0.3))
    running = {k for k, v in edge.items() if v >= threshold and k}
    result = []
    for lines in split:
        result.append(
            [ln for ln in lines if norm(ln) not in running and not PAGE_NO_RE.match(ln)]
        )
    return result


# --------------------------------------------------------------------------
# 2) 표 추출


@dataclass
class Item:
    id: str
    title: str = ""
    page: int = 0
    fields: dict[str, str] = field(default_factory=dict)  # 표에서 얻은 원문
    text: list[str] = field(default_factory=list)  # 본문에서 얻은 줄


def table_rows(pdf: Path):
    """표의 각 행을 (쪽, [첫 칸 글자, 나머지 칸 글자])로 돌려줍니다.

    안내서 표는 칸 경계선이 일부만 그려져 있어 pdfplumber가 내용 칸을 비워 두는 일이
    있습니다. 그래서 행의 위아래 경계만 표에서 얻고, 첫 칸 오른쪽 영역을 잘라
    글자를 따로 읽습니다."""
    import pdfplumber

    with pdfplumber.open(pdf) as doc:
        for pno, page in enumerate(doc.pages, start=1):
            for table in page.find_tables():
                x0, _, x1, _ = table.bbox
                for row in table.rows:
                    cells = [c for c in row.cells if c]
                    if not cells:
                        continue
                    first = cells[0]
                    label = (page.crop(first).extract_text() or "").strip()
                    rest_box = (first[2], row.bbox[1], x1, row.bbox[3])
                    rest = ""
                    if rest_box[2] - rest_box[0] > 1 and rest_box[3] - rest_box[1] > 1:
                        rest = (page.crop(rest_box).extract_text() or "").strip()
                    if label or rest:
                        yield pno, [label, rest]


def items_from_tables(pdf: Path) -> dict[str, Item]:
    items: dict[str, Item] = {}
    current: Item | None = None
    id_only = re.compile(rf"^{ITEM_ID_RE}\.?$")
    id_title = re.compile(rf"^{ITEM_ID_RE}\.?\s+(?P<title>.+)$", re.S)
    for pno, cells in table_rows(pdf):
        # (a) 셀 안에 항목 번호가 있는 행: '항목 | 1.1.1 경영진의 참여' 또는
        #     고시 별표 '... | 1.1.1 | 경영진의 참여 | 상세내용'
        found = None
        for i, c in enumerate(cells):
            one = " ".join(c.split())
            m = id_only.match(one)
            if m:
                rest = [x for x in cells[i + 1 :] if x]
                title = " ".join(rest[0].split()) if rest else ""
                body = max(rest[1:], key=len) if len(rest) > 1 else ""
                found = (m["id"], title, body)
                break
            m = id_title.match(one)
            if m and len(m["title"]) <= 60:
                rest = [x for x in cells[i + 1 :] if x]
                found = (m["id"], " ".join(m["title"].split()), max(rest, key=len) if rest else "")
                break
        if found:
            iid, title, body = found
            current = items.setdefault(iid, Item(iid, page=pno))
            if title and not current.title:
                current.title = title
            if body and match_label(body) is None and "criteria" not in current.fields:
                current.fields["criteria"] = body
            continue
        # (b) '인증기준 | 내용' 같은 라벨 행
        fname = match_label(cells[0])
        if fname and current is not None and cells[1]:
            prev = current.fields.get(fname, "")
            current.fields[fname] = (prev + "\n" + cells[1]).strip()
    return items


# --------------------------------------------------------------------------
# 3) 본문 텍스트에서 항목 경계 찾기

HEAD_RE = re.compile(rf"^\s*(?P<prefix>항\s*목\s+)?{ITEM_ID_RE}\.?\s+(?P<title>\S.{{0,60}}?)\s*$")
SECTION_RE = re.compile(r"^\s*(?P<id>[1-9]\.[0-9]{1,2})\.?\s+(?P<title>[^\d\s].{0,40}?)\s*$")
DOMAIN_RE = re.compile(r"^\s*(?P<id>[1-9])\.\s+(?P<title>[^\d\s].{0,40}?)\s*$")


def looks_like_title(t: str) -> bool:
    t = t.strip()
    return bool(t) and not t.endswith(("다.", "다", "?", ",")) and len(t) <= 60


def longest_increasing(cands: list[tuple[int, str]]) -> list[int]:
    """항목 번호가 문서 순서대로 증가하는 가장 긴 후보열을 고릅니다.
    본문 속 '2.6.1 참조' 같은 언급과 목차를 걸러내는 용도입니다.
    길이가 같으면 뒤쪽(본문)을 고릅니다."""
    n = len(cands)
    best = [1] * n
    prev = [-1] * n
    keys = [id_key(c[1]) for c in cands]
    for i in range(n):
        for j in range(i):
            if keys[j] < keys[i] and best[j] + 1 >= best[i]:
                best[i], prev[i] = best[j] + 1, j
    if not n:
        return []
    end = max(range(n), key=lambda i: (best[i], i))
    seq = []
    while end != -1:
        seq.append(end)
        end = prev[end]
    return seq[::-1]


def items_from_text(pages: list[list[str]]):
    flat: list[tuple[int, str]] = [(p, ln) for p, lines in enumerate(pages, 1) for ln in lines]
    cands = []
    for idx, (_, ln) in enumerate(flat):
        m = HEAD_RE.match(ln)
        if m and not TOC_RE.search(ln) and looks_like_title(m["title"]):
            cands.append((idx, m["id"]))
    # 안내서처럼 '항 목 1.1.1 ...' 줄이 있으면 그 줄만 항목 시작으로 봅니다(요약표·목차 제외).
    prefixed = [c for c in cands if HEAD_RE.match(flat[c[0]][1])["prefix"]]
    if len({c[1] for c in prefixed}) >= max(5, len({c[1] for c in cands}) // 2):
        cands = prefixed
    # 같은 번호가 연달아 나오면(제목 + 표 첫 행) 첫 번째만 남깁니다.
    dedup = []
    for c in cands:
        if dedup and dedup[-1][1] == c[1]:
            continue
        dedup.append(c)
    chosen = [dedup[i] for i in longest_increasing(dedup)]

    items: dict[str, Item] = {}
    for k, (idx, iid) in enumerate(chosen):
        end = chosen[k + 1][0] if k + 1 < len(chosen) else len(flat)
        pno, ln = flat[idx]
        title = HEAD_RE.match(ln)["title"].strip()
        it = Item(iid, title=" ".join(title.split()), page=pno)
        block = [x for _, x in flat[idx + 1 : end]]
        if k + 1 < len(chosen):
            # 다음 항목 앞에 붙은 새 영역/분야 제목은 이 항목 내용이 아닙니다.
            nxt = chosen[k + 1][1].split(".")
            heads = {nxt[0]} if nxt[0] != iid.split(".")[0] else set()
            if nxt[:2] != iid.split(".")[:2]:
                heads.add(".".join(nxt[:2]))
            for j, x in enumerate(block):
                m = SECTION_RE.match(x) or DOMAIN_RE.match(x)
                if m and m["id"] in heads and not TOC_RE.search(x):
                    block = block[:j]
                    break
        it.text = block
        items[iid] = it

    # 영역(1.)과 분야(1.1) 제목: 각 영역/분야 첫 항목보다 앞에서 가장 가까운 후보
    first_idx: dict[str, int] = {}
    for idx, iid in chosen:
        d, s = iid.split(".")[0], ".".join(iid.split(".")[:2])
        first_idx.setdefault(d, idx)
        first_idx.setdefault(s, idx)
    titles: dict[str, str] = {}
    # 목차가 가장 정확합니다. 본문 후보는 목차에 없는 것만 채웁니다.
    for _, ln in flat:
        if not TOC_RE.search(ln):
            continue
        ln2 = TOC_RE.sub("", ln).rstrip(" .·…0123456789")
        for rx in (SECTION_RE, DOMAIN_RE):
            m = rx.match(ln2)
            if m and m["id"] in first_idx and m["id"] not in titles and looks_like_title(m["title"]):
                titles[m["id"]] = " ".join(m["title"].split())
    toc_ids = set(titles)
    for idx, (_, ln) in enumerate(flat):
        if TOC_RE.search(ln):
            continue
        for rx in (SECTION_RE, DOMAIN_RE):
            m = rx.match(ln)
            if (m and m["id"] not in toc_ids and looks_like_title(m["title"])
                    and m["id"] in first_idx and idx <= first_idx[m["id"]]):
                titles[m["id"]] = " ".join(m["title"].split())  # 뒤에 나온 후보가 덮어씀
    return items, titles


def fields_from_lines(lines: list[str]) -> dict[str, str]:
    """줄 맨 앞에 라벨(인증기준, 주요 확인사항 ...)이 오면 그 필드로 바꿉니다."""
    labels = sorted(
        {lbl for lbls in FIELD_LABELS.values() for lbl in lbls} | SKIP_LABELS, key=len, reverse=True
    )
    out: dict[str, list[str]] = {}
    cur = "body"
    for ln in lines:
        stripped = ln.strip()
        hit = None
        for lbl in labels:
            pat = r"\s*".join(re.escape(ch) for ch in lbl)
            m = re.match(rf"^\s*[\[【<]?\s*{pat}\s*[\]】>]?(?=\s|$|:)", ln)
            if m:
                hit = (lbl, ln[m.end() :].lstrip(" :"))
                break
        if hit:
            lbl, rest = hit
            cur = LABEL_TO_FIELD.get(lbl, "skip")
            if rest.strip():
                out.setdefault(cur, []).append(rest)
            continue
        if stripped:
            if cur == "evidence" and not out.get("evidence") and squash(stripped) in {"예시", "(예시)"}:
                continue
            out.setdefault(cur, []).append(ln)
    return {k: "\n".join(v) for k, v in out.items() if k != "skip"}


PUA_RE = re.compile(r"[\ue000-\uf8ff]")
PARA_BULLET_RE = re.compile(r"^(?:[▶▷※·ㆍ○●■□◆◇•\-–\uf000-\uf0ff]|[①-⑳]|\(?[0-9]{1,2}\))")


def format_details(raw: str) -> str:
    """세부 설명: 들여쓰기와 글머리표로 문단을 나누고, 줄바꿈으로 끊긴 문장은 잇습니다.
    결과는 한 줄이 한 문단입니다."""
    lines = [ln.rstrip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return ""
    base = min(len(ln) - len(ln.lstrip()) for ln in lines)
    blocks: list[list] = []  # [text, is_bullet]
    for ln in lines:
        ind = len(ln) - len(ln.lstrip()) - base
        text = re.sub(r"\s{2,}", " ", ln.strip())
        para_start = bool(PUA_RE.match(text))  # 안내서의 큰 문단 글머리표(보이지 않는 글자)
        text = PUA_RE.sub("", text).strip()
        if not text:
            continue
        sub_bullet = not para_start and bool(PARA_BULLET_RE.match(text))
        if not blocks or para_start or sub_bullet:
            blocks.append([text, sub_bullet])
            continue
        prev, prev_sub = blocks[-1]
        if ind <= 1 and (prev_sub or prev.endswith((".", "?", ":"))):
            blocks.append([text, False])
        else:
            blocks[-1][0] = prev + " " + text
    return "\n".join(b[0] for b in blocks)


def split_lines(raw: str) -> list[str]:
    """증거자료처럼 한 줄에 하나씩 적힌 목록."""
    out = []
    for ln in raw.splitlines():
        ln = BULLET_RE.sub("", ln.strip(), count=1).strip()
        if ln:
            out.append(re.sub(r"\s{2,}", " ", ln))
    return out


def split_cases(raw: str) -> list[str]:
    """결함사례: '사례 1 : ...' 단위로 나눕니다. 그런 표시가 없으면 글머리표 단위로."""
    text = " ".join(ln.strip() for ln in raw.splitlines() if ln.strip())
    text = re.sub(r"\s{2,}", " ", text)
    parts = re.split(r"\s*사례\s*\d+\s*[:：]\s*", text)
    if len(parts) > 1:
        return [p.strip() for p in parts if p.strip()]
    return split_list(raw)


# --------------------------------------------------------------------------


def clean_title(t: str) -> str:
    """제목에 다음 항목 번호가 붙어 들어오는 경우(분야 요약표) 그 앞에서 자릅니다."""
    t = re.split(r"\s+[1-9]\.[0-9]{1,2}\.[0-9]{1,2}\s", " " + t + " ")[0]
    return " ".join(t.split())


def tidy(s: str) -> str:
    """보이지 않는 글자를 지우고, 줄바꿈 때문에 '생성· 등록'처럼 벌어진 곳을 붙입니다."""
    s = PUA_RE.sub("", s)
    s = re.sub(r"(?<=[가-힣A-Za-z0-9])([·ㆍ/])\s+(?=[가-힣A-Za-z0-9])", r"\1", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def extract(pdf: Path, version: str) -> dict:
    pages = strip_running_lines(page_texts(pdf))
    text_items, titles = items_from_text(pages)
    try:
        table_items = items_from_tables(pdf)
    except Exception as e:  # pdfplumber가 없거나 표 인식 실패
        print(f"  (표 추출 건너뜀: {e})", file=sys.stderr)
        table_items = {}

    ids = sorted(set(text_items) | set(table_items), key=id_key)
    domains: dict[str, dict] = {}
    for iid in ids:
        t = text_items.get(iid) or Item(iid)
        tb = table_items.get(iid) or Item(iid)
        from_text = fields_from_lines(t.text)
        merged: dict = {
            "id": iid,
            "title": clean_title(t.title or tb.title),
            "page": t.page or tb.page,
        }
        for fname in FIELD_LABELS:
            raw = tb.fields.get(fname) or from_text.get(fname, "")
            if fname == "details":
                merged[fname] = format_details(raw)
            elif fname == "evidence":
                merged[fname] = split_lines(raw)
            elif fname == "defects":
                merged[fname] = split_cases(raw)
            elif fname in LIST_FIELDS:
                merged[fname] = split_list(raw)
            else:
                merged[fname] = clean_text(raw)
        for fname in FIELD_LABELS:
            v = merged[fname]
            if isinstance(v, list):
                merged[fname] = [x for x in (tidy(y) for y in v) if x]
            else:
                merged[fname] = "\n".join(tidy(x) for x in v.split("\n") if tidy(x))
        if not merged["criteria"] and from_text.get("body"):
            # 라벨 없이 본문만 있는 경우 첫 문단을 인증기준으로
            merged["criteria"] = clean_text(from_text["body"]).split("\n")[0]
        d, s = iid.split(".")[0], ".".join(iid.split(".")[:2])
        dom = domains.setdefault(d, {"id": d, "title": titles.get(d, ""), "sections": {}})
        sec = dom["sections"].setdefault(s, {"id": s, "title": titles.get(s, ""), "items": []})
        sec["items"].append(merged)

    return {
        "version": version,
        "source": {
            "file": pdf.name,
            "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "pages": len(pages),
        },
        "extracted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "domains": [
            {**dom, "sections": list(dom["sections"].values())}
            for dom in sorted(domains.values(), key=lambda x: int(x["id"]))
        ],
    }


def summarize(data: dict) -> str:
    lines = [f"버전 {data['version']}: {data['source']['file']}"]
    total = 0
    empty = []
    for dom in data["domains"]:
        n = sum(len(s["items"]) for s in dom["sections"])
        total += n
        lines.append(f"  {dom['id']}. {dom['title'] or '(제목 없음)'}: 분야 {len(dom['sections'])}개, 항목 {n}개")
        for s in dom["sections"]:
            for it in s["items"]:
                if not it["criteria"]:
                    empty.append(it["id"])
    lines.append(f"  전체 항목 {total}개")
    if empty:
        lines.append(f"  인증기준 본문을 못 찾은 항목: {', '.join(empty)}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m isms_p extract")
    ap.add_argument("pdf", type=Path, help="pdfs/YYYY-MM-DD.pdf")
    ap.add_argument("--version", help="버전 날짜 YYYY-MM-DD (기본: 파일 이름)")
    ap.add_argument("--out", type=Path, help="기본: data/<버전>.json")
    a = ap.parse_args(argv)
    version = a.version or a.pdf.stem
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", version):
        ap.error("버전은 YYYY-MM-DD 형식이어야 합니다. 파일 이름을 바꾸거나 --version을 주세요.")
    data = extract(a.pdf, version)
    out = a.out or Path("data") / f"{version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(summarize(data))
    print(f"-> {out}")
    return 0
