#!/usr/bin/env python3
"""Monthly CFS (lower-GI) education workbook pipeline.

  python tools/cfs_edu.py fetch   # crawl the society board -> cfs/edu-data.json (bodies kept in work/)
  python tools/cfs_edu.py build   # cfs/edu-data.json + cfs/edu-summary.json -> cfs/edu.html
  python tools/cfs_edu.py all     # fetch + summarize new items (Command Code, deepseek-v4.1-flash) + build

The board: 대한소화기학회 교육자료, category=2 하부위장관 (public, no login).
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "cfs" / "edu-data.json"
SUMM = ROOT / "cfs" / "edu-summary.json"
OUT = ROOT / "cfs" / "edu.html"
WORK = ROOT / "work" / "cfs_edu"
BODIES = WORK / "bodies.json"
CACHE = WORK / "html"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
LIST_URL = "https://www.gastrokorea.org/bbs2/index.php?code=education&page={}&category=2"
MODEL = "deepseek/deepseek-v4.1-flash"

CATS = [
    ("polyp", "대장 용종과 절제", "Polyp & resection",
     "용종의 형태·조직형, 절제 방법(EMR/ESD/cold snare), 분할절제와 재발, 절제 후 추적."),
    ("crc", "대장암 · 검진 · 질 관리", "Colorectal cancer & screening",
     "조기대장암 치료, 검진 대장내시경의 질, 샘종발견율, CADe/AI, 추적 간격."),
    ("ibd", "염증성 장질환", "Inflammatory bowel disease",
     "궤양성 대장염·크론병·베체트장염의 진단과 치료."),
    ("infection", "감염 · 허혈 · 이식", "Infection, ischemia, transplant",
     "C. difficile, 아메바, 살모넬라, 장결핵, 요충, 허혈결장염, GI GVHD."),
    ("functional", "기능성 · 양성 · 기타", "Functional & benign",
     "과민성장증후군, 변비, 만성 설사, 게실 출혈, 신경내분비종양, 상피하병변, 말단회장염."),
    ("case", "증례", "Case reports", "단일 증례로 제시된 진단·치료 사례."),
]


def curl(url: str) -> str:
    r = subprocess.run(["curl.exe", "-sL", "--max-time", "45", "-A", UA, url],
                       capture_output=True)
    raw = r.stdout
    for enc in ("euc-kr", "cp949", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp949", "replace")


def body_of(doc: str) -> str:
    m = re.search(r'(?:<div[^>]*class="[^"]*(?:view|con|content)[^"]*"[^>]*>)(.*?)'
                  r'(?:<div[^>]*class="[^"]*(?:btn|reply|comment)|<form|</body>)', doc, re.S | re.I)
    b = m.group(1) if m else doc
    b = re.sub(r"<(script|style)\b.*?</\1>", " ", b, flags=re.S | re.I)
    b = re.sub(r"<br\s*/?>", "\n", b, flags=re.I)
    b = re.sub(r"</(p|div|li|tr|h[1-6])>", "\n", b, flags=re.I)
    b = re.sub(r"<[^>]+>", " ", b)
    b = html.unescape(b)
    b = re.sub(r"[ \t\u00a0]+", " ", b)
    b = re.sub(r"\n\s*\n+", "\n", b)
    return b.strip()


def parse_detail(doc: str, fallback_title: str, url: str) -> dict:
    lines = [ln.strip() for ln in body_of(doc).split("\n") if ln.strip()]
    cut = len(lines)
    for j, ln in enumerate(lines):
        if ln in ("논문 바로가기", "목록", "TOP") or ln.startswith("Copyright©"):
            cut = j
            break
    lines = lines[:cut]
    title = lines[0].replace("[하부위장관]", "").strip() if lines else fallback_title
    meta = lines[1] if len(lines) > 1 and "/" in lines[1] else ""
    parts = [p.strip() for p in meta.split("/")] if meta else []
    date = parts[-1] if parts and re.search(r"\d{4}\.\d{1,2}\.\d{1,2}", parts[-1]) else ""
    affil = parts[-2] if len(parts) >= 3 else ""
    author = parts[0] if parts else ""
    rest = lines[2:] if meta else lines[1:]
    full = "\n".join(rest)
    key = []
    m = re.search(r"Key Messages?\s*\n(.*?)(?:\nReferences|\n논문 바로가기|$)", full, re.S | re.I)
    if m:
        for ln in m.group(1).split("\n"):
            ln = re.sub(r"^\s*\d+[\.\)]?\s*", "", ln).strip()
            if ln:
                key.append(ln)
    return {
        "num": "", "title": re.sub(r"\s+", " ", title).strip(),
        "author": author, "affil": affil, "date": date,
        "key": key[:6], "url": url,
        "_body": re.sub(r"\n", " ", full).strip(),
    }


def fetch() -> tuple[list[dict], dict]:
    WORK.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    listing = []
    for page in range(1, 12):
        doc = curl(LIST_URL.format(page))
        items = re.findall(r'href="([^"]*number=(\d+)[^"]*mode=view[^"]*)"[^>]*>(.*?)</a>', doc, re.S)
        n = 0
        for href, num, inner in items:
            txt = html.unescape(re.sub(r"<[^>]+>", " ", inner))
            txt = re.sub(r"\s+", " ", txt).strip()
            if "하부위장관" not in txt:
                continue
            listing.append({"num": num,
                            "title": txt.split("]", 1)[1].strip() if "]" in txt else txt,
                            "url": "https://www.gastrokorea.org" + html.unescape(href)})
            n += 1
        print(f"  list page {page}: {n}", file=sys.stderr)
        if n == 0:
            break
        time.sleep(0.25)

    rows, bodies = [], {}
    for i, it in enumerate(listing, 1):
        fp = CACHE / f"{it['num']}.html"
        if fp.exists() and fp.stat().st_size > 1000:
            doc = fp.read_text(encoding="utf-8", errors="replace")
        else:
            doc = curl(it["url"])
            fp.write_text(doc, encoding="utf-8")
            time.sleep(0.35)
        rec = parse_detail(doc, it["title"], it["url"])
        rec["num"] = it["num"]
        bodies[it["num"]] = rec.pop("_body")
        rows.append(rec)
        if i % 10 == 0:
            print(f"  detail {i}/{len(listing)}", file=sys.stderr)

    rows.sort(key=lambda r: int(r["num"]), reverse=True)
    DATA.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    BODIES.write_text(json.dumps(bodies, ensure_ascii=False), encoding="utf-8")
    print(f"fetched {len(rows)} items -> {DATA.relative_to(ROOT)}")
    return rows, bodies


PROMPT = """다음은 대한소화기학회 교육자료(하부위장관)의 한국어 원문 요약이다. 각 항목에 대해
- "summary": 임상 질문/주제, 핵심 결과, 실전 시사점을 담은 한국어 2–4문장(150–320자)
- "keys": 바로 쓸 수 있는 한국어 불릿 2–4개(각 80자 이내)
- "cat": "polyp" | "crc" | "ibd" | "infection" | "functional" | "case" 중 하나
을 만들라. 원문에 없는 수치·약물·진단을 지어내지 말고, key가 있으면 그것을 뼈대로 삼는다.
출력은 설명 없이 JSON 객체 하나만: {{"<num>": {{"summary": "...", "keys": ["..."], "cat": "..."}}}}.

