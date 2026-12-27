# ScreenTransporter — experimental WAN test

This is a test-only overlay for the existing Windows x64 broadcaster and
receiver packages. Keep the original packages untouched; extract a separate
copy of each before applying the corresponding overlay. Do not mix the DLL
with a different CEF runtime version.

## Broadcaster

Extract the broadcaster WAN-test overlay into the copied broadcaster folder,
where the existing start batch file and system folder are located. Allow the
three Python files to replace the existing copies. Start
`Start ScreenTransporter WAN Test.bat`. Enter the fiber router's public IPv4
address and its external port (the address and port used by the remote viewer).
The broadcaster still listens on its selected assigned private LAN interface,
on the original internal port 8834. Its regular LAN link remains unchanged.
The external URL is shown separately in the console.

Normal startup remains LAN-only. Closing the WAN-test console clears the
experimental address. The test neither changes router/firewall settings nor
adds access authentication; select only non-sensitive media for the test.

## Receiver

Extract the receiver overlay into a copied current Windows x64 receiver
folder, replacing `system/runtime/bst_receiver.dll`. Use its existing start
batch file. Its title will show WAN TEST. Enter the public IPv4 address and
external port, or the complete HTTP URL. Launching a regular browser is also
supported with the configured URL. The native viewer still uses only the
selected HTTP origin and read-only viewer endpoints. The media format,
buffering, and synchronization logic are unchanged.

## Validation

The new portable tests cover public IPv4 parsing, external port translation,
normal LAN behavior, refusal of an unconfigured Host, read-only routes, and
cross-origin request rejection. All test requests connect only to loopback;
the public addresses in unit tests are strings, not contacted hosts.

The overlay contains only modified project files; it reuses the dependencies
from the existing Windows packages. The current production release and
documentation are not changed. Actual fiber-to-Starlink playback remains to
be validated by the operator.
