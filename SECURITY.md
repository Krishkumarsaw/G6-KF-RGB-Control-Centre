# Security Policy

## Reporting a Vulnerability

If you discover a security issue in **G6 KF RGB Control Centre** (for example: command/path injection, unsafe deserialization, privilege-escalation flaw around Windows elevation, or credential/data exposure):

- **Do NOT** post exploit details in a public GitHub Issue before coordination.
- Report privately via GitHub Security Advisories (**Security → Advisories → Report a vulnerability**) on this repository.
- Include reproduction steps, affected version/commit, and potential impact.

---

## Security & Privacy Model

- **No telemetry, analytics, or network calls:** The application operates 100% offline. It makes zero HTTP/network requests and collects no usage metrics.
- **Local storage only:** Preferences, schedules, and presets are stored strictly locally under `%APPDATA%\G6KF_RGB\effects.json` and `%APPDATA%\G6KF_RGB\presets.json` using atomic temp-file replacement (`atomic_write_json`).
- **Validated JSON imports:** Settings backup imports (`Import…` in Settings) enforce UTF-8 JSON parsing, a `256 KB` maximum file size, strict schema/range validation (`validate_settings_backup`), and user confirmation before applying.
- **Privilege model:** Direct hardware writes via Microsoft's inbox Windows ACPI-WMI driver (`wmiacpi.sys`) require Administrator access on Windows (`IsUserAnAdmin()`). No proprietary external EXEs/DLLs, network sockets, or background system services are used.
- **Safe command validation:** Every SCMD `0x67` LED write passes allowlist validation in `engine/protocols/clevo_ec.py` (blocking arbitrary or unsafe EC register writes); see [`engine/SAFETY.md`](engine/SAFETY.md).
