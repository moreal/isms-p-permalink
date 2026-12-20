"""data/*.json -> 정적 사이트(_site/).

만들어지는 구조
  _site/index.html               버전 목록 (#2.5.1 처럼 앵커가 붙어 오면 최신 버전으로 보냄)
  _site/latest/index.html        가장 최근 버전과 같은 내용
  _site/<YYYY-MM-DD>/index.html  버전별 전체 인증기준, 항목마다 id="2.5.1"
  _site/<YYYY-MM-DD>/items.json  버전별 데이터
  _site/versions.json            버전 목록과 각 버전의 항목 번호
"""

from __future__ import annotations

import json
import shutil
from html import escape
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"
SITE_TITLE = "ISMS-P 인증기준"

FIELD_NAMES = [
    ("criteria", "인증기준"),
    ("checks", "주요 확인사항"),
    ("laws", "관련 법규"),
    ("details", "세부 설명"),
    ("evidence", "증거자료 예시"),
    ("defects", "결함사례"),
]


def load_versions(data_dir: Path) -> list[dict]:
    versions = []
    for p in sorted(data_dir.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        d.setdefault("version", p.stem)
        versions.append(d)
    versions.sort(key=lambda d: d["version"])
    return versions


def all_items(d: dict) -> dict[str, dict]:
    return {it["id"]: it for dom in d["domains"] for s in dom["sections"] for it in s["items"]}


def fingerprint(it: dict) -> str:
    return json.dumps({k: it.get(k) for k in ("title", "criteria", "checks")}, ensure_ascii=False)


def para(text: str) -> str:
    out = []
    for p in text.split("\n"):
        p = p.strip()
        if not p:
            continue
        if p.startswith(("▶", "▷")):
            out.append(f'<p class="sub">{escape(p.lstrip("▶▷ "))}</p>')
        elif p.startswith(("·", "ㆍ", "-", "–")):
            out.append(f'<p class="sub2">{escape(p.lstrip("·ㆍ-– "))}</p>')
        elif p.startswith("※"):
            out.append(f'<p class="note">{escape(p)}</p>')
        else:
            out.append(f"<p>{escape(p)}</p>")
    return "".join(out)


def render_item(it: dict, version: str, prev: dict | None, prev_version: str | None) -> str:
    iid = escape(it["id"])
    badge = ""
    if prev is not None and prev_version:
        old = prev.get(it["id"])
        if old is None:
            badge = '<span class="badge new">이번 버전 신설</span>'
        elif fingerprint(old) != fingerprint(it):
            badge = (
                f'<a class="badge changed" href="../{escape(prev_version)}/#{iid}"'
                f' title="{escape(prev_version)} 버전과 비교">이전 버전과 다름</a>'
            )
    body = []
    for key, label in FIELD_NAMES:
        val = it.get(key)
        if not val:
            continue
        if isinstance(val, list):
            inner = "<ul>" + "".join(f"<li>{escape(v)}</li>" for v in val) + "</ul>"
        else:
            inner = para(val)
        cls = ' class="criteria"' if key == "criteria" else ""
        open_attr = " open" if key in ("criteria", "checks") else ""
        if key == "criteria":
            body.append(f'<div{cls}>{inner}</div>')
        else:
            body.append(f'<details class="field field-{key}"{open_attr}><summary>{label}</summary>{inner}</details>')
    return f"""
<article class="item" id="{iid}" data-id="{iid}">
  <header>
    <h4><a class="anchor" href="#{iid}">{iid}</a> {escape(it.get('title', ''))}</h4>
    {badge}
    <button class="copy" type="button" data-id="{iid}" aria-label="{iid} 링크 복사">링크 복사</button>
  </header>
  {''.join(body)}
</article>"""


def version_select(versions: list[str], current: str, latest: str, is_latest_page: bool) -> str:
    opts = []
    for v in reversed(versions):
        label = v + (" (최신)" if v == latest else "")
        sel = " selected" if (v == current and not is_latest_page) else ""
        opts.append(f'<option value="{escape(v)}"{sel}>{escape(label)}</option>')
    latest_sel = " selected" if is_latest_page else ""
    opts.insert(0, f'<option value="latest"{latest_sel}>최신 버전 따라가기 (latest)</option>')
    return f'<label class="vsel">버전 <select id="version-select">{"".join(opts)}</select></label>'


def render_version(d: dict, prev_d: dict | None, versions: list[str], latest: str, is_latest_page: bool) -> str:
    v = d["version"]
    prev_items = all_items(prev_d) if prev_d else None
    prev_v = prev_d["version"] if prev_d else None
    toc, main = [], []
    for dom in d["domains"]:
        did = escape(dom["id"])
        toc.append(f'<li><a href="#{did}">{did}. {escape(dom["title"])}</a><ul>')
        main.append(f'<section class="domain" id="{did}"><h2>{did}. {escape(dom["title"])}</h2>')
        for s in dom["sections"]:
            sid = escape(s["id"])
            toc.append(f'<li><a href="#{sid}">{sid} {escape(s["title"])}</a><ul>')
            main.append(f'<section class="section" id="{sid}"><h3>{sid} {escape(s["title"])}</h3>')
            for it in s["items"]:
                toc.append(f'<li><a href="#{escape(it["id"])}">{escape(it["id"])} {escape(it.get("title", ""))}</a></li>')
                main.append(render_item(it, v, prev_items, prev_v))
            toc.append("</ul></li>")
            main.append("</section>")
        toc.append("</ul></li>")
        main.append("</section>")

    removed = ""
    if prev_items is not None:
        gone = [i for i in prev_items if i not in all_items(d)]
        if gone:
            links = "".join(
                f'<li><a href="../{escape(prev_v)}/#{escape(i)}">{escape(i)} {escape(prev_items[i].get("title", ""))}</a></li>'
                for i in gone
            )
            removed = f'<section class="removed"><h2>{escape(prev_v)} 버전에 있었지만 이번 버전에 없는 항목</h2><ul>{links}</ul></section>'

    src = d.get("source", {})
    count = len(all_items(d))
    page_url = "latest" if is_latest_page else v
    notice = (
        f'<p class="latest-note">지금은 최신 버전({escape(v)})을 보고 있어요. '
        f'바뀌지 않는 링크가 필요하면 <a href="../{escape(v)}/">{escape(v)}</a> 주소를 쓰세요. '
        f'"링크 복사"는 날짜가 들어간 주소를 복사합니다.</p>'
        if is_latest_page else ""
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{SITE_TITLE} ({escape(v)})</title>
<link rel="canonical" href="../{escape(v)}/">
<link rel="stylesheet" href="../assets/style.css">
</head>
<body data-version="{escape(v)}" data-page="{escape(page_url)}">
<header class="top">
  <a class="home" href="../">{SITE_TITLE}</a>
  <span class="ver">{escape(v)} 버전 · 항목 {count}개</span>
  {version_select(versions, v, latest, is_latest_page)}
  <input id="filter" type="search" placeholder="번호나 낱말로 찾기 (예: 2.5.1, 접근권한)" aria-label="항목 찾기">
</header>
<div id="missing" class="missing" hidden></div>
<div class="layout">
<nav class="toc"><ul>{''.join(toc)}</ul></nav>
<main>
{notice}
{''.join(main)}
{removed}
<footer class="src">원본: {escape(src.get('file', ''))} · SHA-256 {escape(src.get('sha256', '')[:12])} · 추출 {escape(d.get('extracted_at', ''))}</footer>
</main>
</div>
<script src="../assets/app.js"></script>
</body>
</html>
"""


def render_index(versions: list[dict], latest: str) -> str:
    rows = []
    for d in reversed(versions):
        v = escape(d["version"])
        tag = ' <span class="badge new">최신</span>' if d["version"] == latest else ""
        rows.append(f'<li><a href="./{v}/">{v}</a>{tag} · 항목 {len(all_items(d))}개 · {escape(d.get("source", {}).get("file", ""))}</li>')
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{SITE_TITLE}</title>
<link rel="stylesheet" href="./assets/style.css">
<script>
  // 루트에 앵커가 붙어 오면(/#2.5.1) 최신 버전의 같은 항목으로 보냅니다.
  if (location.hash.length > 1) location.replace("./latest/" + location.hash);
</script>
</head>
<body class="index">
<main>
<h1>{SITE_TITLE}</h1>
<p>정보보호 및 개인정보보호 관리체계(ISMS-P) 인증기준을 항목마다 고정 링크로 볼 수 있게 만든 페이지입니다.</p>
<p>링크 형식: <code>/&lt;버전 날짜&gt;/#&lt;항목 번호&gt;</code> (예: <code>./{escape(latest)}/#2.5.1</code>).
<a href="./latest/">./latest/</a>는 항상 가장 최근 버전을 보여 줍니다.</p>
<h2>버전</h2>
<ul class="versions">{''.join(rows)}</ul>
</main>
</body>
</html>
"""


def build(data_dir: Path, out: Path) -> list[str]:
    versions = load_versions(data_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    for f in ASSETS.iterdir():
        shutil.copy(f, out / "assets" / f.name)
    if not versions:
        # 아직 PDF를 넣지 않았을 때도 배포가 실패하지 않도록 안내 페이지만 만듭니다.
        print(f"{data_dir}에 버전 데이터(JSON)가 없어 안내 페이지만 만듭니다.")
        (out / "index.html").write_text(
            '<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>' + SITE_TITLE
            + '</title><link rel="stylesheet" href="./assets/style.css"></head><body class="index"><main><h1>'
            + SITE_TITLE + '</h1><p>아직 올라온 버전이 없습니다.</p></main></body></html>\n',
            encoding="utf-8",
        )
        (out / ".nojekyll").write_text("")
        return []

    names = [d["version"] for d in versions]
    latest = names[-1]
    for i, d in enumerate(versions):
        prev = versions[i - 1] if i > 0 else None
        vdir = out / d["version"]
        vdir.mkdir()
        (vdir / "index.html").write_text(render_version(d, prev, names, latest, False), encoding="utf-8")
        (vdir / "items.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        if d["version"] == latest:
            (out / "latest").mkdir()
            (out / "latest" / "index.html").write_text(
                render_version(d, prev, names, latest, True), encoding="utf-8"
            )
            (out / "latest" / "items.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "versions.json").write_text(
        json.dumps(
            {"latest": latest, "versions": [{"version": d["version"], "items": list(all_items(d))} for d in versions]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (out / "index.html").write_text(render_index(versions, latest), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    return names


def main(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="python -m isms_p build")
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("_site"))
    a = ap.parse_args(argv)
    names = build(a.data, a.out)
    print(f"{len(names)}개 버전을 {a.out}/에 만들었습니다: {', '.join(names)}")
    return 0
