# Security Policy

## Supported Versions

Only the latest release on `main` receives security updates.

## Reporting a Vulnerability

Because Zavox reads raw `/dev/input/event*` devices via the Linux `input` group to detect push-to-talk key release on Wayland, we take input isolation and local D-Bus security seriously.

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, report them privately via [GitHub Security Advisories](https://github.com/Ibadat-Ali86/zavox/security/advisories/new). Include:
- Affected component (`zavox` daemon or GNOME Shell extension)
- Steps to reproduce or proof of concept
- Potential impact

You can expect an acknowledgment within 72 hours and a coordinated fix before public disclosure.