항목:
{items}
"""


def summarize(rows: list[dict], bodies: dict) -> int:
    summ = json.loads(SUMM.read_text(encoding="utf-8")) if SUMM.exists() else {}
    missing = [r for r in rows if r["num"] not in summ]
    if not missing:
        print("no new items to summarize")
        return 0
    batch, added = [], 0
    for r in missing:
        batch.append({"num": r["num"], "title": r["title"],
                      "key": r["key"], "body": bodies.get(r["num"], "")[:1800]})
        if len(batch) >= 15:
            added += _summarize_batch(batch, summ)
            batch = []
    if batch:
        added += _summarize_batch(batch, summ)
    SUMM.write_text(json.dumps(summ, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"summarized {added} new items -> {SUMM.relative_to(ROOT)}")
    return added


def _summarize_batch(batch: list[dict], summ: dict) -> int:
    prompt = PROMPT.format(items=json.dumps(batch, ensure_ascii=False, indent=1))
    cmd = ["commandcode.cmd", "-p", prompt, "-m", MODEL, "--effort", "low",
           "--permission-mode", "dont-ask", "--no-auto-update", "--skip-onboarding"]
    print(f"  calling commandcode ({MODEL}) for {len(batch)} items ...", file=sys.stderr)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(ROOT), timeout=1200)
    out = r.stdout or ""
    m = re.search(r"\{.*\}", out, re.S)
    if not m:
        print("  ! no JSON in model output; keeping fallback", file=sys.stderr)
        return 0
    try:
        got = json.loads(m.group(0))
    except Exception as e:  # noqa: BLE001
        print(f"  ! bad JSON: {e}", file=sys.stderr)
        return 0
    n = 0
    for k, v in got.items():
        key = f"{int(k):04d}"
        if isinstance(v, dict) and v.get("summary"):
            summ[key] = {"summary": v["summary"], "keys": v.get("keys", [])[:4],
                         "cat": v.get("cat", "case")}
            n += 1
    return n


def build() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    summ = json.loads(SUMM.read_text(encoding="utf-8")) if SUMM.exists() else {}
    by_cat = {c[0]: [] for c in CATS}
    for item in data:
        s = summ.get(f"{int(item['num']):04d}", {})
        cat = s.get("cat", "case")
        cat = cat if cat in by_cat else "case"
        summary = s.get("summary") or " ".join(item.get("key", [])[:2]) or item["title"]
        by_cat[cat].append((item, summary, s.get("keys") or item.get("key", [])[:3]))

    parts = []
    for cid, label, en, lead in CATS:
        rows = by_cat[cid]
        if not rows:
            continue
        parts.append(f'<h2 id="s-{cid}">{label} <span class="mut" style="font-size:.6em">{en}</span></h2>')
        parts.append(f'<p class="glead">{lead} · {len(rows)}편</p>')
        for i, (item, summary, keys) in enumerate(rows, 1):
            keyhtml = "".join(f"<li>{html.escape(k)}</li>" for k in keys[:4])
            parts.append(f"""
