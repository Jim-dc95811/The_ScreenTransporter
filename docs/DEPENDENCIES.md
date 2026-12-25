# Runtime dependency and archive policy

The broadcaster uses Python/Tk 3.12, Pillow 12.0.0, native WASAPI helper (Windows/MSVC), and FFmpeg with libvpx VP8 and libopus support. CI provisions FFmpeg package version 9.1.0 for the test baseline. No Chromium or CEF runtime is needed in the broadcaster.

The optional receiver uses the standard Windows x64 CEF SDK 158.0.7+g8900448+chromium-158.0.8127.108. Its build validates the vendor SHA-1 sidecar and a previously measured pinned SHA-256; see receiver/build.ps1. CEF runtime and notices are staged, and sandboxing remains enabled. The receiver does not ship Python or FFmpeg.

A source commit is not a complete release archive. For each approved build, retain a verified immutable ZIP, its checksum and manifest, the source commit, toolchain/dependency versions and exact upstream archives/checksums. For FFmpeg redistribution include the license notices and corresponding source/build materials required by its exact build's license; verify the package configuration and source availability before public binary distribution. Include Python, Tcl/Tk, Pillow, CEF and other applicable notices and comply with their own terms. The project MIT license does not relicense third-party dependencies.

Engineering builds in the workflow are tested on the runner, not published as public binary releases. Preserve qualified, complete runtime packages separately for offline deployment, and validate the archived installer with internet disconnected. Network isolation is necessary for systems that cannot be maintained; being offline does not imply the software is invulnerable. Do not rely solely on expiring CI artifacts or mutable upstream links.
