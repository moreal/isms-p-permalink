import sys

USAGE = """사용법:
  python -m isms_p fetch                         sources.json의 공식 게시글에서 PDF 내려받기
  python -m isms_p extract pdfs/YYYY-MM-DD.pdf   PDF -> data/YYYY-MM-DD.json
  python -m isms_p build                         data/*.json -> _site/
  python -m isms_p all [--force]                 data/에 JSON이 없는 pdfs/*.pdf를 추출한 뒤 build
                                                 (--force: 이미 있는 JSON도 다시 추출해 덮어씀)
"""


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in {"fetch", "extract", "build", "all"}:
        print(USAGE)
        return 2
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "fetch":
        from .fetch import main as m
        return m(rest)
    if cmd == "extract":
        from .extract import main as m
        return m(rest)
    if cmd == "build":
        from .build import main as m
        return m(rest)
    from pathlib import Path
    from .extract import main as ex
    from .build import main as bd
    force = "--force" in rest
    rest = [a for a in rest if a != "--force"]
    for pdf in sorted(Path("pdfs").glob("*.pdf")):
        if force or not (Path("data") / f"{pdf.stem}.json").exists():
            ex([str(pdf)])
    return bd(rest)


if __name__ == "__main__":
    sys.exit(main())
