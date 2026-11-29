#!/usr/bin/env bash
# Probe UI testing access without requesting permissions or changing settings.
set -euo pipefail
export LC_ALL=C

level=3
missing=
checks=()

ok() {
  checks+=("OK - $1: $2")
}

unavailable() {
  missing="${missing:+$missing, }$1"
  checks+=("MISSING - $1: $2")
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
  with_timeout 15 /usr/bin/swift - 2>/dev/null <<'SWIFT'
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

platform=$(uname -s)
if [[ "$platform" == Darwin ]]; then
  developer_dir=$(with_timeout 5 /usr/bin/xcode-select -p </dev/null 2>/dev/null) || developer_dir=
  permissions=
  # The Swift and xcrun shims can offer to install tools on an unconfigured Mac.
  if [[ -d "$developer_dir" ]]; then
    # System Events may have exited while idle. Open it in the background for the query.
    with_timeout 5 /usr/bin/open -g -j -b com.apple.systemevents </dev/null >/dev/null 2>&1 || true
    permissions=$(probe_permissions) || true
  fi
  privacy="System Settings > Privacy & Security"
  if [[ "$permissions" == *"accessibility=true"* ]]; then
    ok "Accessibility" "granted to the calling process."
  elif [[ "$permissions" == *"accessibility=false"* ]]; then
    unavailable "Accessibility" "grant access to the host app in $privacy > Accessibility."
  else
    unavailable "Accessibility" "could not check permission. Verify Swift can run with the selected developer tools."
  fi
  if [[ "$permissions" == *"screen_recording=true"* ]]; then
    ok "Screen Recording" "granted to the calling process."
  elif [[ "$permissions" == *"screen_recording=false"* ]]; then
    unavailable "Screen Recording" "grant access to the host app in $privacy > Screen & System Audio Recording."
  else
    unavailable "Screen Recording" "could not check permission. Verify Swift can run with the selected developer tools."
  fi
  if [[ "$permissions" == *"system_events=true"* ]]; then
    ok "System Events query" "UI elements enabled."
  elif [[ "$permissions" == *"system_events=false"* ]]; then
    unavailable "System Events query" "UI elements disabled. Check $privacy > Accessibility."
  elif [[ "$permissions" == *"system_events_error=-1743"* || "$permissions" == *"system_events_error=-1744"* ]]; then
    unavailable "System Events query" "allow the host app to control System Events in $privacy > Automation."
  else
    unavailable "System Events query" "could not query UI elements. Check the selected developer tools and run from a signed-in desktop session."
  fi

  xcode_ready=false
  if [[ -d "$developer_dir" ]] && with_timeout 5 /usr/bin/xcrun --find xcodebuild </dev/null >/dev/null 2>&1; then
    xcode_ready=true
    ok "Xcode tools" "xcodebuild is available."
  else
    unavailable "Xcode tools" "install Xcode and select its developer directory."
  fi

  simulator_ready=false
  simulators=
  if [[ "$xcode_ready" == true ]]; then
    simulators=$(with_timeout 8 /usr/bin/xcrun simctl list devices booted </dev/null 2>/dev/null) || simulators=
  fi
  booted=$(awk '/\(Booted\)/ { count++ } END { print count+0 }' <<< "$simulators")
  if (( booted > 0 )); then
    simulator_ready=true
    ok "iOS Simulator" "$booted booted."
  else
    unavailable "iOS Simulator" "boot an iOS device in Xcode Simulator."
  fi

  macos_automation_ready=false
  if automation=$(with_timeout 5 /usr/bin/automationmodetool </dev/null 2>/dev/null); then
    if [[ "$automation" == *"This device requires user authentication"* ]]; then
      unavailable "Xcode automation authentication" "${automation//$'\n'/ } Authorize a macOS UI test in Xcode."
    elif [[ "$automation" == *"DOES NOT REQUIRE user authentication"* ]]; then
      ok "Xcode automation authentication" "${automation//$'\n'/ }"
      macos_automation_ready=true
    else
      unavailable "Xcode automation authentication" "authentication status unknown. Check automationmodetool in a signed-in macOS session."
    fi
    if [[ "$automation" == *"Automation Mode is enabled."* ]]; then
      macos_automation_ready=true
    fi
  else
    unavailable "Xcode automation authentication" "automationmodetool did not return a status. Check it in a signed-in macOS session."
  fi

  if [[ "$permissions" == *"accessibility=true"* && "$permissions" == *"screen_recording=true"* ]]; then
    level=1
  elif [[ "$xcode_ready" == true && ( "$simulator_ready" == true || "$macos_automation_ready" == true ) ]]; then
    level=2
  fi
else
  unavailable "Desktop access" "macOS-only checks. Browser availability is listed below."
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
  ok "Browsers" "$browsers."
else
  unavailable "Browsers" "install a supported browser or expose its executable on PATH."
fi

printf 'ACCESS: level %s - %s\n' "$level" "${missing:-none missing}"
printf '%s\n' "${checks[@]}"
