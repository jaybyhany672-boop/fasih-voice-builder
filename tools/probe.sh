#!/usr/bin/env bash
# Emulator probe 2: install the app, put the v2 pack where Fasih keeps its voices, and see whether
# the app lists it. Everything goes to probe.txt, which the workflow prints in the run summary.
set +e
OUT="${GITHUB_WORKSPACE:-$PWD}/probe.txt"
exec >>"$OUT" 2>&1

PKG=org.pbt.fasih
VOICES=/data/data/$PKG/files/data/voices
DEST=$VOICES/Arabic/Marco

echo "=== install ==="
adb install -r -t Fasih.apk
adb shell pm path $PKG
adb shell pm list packages | grep -i fasih

echo "=== root ==="
adb root
sleep 3
adb wait-for-device

echo "=== existing voices ==="
adb shell ls -la $VOICES
adb shell ls -la $VOICES/Arabic

echo "=== push the pack ==="
adb shell mkdir -p $DEST
for f in pack/data/*; do
  echo "push $f"
  adb push "$f" $DEST/
done
adb shell ls -la $DEST
UID_APP=$(adb shell stat -c %u /data/data/$PKG/files/data | tr -d '\r')
[ -n "$UID_APP" ] || UID_APP=u0_a167
echo "app uid=$UID_APP"
adb shell chown -R $UID_APP:$UID_APP $DEST
adb shell chmod -R 700 $DEST
adb shell ls -la $DEST

echo "=== relaunch ==="
adb shell am force-stop $PKG
adb shell monkey -p $PKG -c android.intent.category.LAUNCHER 1
sleep 25
adb shell dumpsys window | grep -E "mCurrentFocus"

echo "=== ui after install ==="
adb shell uiautomator dump /sdcard/ui2.xml
adb pull /sdcard/ui2.xml ui2.xml
if [ -f ui2.xml ]; then
  tr '>' '>\n' < ui2.xml | grep -oE 'text="[^"]+"|content-desc="[^"]+"' | sort -u | head -40
fi

echo "=== open the voice menu ==="
NODE=$(tr '>' '>\n' < ui2.xml | grep -oE 'content-desc="Select Primary Voice[^"]*"[^>]*bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]"' | head -1)
echo "node: $NODE"
B=$(echo "$NODE" | grep -oE '\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]')
echo "bounds: $B"
if [ -n "$B" ]; then
  set -- $(echo "$B" | tr -d '[]' | tr ',' ' ')
  adb shell input tap $(( ($1+$3)/2 )) $(( ($2+$4)/2 ))
  sleep 6
  adb shell uiautomator dump /sdcard/ui3.xml
  adb pull /sdcard/ui3.xml ui3.xml
  echo "=== voice list ==="
  tr '>' '>\n' < ui3.xml | grep -oE 'text="[^"]+"|content-desc="[^"]+"' | sort -u | head -60
fi

echo "=== logcat ==="
adb logcat -d | grep -iE "fasih|rhvoice|marco" | tail -40

echo "=== end ==="
