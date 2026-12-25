# The Screen Transporter — Broadcaster

Extract the complete Windows x64 package into a new folder and double-click **Start The Screen Transporter.bat**. Do not run two broadcasters on port 8834 on the same host. Select the network interface reachable by your audience, share the QR or address, and click **Screen region**. Draw a rectangle on the primary display with room above or below for the visible live strip. Esc cancels. Confirm the preview and audio selections before starting.

System audio is selected by default; microphone is off by default. Uncheck both for silent capture. Audio includes the whole default output endpoint when selected, regardless of which pixels are inside the region. Avoid audio feedback from local receivers. An unavailable selected endpoint stops capture rather than choosing another device.

The compact dashboard minimizes when broadcasting begins. Restore it from the taskbar as needed; keep it outside the region. The visible live strip and dashboard both offer Resync All and Stop. Stop restores the dashboard. A receiver may still play buffered content after stopping.

Normal operation has no saved media recording. Protected content may appear black. Display-dimension changes stop region capture; there is no full-desktop fallback. Audience viewers use compatible browsers or the optional dedicated receiver.

Use a trusted LAN; do not expose port 8834 to the Internet. Firewall preflight checks the packaged Python path, selected interface, active profile and matching rules without modifying them. Review and explicitly approve any narrowly scoped Private-network rule. Existing or managed rules and Public profiles are not changed. Never disable the firewall.

For test reports collect the local producer.log, encoder.log and report.json only after reviewing for sensitive information. Do not share captured media, screenshots, credentials or packet captures by default.
