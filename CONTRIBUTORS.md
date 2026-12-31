# Contributors

`python-hwpx`는 공개 기여를 반영하며 성장합니다. 이 문서는 코드·테스트·문서·이슈 리포팅 등 의미 있는 기여를 해 주신 분들을 기록합니다.

기여자 목록은 시간 역순(최근 기여가 위)입니다. 새 기여자를 추가할 때는 해당 릴리즈 항목 아래에 `- Name ([@github-handle](https://github.com/github-handle)) — 기여 내용` 형식으로 적어 주세요.

## Unreleased

- Lenin Mookiah ([@leninworld](https://github.com/leninworld)) — 수식을 넣을 때 기준선을 직접 정하는 `add_equation(base_line=)` 인자와 회귀 테스트 (#1076, #1078).
- wndi1130-dot ([@wndi1130-dot](https://github.com/wndi1130-dot)) — 표를 만들기 전에 열 너비와 가로 병합을 확인하는 `doc.tables.check_column_widths` (#1030, #1067), 표가 많은 문서의 저장 검사 시간 단축 (#1048, #1068).
- jay23606 ([@jay23606](https://github.com/jay23606)) — 여러 스레드에서 새 문서를 동시에 만들면 캐시한 `ZipInfo`를 나눠 써 파일이 깨지던 문제의 수정과 회귀 테스트 (#1061, #1063).
- searchformyusername ([@searchformyusername](https://github.com/searchformyusername)) — 하이퍼링크 표시 문자열의 탭이 사라지고 줄바꿈이 잘못 저장되던 문제의 수정과 회귀 테스트 (#1029, #1056).
- Heewon Chae ([@heeoneie](https://github.com/heeoneie)) — `export_text(list_labels=True)`가 시작 번호 0을 읽는 자리의 결함 제보와 수정안·회귀 테스트 (#1035, #1036, #1037로 반영).
- Aleteria031 ([@Aleteria031](https://github.com/Aleteria031)) — `doc.text.plain(tracked_deletions="drop")`이 짝 없는 `hp:deleteBegin` 뒤 글을 섹션 끝까지 지우던 문제의 재현·수정과 회귀 테스트 (#1018, #1019).
- kyu7002 ([@kyu7002](https://github.com/kyu7002)) — 한/글 2022 COM 실측에 바탕한 수식·검증기·줄 배치 제보, 영수증의 열기 안전 판정과 COM 검증 스크립트 수정안 (#946, #948, #979로 반영), 수식이 섞인 문단의 `paragraph.text` 문서·회귀 테스트 (#1004), 수식 크기 계산의 한/글 2022 대조 검토 (#998).
- Homer ([@kilomanyo](https://github.com/kilomanyo)) — EqEdit `triangle`/`TRIANGLE` 토큰 인식과 미리보기 MathML의 연산자 역할 보존, 식별자 분리 음성 테스트 (#93).
- rolee74 ([@rolee74](https://github.com/rolee74)) — lxml 상한을 `<7`로 완화하여 lxml 6.x 지원 (#46).

## 2.10.2

- Dahyun Lee ([@AgentBridge-Lab](https://github.com/AgentBridge-Lab)) — rich Markdown export, 각주/미주 본문 helper, `charPrIDRef` 각주 본문 적용 수정, 회귀 테스트 추가 (#42).

## 2.9.1

- Seonghoon Jeong ([@seonghoony](https://github.com/seonghoony)) — signed int32 범위 밖 ID 생성 버그 수정 (#34), 번들 Skeleton 템플릿 재생성 (#35), 회귀 테스트 추가.
- YuliusHam ([@hhy827](https://github.com/hhy827)) — lxml 엘리먼트 상에서 `ET.SubElement` 호출로 인한 셀 텍스트/런 스타일 수정 경로의 `TypeError` 수정 (#30), 회귀 테스트 추가.

## Earlier

- devnoff ([@devnoff](https://github.com/devnoff)) — 셀 텍스트 경로의 `TypeError` 별도 재현 및 수정안 상세 제보 (#30 코멘트).
- 그리고 이슈·토론·문서 개선에 기여해 주신 모든 분들. 더 기록해야 할 이름이 있다면 PR이나 이슈로 알려 주세요.

---

## 기여자 등재 기준

아래 중 하나에 해당하면 본 문서에 등재됩니다.

- 머지된 pull request (코드, 테스트, 문서 모두 포함)
- 재현 단계·수정안·패치 제안을 포함한 이슈 제보로, 수정안이 실제로 반영된 경우
- 보안 취약점 책임 공개 (Responsible Disclosure)

단순 "+1" 또는 중복 제보 코멘트는 제외합니다. 애매한 경우 기여자 본인의 의사를 우선 존중합니다.
