# Troubleshooting

- Environment mismatch. Run the exact venv Python with `-m vsm --version`
  and use the same path for docs, imports and execution.
- Host hangs during startup or the output directory stays empty. Check
  `vsm doctor --json` and follow [execution diagnostics](execution-environment.md).
- Bundle missing. Check `artifacts.directory` in the doctor report. Editable
  installs discover the imported repository's `artifacts/` automatically.
  Ask for a path only when the required bundle cannot be located.
- SSH failure. Check target reachability, SFTP availability and the configured
  host key. Keep recovery evidence if cleanup is unconfirmed.
- Metric unavailable. Check target-side tools, paths and permissions. Report
  missing optional hardware sources explicitly.
- Output collision. Supply a fresh path; `Run` creates it on entry.
- Unfinalized log. Move log access after the capture context exits. Preserve
  incomplete status and investigate the collector diagnostics.
