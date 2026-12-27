# ScreenTransporter

**ScreenTransporter is a free, open-source software package you use with a Windows computer and a Wi-Fi router to create your own desktop broadcast station.**

Broadcast a selected area of your screen, with optional audio, to compatible phones, tablets and computers on your local network. Viewers join through a compatible web browser or the optional Windows receiver. They follow a shared playback timeline without needing the original file or application or controlling the presenter computer.

![One source, many screens: a Windows computer sends the same presentation to tablets and a phone through a local router.](docs/site-assets/one-source-many-screens.webp)

**Draw a box. Go on air.**

**Current stage: burn-in / field evaluation.** The feature baseline is established; extended operation and practical compatibility are being evaluated. Production release qualification is not yet complete.

[Public website](https://jim-dc95811.github.io/The_ScreenTransporter/) · [Watch the five-minute live demonstration](https://www.youtube.com/watch?v=0khrHL_Vve0) · [Four-page introduction (PDF)](https://drive.google.com/file/d/1GVz-0r7CcNiJNC7nLqHO3zJxzXqyhNAK/view) · [At a glance (PDF)](https://drive.google.com/file/d/1djzWIxKyQH6DKBxue77htU9pqDdoL_fa/view) · [User manual (PDF)](https://drive.google.com/file/d/1JUoo-ZbGZxeJPKfU4YSl_4fb-PS6xhv1/view) · [All literature and packages](https://drive.google.com/drive/folders/1wAkYtNiR0LUGzHRIi5retgSUcGXVwYhC)

The demonstration shows three receivers. Larger audiences depend on the broadcaster, network, viewer devices and content; test your intended setup during field evaluation.

## Where the idea came from

ScreenTransporter grew out of the [Shield 11 Windows 10 refurbishing project](https://jim-dc95811.github.io/Windows10_Refurbishing/#track2-detail), which needed quality picture and sound alongside Remote Desktop while internet browsing took place in a Windows 11 virtual desktop. That idea proved useful far beyond Shield 11, and evolved into an independent local-network broadcast station for classrooms, demonstrations, meetings and other audiences. The current Shield 11 media implementation uses OBS Studio and MediaMTX; ScreenTransporter is not required.

## Where it fits

- Education and hands-on training: bring a lesson or demonstration to each viewer's screen.
- Field demonstrations: show locally available material without a WAN connection.
- Meetings, community and information displays: share authorized content without distributing source files.
- Hardware reuse: make compatible existing phones, tablets and computers useful viewing devices.

[Explore six illustrated application flyers](https://drive.google.com/file/d/1DqgOARujgq4Kn8w4JqtQ6feiMAUoY07W/view).

## Optional concept — on-demand remote viewing

A business owner could show a client a product demonstration or a family could share a live event with relatives across the country. The viewer receives a browser link and watches; no social-media account, cloud video host or file upload is required. The owner opens a temporary viewing window and closes it when the session ends.

A dedicated Windows 11 broadcasting VM can live on the internet-capable side of Shield 11. A reachable public address at Router 1 allows a separately secured viewing service on that side to serve invited remote viewers without giving the Windows 10 terminals a direct internet route. Router 2’s dead-end WAN gateway stays unchanged.

Prefer port translation at the internet-facing edge router. Consult the IANA port registry and local network policy; choose an administrator-approved, unused external port that avoids conflicting assigned or reserved services and translate it to the secured service's internal port. The port numbers need not match. The invited viewer receives only the public-facing link; internal VM addresses and service ports stay in the administrator's configuration. Separate saved rules can serve different authorized audiences or dedicated VMs; control each independently and keep each disabled except during the intended session. Port selection does not authenticate a viewer. See the [IANA port registry](https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.xhtml).

**Boundary:** This is an optional deployment concept, not a tested internet feature of the current software. ScreenTransporter’s native LAN viewer (HTTP, TCP 8834) has no login or encryption. Keep it private; an independently secured, authenticated and encrypted viewing gateway would be needed for private off-site viewing. A VM and a port forward alone do not provide that protection. WAN playback and capacity have not been validated.

Read the [Shield 11 architecture](https://jim-dc95811.github.io/Windows10_Refurbishing/#on-demand-broadcast) and [remote-viewing concept](https://jim-dc95811.github.io/The_ScreenTransporter/#on-demand-broadcast).

## How it works

1. Open your presentation, document, video, camera preview or other authorized content in its usual application.
2. Start **ScreenTransporter** and select the audience network. Share the displayed address or QR code.
3. Choose **Screen region**, draw the rectangle, check the preview and choose audio. System audio starts checked; the microphone starts unchecked.
4. Confirm **Start broadcast**. The broadcaster minimizes, leaving a visible red boundary and live controls. Viewers join from compatible browsers, or use the optional dedicated Windows receiver.
5. Use **Resync All** or **Stop** from the dashboard or live strip.

The broadcaster uses a 720p/30 fps VP8/Opus stream with a common 10-second presentation delay. A Windows x64 broadcaster, trusted local network and compatible audience devices are needed for local presentation. Internet access is required only for content or services that need it, not for the LAN transport. The broadcaster has no embedded browser or document opener.

## Presenter privacy

Only the confirmed screen rectangle is captured, including anything that subsequently overlaps it. Keep unrelated windows and notifications outside the region. System audio includes the entire default output mix, not just sound associated with the rectangle. The microphone is opt-in. No remote input, desktop fallback or automatic broadcasting. Normal operation keeps rolling media in memory rather than recording it to disk.

The viewer service is HTTP on the selected private IPv4 interface (TCP 8834), not an Internet service. Reachable clients can watch without authentication or transport encryption. Use authorized, non-sensitive content. Use a trusted, appropriately isolated network; do not expose the viewer port publicly. Firewall preflight is read-only until the operator explicitly approves a scoped Private-network rule. See the [Theory of Operation](docs/THEORY_OF_OPERATION.md).

## Packages and project status

- **[Compact Controls broadcaster (field-evaluation ZIP)](https://drive.google.com/file/d/1NRA6fTre8QdP2lJDenxpJQVmgTRhaYO0/view):** one launcher and a system folder, containing the necessary Windows runtime. No presenter browser dependency. Includes the separate Gyan FFmpeg 9.1 Essentials executables under GPLv3; [exact build, license, source links and corresponding-source verification status](docs/FFMPEG_DISTRIBUTION.md). Complete corresponding source has not yet been verified; the broadcaster ZIP is not cleared for further public redistribution.
- **[Optional receiver (field-evaluation ZIP)](https://drive.google.com/file/d/1bi8KbM1BdLJ1QXKNlo_eBl1ceVIEnuEI/view):** a dedicated viewer-only Windows application; compatible ordinary browsers can be used instead.
- **Source and engineering tests:** in this repository. Preserve the exact source and packaged build; qualify each intended deployment. For redistribution, review the [licensing and responsible use statement](https://drive.google.com/file/d/1m8bvbgTGwwQFwr-vExWKep3SkD-RQt2y/view). A production release is not yet declared.

| Directory | Responsibility |
| --- | --- |
| [broadcaster](broadcaster/) | Operator controls, selected-region acquisition, audio, encoding, shared clock and audience service |
| [receiver](receiver/) | Optional native Windows viewer |
| [docs](docs/) | Theory of operation, build and qualification guidance |

[Build and qualification](docs/BUILD_AND_TEST.md) · [Dependency and distribution policy](docs/DEPENDENCIES.md)

Project source is under the [MIT License](LICENSE). Third-party runtime components retain their own terms. See the [FFmpeg distribution record](docs/FFMPEG_DISTRIBUTION.md) for the exact source revision, bundled license and build configuration, and the remaining source-material verification.

## Field feedback

Have a question or a useful field-evaluation observation? [Report an issue or share feedback](https://github.com/Jim-dc95811/The_ScreenTransporter/issues). Include the presenter and viewer devices, network type and what happened; do not include private or sensitive content.