<article class="edu-item" id="c{item['num']}">
  <div class="edu-head"><span class="edu-no">{i:02d}</span>
    <div><h3>{html.escape(item['title'])}</h3>
    <p class="edu-meta">{html.escape(item['author'])} · {html.escape(item['affil'])} · {html.escape(item['date'])}</p></div>
  </div>
  <p class="edu-sum">{html.escape(summary)}</p>
  {f'<ul class="edu-keys">{keyhtml}</ul>' if keyhtml else ''}
  <p class="edu-src">출처 · <a href="{html.escape(item['url'])}" target="_blank" rel="noopener">대한소화기학회 교육자료 (하부위장관)</a></p>
</article>""")

    css = """\
.edu-item{border-top:1px solid var(--line);padding:16px 0 6px;break-inside:auto}
.edu-head{display:flex;gap:12px;align-items:baseline}
.edu-no{font-family:var(--mono);font-size:12px;color:var(--acc);letter-spacing:.1em;min-width:2.2em}
.edu-head h3{font-size:17px;margin:0 0 3px;color:var(--ink);line-height:1.35}
.edu-meta{margin:0;font-size:12.5px;color:var(--mut)}
.edu-sum{margin:9px 0 7px;font-size:14.6px;line-height:1.7}
.edu-keys{margin:0 0 7px;padding-left:20px;font-size:13.8px;color:#2b3a34}
.edu-keys li{margin:3px 0}
.edu-src{margin:0 0 6px;font-size:11.5px;color:var(--mut)}
.glead{margin:-4px 0 12px;color:var(--mut);font-size:13.5px}
@media print{.edu-item{break-inside:auto}.edu-head{break-after:avoid}.edu-sum{orphans:2;widows:2}}
"""
    stamp = time.strftime("%Y-%m-%d")
    body = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CFS · 대장내시경 교육자료 워크북 — 대한소화기학회</title>
<meta name="description" content="대한소화기학회 교육자료 하부위장관 {len(data)}편을 정리한 대장내시경 학습 워크북. 용종·절제, 대장암·검진, IBD, 감염, 기능성 질환.">
<link href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/book.css">
<style>{css}</style>
</head>
<body class="dx">
<header class="topbar">
  <a class="brand" href="../index.html">Endoscopy Study</a>
  <span class="chap">CFS · 교육자료 워크북</span>
  <span class="nav"><a href="../egd/index.html">EGD</a><a href="index.html">CFS</a><a href="surveillance.html">추적 간격</a></span>
</header>
<div class="layout">
<main class="cover" style="max-width:940px;margin-inline:auto">
  <div class="chapter-head">
    <div class="no">CFS · EDUCATION</div>
    <h1>대장내시경 교육자료 워크북</h1>
    <p class="lead">대한소화기학회 교육자료 「하부위장관」 {len(data)}편을 한곳에 모아 요약했다. 각 항목은 임상 질문·핵심 결과·실전 포인트로 정리했고, 끝에 원문 링크를 두었다. 로그인 없이 열리는 공개 자료만 사용했다.</p>
  </div>
  <div class="pearl"><div class="t">읽는 법</div><ul>
    <li>위에서부터 용종·절제 → 대장암·검진 → IBD → 감염·허혈 → 기능성·기타 순서다.</li>
    <li>각 항목의 <b>요약</b>은 원문의 결론을 2–4문장으로 옮긴 것이고, <b>핵심</b>은 바로 쓸 수 있는 문장으로 줄인 것이다.</li>
    <li>수치·약물·용량은 원문을 그대로 따랐다. 임상 적용 전 원문과 최신 가이드라인을 확인한다.</li>
    <li>매월 초 새 교육자료를 자동으로 반영한다. 이 판은 <b>{stamp}</b> 갱신.</li>
  </ul></div>
  <p class="edu-src">원저: 대한소화기학회 교육자료(하부위장관) 각 저자 · <a href="https://www.gastrokorea.org/bbs2/index.php?code=education&amp;category=2" target="_blank" rel="noopener">전체 목록</a> · 정리: 김형석, 2026</p>
  {''.join(parts)}
  <a class="back" href="index.html">← CFS 현황으로</a>
  <footer class="credit">
    <p>이 워크북은 대한소화기학회가 공개한 교육자료를 개인 학습용으로 요약한 2차 정리물이다. 원문의 저작권은 학회와 각 저자에게 있으며, 상업적 이용·재배포를 하지 않는다.</p>
    <p>요약의 오류와 해석은 정리한 사람의 것이다. 진단·처방은 최신 가이드라인과 환자 상태를 확인해 결정한다.</p>
  </footer>
</main>
</div>
<button id="totop" title="맨 위로">↑</button>
<script src="../assets/book.js"></script>
</body>
</html>"""
    OUT.write_text(body, encoding="utf-8")
    print(f"built {OUT.relative_to(ROOT)} ({len(data)} items)")


def main() -> None:
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("fetch", "all"):
        rows, bodies = fetch()
    else:
        rows = json.loads(DATA.read_text(encoding="utf-8"))
        bodies = json.loads(BODIES.read_text(encoding="utf-8")) if BODIES.exists() else {}
    if what in ("summarize", "all"):
        summarize(rows, bodies)
    if what in ("build", "all"):
        build()


if __name__ == "__main__":
    main()
