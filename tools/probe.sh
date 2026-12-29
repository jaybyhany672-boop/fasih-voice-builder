#!/usr/bin/env bash
# Emulator probe 3: install the app, put the v2 pack in Fasih's voice folder with the app's own uid,
# relaunch, and open the primary-voice list to see whether the pack is recognised.
set +e
OUT="${GITHUB_WORKSPACE:-$PWD}/probe.txt"
exec >>"$OUT" 2>&1

PKG=org.pbt.fasih
DEST=/data/data/$PKG/files/data/voices/Arabic/Marco

echo "=== install ==="
adb install -r -t Fasih.apk
adb shell pm list packages -U | grep -i fasih
UID_APP=$(adb shell pm list packages -U | grep -i "package:$PKG" | sed -E 's/.*uid:([0-9]+).*/\1/' | tr -d '\r')
echo "app uid=$UID_APP"
[ -n "$UID_APP" ] || UID_APP=10167

echo "=== root ==="
adb root
sleep 3
adb wait-for-device

echo "=== push the pack ==="
adb shell mkdir -p $DEST
adb push pack/data/. $DEST/
adb shell chown -R $UID_APP:$UID_APP /data/data/$PKG/files/data/voices
adb shell chmod -R 771 /data/data/$PKG/files/data/voices
adb shell find /data/data/$PKG/files/data/voices -maxdepth 4 -exec ls -ld {} \;

echo "=== relaunch ==="
adb shell am force-stop $PKG
adb shell monkey -p $PKG -c android.intent.category.LAUNCHER 1
sleep 25
adb shell dumpsys window | grep -E "mCurrentFocus"
adb shell uiautomator dump /sdcard/ui2.xml
adb pull /sdcard/ui2.xml ui2.xml
echo "=== ui after install ==="
tr '>' '>\n' < ui2.xml | grep -oE 'text="[^"]+"|content-desc="[^"]+"' | sort -u | head -40

echo "=== tap the primary voice selector ==="
python3 - <<'PY'
import re, subprocess
xml = open("ui2.xml", encoding="utf-8", errors="replace").read()
m = re.search(r'content-desc="Select Primary Voice[^"]*"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
if not m:
    m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"[^>]*content-desc="Select Primary Voice[^"]*"', xml)
if not m:
    print("selector not found")
else:
    x1, y1, x2, y2 = map(int, m.groups())
    print("tapping", (x1 + x2) // 2, (y1 + y2) // 2)
    subprocess.run(["adb", "shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2)])
PY
sleep 8
adb shell uiautomator dump /sdcard/ui3.xml
adb pull /sdcard/ui3.xml ui3.xml
echo "=== voice list ==="
tr '>' '>\n' < ui3.xml | grep -oE 'text="[^"]+"|content-desc="[^"]+"' | sort -u | head -60

echo "=== logcat ==="
adb logcat -d | grep -iE "fasih|rhvoice|marco|voice" | tail -50

echo "=== end ==="
