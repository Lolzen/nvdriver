# Follow-up nach #1992 (CodeRabbit-Review 6420930518 auf dd849ca8, als Folge-PR umzusetzen)

1. ☑ (in #1992 nachgezogen, `b05b0bf1`) 580: RC_TRIGGERED ROBUST_CHANNEL_FAST_PATH_ERROR setzt neben dem ECC-ACK wieder scrub_rc für den beobachteten Scrubber-Kanal (Regression gegenüber master).
2. ☑ (in #1992 nachgezogen, `b05b0bf1`) Bring-up-Bereitschaft verlangt running && !fatal (ga10x_gsp.rs ~3281).
3. RcTriggered::parse: Xid-Felder ab 36 Byte (BASE-Projektion), RC-Records 44–47 Byte nicht als Truncated verwerfen; Tests 35/36/48.
4. Doku-Verweis docs/GSP_EVENTS.md in gsp_event.rs (ABSENT) korrigieren.
5. ◐ (erster Teil in #1992 nachgezogen, `b05b0bf1`) Ausstehender ECC-ACK auch bei ga10x_events=0 erneut senden; ACK in flush_async ohne Warten auf Queue-Platz; GMC-Wait endet bei Fatal-Latch.
6. Gegen OGKM klären: ein ACK pro ECC-Notification? ACK vor RPC-Antwort nötig (inkl. Boot-Waits)?
