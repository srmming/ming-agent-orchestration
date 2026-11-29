#!/usr/bin/env bash
# Probe UI testing access without requesting permissions or changing settings.
set -euo pipefail
export LC_ALL=C

json_path=
if [[ $# -gt 0 ]]; then
  if [[ $# -ne 2 || "$1" != --json || -z "$2" ]]; then
    printf 'Usage: %s [--json <file>]\n' "$0" >&2
    exit 2
  fi
  json_path=$2
fi

macos_level=3
ios_level=3
web_level=3
macos_missing=()
ios_missing=()
web_missing=()
missing=
checks=()

ok() {
  checks+=("OK - $1: $2")
}

unavailable() {
  local item="$2${4:+ ($4)}"
  case "$1" in
    macos) macos_missing+=("$item") ;;
    ios) ios_missing+=("$item") ;;
    web) web_missing+=("$item") ;;
  esac
  missing="${missing:+$missing, }$1: $item"
  checks+=("MISSING - $2: $3")
}

with_timeout() {
  # Kill the whole probe if it times out, including any Swift compiler children.
  /usr/bin/perl -MPOSIX=setpgid -e '
    my $seconds = shift;
    my $pid = fork();
    exit 127 unless defined $pid;
    if ($pid == 0) {
      setpgid(0, 0);
      exec @ARGV or exit 127;
    }
    $SIG{ALRM} = sub {
      kill "KILL", -$pid;
      kill "KILL", $pid;
      waitpid($pid, 0);
      exit 124;
    };
    alarm $seconds;
    waitpid($pid, 0);
    alarm 0;
    exit(($? & 127) ? 128 + ($? & 127) : $? >> 8);
  ' "$@"
}

probe_permissions() {
  with_timeout 15 swift - 2>/dev/null <<'SWIFT'
import ApplicationServices
import Foundation

print("accessibility=\(AXIsProcessTrusted())")
print("screen_recording=\(CGPreflightScreenCaptureAccess())")

// Equivalent to asking System Events for "UI elements enabled" in AppleScript,
// with an explicit no-consent-prompt option on the outgoing Apple event.
let target = NSAppleEventDescriptor(bundleIdentifier: "com.apple.systemevents")
let query = NSAppleEventDescriptor(
    eventClass: AEEventClass(kAECoreSuite), eventID: AEEventID(kAEGetData),
    targetDescriptor: target, returnID: AEReturnID(kAutoGenerateReturnID),
    transactionID: AETransactionID(kAnyTransactionID)
)
let property = NSAppleEventDescriptor.record()
property.setDescriptor(.init(typeCode: DescType(cProperty)), forKeyword: AEKeyword(keyAEDesiredClass))
property.setDescriptor(.null(), forKeyword: AEKeyword(keyAEContainer))
property.setDescriptor(.init(enumCode: OSType(formPropertyID)), forKeyword: AEKeyword(keyAEKeyForm))
property.setDescriptor(.init(typeCode: 0x7569656e), forKeyword: AEKeyword(keyAEKeyData)) // 'uien'
if let specifier = property.coerce(toDescriptorType: DescType(typeObjectSpecifier)) {
    query.setParam(specifier, forKeyword: AEKeyword(keyDirectObject))
    let options: NSAppleEventDescriptor.SendOptions = [
        .waitForReply, .neverInteract, .init(rawValue: UInt(kAEDoNotPromptForUserConsent))
    ]
    do {
        let reply = try query.sendEvent(options: options, timeout: 3)
        if let error = reply.paramDescriptor(forKeyword: AEKeyword(keyErrorNumber)), error.int32Value != 0 {
            print("system_events_error=\(error.int32Value)")
        } else if let enabled = reply.paramDescriptor(forKeyword: AEKeyword(keyDirectObject)) {
            print("system_events=\(enabled.booleanValue)")
        }
    } catch {
        print("system_events_error=\((error as NSError).code)")
    }
}
SWIFT
}

probe_ios() {
  local simulators status booted
  if simulators=$(with_timeout 8 xcrun simctl list devices booted --json </dev/null 2>/dev/null); then
    if ! booted=$(python3 -c '
import json
import sys

devices = json.load(sys.stdin)["devices"]
print(sum(
    device["state"] == "Booted"
    for runtime, entries in devices.items()
    if runtime.startswith("com.apple.CoreSimulator.SimRuntime.iOS-")
    for device in entries
))
' <<< "$simulators" 2>/dev/null); then
      unavailable ios "iOS Simulator" "simctl returned unreadable output. Check Xcode Simulator." "unreadable output"
    elif (( booted > 0 )); then
      ios_level=2
      ok "iOS Simulator" "$booted booted."
    else
      unavailable ios "iOS Simulator" "no booted iOS devices. Boot an iOS device in Xcode Simulator." "no booted iOS devices"
    fi
  else
    status=$?
    if [[ "$status" == 124 ]]; then
      unavailable ios "iOS Simulator" "probe timed out. Check Xcode Simulator." "probe timed out"
    else
      unavailable ios "iOS Simulator" "probe failed (exit $status). Check xcrun simctl and Xcode Simulator." "probe failed"
    fi
  fi
}

write_preflight() {
  local IFS=$'\n'
  python3 - "$json_path" "$macos_level" "${macos_missing[*]-}" "$ios_level" "${ios_missing[*]-}" "$web_level" "${web_missing[*]-}" <<'PYTHON'
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

output, macos_level, macos_missing, ios_level, ios_missing, web_level, web_missing = sys.argv[1:]
platforms = {
    name: {"level": int(level), "missing": missing.splitlines()}
    for name, level, missing in (
        ("macos", macos_level, macos_missing),
        ("ios", ios_level, ios_missing),
        ("web", web_level, web_missing),
    )
}
data = {
    "platforms": platforms,
    "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
}
Path(output).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PYTHON
}

platform=$(uname -s)
if [[ "$platform" == Darwin ]]; then
  developer_dir=$(with_timeout 5 xcode-select -p </dev/null 2>/dev/null) || developer_dir=
  permissions=
  # The Swift and xcrun shims can offer to install tools on an unconfigured Mac.
  if [[ -d "$developer_dir" ]]; then
    # System Events may have exited while idle. Open it in the background for the query.
    with_timeout 5 open -g -j -b com.apple.systemevents </dev/null >/dev/null 2>&1 || true
    permissions=$(probe_permissions) || true
  fi
  privacy="System Settings > Privacy & Security"
  if [[ "$permissions" == *"accessibility=true"* ]]; then
    ok "Accessibility" "granted to the calling process."
  elif [[ "$permissions" == *"accessibility=false"* ]]; then
    unavailable macos "Accessibility" "grant access to the host app in $privacy > Accessibility."
  else
    unavailable macos "Accessibility" "could not check permission. Verify Swift can run with the selected developer tools."
  fi
  if [[ "$permissions" == *"screen_recording=true"* ]]; then
    ok "Screen Recording" "granted to the calling process."
  elif [[ "$permissions" == *"screen_recording=false"* ]]; then
    unavailable macos "Screen Recording" "grant access to the host app in $privacy > Screen & System Audio Recording."
  else
    unavailable macos "Screen Recording" "could not check permission. Verify Swift can run with the selected developer tools."
  fi
  if [[ "$permissions" == *"system_events=true"* ]]; then
    ok "System Events query" "UI elements enabled."
  elif [[ "$permissions" == *"system_events=false"* ]]; then
    unavailable macos "System Events query" "UI elements disabled. Check $privacy > Accessibility."
  elif [[ "$permissions" == *"system_events_error=-1743"* || "$permissions" == *"system_events_error=-1744"* ]]; then
    unavailable macos "System Events query" "allow the host app to control System Events in $privacy > Automation."
  else
    unavailable macos "System Events query" "could not query UI elements. Check the selected developer tools and run from a signed-in desktop session."
  fi

  xcode_ready=false
  if [[ -d "$developer_dir" ]] && with_timeout 5 xcrun --find xcodebuild </dev/null >/dev/null 2>&1; then
    xcode_ready=true
    ok "Xcode tools" "xcodebuild is available."
    probe_ios
  else
    unavailable macos "Xcode tools" "install Xcode and select its developer directory."
    unavailable ios "iOS Simulator" "could not run simctl. Install Xcode and select its developer directory." "Xcode tools unavailable"
  fi

  macos_automation_ready=false
  if automation=$(with_timeout 5 automationmodetool </dev/null 2>/dev/null); then
    if [[ "$automation" == *"This device requires user authentication"* ]]; then
      unavailable macos "Xcode automation authentication" "${automation//$'\n'/ } Authorize a macOS UI test in Xcode."
    elif [[ "$automation" == *"DOES NOT REQUIRE user authentication"* ]]; then
      ok "Xcode automation authentication" "${automation//$'\n'/ }"
      macos_automation_ready=true
    else
      unavailable macos "Xcode automation authentication" "authentication status unknown. Check automationmodetool in a signed-in macOS session."
    fi
    if [[ "$automation" == *"Automation Mode is enabled."* ]]; then
      macos_automation_ready=true
    fi
  else
    unavailable macos "Xcode automation authentication" "automationmodetool did not return a status. Check it in a signed-in macOS session."
  fi

  if [[ "$permissions" == *"accessibility=true"* && "$permissions" == *"screen_recording=true"* ]]; then
    macos_level=1
  elif [[ "$xcode_ready" == true && "$macos_automation_ready" == true ]]; then
    macos_level=2
  fi
else
  unavailable macos "Desktop access" "macOS-only check."
  unavailable ios "iOS Simulator" "requires macOS and Xcode."
fi

browsers=
find_browser() {
  local label=$1 candidate
  shift
  for candidate in "$@"; do
    if [[ "$candidate" == /* ]]; then
      [[ "$platform" == Darwin && -d "$candidate" ]] || continue
    else
      command -v "$candidate" >/dev/null 2>&1 || continue
    fi
    browsers="${browsers:+$browsers, }$label"
    return
  done
}

find_browser Safari "/Applications/Safari.app" "/System/Applications/Safari.app"
find_browser Chrome google-chrome google-chrome-stable "/Applications/Google Chrome.app" "${HOME:-}/Applications/Google Chrome.app"
find_browser Chromium chromium chromium-browser "/Applications/Chromium.app" "${HOME:-}/Applications/Chromium.app"
find_browser Firefox firefox firefox-esr "/Applications/Firefox.app" "${HOME:-}/Applications/Firefox.app"
find_browser Edge microsoft-edge microsoft-edge-stable "/Applications/Microsoft Edge.app" "${HOME:-}/Applications/Microsoft Edge.app"
find_browser Brave brave brave-browser "/Applications/Brave Browser.app" "${HOME:-}/Applications/Brave Browser.app"
if [[ -n "$browsers" ]]; then
  web_level=2
  ok "Browsers" "$browsers."
else
  unavailable web "Browsers" "install a supported browser or expose its executable on PATH."
fi

if [[ -n "$json_path" ]]; then
  write_preflight
fi
printf 'ACCESS: macos=%s ios=%s web=%s - %s\n' "$macos_level" "$ios_level" "$web_level" "${missing:-none missing}"
printf '%s\n' "${checks[@]}"
