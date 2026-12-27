# The Screen Transporter — Theory of Operation
**Standalone engineering baseline · 25 December 2026**

## 1. Purpose and boundaries
Deliver an operator-selected rectangle and optional audio from a Windows presentation computer to compatible viewers over a trusted LAN. Media is an input to the operator's usual applications; the transport does not have to interpret document or media formats. Connected sites may use online content. Offline sites may use approved local files with their existing applications; no Internet service is required to carry the local feed.

## 2. Signal path

```text
Authorized content rendered by a local application
  -> explicit region selection/preview/consent
  -> Windows GDI capture (primary display, selected pixels only)
  -> 1280 x 720 aspect-preserving BGRA frames, 30 fps
                                                                             -> bounded timestamped input timeline
Default output mix (optional)          /   -> FFmpeg VP8 + Opus / live WebM
Default microphone (optional)         /    -> ordered WebM init + clusters
  -> WASAPI helper, resampling/mixing      -> rolling RAM history and shared clock
  -> timestamped stereo PCM                -> read-only HTTP viewer (TCP 8834)
                                           -> MSE decoding + synchronized playback
```

No publisher control endpoint is exposed to viewers. The capture/encoder handoffs are local loopback connections. The encoded stream is republished to each connected viewer using HTTP, not IP multicast. With multiple clients, aggregate bandwidth scales with the number of receiving connections and content bitrate. The current audience limit is a protective connection cap, not a qualified capacity claim.

## 3. Operator lifecycle
At launch a single dashboard discovers assigned private IPv4 interfaces and provides a QR code, URL, time, byte and viewer counters. File Lady provides an idle lobby. The operator opens content independently. Region selection hides the dashboard; cancellation does not broadcast. The preview must be confirmed and audio selections made before source capture begins. The red live outline/strip remains a visible sharing indicator, with Stop and Resync All. The dashboard can be restored or minimized without restarting the stream. Stop releases the source and drains the encoder; viewer buffered content may finish. No automatic source starts on launch.

## 4. Timing and buffering
Frame and audio timestamps are aligned to the producer timeline. The scheduler emits one video frame and stereo PCM block per frame period, holding the last picture and inserting silence for missing samples within bounded queues. The encoder generates a live WebM VP8/Opus stream with decoder-access anchor points and ordered media chunks. Viewers obtain initialization data, read indexed chunks and align to a common presentation clock using the default 10-second shared delay. Resync All updates the group clock without restarting the native capture source. The strategy prioritizes common playback over interactive low latency.

## 5. Presenter privacy
The selected primary-screen rectangle is a fixed region, not a window lock. Anything that overlaps it can be seen, including notifications and restored controls. Capture cannot follow a moved window automatically. System audio includes all sounds on the default output endpoint, while microphone capture is separately enabled and disabled by default. The application does not promise per-application audio isolation. No full-desktop fallback, hidden operation, remote control or recording by default. Stop capture if the captured display dimensions change or a selected audio endpoint becomes unavailable. Protected media may render black.

## 6. Audience and network model
Viewers initiate HTTP connections to the selected broadcaster IP and port; the host does not need individual viewer addresses. The viewer interface does not permit POST/publisher requests. Routed segments may work when routing/firewall policy permits; client isolation and overlapping subnets may prevent access. Use a trusted local network, never public Internet port forwarding. HTTP is neither encrypted nor authenticated. A QR code is convenient access, not authentication. Firewall preflight does not silently open ports, change profile or disable policy: a narrow Private-network rule requires explicit approval and elevation. Physical network reachability must be verified by a real viewer.

### Optional future deployment: on-demand remote viewing

A dedicated Windows 11 broadcasting VM can live on the internet-capable side of Shield 11. A reachable public address at Router 1 allows a separately secured viewing service on that side to serve invited remote viewers without giving the Windows 10 terminals a direct internet route. Router 2’s dead-end WAN gateway stays unchanged.

Prefer port translation at the internet-facing edge router. Consult the IANA port registry and local network policy; choose an administrator-approved, unused external port that avoids conflicting assigned or reserved services and translate it to the secured service's internal port. The port numbers need not match. The invited viewer receives only the public-facing link; internal VM addresses and service ports stay in the administrator's configuration. Separate saved rules can serve different authorized audiences or dedicated VMs; control each independently and keep each disabled except during the intended session. Port selection does not authenticate a viewer. See the [IANA port registry](https://www.iana.org/assignments/service-names-port-numbers/service-names-port-numbers.xhtml).

This is an optional deployment concept, not a tested internet feature of the current software. ScreenTransporter’s native LAN viewer (HTTP, TCP 8834) has no login or encryption. Keep it private; an independently secured, authenticated and encrypted viewing gateway would be needed for private off-site viewing. A VM and a port forward alone do not provide that protection. The current qualification and firewall profile remain LAN-only. See the [public concept](https://jim-dc95811.github.io/The_ScreenTransporter/#on-demand-broadcast).

## 7. Receiver
The ordinary compatible browser is sufficient. An optional dedicated Windows receiver provides a consistent sandboxed CEF viewer, explicit joining, fullscreen and disconnect. It has no publisher, listener, encoding, capture or Python requirements. It does not replace operating-system firewall or network isolation. A connected receiver still needs appropriate security maintenance, even when a runtime version is pinned.

## 8. Qualification and maintenance
Keep UI/acquisition, audio timing, WebM ordering, shared-clock behavior and audience read-only handling under regression tests. Validate Windows builds with controlled local capture fixtures, no actual private desktop content, and with both available and unavailable audio endpoints. Field tests include three clients, extended audio/video synchronization, late join, resync, stop/restart, minimize/restore, firewall reachability and disconnected-WAN operation. The new standalone source baseline must pass its own hosted Windows and physical qualification; historical successful runs do not certify a newly built artifact. Preserve the exact release ZIP, hash, corresponding source and third-party runtime/license materials for offline maintenance.
