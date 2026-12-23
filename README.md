# Chirpy Tone Sync

An experimental macOS companion that reads call and text tone assignments from local Contacts data and builds notification rules for Chirpy. It uses the paired iPhone's catalog to identify sounds and converts your local audio files to WAV. It never writes to Contacts or the phone.

This is a source project for local builds. It is independent of Apple and Chirpy. It uses private data formats observed with Chirpy 3.9. A macOS, iOS or Chirpy update can break compatibility.

## What it can do

- Resolve purchased tones by signed persistent ID, imported tones by GUID, and named system tones by local resource filename.
- Work from cached metadata while a phone is asleep or unreachable. Refresh through the existing Wi-Fi pairing when available.
- Reconcile separate Phone and Messages rules using full names, organizations and nicknames. Skip ambiguous names and retain distinct aliases.
- Preview before writing, check repeatability, verify conversions, and keep a previous rules snapshot.

This is notification matching. It does not replace the native call audio engine. It cannot guarantee exclusive playback, stop playback on answer, or reproduce global defaults, Emergency Bypass, vibrations, Focus or silent mode. Notification text can match a name in message content. Hidden previews and ambiguous names can cause missed or duplicate alerts. Test with a non-sensitive notification before relying on it.

## Prerequisites

- macOS, Python 3.9 or later, Xcode Command Line Tools for the helper, and a working Chirpy installation with at least one saved rule. Check that Chirpy can already see an incoming notification. The CLI runs without a background helper.
- Locally synced Contacts with at least one explicit ringtone or text assignment. Terminal and the background app have separate privacy contexts.
- Your own original custom .m4r files in a single directory. The phone connection reads metadata only. Built-in sounds use macOS resources.
- For wireless lookup, a previously trusted iPhone visible via Wi-Fi and libimobiledevice with afcclient, ideviceinfo and idevice_id. On a Homebrew Mac use `brew install libimobiledevice`. No paid API or Python package dependencies. Existing cached installations can skip pairing. See [Apple Wi-Fi sync](https://support.apple.com/guide/mac-help/mchlada1d602/mac) and [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice).

## First run

From the repository root run the following. Commands assume the selected python3 satisfies the version requirement.

```sh
python3 -m unittest -v
python3 chirpy-tone-sync init
python3 chirpy-tone-sync config
```

Edit `~/.config/chirpy-tone-sync/settings.ini` if the audio directory differs. The example is [settings.ini](settings.ini). Init preserves existing settings. Keep the source directory separate from your private audio and metadata.

For a new wireless setup, make exactly one paired iPhone visible. Run `python3 chirpy-tone-sync pair`. This pins its identifier locally and requests the catalog. It cannot establish iOS trust or override a lock. For built-in sounds only, skip pairing.

```sh
python3 chirpy-tone-sync preview --offline
python3 chirpy-tone-sync verify --offline
```

Preview reports coverage and rule counts. Verify can create local audio cache files. It checks for missing audio, duplicate IDs and repeat planning. Look for zero unresolved assignments and REPEAT=PASS. Read the limitations above before proceeding. A reserved rule name starting with [ChirpySync] denotes a managed rule. Rename any unrelated rules using that prefix before enabling sync.

To apply once, use `python3 chirpy-tone-sync sync --offline`. This may quit and reopen Chirpy. To enable periodic sync, use `python3 chirpy-tone-sync install`. Installation also applies the plan when run_at_login is enabled. Allow Contacts access for Chirpy Tone Sync when macOS prompts. Inspect `python3 chirpy-tone-sync status` and `python3 chirpy-tone-sync logs`. Look for an exit code of zero and a second successful run after the interval. A timer job can be idle between runs.

## Migration from chirpy-sync

Use a fresh checkout alongside the old project. Keep the old folder until migration succeeds. Run init, verify --offline and install. Skip pair if already pinned. The shared private cache, device pin, generated IDs and existing WAV paths remain under ~/Library/Application Support/ChirpySync. The new installer recognizes the original local.chirpy-sync job pointing at chirpy-sync/sync.py. It snapshots existing job plists and rules, stops the old job, verifies the new helper under launchd, then retires the old plist after a successful switch. On a failed trial it attempts to restore previously loaded jobs. Review the backup path printed during install. A restored job may still have its original permissions issue.

The new process is ChirpyToneSync, the app is Chirpy Tone Sync.app in /Applications or ~/Applications and the label is local.chirpy-tone-sync. The helper uses an ad hoc signature and runs a bundled copy of sync.py with the installing interpreter in isolated mode. If you upgrade the engine, uninstall the job and archive the old app outside both Applications folders before reinstalling. A new signature may require new consent.

## Controls and recovery

| Command after python3 chirpy-tone-sync | Effect |
| --- | --- |
| config | Show local INI and path |
| refresh | Attempt a wireless refresh and preview using valid cached data on failure |
| preview, verify, sync | Plan, validate or apply. Each accepts --offline |
| sync --allow-removal | Allow obsolete managed rules to be removed after reviewing preview |
| status, logs | Print launchd state or recent local log lines |
| stop, start, restart | Unload or reload the current job for this login |
| rollback | Stop the new job and swap the previous rule snapshot with current rules |
| uninstall | Unload and remove the new job plist. Leaves rules, app, cache and settings intact |

Before rollback, preserve manual changes you made after the snapshot. Rollback replaces the entire saved rule list. Stop alone does not prevent reloading on login. Uninstall for persistent disablement. Do not delete cached WAVs while any Chirpy rule uses them.

## Settings

- service.interval_seconds allows 60 to 86400. run_at_login controls the initial run upon loading. Reinstall to change the timer or login behavior.
- wireless.enabled disables all phone requests when false. refresh_hours allows 1 to 8760. Missing metadata may trigger earlier retries. Individual purchase metadata is reused until a forced refresh. Inspect refreshed counts, since a successful offline plan does not prove current phone connectivity.
- sync.audio_dir accepts an absolute path or tilde. calls and texts enable independent channels. Disabled channels retain managed rules. Leave at least one enabled. volume ranges from 0 to 100 for generated rules.
- update_existing_audio defaults to no. Existing literal triggers take precedence, including disabled rules. Opting in updates audio for enabled manual rules whose literal triggers resolve to one tone. Wildcard defaults are preserved. Removing managed rules requires an explicit foreground command.

## Troubleshooting

If verify works in Terminal but the agent fails, check the migration log, Contacts consent, and the background job's exit code. Contacts authorization may not allow direct reads of the database. Do not grant a general-purpose interpreter unrestricted disk access to work around this. Use the foreground command if the helper cannot read Contacts. A failed catalog download leaves valid cached metadata in place. If resolution fails, check original file names, ambiguous titles and system sound availability. An empty or unsupported Contacts source cannot safely establish deletion.

See [security notes](SECURITY.md) and [testing and contributions](CONTRIBUTING.md).

## Verify background access with minimal permissions

An existing /Applications/Chirpy Tone Sync.app is recognized. Fresh builds default to the current user’s Applications folder. Duplicate copies cause an explicit stop. Changing the CLI does not require re-signing an unchanged helper.

Run `python3 chirpy-tone-sync audit` after installation. It validates the signature, engine, job path, timer, legacy job removal, unique IDs and every local audio reference, including manual rules. It compares foreground and one-shot background verification counts and checks preferences for changes. The probe uses a temporary launchd label and the installed helper in offline verify mode. It can populate missing WAVs. It does not stop or alter your scheduled job. A simultaneous sync can hold the lock. The audit retries confirmed file-lock contention twice. Other helper errors stop immediately. The latest helper failure is retained locally at ~/Library/Logs/ChirpyToneSync/last-audit-failure.log even after a successful retry. Treat it as private. Inspect the printed production exit code separately. Passing the probe does not prove playback or show which permissions were granted.

1. Establish a passing baseline. Leave the app at the same path. Keep Contacts authorization enabled.
2. In System Settings > Privacy & Security, inspect the helper’s Full Disk Access setting. If enabled, turn it off for this helper alone. Do not change Terminal or Python permissions. Rerun audit.
3. If database access fails, check Files & Folders for a folder-specific choice. Where macOS offers it, allow only ~/Library/Application Support/AddressBook and repeat the test. Apple may not offer that location or access mode. The database can include the full address book.
4. If successful, confirm the regular job’s run count increases and its last exit code stays zero after a full interval. If unsuccessful, stop the job and use foreground sync, or restore the previously working setting only after reviewing its scope. No permission change is automatic.

See [Apple’s access controls](https://support.apple.com/en-us/149699). CNContactStore authorization alone does not establish direct database access. Cached tone metadata does not contain current contact assignments. A cached snapshot of assignments would miss changes and could restore outdated rules, so no snapshot is used as a live Contacts substitute.

## Playback evidence

Run `python3 chirpy-tone-sync playback` before and after ordinary incoming calls and texts. This optional local command counts retained Phone and Messages events, error flags and explicit references to currently saved rule IDs. It prints no notification text. A missing ID field is inconclusive. Counts can roll over. A rule ID alone cannot prove the sound was audible, unique or stopped on answer. For the live acceptance procedure see [release notes](RELEASE.md).

## License

[MIT](LICENSE) covers this project's code and documentation. Supply your own licensed Chirpy installation and audio. Apple and Chirpy software, recordings, device catalogs and personal data are not included.

## Compare saved rules and observe notifications

From an installed checkout run `python3 reconcile.py` for an offline audit. Add `--watch 300` to observe new Phone and Messages event IDs for five minutes. This command does not call or message anyone, play audio, change permissions, or apply a plan. It uses the existing audit, which can populate cached WAVs and save private diagnostic errors. The scheduled service continues independently.

- A matching plan checks rule IDs, complete rule dictionaries and list order. Manual overrides preserved by policy can still differ from the phone.
- The overlap report counts wildcard triggers, literal triggers and wildcard exclusions. It cannot infer Chirpy's precedence or exclusion behavior.
- The duration report measures source file length. A long ringtone can continue after an answer if the player does not stop it. This companion has no supported call-state or playback-stop integration.
- Event references are an aggregate heuristic for enabled, app-specific rules. The observer compares new IDs with the rules at the start. It ignores new records without an event ID and does not save event contents. A missing reference is inconclusive. Only listening can confirm which sound played and when it stopped.
- A successful background probe demonstrates effective read access for that run. It cannot determine which permission granted that access. Check the production exit code separately.
