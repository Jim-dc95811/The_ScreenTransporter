# Build and qualification

The broadcaster and optional receiver each have their own launcher, code and runtime. This repository is self-contained as a source project: it does not restore an artifact from another repository. Windows compilation provisions external toolchain dependencies as listed in DEPENDENCIES.md.

## Local portable tests

From the broadcaster directory, decode the checked-in welcome artwork to the local generated file and run the unit suite:

```sh
python -c "import base64,pathlib; p=pathlib.Path('receiver/filing-lady.webp.b64'); p.with_suffix('').write_bytes(base64.b64decode(p.read_text()))"
python -m unittest test_engine test_region test_region_audio test_firewall_preflight -v
```

Python 3.12 with Pillow 12.0.0 is the engineering test configuration. Tests cover bounded audio timeline, region geometry and crop, source restriction, viewer read-only policy, and firewall classification (mocked). The optional receiver's portable source test requires C++20.

## Windows workflow
Windows CI builds the native audio helper, stages Python/Tk/Pillow and FFmpeg, then runs the test scripts using the staged interpreter. It exercises the actual interactive Windows region fixture, scaling, consent/defaults, live minimize/restore, resync and stop, read-only firewall inspection, silent decode, and simulated native audio modes. A physical endpoint may not exist on the hosted runner. The receiver separately compiles the pinned CEF SDK and uses a silent controlled WebM fixture to validate two real native viewer windows. The test outputs are not a production binary release; source/licensing archival and field gates remain necessary.

## Physical burn-in criteria
- Verify audience lobby, QR and three reachable devices; then select a region and confirm audio.
- Let local video or another authorized A/V source run for an extended session. Observe audio/video sync, inter-viewer sync, resource use, late join and reconnect.
- Verify system-only, microphone-only, both, and silent; stop/restart; minimize/restore; Resync All; no unexpected source or desktop exposure.
- Test actual Windows Firewall and a trusted network with the WAN disconnected. Do not disable the firewall.
- Preserve sanitized producer, encoder and report logs, exact package identity, device configuration and duration. Report physical audio and connectivity separately from automated fixtures.
