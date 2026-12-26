# FFmpeg third-party distribution record

**Status (26 December 2026): complete Corresponding Source verification pending.** This record provides the exact vendor identity, license, FFmpeg source revision and build information currently verified for the existing broadcaster package. It is not a declaration that all GPL distribution obligations have been fulfilled. Do not treat the broadcaster ZIP as cleared for further public redistribution until the missing materials below are available.

## What is included

The Windows broadcaster includes separate, unmodified vendor executables `system/tools/ffmpeg.exe` and `system/tools/ffprobe.exe`, identified by their bundled README as **9.1-essentials_build-www.gyan.dev** (64-bit static Windows build, GNU GPL version 3). The optional ScreenTransporter Windows receiver does not contain FFmpeg. The ScreenTransporter project's original source remains under its [MIT license](../LICENSE); FFmpeg and its linked components retain their own licenses.

- [GNU GPLv3 license included with the binaries](third-party/ffmpeg/LICENSE.txt).
- [Original vendor README and build configuration included with the binaries](third-party/ffmpeg/BUILD-README.txt).
- [Gyan's exact 9.1 release](https://github.com/GyanD/codexffmpeg/releases/tag/9.1), and [vendor build information](https://www.gyan.dev/ffmpeg/builds/).
- [FFmpeg source revision identified by the vendor: 74e4393595](https://github.com/FFmpeg/FFmpeg/commit/74e4393595) ([source tree](https://github.com/FFmpeg/FFmpeg/tree/74e4393595), [source ZIP](https://github.com/FFmpeg/FFmpeg/archive/74e4393595.zip)).
- [FFmpeg licensing information](https://ffmpeg.org/legal.html) and [GPLv3 text](https://www.gnu.org/licenses/gpl-3.0.html).

The source tree/ZIP above corresponds to the FFmpeg revision identified by the upstream build; it is **not** represented as a complete corresponding-source bundle for the vendor's static binaries.

## Exact package identification

SHA-256 values measured from the current downloadable ZIPs and their enclosed FFmpeg files (no application or package bytes changed):

| File | SHA-256 |
| --- | --- |
| The-Screen-Transporter-Software.zip | `9c50e44eae60df8b508dcd3ee59fd10755e69d845709c334c268bc0dca2b39e1` |
| system/tools/ffmpeg.exe | `ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07` |
| system/tools/ffprobe.exe | `df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08` |
| system/tools/LICENSE | `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903` |
| system/tools/README.txt | `693a04eb542211fceb84169b073578311c0fed751d716ff90806e0818c71e780` |
| The-Screen-Transporter-Receiver.zip (no FFmpeg) | `a83cb638fc2750cbe801c0b16c39780aa9985164cc70934a33a122fb555edefd` |

The two notice files above are preserved byte-for-byte from the broadcaster ZIP.

## What remains before broadcaster public redistribution is cleared

GPLv3 sections 1 and 6 govern distribution of non-source forms. For downloadable binaries, section 6(d) permits equivalent, no-additional-charge access to complete machine-readable Corresponding Source, including on a third-party server with clear directions beside the object code. Responsibility for source accessibility remains with the distributor. A release's source link and a configuration summary are not by themselves proof that all corresponding source is available.

The Gyan Essentials build includes numerous external libraries, including libvpx, libopus, libx264 and libx265. The vendor's release and build page identify the FFmpeg commit but the complete matching sources for all required linked dependencies, applicable modifications/patches, license notices and scripts controlling build and installation have not been verified. The actual configuration is preserved above; obtain the remaining materials from the build provider, or verify a complete matching set before publishing a version-specific source archive or equivalent source-access links next to the binary. Retain this record and the exact binary checksums for users who already downloaded the package.

For requests about the source materials or other third-party notices, use [ScreenTransporter project issues](https://github.com/Jim-dc95811/The_ScreenTransporter/issues). Do not post confidential information. The project will update this notice when the corresponding-source materials are verified.

See [runtime dependency and archive policy](DEPENDENCIES.md) and [licensing and responsible use](https://drive.google.com/file/d/1m8bvbgTGwwQFwr-vExWKep3SkD-RQt2y/view). This is a project distribution record, not legal advice.
