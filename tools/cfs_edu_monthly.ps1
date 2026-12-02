# Monthly CFS education workbook refresh (1st of every month, 04:30 KST).
# collects new society articles, summarizes them with Command Code
# (deepseek-v4.1-flash, fixed), rebuilds cfs/edu.html, commits and pushes.
# Pages + PDF release are produced by GitHub Actions on push.

$ErrorActionPreference = 'Continue'
$ROOT = 'D:\kimaki-projects\endoscopy-study'
$LOG = "$ROOT\work\cfs_edu\monthly.log"
$env:PYTHONIOENCODING = 'utf-8'
$env:GIT_TERMINAL_PROMPT = '0'
$env:PATH = "$env:APPDATA\npm;$env:PATH"
Set-Location $ROOT

function Log($m) {
  $t = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
  New-Item -ItemType Directory -Force -Path (Split-Path $LOG) | Out-Null
  "$t  $m" | Out-File -Append -Encoding UTF8 $LOG
}

Log "cfs-edu monthly start"

python tools\cfs_edu.py all *>> $LOG
if ($LASTEXITCODE -ne 0) { Log "pipeline failed ($LASTEXITCODE)"; exit 1 }

git add cfs/edu-data.json cfs/edu-summary.json cfs/edu.html *>> $LOG
$changed = git diff --cached --quiet; if ($?) { Log "no changes"; exit 0 }

$msg = @"
chore(cfs): 월간 교육자료 워크북 갱신

대한소화기학회 하부위장관 교육자료를 다시 수집·요약해 cfs/edu.html을 갱신했습니다.

Co-authored-by: CommandCodeBot <noreply@commandcode.ai>
"@
[IO.File]::WriteAllText("$ROOT\work\cfs_edu\commitmsg.txt", $msg, (New-Object Text.UTF8Encoding($false)))
git commit -F "$ROOT\work\cfs_edu\commitmsg.txt" *>> $LOG

for ($i = 1; $i -le 3; $i++) {
  git pull --rebase --autostash origin master *>> $LOG
  git push origin master *>> $LOG
  if ($LASTEXITCODE -eq 0) { Log "pushed"; break }
  Start-Sleep -Seconds 10
}
Log "cfs-edu monthly done"
