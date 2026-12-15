# 디어 도란 편집기 — 배포 정보

- **운영 URL: https://deardoran-editor.pages.dev** (Cloudflare Pages, Direct Upload)
- 계정: anthology.park@gmail.com / Account ID `ceb79eaa2e4a98ab1714186d48ce18b2` / 프로젝트명 `deardoran-editor`
- 2026-12-13 16:27 KST 첫 배포(파일 9개) → 2026-12-13 20:20 KST 재배포(버그·UX 통합 수정본, 파일 9개) → **2026-12-14 05:0x KST 재배포(3유형 선택·문구 통일, 파일 9개)**.
- 이전 호스팅(Netlify) 주소 `https://deardoran-editor.netlify.app/` 는 그대로 남아 있어 최신본이 아님.

## 다시 배포하는 방법
1. 이 폴더 전체로 zip을 만든다(DEPLOY.md는 빼고 올린다).
   `cd work/deardoran-editor && python3 -c "import zipfile,os;z=zipfile.ZipFile('../deardoran-editor-pages.zip','w',zipfile.ZIP_DEFLATED);[z.write(os.path.join(r,f),os.path.relpath(os.path.join(r,f),'.')) for r,d,fs in os.walk('.') for f in fs if f!='DEPLOY.md'];z.close()"`
2. dash.cloudflare.com → Workers & Pages → `deardoran-editor` → **배포 생성** → `전체 내용`(zip 업로드) → `저장 및 배포`.

## 검색 차단
- `robots.txt`(Disallow: /), `index.html`의 `<meta name="robots" content="noindex, nofollow">`,
  `_headers`(`X-Robots-Tag: noindex, nofollow`) 세 겹으로 막혀 있음. 응답 헤더에 실제로 내려오는 것 확인(2026-12-13).

## 제출 연동
- Google Apps Script 웹앱(`assets/app.js`의 `SUBMIT_URL`)으로 주문 폴더·주문정보.txt·사진을 RBTRZ Drive의 `디어도란 주문` 폴더에 저장.
- 2026-12-13 pages.dev 도메인에서 테스트 제출 `DD-261213-4051`, `DD-261213-1442` 정상 → 두 폴더 모두 휴지통 처리.

## 2026-12-13 20:20 재배포에 들어간 수정 (한 번에 반영)
1. **특징 한 줄 입력 시 페이지 전체 리렌더 제거** — 이름·관계·생일·직업·특징 모두 타이핑 중에는 `render()`를 부르지 않고
   `.char-count`·정보카드 미리보기(`.ic-name-badge`, `.ic-rows`)·가족 칩 이름표·진행 카운트만 부분 갱신. (모바일 한글 IME·튕김 원인 제거)
2. **사진도 브라우저에 임시저장** — IndexedDB `dd_draft_photos_v1`(슬롯별 file/imgW/imgH/originalW/originalH/printW/printH/reencoded/lowRes/mimeType),
   재방문 시 `URL.createObjectURL`로 미리보기 복원, `clearDraft()`는 텍스트(`dd_draft_text_v2`)와 함께 IndexedDB도 비움. (구 키 `dd_draft_text_v1`은 읽지 않음)
3. **생년월일 숫자 입력** — `<input type="date">` 제거, `#in-birth`에 숫자 8자리를 받아 `1989.12.18`로 자동 포맷(양력/음력 토글 유지).
4. **예시 인물 10칸 기본 비우기** + `[예시로 채워보기]` / `[모두 비우기]`(내용이 있으면 확인 후 덮어씀).
5. **특징 추천 태그 12개** — 누르면 입력칸·글자수·정보카드가 즉시 반영(24자 제한, 다시 누르면 해제).
6. **실물 넓은 아치 원복** — `.face-photo` 폭 70.8cqw·높이 92.6cqw·위 28.6cqw, 모서리 50%/38.2%·22.7%/17.35%, 테두리 0.44cqw.
   `work/deardoran-print/dd_print_lib.py`도 같은 값(FW=0.708·FH=0.926·FY=0.286·radius 동일)으로 맞춰 **미리보기 = 인쇄 PDF**.
7. **투명 PNG 크림 배경** — 미리보기·인쇄용 캔버스를 그리기 전에 `#F1EAD9`로 `fillRect`(검정 방지).
8. **최소 6명 제출** — 6명 이상이면 미리보기·제출 가능, 빈칸은 질문 카드로 표시되고 미리보기·요약·`주문정보.txt`에 `질문 카드 N쌍` 안내.

## 2026-12-14 05:00 재배포에 들어간 수정 (카드 3유형 확정 반영)
1. **카드 유형 선택(3유형)** — 1단계 맨 위에 라디오형 선택 카드를 넣었습니다.
   · `name` 같은 사진 찾기(이름): 얼굴 카드에 이름 명패, 10종 × 2장 = 20장
   · `rel` 같은 사진 찾기(호칭): 얼굴 카드에 호칭 명패, 10종 × 2장 = 20장
   · `match` 얼굴·정보 매칭: 무명 얼굴 10장 + 정보 10장 (기본값)
   선택값은 `주문정보.txt`의 `유형:` 줄과 주문 요약·복사 내용에 그대로 들어가고, 초안(localStorage `dd_draft_text_v2`)에 `type`으로 저장됩니다.
2. **유형별 입력칸·검증** — 이름형은 이름만, 호칭형은 호칭(이름은 선택·인쇄 안 됨), 매칭형은 이름+생일 필수(관계·직업·특징은 선택). `isFilled()`가 유형을 따릅니다.
3. **미리보기** — 1·2번은 같은 얼굴 카드 2장을 나란히, 2단계 그리드는 10종(라벨 `×2`)과 헤더 `총 20장`. 3번은 기존 얼굴/정보/뒷면.
4. **최소 인원 6명 → 1명** — `MIN_PEOPLE = 1`. 안내 문구는 `총 20장(10쌍)이 기본 구성이에요 · 1명만 입력해도 되고, 남는 칸은 질문 카드로 채워 드려요`.
5. **개인정보 문구 통일** — 제출 화면 `올려 주신 사진과 정보는 제작에만 쓰이며, 배송 완료 후 30일 안에 영구 삭제됩니다.` (상세페이지 04와 같은 문장)
6. **생일 예시값** — 입력 예시를 `19891218`/`1989.12.18` → `19600305`/`1960.03.05`로 바꿈(사장님 실제 생일이 예시로 보이지 않게).
7. **얼굴 명패 CSS** — `.face-card .fp-name`(아래 6.2cqw, 최대 64cqw, 11.6cqw SemiBold, 샴페인 배지). 아치 폭 70.8cqw는 그대로.

검증: 로컬 390×844·데스크톱에서 세 유형 전환·입력·미리보기·제출 화면 확인, pages.dev에서 실제 제출 `DD-261214-3318`(유형 줄 포함 확인 후 휴지통 정리).
남은 일: 1·2번(같은 사진 찾기) 인쇄 PDF 빌더는 아직 얼굴 명패를 그리지 않습니다. 해당 유형 주문이 들어오면 `dd_print_lib.render_face()`에 명패 렌더를 추가해야 미리보기와 인쇄가 같아집니다.
