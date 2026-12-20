# Follow-up nach #1992 (CodeRabbit-Review 6420930518 auf dd849ca8, als Folge-PR umzusetzen)

1. ☑ (in #1992 nachgezogen, `b05b0bf1`) 580: RC_TRIGGERED ROBUST_CHANNEL_FAST_PATH_ERROR setzt neben dem ECC-ACK wieder scrub_rc für den beobachteten Scrubber-Kanal (Regression gegenüber master).
2. ☑ (in #1992 nachgezogen, `b05b0bf1`) Bring-up-Bereitschaft verlangt running && !fatal (ga10x_gsp.rs ~3281).
3. RcTriggered::parse: Xid-Felder ab 36 Byte (BASE-Projektion), RC-Records 44–47 Byte nicht als Truncated verwerfen; Tests 35/36/48.
4. Doku-Verweis docs/GSP_EVENTS.md in gsp_event.rs (ABSENT) korrigieren.
5. ◐ (erster Teil in #1992 nachgezogen, `b05b0bf1`) Ausstehender ECC-ACK auch bei ga10x_events=0 erneut senden; ACK in flush_async ohne Warten auf Queue-Platz; GMC-Wait endet bei Fatal-Latch.
6. Gegen OGKM klären: ein ACK pro ECC-Notification? ACK vor RPC-Antwort nötig (inkl. Boot-Waits)?

Aus dem freigebenden Review (6431693968/6431694535 auf b05b0bf1, 2026-12-20, ohne Thread):

7. 580-ECC-Fast-Path (RC_TRIGGERED ROBUST_CHANNEL_FAST_PATH_ERROR) kehrt nach ACK + Scrubber-Meldung zurück, ohne den
   Record an die XidQueue zu geben: master druckte ihn dort nicht, setzte aber den Marker des letzten Fehlertext-Logs
   zurück. Mit gesetztem Marker unterdrückt head danach ein gleiches Xid/Kanal-RC fälschlich. Gegen 580
   `_kgspRpcRCTriggered` prüfen, ob der Fast-Path den Error-Log-Marker zurücksetzt; dann den Reset im Fast-Path nachziehen.
8. (unverifiziert, gehört zu 6) ECC-ACK wird erst nach dem RPC-Wait geflusht; GSP_INIT-Drain flusht ihn gar nicht.
   Stock sendet inline. Falls die Antwort vom ACK abhängt: ACK vor dem Weiterwarten senden, auch im GSP_INIT-Drain.

Aus dem freigebenden Review (6431960427/6431960990 auf 449dafca, 2026-12-20, ohne Thread; Merge Risk Moderate):

9. GMCAPI-ECC-ACK wartet im Event-Drain unter dem gemeinsamen RM-Lock auf Queue-Platz (normaler Publikationspfad,
   kein kürzeres Deadline): bei voller Command-Queue bis ~1 s pro Versuch, bis zu acht Versuche; der Merge-Base sendete
   im Drain nicht. Nötig: ACK im Drain nur nicht-blockierend versuchen (sonst an den verzögerten Worker), gehört zu 5/6.
10. Gemeinsamer Decoder verlangt für Legacy-RC-Records 48 Byte (Journal-Ende), der Merge-Base-GA10x-Handler nahm
   44–47 Byte an und gab die Fault-Felder an XidQueue/Scrubber; diese Längen werden jetzt vor beiden Übergaben
   verworfen. Deckt sich mit 3 (Journal nicht für XidQueue/Scrubber verlangen); kein Beleg, dass Firmware solche Längen
   sendet.
