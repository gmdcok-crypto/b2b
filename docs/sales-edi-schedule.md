# 영업 EDI 출하 스케줄 운영 기준

## 목적
- GM Material Release PDF를 기반으로 주간 출하 스케줄을 관리한다.
- 매주 갱신되는 PDF의 **변경 이력**을 남겨, 이전 주차 대비 수량·품번·입고처 변화를 추적한다.

## 입력 문서
- 유형
  - GM Material Release PDF
  - DMAX DELFOR (Delivery Forecast)
  - Hengst DELFOR
- 예시
  - GMS: `GMM_EDU_Ramos_Arizpe__GMS-eMobility_261130_PD_2.pdf` (Ship To `23016` Ramos)
  - GST: `GMM_SLP__PN25205335_261130_GS_TECH.pdf` (Ship To `23773` San Luis Potosi, PN `25205335`)
  - DMAX: Buyer's item number → 품번, Discrete quantity Start Date → 주차시작일
  - Hengst: Item Number → 품번(매핑 적용), Date −60일 → 주차시작일
- Hengst 품번 매핑
  - `1438602356` → `40009430`
  - `1438602069` → `40009429`
- 핵심 추출 항목
  - 제품코드 (`Part Number` / Buyer's item number / Item Number)
  - 품명
  - 입고처 (`Ship To` Code·Address)
  - Material Issuer / Ship From
  - PO
  - 주차별 수량 (Material Release: `W - Week` / DELFOR: Discrete quantity)

## 현재 DB 반영(마스터)
- 입고처
  - `23016` Ship To / RAMOS ARIZPE ENGINE#2 (GMS)
  - `23773` Ship To / SAN LUIS POTOSI ASSEM (GST)
  - `88835` Material Issuer (GST, SLP PDF 기준)
- 제품
  - `25205335` BRACE-TRANSAXLE (프로젝트: D2UC BRACE-TRANSAXLE)

## 운영 주기
- PDF는 **매주 1회** 신규 파일이 내려온다.
- 신규 PDF 수신 시 바로 덮어쓰지 않고, 아래 순서로 처리한다.
  1. PDF 업로드/수신
  2. 필요 항목만 파싱해 스케줄 스냅샷 생성
  3. 직전 주차 스냅샷과 비교
  4. 변경분(신규/삭제/수량변경)을 이력으로 저장
  5. 현재 스케줄 뷰에 최신본 반영

## 데이터 구조 권장
- `edi_releases`
  - 릴리즈 메타(수신일, Release Number, Horizon, Ship From/To, 원본 파일명)
- `edi_schedule_lines`
  - 제품코드, 주차시작일, Firm/Planning, 수량
- `edi_schedule_changes` (변경 이력)
  - 비교 기준 릴리즈(이전/현재)
  - 변경유형: `신규`, `삭제`, `수량변경`, `속성변경`
  - 이전값/이후값, 제품코드, 주차, 기록시각, 처리자

## 변경 이력 판정 규칙
- 키: `제품코드 + Ship To + 주차시작일`
- 수량 다름 → `수량변경`
- 이전엔 없고 현재만 있음 → `신규`
- 이전이 있고 현재 없음 → `삭제`
- Firm/Planning 등 속성만 변경 → `속성변경`

## 화면(영업 탭) 연계
- 프로젝트관리: 스케줄 헤더의 프로젝트명 마스터
- 입고처관리: Ship To Code·Address 마스터
- 수주관리
  - 수주등록: Material Release / DMAX·Hengst DELFOR PDF 업로드
  - 문서번호
    - GM Material Release: `{연도}G` + Release Number (예: `2026G49`)
    - DMAX DELFOR: `{연도}D` + Delivery schedule (예: `2026D31`)
    - Hengst DELFOR: `{연도}H` + Delivery schedule (예: `2026H52`)
    - 동일 번호 충돌 시 `-{Ship To}` 또는 `-2` 접미
  - 스케줄 표: 품번/주차/Firm·Planning/수량
  - 변경이력: 동일 입고처 직전 릴리즈 대비 신규/삭제/수량변경

## 보관 원칙
- 원본 PDF 파일은 삭제하지 않고 릴리즈 단위로 보관한다.
- 스케줄은 “최신본만”이 아니라 **주차(릴리즈) 스냅샷**을 유지한다.
- 이력은 최소 12개월 이상 조회 가능해야 한다.

## 체크리스트
- 이번 주 PDF가 신규 릴리즈로 등록됐는가?
- 직전 릴리즈와 자동 비교가 수행됐는가?
- 수량 변경·신규·삭제 이력이 남았는가?
- 프로젝트/입고처 마스터와 코드가 연결되는가?
