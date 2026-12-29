#!/usr/bin/env bash
# Emulator probe: install the published Fasih app, launch it, and dump what it looks like from adb.
# Everything goes to probe.txt (read back in the run summary) so a failure is still readable.
set +e
OUT="${GITHUB_WORKSPACE:-$PWD}/probe.txt"
exec >>"$OUT" 2>&1

echo "=== devices ==="
adb devices

echo "=== install ==="
adb install -r -t Fasih.apk
echo "install exit=$?"

echo "=== packages ==="
adb shell pm list packages | grep -i fasih

echo "=== path ==="
adb shell pm path org.pbt.fasih

echo "=== launch ==="
adb shell monkey -p org.pbt.fasih -c android.intent.category.LAUNCHER 1
sleep 20

echo "=== focus ==="
adb shell dumpsys window | grep -E "mCurrentFocus|mFocusedApp"

echo "=== ui dump ==="
adb shell uiautomator dump /sdcard/ui.xml
adb pull /sdcard/ui.xml ui.xml

echo "=== ui nodes ==="
if [ -f ui.xml ]; then
  tr '>' '>\n' < ui.xml | grep -oE 'text="[^"]+"|content-desc="[^"]+"' | sort -u | head -60
fi

echo "=== root ==="
adb root
sleep 3
adb wait-for-device

echo "=== data dir ==="
adb shell ls -la /data/data/org.pbt.fasih/files
adb shell ls -la /data/data/org.pbt.fasih/files/data
adb shell ls -la /data/data/org.pbt.fasih/files/data/voices

echo "=== logcat ==="
adb logcat -d | grep -iE "fasih|rhvoice" | tail -40

echo "=== end ==="
