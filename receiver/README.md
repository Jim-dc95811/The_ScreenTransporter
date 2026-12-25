# The Screen Transporter — Receiver

An optional, dedicated, read-only Windows x64 viewer. No Python, FFmpeg or separate installed broadcaster is required on the receiver. Ordinary compatible browsers are still supported.

1. Extract the complete package. Double-click **Start The Screen Transporter Receiver.bat**.
2. Enter the audience URL shown on the broadcaster dashboard (including the port), or its private IPv4 address. A bare address defaults to TCP 8834.
3. Click **Join** or press Enter. The waiting screen remains until a presentation is available. Sound plays through the receiver's normal audio output.
4. **Fullscreen** or F11 enlarges the viewing area; Escape or F11 exits.
5. **Disconnect** leaves the broadcast. The last address is stored locally; there is no automatic join.

This receiver uses a separately packaged and sandboxed CEF runtime with the broadcaster's normal synchronized viewer page and transport. It does not capture, publish, scan for broadcasters, allow remote control, or function as a general-purpose web browser. It accepts private IPv4 or loopback audience URLs and restricts requests to the chosen viewer origin and read-only resources. Local network routing still determines reachability. HTTP is unencrypted; use a trusted network.

The package must pass native Windows compilation, address-policy tests and actual decoded playback against the audience service before burn-in. The pinned CEF version is a compatibility baseline, not a guarantee of security; maintain connected devices and update the runtime as needed.
