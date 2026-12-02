---
title: CFS 교육자료 워크북 매월 갱신
description: >
  Managed by a Windows scheduled task (EndoTODAY-CFS-Edu-Monthly).
  Runs on the 1st of each month at 04:30 KST.
---

매월 1일 04:30 KST. 대한소화기학회 교육자료 「하부위장관」을 다시 받아 요약하고
`cfs/edu.html`을 갱신한 뒤 배포한다.

## 실행

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\cfs_edu_monthly.ps1
```

스케줄: `schtasks /query /tn EndoTODAY-CFS-Edu-Monthly`

## 하는 일

1. `tools/cfs_edu.py fetch` — `gastrokorea.org` 교육자료 category=2 목록·상세를 수집해
   `cfs/edu-data.json`을 갱신한다(원문 HTML은 `work/cfs_edu/html/` 캐시).
2. `summarize` — 요약이 없는 **새 항목만** Command Code 헤드리스로 요약한다.
   - 모델 고정: `deepseek/deepseek-v4.1-flash`, `--effort low`
   - 출력: `cfs/edu-summary.json` (`summary`, `keys`, `cat`)
3. `build` — `cfs/edu.html`을 다시 만든다.
4. 변경이 있으면 `cfs/edu-data.json`·`edu-summary.json`·`edu.html`만 커밋·푸시한다.
   푸시하면 GitHub Actions가 Pages를 갱신하고 EGD·CFS PDF를 릴리스에 올린다.

## 규칙

- **바뀐 것이 없으면 커밋하지 않는다.**
- 모델은 반드시 `deepseek-v4.1-flash`로 고정한다(다른 모델로 바꾸지 않는다).
- 원문에 없는 수치·약물·진단을 만들지 않는다. 새 항목의 `key`가 있으면 그것을 뼈대로 쓴다.
- 수집 실패(SSL·타임아웃) 시에는 기존 데이터를 유지하고 다음 달에 다시 시도한다.
- 워크북의 저작권 표기(학회·각 저자, 개인 학습용)를 유지한다.

## 수동 점검

```powershell
python tools\cfs_edu.py fetch
python tools\cfs_edu.py summarize
python tools\cfs_edu.py build
git status --short
```
