# Privacy and reporting

This tool handles personal data. The Contacts database is opened read-only. The tool requests only catalog and purchase metadata from the pinned phone. Purchase property lists can contain account or transaction data. Cached WAVs, snapshots and rules may disclose contact names and preferences. Keep the following directories private.

- ~/Library/Application Support/ChirpySync
- ~/.config/chirpy-tone-sync
- ~/Library/Logs/ChirpyToneSync.log
- Personal audio sources and any preference exports

The CLI reports aggregate counts. Errors, paths and OS diagnostics can identify you. Redact logs before sharing. Never commit real fixtures, phone identifiers, credentials, receipt data, contact records, licenses or audio. Git ignore patterns are a convenience only.

The app is built locally. Review the source before installing. No telemetry or hosted service is required. A linked device must already be trusted. The helper requests Contacts access, which may be insufficient for private databases. No privacy settings are changed programmatically.

Send security reports privately to the repository owner using a private advisory if enabled. Use synthetic reproduction steps only. For unintended rule changes, stop the job and preserve a private snapshot before rollback.

## Permissions audit

Full Disk Access is broad and is not requested by the installer. An administrator can inspect or revoke it separately. The helper needs current tone assignments, and currently reads private SQLite stores. Prefer a passing restricted configuration. Avoid authorizing a general-purpose shell or Python interpreter. Never attach raw database files or full preference exports to reports. The audit validates observable access, not macOS privacy policy state.
