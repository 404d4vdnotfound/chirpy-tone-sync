# Testing and contributions

Run `python3 -m unittest -v` and `git diff --check` from the checkout. Use temporary homes and mock device, process, preference and launchd interfaces. Add a failing regression case before changing a parser. No real personal data or proprietary audio in tests. No CI service is required.

## Architecture

- sync.py joins Contacts rows by owner, resolves identifiers and filenames, plans rules, converts audio, and writes only the saved_rules preference.
- chirpy-tone-sync handles user commands, configuration, local app builds and migration.
- Agent.m requests consent and launches only fixed verify or apply modes.
- settings.ini contains portable defaults. Runtime files live outside Git.

## macOS release checklist

1. Test on a disposable account with a saved manual rule. Record OS, Python, Chirpy and libimobiledevice versions.
2. Verify new and existing setups. Confirm offline mode makes no phone requests. Compare before and after manual rule IDs, text conditions and audio URLs.
3. Test two devices, a missing custom sound, a shared name with different aliases, and a corrupt download. Check that incomplete resolution cannot replace the rule set.
4. Install with consent denied, then with consent granted. Check failed migration restoration, first launch and the scheduled second run. A successful unit test does not verify macOS privacy permissions.
5. Test real incoming calls and messages, dismissal, defaults and overlapping triggers. Document any double playback. Test rollback and uninstall.
6. Review the complete tracked file list and history before publishing. Check the MIT notice and confirm rights before distributing third-party material.

For permission regressions record the same app path, signature and version throughout the test. Run audit with the baseline, Contacts alone and scoped folder access if available. Record the one-shot check and the regular timer result separately. Never commit logs. A local CLI update must preserve the installed app identity and existing settings.
