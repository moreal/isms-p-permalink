# ISMS-P 인증기준 퍼머링크

정보보호 및 개인정보보호 관리체계(ISMS-P) 인증기준 PDF를 정적 사이트로 만들어,
항목마다 바뀌지 않는 링크를 줍니다.

```
https://<계정>.github.io/isms-p-permalink/2023-10-31/#2.5.1   특정 버전의 2.5.1 (고정)
https://<계정>.github.io/isms-p-permalink/latest/#2.5.1       최신 버전의 2.5.1
https://<계정>.github.io/isms-p-permalink/#2.5.1              최신 버전으로 이동
```

- **앵커**: 항목 번호 그대로 (`#2.5.1`). 분야는 `#2.5`, 영역은 `#2`.
- **버전**: 인증기준 시행일 날짜 경로 (`/YYYY-MM-DD/`). `latest/`는 가장 최근 날짜와 같은 내용입니다.
- **변경 표시**: 이전 버전과 인증기준·확인사항이 달라진 항목에는 "이전 버전과 다름"(이전 버전의 같은 항목으로 연결),
  새로 생긴 항목에는 "이번 버전 신설" 표시가 붙고, 빠진 항목은 페이지 끝에 모아 보여 줍니다.
- 이 버전에 없는 항목 번호로 들어오면, 그 항목이 있는 버전을 안내합니다.
- "링크 복사" 버튼은 `latest`에서 보더라도 날짜가 들어간 고정 주소를 복사합니다.

## 구조

```
pdfs/YYYY-MM-DD.pdf   원본 PDF (파일 이름 = 버전 날짜)
data/YYYY-MM-DD.json  PDF에서 뽑은 구조화 데이터 (커밋해 두고, 틀린 곳은 직접 고침)
isms_p/extract.py     PDF -> JSON
isms_p/build.py       JSON -> _site/ (정적 HTML)
```

사이트는 `data/*.json`만으로 만들어집니다. 그래서 추출 결과를 사람이 검토하고 고친 뒤 커밋할 수 있고,
버전 사이의 차이도 JSON diff로 볼 수 있습니다.

## 새 버전 추가 (공식 게시글에서 자동으로)

`sources.json`에 버전을 하나 더 적고 `main`에 push하면, GitHub Actions(`fetch.yml`)가
게시글 페이지에서 PDF 첨부파일을 찾아 내려받고(`pdfs/<버전>.pdf`), 추출해서(`data/<버전>.json`)
커밋한 뒤 사이트를 다시 배포합니다.

```json
{
  "version": "2023-10-31",
  "title": "ISMS-P 인증기준 안내서(2023.11. 개정)",
  "page": "https://www.privacy.go.kr/front/bbs/bbsView.do?bbsNo=...&bbscttNo=...",
  "attachment": "인증기준 안내서"
}
```

`attachment`는 첨부파일 이름에 들어 있는 글자입니다. 게시판 다운로드 주소는 토큰이 바뀔 수 있어
매번 게시글을 다시 읽어 링크를 찾습니다.

## 새 버전 추가 (PDF를 직접)

```sh
pip install -r requirements.txt          # pdftotext(poppler)가 있으면 더 잘 읽습니다
cp ~/Downloads/ISMS-P_인증기준.pdf pdfs/2023-10-31.pdf
python -m isms_p extract pdfs/2023-10-31.pdf
# 출력된 영역/분야/항목 개수와 "인증기준 본문을 못 찾은 항목"을 확인하고 data/2023-10-31.json 검토
python -m isms_p build                   # _site/ 생성
python -m http.server -d _site           # http://localhost:8000 에서 확인
```

PDF만 커밋해도 GitHub Actions가 JSON이 없는 PDF를 추출해서 배포합니다(`python -m isms_p all`).
다만 추출 결과를 검토할 수 있도록 로컬에서 JSON을 만들어 함께 커밋하는 쪽을 권합니다.
이미 있는 JSON을 다시 뽑으려면 `python -m isms_p all --force`.

## 추출 방식

1. **표**(pdfplumber): `항목 | 인증기준 | 주요 확인사항 | 관련 법규` 같은 라벨 행,
   또는 고시 별표처럼 `분야 | 항목 번호 | 항목명 | 상세내용` 행을 읽습니다.
2. **본문 텍스트**(pdftotext `-layout`): 항목 번호 줄(`2.5.1 사용자 인증`)로 경계를 나누고,
   줄 앞의 라벨(세부 설명, 증거자료, 결함사례 등)로 필드를 나눕니다.
   - 반복되는 머리글/바닥글과 쪽번호는 지웁니다.
   - 목차(점선·쪽번호)와 본문 속 다른 항목 번호 언급은, 번호가 문서 순서대로 늘어나는
     가장 긴 열만 골라 걸러 냅니다.

라벨 이름은 `isms_p/extract.py`의 `FIELD_LABELS`에서 고칠 수 있습니다.

## 배포 (GitHub Pages)

`main`에 push하면 `.github/workflows/pages.yml`이 테스트, 추출, 빌드 후 Pages에 배포합니다.
저장소 Settings → Pages → Source를 **GitHub Actions**로 한 번 설정해야 합니다.

## 테스트

```sh
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

테스트는 `tests/make_fixture.py`가 만드는 **가짜 PDF**(지어낸 시험용 문장)를 씁니다.

## 저작권

인증기준 원문의 저작권은 발행 기관(과학기술정보통신부·개인정보보호위원회·한국인터넷진흥원)에 있습니다.
원본 PDF와 추출 데이터를 공개 저장소에 올리기 전에 해당 문서의 이용 조건(공공누리 유형 등)을 확인하세요.
