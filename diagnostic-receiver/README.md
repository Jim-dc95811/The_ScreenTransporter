# The Screen Transporter — Clock Diagnostic Receiver 1.0
**Engineering measurement only.** Separate from the proven production receiver. The receiver runs the same VP8/Opus MSE playback and original proportional synchronization controller. It replaces only its own presentation page with a diagnostic dashboard and mutes the media element before playback and requests native host mute as a second safeguard. It connects directly to the selected broadcaster via the normal read-only HTTP media and timing routes. No source media is stored. No system-clock adjustment or learned frequency correction is applied.

## Run on Windows 10
1. Extract this complete ZIP into a new writable folder. Double-click **Start Clock Diagnostic Receiver.bat**.
2. Enter the same audience URL used by the other receivers, then click Join. The diagnostic counts as another viewer; you do not need the normal receiver running alongside it on the Win10.
3. Leave the diagnostic window visible, and keep Windows awake. Run a normal long broadcast with audio and motion if possible. Do not deliberately resync during the baseline unless necessary; if you do, the logger records seeking/rejoin events.
4. Disconnect or close the window when finished. Send the CSV in the new `logs` folder to the project engineer. No other logs or media needed. Each native Join creates a distinct UTC/PID/sequence filename; rows are flushed continuously and capped at 256 MiB per log. If logging fails, the window title reports the error. The rolling display shows the last 15 minutes; CSV retains the full run.

## What is measured
- Phase error = publisher group target minus receiver media position. Positive = behind; negative = ahead. Not a direct measurement of physical oscillator frequency.
- Actual media time, target, commanded playbackRate, integrated rate command against the local monotonic timer, buffer ahead, decoded/dropped frames, byte count, pause/seek state, group revision, local session index, and raw/applied offset/RTT for every clock metadata sample.
- One sample per second plus raw clock samples and events. UTC column is only a human-readable label, never the measurement clock. The local monotonic elapsed time, raw midpoint and publisher monotonic sample are recorded separately.
- Eligible stable samples require synchronized running playback, fresh metadata, nonlimited target, at least 0.5 s buffered, readyState >= 3, visible window, no active recovery, and five seconds after an interruption. Segment IDs distinguish stable periods. Graph gaps are intentional. The phase controller remains active. The displayed PPM is the **commanded rate adjustment**, not an inferred hardware PPM value. Compare only uninterrupted valid segments and account for all applied corrections.
- Media-element/host mute and the concealed video element may affect physical output/compositor clock behavior. Decoded-frame counters and advancing media time confirm consumption, not speaker/display timing. This is a diagnostic baseline, not proof of actual display synchrony. A later A/B beta may need a normal audible/visible playback run.

No separate Python or Internet access required. CEF sandbox and restricted private-LAN receiver policy retained. Use only the authorized broadcaster and trusted LAN.
