# v0.1.0-alpha.1

Experimental source release for macOS. Sync call and text alert assignments from local Contacts data to Chirpy with optional Wi-Fi metadata refresh and offline verification. No audio or personal data is distributed.

Read README.md and SECURITY.md before installation. Start with preview and verify. Applying rules can restart Chirpy. Existing manual triggers take priority by default. A missed or changed assignment is possible if contact aliases overlap or a manual rule shadows a contact. No silent removal of stale rules.

## What has been tested

Local source tests cover matching, cache failures, device selection, rollback, job migration, audit retries and privacy of history summaries. One Mac running Chirpy 3.9 demonstrated wireless catalog retrieval, persisted rules, successful scheduled execution and an independent background check. The precise minimum authorization is unknown. An earlier trial without Full Disk Access failed. Later successful runs did not establish which grants were active. Do not assume Full Disk Access is required or that narrower access will work everywhere.

## Live acceptance

1. Record the current permission selections locally. With a fixed helper path and signature, follow the permission comparison in README.md. Check both the scheduled exit status and the independent audit.
2. Run the playback command. Observe an incoming text from a contact with a unique tone and another without an override. Check for the intended sound exactly once and whether the default overlaps.
3. Observe incoming calls with and without an override. Check what happens when answered, declined and silenced. Treat persistent audio or missed alerts as failures. Repeat the playback command. Keep notification contents private.
4. A passing audit, successful conversion or event count does not establish audible playback. Real call and message outcomes remain unverified in this release.
