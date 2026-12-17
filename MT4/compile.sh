#!/bin/bash
# คอมไพล์ .mq4 ด้วย MetaEditor ที่มากับแอป MetaTrader 4 บน Mac — ไม่ต้องกด F7 เอง
#   ./compile.sh                 ทุกไฟล์ในโฟลเดอร์นี้
#   ./compile.sh MySignal.mq4    เฉพาะไฟล์
#   ./compile.sh --out โฟลเดอร์    เก็บไฟล์ .ex4 ที่ได้ไว้ด้วย
# ทำงานใน Wine ชั่วคราวคนละชุดกับ MT4 ที่เปิดเทรดอยู่ ไม่แตะโฟลเดอร์ MT4 จริง
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="/Applications/MetaTrader 4.app/Contents/SharedSupport/wine/bin"
MT4="$HOME/Library/Application Support/net.metaquotes.wine.metatrader4/drive_c/Program Files (x86)/MetaTrader 4"
[ -x "$APP/wine64" ] && [ -f "$MT4/metaeditor.exe" ] || { echo "ไม่พบ MetaTrader 4 ในเครื่องนี้"; exit 2; }

OUT=""
if [ "${1:-}" = "--out" ]; then
  mkdir -p "${2:?ใส่ชื่อโฟลเดอร์ด้วย}"; OUT="$(cd "$2" && pwd)"; shift 2
fi
TMP="$(mktemp -d /tmp/mq4.XXXXXX)"
export WINEPREFIX="$TMP/wp" WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=;winemenubuilder.exe=d"
trap '"$APP/wineserver" -k 2>/dev/null; rm -rf "$TMP"' EXIT
mkdir -p "$WINEPREFIX"
"$APP/wine64" wineboot -i >/dev/null 2>&1
D="$WINEPREFIX/drive_c/mt"; mkdir -p "$D/MQL4/Experts"
cp "$MT4/metaeditor.exe" "$D/"; cp -R "$MT4/MQL4/Include" "$D/MQL4/"; cd "$D" || exit 2

[ $# -gt 0 ] || set -- "$HERE"/*.mq4
bad=0
for f in "$@"; do
  n="$(basename "$f" .mq4)"
  cp "$HERE/$n.mq4" MQL4/Experts/ || { bad=1; continue; }
  # perl alarm = กันค้าง (macOS ไม่มีคำสั่ง timeout) · MetaEditor คืน exit code ไม่แน่นอน จึงอ่านจาก log
  perl -e 'alarm 60; exec @ARGV' "$APP/wine64" metaeditor.exe \
    "/compile:C:\\mt\\MQL4\\Experts\\$n.mq4" "/include:C:\\mt\\MQL4" /log >/dev/null 2>&1
  log="$(iconv -f UTF-16 -t UTF-8 "MQL4/Experts/$n.log" 2>/dev/null | tr -d '\r')"
  if [ -f "MQL4/Experts/$n.ex4" ] && grep -q "Result: 0 errors" <<<"$log"; then
    echo "ผ่าน    $n — $(grep -o '[0-9]* warnings' <<<"$log")"
    [ -n "$OUT" ] && cp "MQL4/Experts/$n.ex4" "$OUT/"
  else
    bad=1; echo "ไม่ผ่าน $n"
  fi
  grep -E " : (error|warning)" <<<"$log" | sed 's/^/        /'
done
exit $bad
