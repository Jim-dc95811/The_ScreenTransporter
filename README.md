# The Screen Transporter

**Draw a box. Share it with the room.**

[Public project website](https://jim-dc95811.github.io/The_ScreenTransporter/)

The Screen Transporter is a Windows-based, one-way, synchronized screen-region broadcast system for trusted local networks. It transports the presentation as it appears on screen rather than requiring viewers to own the application, file or source browser.

## How it works

1. Open your presentation, document, video, camera preview or other authorized content in its usual application.
2. Start **The Screen Transporter** and select the audience network. Share the displayed address or QR code.
3. Choose **Screen region**, draw the rectangle, check the preview and choose audio. System audio starts checked; the microphone starts unchecked.
4. Confirm **Start broadcast**. The broadcaster minimizes, leaving a visible red boundary and live controls. Viewers join from compatible browsers, or use the optional dedicated Windows receiver.
5. Use **Resync All** or **Stop** from the dashboard or live strip.

The broadcaster uses a 720p/30 fps VP8/Opus stream with a common 10-second presentation delay. A laptop, local network/router and audience devices are sufficient for local presentation. Internet access is required only for content or services that need it, not for the LAN transport. The broadcaster has no embedded browser or document opener.

## Presenter privacy

Only the confirmed screen rectangle is captured, including anything that subsequently overlaps it. Keep unrelated windows and notifications outside the region. System audio includes the entire default output mix, not just sound associated with the rectangle. The microphone is opt-in. No remote input, desktop fallback or automatic broadcasting. Normal operation keeps rolling media in memory rather than recording it to disk.

The viewer service is HTTP on the selected private IPv4 interface (TCP 8834), not an Internet service. Reachable clients can watch without authentication. Use a trusted, appropriately isolated network; do not expose the viewer port publicly. Firewall preflight is read-only until the operator explicitly approves a scoped Private-network rule. See the [Theory of Operation](docs/THEORY_OF_OPERATION.md).

## Packages and project status

- **Broadcaster:** one launcher and a system folder, containing the necessary Windows runtime. No publisher browser dependency.
- **Optional Receiver:** a dedicated viewer-only Windows application; compatible ordinary browsers can be used instead.
- **Source and engineering tests:** in this repository. A fresh standalone Windows build must pass the new repository's test workflow before a new package is designated for burn-in. A production release is not yet declared.

| Directory | Responsibility |
| --- | --- |
| [broadcaster](broadcaster/) | Operator controls, selected-region acquisition, audio, encoding, shared clock and audience service |
| [receiver](receiver/) | Optional native Windows viewer |
| [docs](docs/) | Theory of operation, build and qualification guidance |

[Build and qualification](docs/BUILD_AND_TEST.md) · [Dependency and distribution policy](docs/DEPENDENCIES.md)

Project source is under the [MIT License](LICENSE). Third-party runtime components retain their own terms.
