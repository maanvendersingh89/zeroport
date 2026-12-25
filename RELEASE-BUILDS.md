# Automated installer builds

1. Create a GitHub repository and upload the CONTENTS of this ZeroPort folder, including the hidden `.github` directory, to the repository root. `app.py` and `.github/workflows/build.yml` must be at the paths shown.
2. Open the repository's Actions tab. Enable Actions if prompted.
3. Select **Build ZeroPort installers**, then **Run workflow** on the branch containing these files.
4. When jobs finish, open the workflow run and download the artifacts: macOS arm64 DMG, macOS x64 DMG, and Windows x64 Setup EXE. GitHub downloads each artifact as a ZIP; extract it first.

A tag beginning with `v` (for example `v1.0.1`) also triggers builds, sets the Windows installer version from the tag, and creates a draft GitHub Release with all three installers. Review and publish the draft on the Releases page. Manual runs use version `1.0.0` and only upload artifacts. GitHub Actions usage limits and runner availability apply.

These are unsigned preview builds, not notarized. macOS Gatekeeper and Windows SmartScreen may warn. Test on clean target machines before distributing. Public releases should use appropriate signing and macOS notarization. Build architecture and OS compatibility depend on Python, Qt and runner versions. Caddy and cloudflared remain separately managed by the application and need internet for installation. Back up existing configuration before testing. See README-Qt.md and COMPATIBILITY.md.
