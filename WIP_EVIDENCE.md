# `wip-stuff2`: Evidenz der Meilensteine

Gilt nur für den Branch `wip-stuff2` im Fork `Lolzen/nvdriver` und geht nie in einen Upstream-PR. Hier steht, **womit**
ein Meilenstein belegt ist: Lauf, Build, Quelle, Ergebnis, Datum. `WIP_STUFF_HANDOFF.md` sagt, was zu tun ist; diese
Datei sagt, was bewiesen ist. Die Pflicht dazu steht in `WIP_STUFF_HANDOFF.md` §0 („Evidenz-Pflicht“).

## 0. Regeln

- **Kategorien** (AGENTS.md §1.3, wie im Handoff): **[HW]** auf der Karte des Nutzers gelaufen; **[OFF]** offline
  (Build gate, Unit-Tests, Review-Gate); **[OGKM]** aus dem Stock-Quellcode abgeleitet; **[ANN]** Annahme. Nicht mischen:
  ein [OFF]-Beleg ersetzt keinen [HW]-Beleg.
- **Ein Eintrag** im Log (Abschnitt 2) hat: Datum, Meilenstein, Kategorie, **Build** (Commit des geladenen Moduls, bei
  [HW] auch `srcversion`, wenn bekannt; sonst ausdrücklich „nicht festgehalten“), **Quelle** (Trial-Tarball,
  `nvdiag`-Fall und Tarball, Gate-Run-ID), **Ergebnis** (Zahlen, Status, was fehlte) und, wenn es eine gibt, die
  Abweichung von Stock.
- **Gültigkeit** (Abschnitt 1): je Meilenstein der letzte Beleg und sein Stand. „belegt“ heißt: auf dem heutigen
  Aufbau von `wip-stuff2` gelaufen. „neu zu belegen“: der letzte Beleg stammt von einem Stand vor einer strukturellen
  Änderung (Neuaufbau, Neuschnitt, Release-Wechsel). „offen“: nie belegt.
- Trial- und Diagnose-Tarballs enthalten die GPU-UUID: hier nur Dateinamen, nie Inhalte mit UUID.
- Falsches wird korrigiert, nicht gelöscht: alter Eintrag bleibt, mit „ersetzt durch <Datum>“.

## 1. Gültigkeit je Meilenstein (Stand 2026-12-14)

Struktureller Bruch zuletzt: **Merge von master `ea6208e6` am 2026-12-14** (`095e2d66`, 108 Upstream-Commits seit
`6a82d2f0`, darunter BAR1-Rebind #1355, FB-Flush #1217, Blackwell-Retrigger, vGPU #1441, eigene #1409/#1418). Er berührt
GA10x/AD10x-Pfade (BAR1-Root, `post_alloc`, Display-Interrupt); jeder [HW]-Beleg auf `b81865c4` ist daher neu zu belegen.
Davor: **Neuaufbau `wip-stuff` → `wip-stuff2` am 2026-12-12** (alle eigenen Änderungen als
`pr/*-v2` von `master` `6a82d2f0` neu geschnitten, danach integriert). Alles davor ist ein Beleg für `wip-stuff`, nicht
für `wip-stuff2`.

| Meilenstein | Letzter Beleg | Stand des Belegs | Status auf `wip-stuff2` |
|---|---|---|---|
| 615-0 Gate `wip-stuff2` | [OFF] Run 49302482985 grün | `71777ac4` (2026-12-14, master `a7f991b7`) | belegt |
| 615-1 Compute-Trial (GSP-RM 615 bootet, Parity-Digests = Stock, Leistung) | [HW] `run-20261209-135225` | `wip-stuff` `af04a89a` | **neu zu belegen** (Teilbeleg: `cuda_basic` im Desktop, nvdiag 12, s. u.; Parity-Suite und Leistung nicht) |
| 615-H H0 Replayable Faults | [HW] nvdiag 24 (`nvtall`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`ga10x_replayable_faults=Y`, ~4700 Fault-Batches bedient, GPU-Zugriffe auf Pageable-Speicher korrekt) |
| 615-H H2 `va_space_mm` | [HW] nvdiag 12 (`nvtall`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`uvm_mm_check` PASS 10/10) |
| 615-H H3e HMM (CUDA auf `mmap()`-Speicher) | [HW] nvdiag 24 (`nvt24`, 2026-12-14 00:13, korrigierter Test) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`hmm_check` PASS: Zugriff auf CPU-beschriebenen und unberührten privaten Speicher, Invalidierung nach `MADV_DONTNEED`, 10 Runden, read-only → 700 wie Stock und Speicher unverändert). **Abweichung:** Stock schreibt beim read-only-Abbruch 1 Xid-31-Zeile (Text von GSP-RM über `OS_ERROR_LOG`), nvdriver 54 bzw. 106 eigene (s. Log, Stock-Lauf nvdiag 24) |
| hwmon über RUSD | [HW] nvdiag 13 (2026-12-14 23:54) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt |
| CUDA im Desktop-Betrieb | [HW] nvdiag 12 (`nvd12`, 2026-12-14 23:56) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt (H2 PASS, 9× `cuda_basic`) |
| mpv-Vulkan (libplacebo) | [HW] nvdiag 11 (`nvtrest`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`gpu-next`/Vulkan, Vulkan-Gerät erstellt, Wiedergabe bis Dateiende) |
| VDPAU, NVDEC-Dekodierung | [HW] nvdiag 17 mit ffmpeg (2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` (im Archiv festgehalten) | NVDEC belegt (`-hwaccel cuda` und `h264_cuvid`: 300 Bilder bitgleich mit Software; Transcode NVDEC → hevc_nvenc 300 Bilder). VDPAU belegt (nvdiag 14/11 `nvtrest`: `vdpauinfo` NVIDIA VDPAU 615.71.09, `mpv --hwdec=vdpau-copy` auf der GPU) |
| NVENC h264/hevc/av1 | [HW] nvdiag 17 (2026-12-14 23:55) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt (PSNR und Größen = Stock) |
| Stage-1-Desktop: X, 3 Monitore | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt |
| Vsync 144 Hz (NV9010) | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt (`glxgears` 144,16 / 143,81 FPS) |
| OpenGL ohne root (#1206) | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt (`glxinfo`, `vulkaninfo`, `vkcube` 10 s) |
| Stress: glmark2, vkcube, 10 X-Neustarts | [HW] nvdiag 10 (`nvtrest`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (Parity-Suite = Stock außer `total_mem`/`pageable_memory_access`, glmark2 26078/26064, vkcube 20 s, 10 X-Neustarts). CUDA+glmark2 gleichzeitig nicht gelaufen (Skriptfehler, behoben) |
| Vulkan/Proton (MTG Arena ~30 min) | [HW] Angabe des Nutzers (2026-12-14) | `wip-stuff2` `b81865c4` (Zuordnung über die Zeit: Desktop-Sitzung seit `nvt24`, kein Log) | **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (zwei Sitzungen, ~15 und ~30 min, ohne gemeldeten Fehler) |
| 615-4 A1 formal: Bild auf allen Ausgängen | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt für die 3 DP-Ausgänge; HDMI nicht angeschlossen |
| 615-4 Hotplug | [HW] Angabe des Nutzers; nvdiag 19 (Teil) | `wip-stuff2` `02504067` | **Befund:** X-Ausgang DP-2 (VG249Q5A) bleibt nach Monitor-aus (Stromkabel, auch DPMS) dunkel. nvdiag 19: Abziehen kommt weder bei DRM noch in X an, also kein Hotplug-Ereignis bei NVKMS; Stock nicht verglichen. Offen: Trace für `POST_EVENT`, dann 19/23 erneut |
| 615-4 Sauberes Entladen | [HW] nvdiag 20 (2026-12-14 23:56) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | belegt (Teardown, WPR2 frei, Neu-Attach, Desktop wieder da) |
| 615-4 Suspend ohne / mit Desktop | [HW] 21: GPU zurück, Konsole; 22: GPU zurück, X-Sitzung verloren | — | **nicht erfüllt**: nach Resume kalt gebooteter GSP-RM ohne die Objekte der laufenden Clients (nvidia-modeset, Xorg); fbdev-WARN (Taint +512) |
| 615-4 A3 (Stage 2) | — | — | verschoben (Stage 2 nur 580) |
| 615-5 Spur-A2-Benchmarks | — | — | offen |

## 2. Log (neueste oben)

### 2026-12-15
- **[HW] `nvt27` auf `ed320e22` (Stock-Batching, TTY, `uvm_hmm_migration` aus):** RESULT PASS, alle drei Prefetches
  `status 0, sync 0`, nach Prefetch zur GPU 1 CPU-Fault (nicht migriert), alle Werte stimmen, gleich Stock. Quelle:
  `nvrs-tty27.tar.gz` (nur `tty.log`) und `nvrs-diag27-nomig.tar.gz` (2026-12-15 02:31, srcversion
  `0C73BB684E72508390EFC5B` = Repo-Modul). **Laufzeit:** Kernel-Log `nvdiag27 start` 36,978 s → `nvdiag27 end`
  37,245 s = **0,27 s** (vorher 36 s auf `7d457379`; Stock etwa 3 s laut `health`-Zeitstempeln, hier 02:31:57 →
  02:31:59). Batches voll: `raw=256`, je Durchgang 31–64 Faults abgebildet, `replays=1`; 10 Zeilenpaare im Log (gedrosselt,
  also Untergrenze; vorher 14210). Taint 12288 vorher/nachher, keine Xid, kein WARN. Damit reicht Stocks Batching
  für diesen Fall; die Bedienung je 2-MiB-Block mit Prefetch (`reports/hmm-rea` §15) ist dafür nicht nötig.
- **[HW] nvdiag 27 unter nvidia_rs (`nvt27`, TTY, Repo `7d457379`, `uvm_hmm_migration=N`):** `hmm_prefetch_check`
  RESULT PASS, Taint 12288 vorher/nachher, keine Xid, kein WARN, kein `rt UVM`-Fehler. **Gleich Stock** (`nvd27`):
  alle drei Prefetches `status 0, sync 0`, nach Prefetch zur GPU 1 CPU-Fault beim Rücklesen (nicht migriert), alle
  Werte stimmen. Damit ist HMM Schritt 3a + 3b Teil 1 auf der Karte belegt. Beobachtung: der Lauf dauerte etwa 36 s
  (Stock etwa 3 s); im Fenster stehen 14210 Zeilen `replayable fault batch serviced` und 14208 `deferred faults
  serviced`, also bedient nvidia_rs die Faults auf `malloc()`-Speicher in sehr vielen kleinen Durchgängen.
  Quelle: `nvrs-diag27-nomig.tar.gz`.
- **[OFF/CI] HMM Schritt 3a + 3b Teil 1** (`pr/uvm-hmm-h4` `ba2b0b8f`, hier gemergt): Host-Tests
  `migrate_takes_an_uncovered_span_to_hmm` (Cargo) und `test_hmm_migrate_span` (HMM-Fixture) im Gate grün
  (Runs 49432088076, 49433513621, beide vollständig grün). Noch kein Kartenlauf.
- **[HW] nvdiag 27 unter Stock (`nvd27`, Repo `0d5328a9`, Stock 615.71.09):** `hmm_prefetch_check` RESULT PASS,
  Taint 12288 vorher/nachher, keine Xid, kein WARN. Alle drei Prefetches antworten `status 0, sync 0`: zur GPU auf
  CPU-beschriebenen Speicher (danach beim Rücklesen 1 CPU-Fault -> **nicht migriert**), zurück zur CPU (0 Faults), und
  auf unberührten Speicher mit anschließendem GPU-Schreiben (Werte stimmen). Erklärung [S]: OGKM 615
  `uvm_va_space.c:50-54` `uvm_disable_sam_migration` steht standardmäßig auf `true`, damit ist
  `pageable.migrations_enabled` aus (`:205-217`); `UVM_MIGRATE` lenkt ein GPU-Ziel auf die CPU um
  (`uvm_migrate.c:985-995`) und der Fault-Pfad bleibt im Systemspeicher (`uvm_hmm.c:4027`). Das beantwortet die offene
  Frage aus den nvd26-Läufen. Quelle: `nvrs-diag27-stock.tar.gz`.

### 2026-12-14
- **Probe für HMM Schritt 3 angelegt, noch kein Lauf:** nvdiag 27 (`nvd27` unter Stock zuerst, `nvt27`/`nvt27m` unter
  nvidia_rs), `wip-tools` `8a0230d9`.
- **[HW] `nvt24` auf `d69b9776` (Diagnose `MMU_FAULT_QUEUED`), Konsole:** `shadow buffer registered` (1139,0 s); beim
  read-only-Test `gmc: MMU_FAULT_QUEUED (shadow GET, PUT, reported so far) 0 0 0` (1168,940 s), 1 ms später
  `GSP-RM: RC triggered ... 1f`. GSP-RM kündigt an, reiht aber nichts ein (den GR-Fault behandelt es selbst); keine
  Xid-Zeile. `hmm_check` PASS, read-only 700, Fall OK. Offen als REA-Punkt (`reports/hmm-rea` §13.4): unter Stock
  schickt GSP-RM für dieses RC `OS_ERROR_LOG` (die Xid-Zeile), unter nvidia_rs nicht. Quelle: `nvrs-tty24.tar.gz`.
- **[HW] `nvt24` auf `d6ef6701` (HMM 2b mit Allokator-Fix), Konsole:** `shadow buffer registered (DMA address, bytes,
  capacity) cd400000 221000 11061` (24,4 s); `hmm_check` PASS, read-only 700, `cuda_basic` rc 0, Taint 12288, Fall OK.
  Aber kein `non-replayable fault reported` und keine Xid-Zeile; ein `RC_TRIGGERED` (Typ 0x1f) wie zuvor. Ob GSP-RM
  etwas einreihte, zeigt das Log nicht (`MMU_FAULT_QUEUED` war stumm): Diagnosezeile `6b7c5fb1`, hier gemergt
  ([OFF] Gate grün Run 49428432622). Quelle: `nvrs-tty24.tar.gz`.
- **[HW] nvdiag 26 ohne Migration (`nvt26n`, `d6ef6701`):** `hmm_migrate_check` und `hmm_check` PASS,
  `CPU faults while reading back: 0 -> not migrated`, keine Xid, Taint 12288, kein WARN. Gleiches Verhalten wie Stock
  (dort ebenfalls nicht migriert). Quelle: `nvrs-diag26-nomig.tar.gz`. (Das zugleich geschickte Stock-Archiv ist
  der schon erfasste zweite Stock-Lauf.)
- **[HW] `nvt24` auf `da96f1cd` (HMM 2b-1/2b-2), Konsole:** `hmm_check` PASS, read-only 700, `cuda_basic` rc 0, Taint
  12288, Fall OK. **2b nicht wirksam:** `non-replayable faults: shadow buffer not allocated (queue error, buffer error,
  bytes) 0 -22 221000` (28,8 s): der AD102-Schattenpuffer ist 0x221000 Bytes, der Allokator nahm höchstens 1 MiB. Daher
  wie vorher: ein `RC_TRIGGERED` (Typ 0x1f), keine Xid-Zeile; „GMCAPI event not handled“ für `MMU_FAULT_QUEUED` ist weg.
  Fix `833ab7d1` (Grenze 3000 Seiten), [OFF] Gate grün Run 49425170618, hier gemergt. Quelle: `nvrs-tty24.tar.gz`.
- **Struktureller Bruch:** `pr/uvm-hmm-h4` `89eb0123` gemergt (HMM 2b: Schattenpuffer für nicht wiederholbare Faults,
  nur mit `ga10x_replayable_faults=1`). GSP-RM schreibt ab jetzt in einen Puffer, den nvdriver ausliest; [OFF] Gate grün
  Run 49422345480. Kein [HW]-Beleg; Probe `nvt24`.
- **[HW] Suspend nvdiag 21 / 22, `wip-stuff2` `83b9dfe2`, srcversion `8A6537975B0F1543F286F3F`** (Archiv
  `nvrs-diag21-22-partial.tar.gz`; ersetzt „Ausgang offen“ von Lauf 2):
  - **nvdiag 21** (ohne Desktop, eigener Boot, 23:48): Suspend sauber (`GSP-RM suspended`, fwsec-sb 0,
    booter-unload WPR2-Ende 0, „stopped cleanly“, S3). Resume: Kaltstart des GSP-RM (VBIOS/FWSEC, fwsec-frts 0,
    booter-load), GSP_INIT beantwortet nach 0x36d ms, „GSP-RM and kernel-side RM up“ bei 54,60 s. Danach wie in 22:
    nvidia-modeset-Fehler und der fbdev-WARN (s. u.). **Kein Hänger:** 54,608 s `elogind: Power key pressed short …
    Powering off` — der Druck auf den Einschaltknopf während der 20 s Schlaf hat die Maschine geweckt und dann
    heruntergefahren. Darum fehlt „nach resume“ in `health.txt`.
  - **nvdiag 22** (mit Desktop, Boot von Lauf 1, 23:57): Suspend/Resume des GSP-RM wie in 21 (GSP_INIT 0x684 ms,
    RM up 300,08 s). Dann: `SET_NOTIFICATION not routed (no GSP-RM object): nvdriver's (object, client) 10002
    c1d00000` ×4 → nvidia-modeset „Failed to disable hotplug / HDMI FRL retrain notifications (error 0x1)“,
    „Failure reading maximum pixel clock“ für DP-0/2/4, nvidia-drm „Failed to detect display state“; **WARN**
    `drm_fbdev_ttm.c:152` „Damage blitter failed: ret=-12“ (Taint 12288 → 12800). 300,13 s elogind „Removed
    session 3“: Xorg 4118 der Nutzersitzung beendet. sddm startet ein neues Xorg (300,15 s neuer Client, Device,
    Subdevice, Display 0x73, alle Controls Status 0): 3 Monitore erkannt (DFP-1/4/6, 2670 MHz), vblank auf 3 Köpfen,
    `nvidia-smi` rc 0. `xrandr`/`glxinfo` nachher scheitern an der X-Autorisierung für das neue Xorg (kein Befund).
  - **Bewertung:** Die GPU übersteht S3 in beiden Läufen; was nicht übersteht, sind die vor dem Suspend angelegten
    Client-Objekte. nvidia_rs fährt beim Suspend den GSP-RM ganz herunter („the next open boots it again“) und bootet
    ihn beim Resume neu; die RM-Objekte von nvidia-modeset (Client `c1d00000`) und Xorg existieren danach im GSP-RM
    nicht mehr. Stock-CPU-RM übergibt beim Entladen `bInPMTransition` an GSP-RM (`rpcUnloadingGuestDriver_v1F_07`,
    `rpc.c:9256-9273`) [OGKM 615]; der vollständige S/R-Pfad (Erhalt der Objekte über den Suspend) ist für
    nvidia_rs nicht abgeleitet. **Suspend ist keine Evidenz für einen offenen PR** und wird in PR-Texten nicht
    behauptet.
- **[HW] nvdiag 26 unter Stock, zweiter Lauf (`nvd26`, `wip-stuff2` `4b11d493` mit CPU-Fault-Zählung):** PASS wie
  zuvor, 1 Xid 31 (je Lauf eine; `dmesg.txt` enthält beide Läufe). **Stock migriert hier nicht:** `CPU faults while
  reading back: 1 -> not migrated` (16 MiB GPU-geschriebene Seiten liegen beim Rücklesen im Systemspeicher), 0 MiB
  Grafikspeicher, 3 ms. Damit entspricht nvdrivers Standard (`uvm_hmm_migration` aus) dem beobachteten Stock-Verhalten;
  warum Stock trotz Policy (`block_select_processor_residency`) nicht migriert, ist offen. Quelle:
  `nvrs-diag26-stock.tar.gz` (zweiter Upload).
- **[HW] PR-Evidenz-Lauf 2 (Konsole), `wip-stuff2` `83b9dfe2`, srcversion `8A6537975B0F1543F286F3F`:**
  - nvdiag 24 (`nvt24`, `ga10x_replayable_faults=1`): `hmm_check` RESULT PASS, Schreiben auf read-only-Speicher →
    `cuCtxSynchronize` 700 wie Stock; danach `cuda_basic` rc 0. Kernel-Log: `GSP-RM: RC triggered (engine, chid,
    type, fault address) 1 8 1f …` (GR, Typ 31 = MMU-Fehler), also RC_TRIGGERED → Notifier → CUDA 700 auf der Karte
    durchlaufen. Taint 12288 vorher/nachher, kein WARN/BUG/Oops, nichts verworfen. **Abweichung:** 0 Xid-Zeilen, Stock 1
    (Xid 31 „MMU Fault … FAULT_RO_VIOLATION“). Ursache offen. Kandidaten: GMCAPI-Event `0x40001` = `MMU_FAULT_QUEUED`
    (`gmcapi_table.h`, Kategorie MEMORY_MGMT 0x04, fire-and-forget; Stock `gmcapiMmuFaultQueued` →
    `osQueueMMUFaultHandler`, `kernel_gsp.c:1178`) wird von nvidia_rs nur geloggt („GMCAPI event not handled in
    boot-only mode“); die andere Sitzung sieht die Stock-Zeile in `_kgspRpcOsErrorLog` (`kernel_gsp.c:849`), und
    unter nvidia_rs kommt kein `OS_ERROR_LOG`. Das Format der Stock-Zeile („pid=…, name=…, intr 00000000. MMU Fault:
    ENGINE GRAPHICS GPC7 …“) passt nicht zu `kgmmuPrintFaultInfo_GV100` (`kern_gmmu_gv100.c:559`). [OGKM]
  - nvdiag 26 (`nvt26`, `uvm_hmm_migration=1`, HMM H4, kein offener PR): FAIL. `hmm-ce`-Kanalbau scheitert in
    Schritt d mit Status 0x63, 47550 Wiederholungen (665700 Logzeilen); `hmm_check` danach überall 700,
    `hmm_migrate_check` Timeout. Taint unverändert, kein Oops.
  - nvdiag 21 (`nvt21`, Suspend ohne Desktop): Konsolen-Log endet bei „Fall 21 23:48:52“ (sddm aus), kein Archiv;
    `nvdiag22.out` leer, kein Archiv. Ausgang: siehe Suspend-Eintrag oben.
  Quelle: `nvrs-tty24.tar.gz`, `nvrs-tty26.tar.gz`, `nvrs-tty21.log`, `nvdiag22.out`.
- **[HW] PR-Evidenz-Lauf 1 im Desktop, 2026-12-14 23:53–23:57, `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F`, Stock-Userspace 615.71.09, Kernel 7.3.1_1:**
  ein Boot, Stage 1 bei 38 s geladen (Profil 615.71.09, GSP_INIT nach 1688 ms ab booter-load). In allen fünf
  Archiven Taint 12288 vorher/nachher, keine Xid, kein WARN/BUG/Oops, kein „RC queue“/„FIFO full“/„deferred table full“.
  - nvdiag 18: 3 Monitore an DP-0/DP-2/DP-4 korrekt (Nutzer), `glxgears` mit Vsync 144,16 / 143,81 FPS, ohne
    6327 / 6337 FPS; `glxinfo` direct rendering, RTX 4090, 4.6.0 NVIDIA 615.71.09; `vulkaninfo` rc 0; `vkcube` 10 s.
  - nvdiag 13: erster Lesezugriff `-ENODATA`, ab 5 s gültig (Temperatur 47,7–48,1 °C, Leistung 17,0–18,4 W, Cap 500 W,
    GPC 435–510 MHz, Speicher 405 MHz, P8), mit `hwmon_poll_ms` 500 und 5000; `temp1_max`/`crit`, `in0` `-ENODATA`.
    Wie die Belege vom 2026-12-12 und -14.
  - nvdiag 17: NVDEC (`-hwaccel cuda`, `h264_cuvid`) je 300 Bilder bitgleich mit Software; NVENC h264/hevc/av1 PSNR
    51,577 / 50,176 / 54,565 dB, Größen 14663907 / 12875187 / 14806421 Bytes (byte-gleich mit dem Stock-Lauf);
    Transcode 300 Bilder; CUDA- und Vulkan-UUID gleich.
  - nvdiag 12: `uvm_mm_check` PASS (9 OK, 0 FAIL); `cuda_basic` 9× (strace, 5 nacheinander, 3 parallel) rc 0,
    `roundtrip_match True`.
  - nvdiag 20: `reload_stage1.sh` rc 0. Teardown 238,37–238,92 s (nvidia-drm/-modeset entladen, Bridge entladen,
    `GSP-RM suspended`, `booter-unload` WPR2-Ende 0, „stopped cleanly“), Neu-Attach 239,00–240,19 s (Profil, Bridge,
    booter-load, GSP_INIT nach 754 ms); Xorg läuft danach, `nvidia-smi` rc 0 (P8, 18 W, 351 MiB, Xorg 196 MiB).
    lsmod vorher/nachher gleich (`nvidia_rs` 70 Nutzer).
  Quelle: `nvrs-diag18.tar.gz`, `nvrs-diag13.tar.gz`, `nvrs-diag17.tar.gz`, `nvrs-diag12.tar.gz`, `nvrs-diag20.tar.gz`.
- **[HW] nvdiag 26 unter Stock, Wiederholung mit CPU-Fault-Zähler (`nvd26`, Repo `4b11d493`, Stock 615.71.09, Kernel 7.3.1_1):** `hmm_migrate_check` und `hmm_check` RESULT PASS, Taint 12288 vorher/nachher, kein WARN/BUG. **Genau 1 Xid 31 je Lauf** (`FAULT_RO_VIOLATION ACCESS_TYPE_VIRT_WRITE`, GPC6; das Kernel-Log enthält auch den ersten Lauf mit seiner einen Xid). INFO: 0 MiB Grafikspeicher für 16 MiB GPU-geschriebene Seiten, Rücklesen 3 ms, **1 CPU-Fault beim Rücklesen** (Skript: „not migrated“), `nvidia-smi` 625 → 625 MiB.
  **Noch kein Beweis gegen Migration:** Der Zähler liest nur `ru_minflt`. Ein Fault, den der Kernel als major zählt (`mm_account_fault`: `VM_FAULT_MAJOR` oder `FAULT_FLAG_TRIED`), fehlt darin. Laut [OGKM] 615 sind die Bedingungen für Migration erfüllt: `migrations_enabled` (`uvm_va_space.c:207-217`), der CDMM-Hack greift auf x86 nicht (`uvm_va_space.c:865-870`, `UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES()` = 1, `uvm_linux.h:115-119`), Erstzugriff der GPU ohne Residenz wählt die GPU (`uvm_va_block.c` `block_select_processor_residency`). Ausnahme: `vma_has_cow_sharing` (`uvm_hmm.c:3994-4010`), also nach einem `fork()`. Eindeutig wäre `/proc/self/pagemap` vor dem Rücklesen: eine Seite im Grafikspeicher ist ein Device-private-Eintrag (Bit 62 „swap“, nicht present), eine in Systemspeicher ist present (Bit 63).
  Quelle: `nvrs-diag26-stock.tar.gz` (2. Archiv, 2026-12-14 23:21).
- **Struktureller Bruch (klein):** `pr/uvm-hmm-h4` `efca9498` gemergt: auf GSP-GPUs kein eigenes RC und keine eigene
  Xid 31 mehr für abgebrochene Faults (Stock-Parität). Betrifft H3e/H4 (Xid-Zählung in nvdiag 24/26); vor dem grünen
  Gate gemergt, [OFF] Gate danach grün: Run 49406406315 auf `review/uvm-hmm-h4` `73eaae59`.
- **[HW] nvdiag 26 unter Stock (`nvd26`, 23:14, Stock 615.71.09, Kernel 7.3.1_1), Vergleichslauf HMM H4:**
  `hmm_migrate_check` RESULT PASS (GPU zuerst, 8 CPU/GPU-Runden, CPU zuerst, `munmap` mit Seiten auf der GPU,
  Kindprozess mit 64 MiB endet sauber), `hmm_check` PASS (read-only → 700). Taint 12288 vorher/nachher, kein WARN.
  **Genau 1 Xid 31** (`Xid (PCI:0000:0d:00): 31, pid=…, name=python3, intr 00000000. MMU Fault: ENGINE GRAPHICS GPC7
  GPCCLIENT_T1_0 faulted @ 0x7fef_62e03000 … FAULT_RO_VIOLATION`), wie im Stock-Lauf von nvdiag 24.
  **Ob Stock migriert hat, zeigt dieser Lauf nicht:** INFO 0 MiB Grafikspeicher (`cuMemGetInfo`) für 16 MiB
  GPU-geschriebene Seiten, Rücklesen in 3 ms, `nvidia-smi` 647 → 648 MiB. `cuMemGetInfo` zählt UVMs eigene Blöcke
  womöglich nicht, und Stock holt bei einem CPU-Fault einen ganzen Bereich zurück (3 ms passt zu ~8 Bereichen).
  Laut Policy (`uvm_va_block.c` `block_select_processor_residency`) und Konfiguration (HMM an, also
  `CONFIG_DEVICE_PRIVATE`, `uvm_linux.h:90`) hätte Stock migrieren müssen. Deshalb misst `hmm_migrate_check`
  jetzt die CPU-Faults beim Rücklesen (`wip-tools` `c1ed14b0`); Stock-Lauf `nvd26` wiederholen.
  Quelle: `nvrs-diag26-stock.tar.gz`.
- **[HW] 615-Reload im selben Boot (nachgetragen aus dem Archiv `nvrs-diag17.tar.gz` vom 2026-12-13):** Das
  Kernel-Log zeigt vor dem Fall einen vollständigen Teardown des laufenden Stage-1-Stapels und einen neuen Attach:
  122,95 s `nvidia-modeset: Unloading`, Bridge entladen, Events gestoppt; 123,12 s `GSP-RM suspended`; 123,15 s
  `fwsec-sb` Ergebnis 0, `booter-unload: result, WPR2 lo, hi 0 1ffffe00 0` (WPR2-Ende 0, also frei); 123,16 s
  „GSP-RM stopped cleanly; the next open boots it again“. Dann 123,25 s Profil 615.71.09, 123,82 s `booter-load`,
  124,41 s `GSP_INIT answered` (NV_STATUS 0), „NVIDIA GeForce RTX 4090“, Heap, BAR1-Prüfung, Runlists; 132,75 s
  sddm-Sitzung. Im selben Boot lief danach nvdiag 17 (808–822 s: `uuid_check`, mpv NVDEC GL/Vulkan, alle rc 0).
  Kein Oops, kein BUG, keine Xid. Belegt einen Reload auf der RTX 4090, nicht jede Lage (gezielter Lauf: nvdiag 20).
  Build nicht festgehalten. Quelle: `nvrs-diag17.tar.gz` (Upload 2026-12-13), `dmesg.txt` Z. 5080–5160.
- **Struktureller Bruch: master `ea6208e6` in `wip-stuff2` gemergt** (`095e2d66`, dann `4e543dee`, `48ecd482`,
  `875bbccd` ohne Inhaltsänderung). Konflikte und Auflösung siehe Commit-Text und Handoff-Logbuch. Eigene Ergänzung beim
  Merge: `Bar1RootIo::invalidate` (Core, Default = bisherige Sequenz; Name und Text wie in `pr/uvm-hmm-h4` `4892c7b5`), `Ga10xMem` überschreibt sie mit der
  Variante unter dem Invalidate-Spinlock (HMM H3c). Alle [HW]-Belege auf `b81865c4` in Abschnitt 1 auf „neu zu
  belegen“ gesetzt. Gate auf `e706c41d` (Run 49302183309) abgebrochen, weil master inzwischen `a7f991b7` (#1563) hatte; nach dessen Merge **[OFF] Gate `71777ac4` Run 49302482985 grün**.
- **[HW] nvdiag 25 unter nvdriver (Desktop), Zero-FB-Fix:** Build `wip-stuff2` ab `d208efda` (Repo HEAD `ba600767`),
  srcversion `2D6277874FD648B1D3A55AD`, geladene = Repo-srcversion. Quelle: `nvrs-diag25.tar.gz`.
  - Region (`FB_GET_FB_REGION_INFO`) 0x65a0000..0x5f242ffff: **Anfang = Stock** (vorher 0x64e0000, −0xC0000). Das
    Flag `RESERVE_ZERO_FB_ADDR_AS_REGION` erklärt die untere Lücke also vollständig.
  - Heap (CUDA `total_mem`, `FB_INFO` 0x9) 0x5e6040000 = Stock **+0x30000** (vorher +0xF0000): Rest = Stock-CPU-RM-
    Reserve 0x30000 (Stock `fb_stats.cpu.reserved` = 196608), noch nicht umgesetzt. `RESULT DIFF` erwartet.
  - Regionsende weicht weiter ab: nvdriver 0x5f242ffff, Stock 0x5ec5affff, Differenz 0x5e80000 = reservierter Heap
    0x5e50000 + 0x30000. Stock nimmt Reserve und internen Heap aus der Region heraus (`mem_mgr_ctrl.c:642`).
  - `FB_STATS` (Stock: `fb_stats`) liefert unter nvdriver Status 0xffff (nicht umgesetzt), daher `probe_fb_stats`
    rc 2; Region und `FB_INFO` gültig. Zweiter Stock-Lauf (`nvrs-diag25-stock`, HEAD `43ac2d60`) = erster.
  - Konsole: efifb 3072k wie Stock, danach `nvidia-drmdrmfb` fb0.

- **[T] Stock-Vergleichsläufe nvdiag 25, 17, 24 im Stock-Desktop (615.71.09 Stock, nach dem Gate von `d208efda`):**
  Quelle: `nvrs-diag25-stock.tar.gz`, `nvrs-diag17-stock.tar.gz`, `nvrs-diag24-stock.tar.gz` (UUIDs maskiert).
  - **25 (Heap):** Region 0x65a0000..0x5ec5affff, Heap (CUDA `total_mem`) 0x5e6010000 = alte Referenz; `RESULT PASS`
    gegen sich selbst, die Referenz ist also stabil. `fb_stats.cpu.reserved` = 196608 = **0x30000**: bestätigt die
    CPU-RM-Reserve oben. efifb 1024x768x32, 3072k (0x300000) wie unter nvdriver; danach `nvidia-drmdrmfb` fb0.
  - **17 (UUID, NVDEC/NVENC):** UUID MATCH; NVDEC und `h264_cuvid` 300 Bilder bitgleich mit Software; NVENC h264
    51,577174 dB / 14663907 B, hevc 50,175839 dB / 12875187 B, av1 54,565216 dB / 14806421 B, Transcode 300 Bilder.
    **Byte-gleich mit nvdriver** (`b81865c4`, gleiche Größen und PSNR). RESULT PASS.
  - **24 (HMM):** `hmm_check` PASS (14 Prüfungen, read-only → 700), `cuda_basic` rc 0, Taint 12288 vorher/nachher.
    **Genau 1** Xid-31-Zeile: `Xid (PCI:0000:0d:00): 31, pid=…, name=python3, intr 00000000. MMU Fault: ENGINE GRAPHICS
    GPC2 GPCCLIENT_T1_0 faulted @ 0x…_96400000. Fault is of type FAULT_RO_VIOLATION ACCESS_TYPE_VIRT_WRITE`; keine nach
    `cuda_basic`. nvdriver: 54× bzw. 106× (eigener Text aus `uvm_node.c` `nv_rs_uvm_fault_cancelled`, eine Zeile je
    Fault-Batch mit Abbruch, auch nach Prozessende). (`xid.txt` zählt FaultVAs mit 0, weil Stock `0x…_…` schreibt.)
  - [A] Herkunft der Stock-Zeile (OGKM 615.71.09): Text kommt von GSP-RM im Ereignis `OS_ERROR_LOG` (0x1006),
    CPU-RM druckt ihn in `_kgspRpcOsErrorLog` (`kernel_gsp.c:849`) über `nvErrorLog2_va` → `krcPrintXid`
    (`kernel_rc.c:391`, Format `pid=%s, name=%s, %s`). Stock-CPU-RM selbst schreibt also für den Abbruch keine Xid;
    nvdriver erzeugt RC und Xid selbst. Wie GSP-RM nach dem Abbruch zu genau einer Meldung kommt (vermutlich RC des
    Kanals nach dem Cancel), ist ohne REA nicht ableitbar; Stock-UVM-Abbruchpfad (`uvm_gpu_replayable_faults.c`) ist
    der nächste Lesepunkt.


- **[A]+[HW-Daten] 615-2 Heap-Lücke unten:** aus vorhandenen Daten (Fall 10 `nvrs-tty11-14-10`, `b81865c4`; Stock-
  Referenz `reference-fb-stats.json`): nvdriver Region 0x64e0000..0x5f242ffff, Heap 0x5e6100000; Stock Region
  0x65a0000..0x5ec5affff, Heap 0x5e6010000. efifb in allen Boot-Logs „1024x768x32, using 3072k, total 3072k“. Ursache
  [A] OGKM 615 (siehe Handoff); Fix `edba4c42` ohne [HW]-Beleg, Probe `nvd25`. Keine REA (nicht verfügbar).

- **[A] modeset-bridge statisches BAR1 (CodeRabbit-Fund), Fix `5287ae56`:** Quelle OGKM 615.71.09
  `nvidia-drm-gem-nvkms-memory.c` (mmap über `drm_gem_mmap_obj`, PFN aus dem Fault mit `vmf->pgoff -
  drm_vma_node_start`, `iounmap` nur in `__nv_drm_gem_nvkms_memory_free`). Keine REA (nicht verfügbar). Kein [HW]-Beleg:
  der Pfad läuft nur beim Entfernen der GPU mit offenen BAR1-Abbildungen. [OFF] Review-Gate Run 49186196605 auf
  `review/modeset-bridge-bar1-revoke` `e54e8f21` grün (7 Jobs).

- **[OFF] HMM-Host-Fixture und Altlasten-Fixes, `pr/uvm-hmm-h4`:** Review-Gate Run 49184600544 auf `review/uvm-hmm-h4`
  `989fff36` grün (7 Jobs; `offline python tests` mit `test_uvm_hmm_blocks`, Kernel-Unit-Tests, `test_pci_bridge`);
  mit master `cb9e2f66`: Run 49184939766 auf `9b98dfcd` grün. Kein [HW]-Beleg: nur Host-Code, der Treiber ändert sich
  nicht.
- **[OFF] HMM H4a (Device-Private-Pagemap, ohne Aufrufer), `pr/uvm-hmm-h4` `6b612dd7`:** Review-Gate Run 49185794383
  auf `review/uvm-hmm-h4` `2acfb4f7` grün. Kein Verhalten geändert (kein Aufrufer).
- **[OFF] HMM H4b Teil 1 (CE-Kopier-Kodierung, ohne Aufrufer), `pr/uvm-hmm-h4` `ff5fa381`:** Review-Gate Run
  49187950883 auf `review/uvm-hmm-h4` `ab0d89a1` grün, **belegt aber nichts über `ce_copy`**: der Commit hat
  `pub mod ce_copy;` in `src/nvidia/src/gpu.rs` nicht enthalten, das Modul und seine Tests wurden also nicht
  kompiliert (nachgetragen in `cba663b5`). Kein [HW]-Beleg: der Kernel-CE-Kanal lief noch nie auf der Karte;
  geprüft wird er mit H4c über einen nvdiag-Fall in `wip-tools`.
- **[OFF] HMM H4b Teil 1+2 (CE-Kodierung, `ga10x_kchan::copy_wait`, ohne Aufrufer), `pr/uvm-hmm-h4` `161ffb2c`:**
  Review-Gate Run 49189716466 auf `review/uvm-hmm-h4` `451181c4` grün (7 Jobs); im Log liefen die 12
  `gpu::ce_copy::tests` und `gpu::kchan::tests::ceutils_submit_layout`. Vektoren von Hand aus den Stock-Quellen
  abgeleitet, kein [O]-Orakel. Kein Verhalten geändert (keine gebundene `KchanConfig`, kein Aufrufer).
- **[OFF] HMM H4b Teil 3a (Bindung des HMM-CE-Kanals), `pr/uvm-hmm-h4` `679620ff`:** Review-Gate Run 49191301376 auf
  `review/uvm-hmm-h4` `6b582306` grün (7 Jobs, `kchan::tests::hmm_ce_spec_is_a_ceutils_channel` im Log). Kein
  Verhalten geändert: der Kanal wird noch nicht gebaut, der Abbau gibt ihn nur frei, wenn er etwas hält.
- **[OFF] HMM H4c Owner-Filter im Invalidierungs-Callback, `pr/uvm-hmm-h4` `2782f6e5`:** Review-Gate Run 49206054105
  auf `review/uvm-hmm-h4` `553f3fdf` grün (7 Jobs, Kernel-Modul-Build kompiliert `hmm_adapter.c`). Kein Verhalten
  geändert: ohne Migration trägt kein Bereich den Owner.
- **[OFF] HMM H4b Teil 3b (Grafikspeicher-Blöcke), `pr/uvm-hmm-h4` `87765cd4`:** Review-Gate Run 49296631162 auf
  `review/uvm-hmm-h4` `180661ea` grün (7 Jobs). Geändert ist auch der Modeset-Scanout-Pfad (`modeset_vram_alloc`
  nutzt jetzt `kernel_vram_alloc`, gleiche Anfrage und Fehlerwerte); dafür kein [HW]-Beleg. HMM-Teil ohne Aufrufer.
- **[OFF] `pr/uvm-hmm-h4` mit upstream master `a7f991b7`, `4892c7b5`:** Review-Gate Run 49300570218 auf
  `review/uvm-hmm-h4` `9a4fc90d` grün (7 Jobs). Geändert gegenüber upstream: der BAR1-Invalidate (#1355) hält die
  H3c-Invalidate-Sperre; kein [HW]-Beleg für diesen Pfad mit Sperre (läuft bei jedem GA10x/AD10x-Bring-up).
- **[OFF] HMM H4c Teil 1 (Migration einer Seite, Kernel-Hilfen), `pr/uvm-hmm-h4` `b67b040f`:** Review-Gate Run
  49305801885 auf `review/uvm-hmm-h4` `4d0bdd66` grün (7 Jobs; Kernel-Modul-Build gegen 6.8-Header). Zwei rote Läufe
  davor (49305104084 u. a.): Make-Syntax der neuen Probe, fehlendes `linux/rmap.h`. Ohne Aufrufer.
- **[OFF] HMM H4c Teil 2+3 (Kopierpfad, Migration im Fault-Durchlauf), `pr/uvm-hmm-h4` `c68fc1d5`:** Review-Gates
  Run 49309570831 (`ea77a064`) und Run 49311770312 (`2372b7c1`) grün (je 7 Jobs). Migration hinter dem Schalter
  `nv_rs_uvm_hmm_migration` (aus); die Host-Fixture prüft nur, dass der Durchlauf sie dann nicht erreicht. Der
  Migrationspfad selbst ist weder per Host-Test noch [HW] geprüft.
- **[OFF] HMM H4d (`migrate_to_ram`) + H4c-Abbruch-Fix, `pr/uvm-hmm-h4` `2c153a4e`:** Review-Gate Run 49317707896 auf
  `review/uvm-hmm-h4` `2c4b5982` grün (7 Jobs; Kernel-Modul-Build gegen 6.8). Hinter dem ausgeschalteten Schalter;
  weder Host-Test noch [HW].
- **Struktureller Bruch: `pr/uvm-hmm-h4` `1615fe44` in `wip-stuff2` gemergt** (HMM H4a–H4e). Ohne
  `uvm_hmm_migration=1` ändert sich der Fault-Pfad nicht (Schalter aus), aber `modeset_vram_alloc` geht über das
  gemeinsame `kernel_vram_alloc`: Desktop-Belege danach neu. (BAR1-Root und VF-Invalidate-Sperre ändert der Merge
  nicht, sie kamen mit dem master-Merge und H3.)
- **Probe für HMM H4 angelegt, noch kein Lauf:** nvdiag 26 (`nvt26` mit Migration, `nvt26n` ohne, `nvd26` unter
  Stock), `wip-tools` `c80633db`, in `wip-stuff2` gemergt. Prüft Inhalte nach GPU-zuerst, CPU/GPU-Runden,
  CPU-zuerst, `munmap` und Prozessende mit Seiten auf der GPU; ob Seiten wanderten, zeigen nur INFO-Zeilen (Grafikspeicher,
  `hmm-ce`-Zeilen im Kernel-Log). Braucht einen Build mit `pr/uvm-hmm-h4`.
- **[OFF] HMM H4e Teil 1+2 (Abbau, Modulparameter, Host-Test), `pr/uvm-hmm-h4` `1615fe44`:** Review-Gate Run
  49321743535 auf `review/uvm-hmm-h4` `b37ba1cd` grün (7 Jobs); im Log `test_hmm_migration ... ok` (Migration und
  Vorab-Reservierung aus `uvm_node.c`, Kernel- und Rust-Seite als Stubs). Ohne Host-Test: `hmm_adapter.c`
  (`migrate_to_ram`, Rückholung per `migrate_device_range`). Kein [HW]-Beleg; `uvm_hmm_migration` Standard aus.

- **[OFF] Gate `wip-stuff2` `7f553869`** (master `cb9e2f66`, modeset-bridge `b666d709`): Run 49183958068 grün.
  Die [HW]-Belege vom 2026-12-14 gelten für den Treiber-Code `f3b0c627`; neu hinzu kommt nur master #1503 (GV100-HBM)
  und die Merge-Auflösung der Exportliste, nichts im AD10x-Pfad.

- **[OFF] Review-Gate modeset-bridge Merge mit master `b666d709`:** Run 49182825108 auf
  `review/modeset-bridge-merge-master` (`cb73b98b`) grün, 7 Jobs.

- **[HW] `nvtrest` (Fälle 11, 14, 10 an der Konsole, ein Laden ohne Replayable Faults), 00:45–01:01:** Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D`
  (srcversion im Konsolen-Log), Repo HEAD `6e97d24a`. Alle Fälle rc 0. Taint 12288 vor und nach Fall 10. Kernel-Log:
  keine Xid, kein Oops; RM-Fehlerantworten nur bekannte (`0x12a`, `0x2080014b`, `0x20801357`, `0x20808546`, `0x3d0e`,
  `0x90e70102` → `0x56`/`0x57`; `0x90e70113` → `0x55`; `0x2080132f` FB_STATS → `0xffff`). Quelle:
  `nvrs-tty11-14-10.tar.gz`.
  - **Fall 11:** `cuda_basic` rc 0. `vdpauinfo`: NVIDIA VDPAU 615.71.09, Oberflächen/Decoder gelistet. mpv-Vulkan
    (`gpu-next`, libplacebo): Vulkan-Gerät erstellt, Wiedergabe bis Dateiende (Dekodierung Software, kein hwdec
    verlangt). mpv `--hwdec=vdpau` (zero-copy) → „Could not create device“, Software.
  - **Fall 14:** `mpv --hwdec=vdpau-copy` → „Using hardware decoding (vdpau-copy)“ (VDPAU auf der GPU). `--hwdec=nvdec`
    → Software (mpv ohne CUDA). `--gpu-context=x11` → mpv lehnt die Option ab (Build ohne GLX-Kontext): VDPAU-GL
    zero-copy mit diesem mpv nicht prüfbar. Kein Treiberbefund.
  - **Fall 10:** CUDA-Parity-Suite `passed`, alle Digests und Prüfungen = Stock-Referenz; Abweichungen nur
    `pageable_memory_access` 0 (Laden ohne Replayable Faults; mit ihnen 1, Fall 12/24) und `total_mem` **+0xF0000**
    über Stock (25334644736 statt 25333661696). Laut §2 „Heap-Lücke“ erwartet waren nur noch +0x30000 (CPU-RM-
    Reserved); die Big-Page-, Access-Map- und Konsolen-Fixes (`pr/fb-heap-gmc-stock-reserve-v2`,
    `pr/gmc-console-mem-size-v2`) sind in `wip-stuff2`. Die übrigen 0xC0000 sind **nicht erklärt** (offen, kein
    Kernel-Log-Eintrag dazu im Archiv). glmark2 26078 (`__GL_SYNC_TO_VBLANK=1`) / 26064 (=0): mit Vsync nicht auf
    144 begrenzt, Ursache nicht untersucht (eigenes X auf :1). vkcube 20 s, `vulkaninfo` rc 0, 10 X-Neustarts mit
    `glxinfo` rc 0. `probe_fb_stats` rc 2 (FB_STATS_GET fehlt, bekannt). mpv `--hwdec=vdpau` Software (s. o.).
  - Skriptfehler Fall 10: „Parity parallel zu glmark2“ lief vor dem Start von X, glmark2 brach sofort ab („Could not
    initialize canvas“); CUDA und GL gleichzeitig damit **nicht** geprüft. Behoben (`wip-tools` `8d574681`: nach
    `start_x`; mpv dort `vdpau-copy`; `nv_env`).
  - Maskierung: die Parity-JSONs (`uuid`) und die strace-Dateien waren unmaskiert, weil `nv_mask` nur `*.txt`/`*.log`
    bearbeitete. Jetzt alle Textdateien (`wip-tools`). Die hiesige Kopie ist maskiert; das Archiv beim Nutzer nicht.

- **[HW] Vulkan/Proton, MTG Arena (Angabe des Nutzers):** zweimal gestartet, eine Runde ~15 min, danach länger
  (vorsichtig ~30 min), ohne gemeldeten Fehler. Build über die Zeit zugeordnet: die Desktop-Sitzung nach `nvt24`/
  `nvstart` lief durchgehend auf `b81865c4` (srcversion `9056297F…`, belegt durch nvdiag 12/13/17 in derselben
  Sitzung). Kein eigenes Archiv, kein Kernel-Log.

- **[HW] nvdiag 17 mit ffmpeg, zweiter Lauf (PSNR nach Bildindex):** Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D`; geladene = Repo-srcversion, Repo
  HEAD `6bacf0f4`. **RESULT PASS.** NVDEC (`-hwaccel cuda`, `h264_cuvid`) wieder 300 Bilder bitgleich mit Software.
  NVENC 1080p60 testsrc2, 20 Mbit/s, 300 Bilder: `h264_nvenc` 51,58 dB, `hevc_nvenc` 50,18 dB, `av1_nvenc` 54,57 dB
  (Bezug: libx264 20 Mbit/s 50,6 dB). Ausgabegrößen byte-gleich mit dem ersten Lauf (14663907 / 12875187 / 14806421 B):
  NVENC ist auf demselben Build deterministisch. Transcode NVDEC → hevc_nvenc 300 Bilder. UUID MATCH; Konsole und
  Archiv maskiert. mpv lief nicht (ffmpeg vorhanden, Standard seit `ba2888f4`). Kernel-Log im Lauf: keine Xid, keine
  RM-Fehlerantwort, kein Oops. Quelle: `nvrs-diag17.tar.gz`.

- **[HW] nvdiag 17 mit ffmpeg (`wip/ffmpeg_check.sh`), Desktop:** Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D`; geladene = Repo-srcversion, Repo HEAD
  `654c19e7`. ffmpeg 6.1.6 mit `cuda`-hwaccel, `*_cuvid`, `h264/hevc/av1_nvenc`. Quelle: `nvrs-diag17.tar.gz`.
  - UUID CUDA = Vulkan MATCH. mpv weiter Software-Dekodierung (Build ohne CUDA, wie zuvor).
  - **NVDEC:** `-hwaccel cuda -hwaccel_output_format cuda` (Bilder bleiben im CUDA-Speicher, `hwdownload` schlüge
    sonst fehl) und `h264_cuvid`: je 300 Bilder von `nvrs-test.mp4`, Bild-MD5 bitgleich mit dem Software-Decoder.
    Transcode NVDEC → `hevc_nvenc` im GPU-Speicher: 300 Bilder.
  - **NVENC:** `h264_nvenc`, `hevc_nvenc`, `av1_nvenc` je 300 Bilder testsrc2 1080p60 bei 20 Mbit/s, in Software mit
    allen Bildern dekodierbar. Die gemeldeten PSNR (31,27 / 31,28 / 31,27 dB) sind **ungültig**: der Vergleich paarte
    Bilder nach Zeit, Matroska rundet 1/60 s auf Millisekunden, so traf jedes dritte Bild seinen Nachbarn; ein
    verlustfreies x264-Video ergibt damit ebenfalls 31,27 dB (hier nachgemessen; nach Bildindex: inf, x264 20 Mbit/s
    50,6 dB). Skript paart jetzt nach Index, Schwelle 40 dB (`wip-tools`). Die Bildqualität von NVENC ist also noch
    nicht gemessen, nur Bildzahl und Dekodierbarkeit.
  - Kernel-Log im Lauf: keine Xid, keine RM-Fehlerantwort, kein Oops.
  - Konsole: Fall 16/17 gaben `uuid_check.txt` vor dem Maskieren aus (die Ausgabe landete so im Chat). Jetzt wird
    vor der Ausgabe maskiert. Das Archiv selbst war maskiert.

- **[HW] nvdiag 17 im Desktop, 743–757 s nach dem Boot:** derselbe Boot wie `nvt24`/`nvd12`/`nvd13` (Kernel-Log
  enthält deren Zeilen), also Build `b81865c4`, srcversion `9056297F…`; Fall 17 hielt sie selbst nicht fest (ab
  `wip-tools` nach `c7d5a24e` über `nv_env`). Quelle: `nvrs-diag17.tar.gz`.
  - UUID CUDA (`cuDeviceGetUuid_v2`) = Vulkan `deviceUUID`: **MATCH**; `vulkaninfo` rc 0.
  - mpv `--hwdec=nvdec` mit OpenGL und Vulkan: rc 0, Video bis zum Ende, aber „Could not create device“ → Software-
    Dekodierung. mpv-Build ohne `cuda-hwaccel`/`cuda-interop` (Feature-Liste: nur `vaapi*`, `vdpau`, `vulkan`), wie am
    2026-12-12; kein Treiberbefund, zero-copy mit diesem mpv nicht prüfbar.
  - Kernel-Log im Lauf ohne Befund (`0x12a` → `0x56` 1×, `0x20800146` → `0x63` 2×, bekannt).
  - Maskierung: `uuid_check.txt` enthielt die GPU-UUID als 32 Hex-Zeichen ohne Bindestriche, die `nv_mask` nicht
    erfasste. `nv_mask` maskiert jetzt auch diese Form (nach „uuid“). Die hier ausgepackte Kopie ist maskiert; das
    Archiv auf der Maschine des Nutzers nicht.

- **[HW] nvdiag 13 im Desktop, 00:23–00:24 (623 s nach dem Boot):** alte Fassung von Fall 13 ohne srcversion im
  Archiv. Zuordnung: derselbe Boot wie `nvt24` (54 s) und `nvd12` (495 s), laut Nutzer kein Neuladen dazwischen
  (`nvstart` startet nur sddm), also das Laden von `nvt24`, Build `b81865c4`, srcversion `9056297F…`. Das Archiv selbst
  belegt nur den Boot (Kernel-Zeit), nicht das Fehlen eines Neuladens. Quelle: `nvrs-diag13.tar.gz`.
  - Erster Lesezugriff (00:23:23) überall `-ENODATA`, `sensors` einmal davor ebenso N/A. Ab 00:23:28 alle 5 s gültig:
    Temperatur 50,5–51,1 °C, Leistung 23,5–30,9 W, Cap 500 W, GPC 1065–1350 MHz, Speicher 810 MHz, P5; mit
    `hwmon_poll_ms=500` und nach der Umstellung auf 5000 gleich. `temp1_max`, `temp1_crit`, `in0_input` `-ENODATA`.
    Wie der Beleg vom 2026-12-12 (Abschnitt dort: „erster Lesezugriff leer, danach … gültig“). Kernel-Log ohne Befund.

- **[HW] nvdiag 12 im Desktop (`nvd12`), ~495 s nach dem Boot:** dieselbe Sitzung und dasselbe Laden wie `nvt24`
  (00:13, mit `ga10x_replayable_faults=1`; danach `nvstart`, Desktop). Build `b81865c4`, srcversion `9056297F…`; der
  Fall-12-Kopf hielt sie selbst nicht fest (`modinfo nvidia_rs` findet das unsignierte Modul nicht), ab `wip-tools`
  nach `c7d5a24e` schreiben 12 und 13 sie über `nv_env`. Repo HEAD `c7d5a24e`. Quelle: `nvrs-diag12.tar.gz`.
  - `uvm_mm_check` PASS (10/10). `cuda_basic` unter strace, 5× nacheinander, 3× parallel: alle rc 0,
    `roundtrip_match True`, neun gleiche Ausgaben. Taint 12288 durchgehend. Kernel-Log: nur die drei erwarteten
    UVM-Status aus dem Check und `0x20800146` → `0x63` 2× (bekannt); kein Xid, kein Oops.

- **[HW] `nvt24` mit korrigiertem `hmm_check.py` (`MAP_PRIVATE`, `wip-tools` `afe0bb31`), 00:13, frischer Boot:**
  Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` (Repo HEAD `be1add76`, nur WIP-Dateien neuer). Laden ohne Befund. **`hmm_check` RESULT PASS (alle 14
  Prüfungen)**, `cuda_basic` rc 0. Taint 12288 vorher und nachher, kein Oops. Quelle: `nvrs-tty24.tar.gz`.
  - Entscheidend neu: nach `MADV_DONTNEED` liest die CPU 0, der nächste Kernel sieht die neuen Nullseiten und schreibt
    (1, 1). Eine veraltete GPU-Abbildung hätte in die alten Seiten geschrieben und die CPU 0 gelassen; die
    Invalidierung über den MMU-Notifier wirkt also. read-only: 700 wie Stock, CPU-Wert unverändert (1).
  - Kernel-Log: ~6700 bediente Fault-Batches. 106× `Xid 31` (87 verschiedene FaultVAs) von 71,05 bis 71,43 s, also
    auch nach dem Ende des Falls (71,30 s, `cuda_basic` lief dazwischen fehlerfrei): Faults des abgebrochenen Kanals,
    die noch im Puffer standen. Ob Stock pro abgebrochenem Fault ebenso je eine Xid-Zeile schreibt, ist nicht
    verglichen ([ANN] offen; braucht einen `hmm_check`-Lauf unter Stock mit Kernel-Log).

- **[HW] nvdiag 18, 00:04–00:05, im Desktop:** Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D`; geladene = Repo-srcversion. Dasselbe Laden wie `nvtall`
  (mit `ga10x_replayable_faults=1`), **ohne Neustart dazwischen**: Fall 12 und 24 liefen in derselben Sitzung davor
  (Kernel-Log zeigt ihre Xid-31-Zeilen bei 62 s; sddm-Login bei 118 s; 18 von 267 bis 359 s). Quelle:
  `nvrs-diag18.tar.gz`.
  - Bild: X auf DP-0, DP-4 (primär), DP-2, je 1920×1080; DRM `card0-DP-1..3` verbunden, EDID 256 B, `enabled=disabled`
    (Ausgabe über NVKMS, erwartet). Antwort „alle Monitore korrekt: **j**“ (der seit Fall 19 dunkle Monitor zeigt
    nach dem Neuladen wieder Bild). „glxgears/vkcube sauber“: nachgereicht **j** (kein Flackern/Zucken).
  - GL/Vulkan: OpenGL 4.6.0 NVIDIA 615.71.09, `vulkaninfo` rc 0, `vkcube` 10 s (rc 124). `glxgears` 144,31 / 143,86 FPS
    mit Vsync, 4604 / 4599 ohne (vorher ~5500; andere Last, keine Bewertung).
  - Gesundheit: Taint 12288 vorher und nachher. RM-Fehlerantworten in der ganzen Sitzung nur `0x12a` → `0x56` 2×
    (bekannt). Kein Oops; die einzigen Xid sind die 54× Xid 31 aus Fall 24.

- **[HW] `nvtall` (nvdiag 12 und 24 an der Konsole, ein Laden mit `ga10x_replayable_faults=1`), 00:00–00:01:**
  Build `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D`; geladene = Repo-srcversion. Laden ohne Befund (Modul, `/dev/nvidia-uvm`, Parameter `Y`, kein „lost
  RPCs“). Taint 12288 vor und nach beiden Fällen, kein D-Prozess, kein Oops. Quelle: `nvrs-tty12-24.tar.gz` (enthält
  `nvrs-diag12.tar.gz`, `nvrs-diag24.tar.gz`; das einzeln hochgeladene `nvrs-diag12.tar.gz` ist inhaltsgleich).
  - **Fall 12:** `uvm_mm_check` PASS (alle 10 Prüfungen, `pageableMemAccess` = 1 wie Stock 615). `cuda_basic` unter
    strace, 5× nacheinander, 3× parallel: alle rc 0, `roundtrip_match True`, alle neun Ausgaben gleich. Kernel-Log nur
    die drei erwarteten UVM-Status `0x40`, `0x17`, `0x5d` aus dem Check.
  - **Fall 24 (H3e):** `hmm_check` RESULT FAIL (3), `cuda_basic` rc 0. Bestanden: `pageableMemoryAccess` 1; Kernel auf
    CPU-beschriebenem Speicher (erste Seite, Stichprobe, letzte Seite); Kernel auf unberührtem Speicher (0 → 1);
    zehn weitere Runden (11); Schreiben auf read-only-Speicher → 700 `CUDA_ERROR_ILLEGAL_ADDRESS` wie Stock, CPU-Wert
    unverändert (2 = Wert vor `mprotect`).
  - Die drei FAILs sind ein Testfehler, kein Treiberbefund: Pythons `mmap.mmap(-1, n)` ist `MAP_SHARED` (shmem);
    `MADV_DONTNEED` behält dort die Daten, also liest die CPU danach 1 statt 0, die GPU macht daraus (2, 2), und der
    read-only-Vergleich erwartete 1 statt des tatsächlichen Vorwerts 2. Folgerichtig für geteilten Speicher, aber die
    Invalidierung ist damit nicht geprüft (eine veraltete GPU-Abbildung gäbe dasselbe Bild). Test auf `MAP_PRIVATE`
    umgestellt, read-only vergleicht mit dem Vorwert (`wip-tools` `afe0bb31`).
  - Kernel-Log 24: ~4700 bediente Fault-Batches; 54× `Xid 31` (62,50–62,77 s, ein Kanal, FaultVAs im Puffer `fresh`)
    zum read-only-Schreiben. Ob Stock für denselben abgebrochenen Fault ebenso viele Xid-Zeilen schreibt, ist nicht
    verglichen ([ANN] offen; Stock-Lauf von `hmm_check` fehlt).

### 2026-12-13

- **[HW] nvdiag 18, 23:53–23:56, gilt NICHT für den heutigen Stand:** geladen war srcversion
  `2E71E326A95E9E40835A283` = der Build `02504067` des Belegs vom 2026-12-12 (Stage 1 um ~6157 s nach dem Boot geladen).
  Der Repo-Build von 23:41 (HEAD `b81865c4`, srcversion `9056297F56ABAC1E5FE484D`) war gebaut, aber nicht geladen.
  Damit ein Wiederholungsbeleg für `02504067`, kein Beleg für `wip-stuff2` nach den GMCAPI-Boot-Fixes; Status in §1
  bleibt „neu zu belegen“. Quelle: `nvrs-diag18.tar.gz`.
  - Bild: X auf DP-0, DP-4 (primär), DP-2, je 1920×1080; DRM-Connectors `card0-DP-1..3` verbunden, EDID 256 B,
    `enabled=disabled` (X gibt über NVKMS aus, erwartet). Antwort „alle Monitore korrekt: **n**“; Anmerkung des Nutzers:
    ein Monitor ist seit dem Hotplug-Test (Fall 19) noch „tot“, Wiederholung nach `nvtall` möglich.
  - GL/Vulkan wie zuvor (OpenGL 4.6.0 / ES 3.2 NVIDIA 615.71.09, 24564 MB; Vulkan 1.4.351, Treiber 615.71.9.0).
    `glxgears` 144,08 / 143,85 FPS mit Vsync, 5510 / 5667 ohne; `vkcube` 10 s (rc 124). Antwort „sauber: **j**“.
  - Gesundheit: Taint 12288 vorher und nachher. Kernel-Log der Sitzung (~6157–26230 s): nur `0x90960101` → `0x80` 46×
    und `0x20800146` → `0x63` 9× (bekannt, Stock-Semantik). Kein Oops, kein Xid.
  - Folge: `nv_env` warnt jetzt, wenn geladene und Repo-srcversion abweichen (`wip-tools` `f9d1b93b`).

- **[OFF] Review-Gate modeset-bridge `03728262`**: Run 49171454721 auf `review/modeset-bridge-cache` grün.

- **[OFF] Gate `wip-stuff2` `1c5c51b6`** (master #1505, gmcapi-boot `81847695`/`64a6fc57`, modeset-bridge bis
  `4ef7ac6d`, Reload-Fix `5c6680da`): Run 49168885749 grün (gemeldet vom Nutzer). Nächster [HW]-Lauf auf diesem Stand.

- **[OFF] Review-Gate modeset-bridge `4ef7ac6d`**: Run 49167983635 auf `review/modeset-bridge-pfn` (`61a40943` = Fix +
  `review/general` + master-Testfix `32b066d1`) grün.
- **Struktureller Bruch (Upstream-Merge #1505, PR-Integrationen):** #1505 betrifft GV100-IRQ/P2P und `GpuTable`
  (`translating_iommu`), keinen auf der 4090 belegten Pfad [ANN]. `nvidia_rs_drm.c` (Stage 2) läuft im Stage-1-Desktop
  nicht. Geändert für belegte Pfade: GMCAPI-Boot (`81847695`: verlorener RPC in den optionalen Setup-Controls stoppt den
  Boot; `64a6fc57`: Parent-Suche für Binary-API-/Display-Objekte) betrifft 615-1, H0, Desktop und alles danach.
  Deshalb sind die [HW]-Belege auf `02504067`/`881639a3`/`1073d3dc` bis zum nächsten Lauf auf dem neuen Kopf
  **neu zu belegen** (ein Lauf von nvdiag 18 genügt für Desktop, Vsync, OpenGL; 12 für CUDA/H2).

- **[HW] nvdiag 19 (615-4 Hotplug), abgebrochener Teil**, 18:15–18:17. Build: Repo `02504067`, geladenes Modul =
  Repo-Modul, srcversion `2E71E326A95E9E40835A283`. Quelle: `nvrs-diag19-teil.tar.gz`. Monitore laut nvidia-settings
  (Screenshot des Nutzers): X-DP-0 und X-DP-4 ASUS VG249, X-DP-2 ASUS VG249Q5A (4 Lanes × 5,4 Gbit/s, 143,98 Hz).
  Unter dem Stock-Treiber noch nicht versucht (Angabe des Nutzers).
  - `card0-DP-1` übersprungen. Am Prompt `card0-DP-2` Kabel gezogen: `status` blieb 20 s lang `connected`
    (Wartezeit abgelaufen); Schnappschuss 18:17:07: sysfs `card0-DP-1..3` alle `connected`, X meldet DP-0, DP-2
    (`+3840+0`) und DP-4 weiter als `connected` mit unverändertem Modus. Das Abziehen kam also weder bei DRM noch in X an.
  - Kernel-Log mit GSP-Route-Trace zwischen Start und Schnappschuss: keine Meldung zu Hotplug, HPD oder DP-IRQ. Der
    Trace hat für GSP-RMs `EVENT_POST_EVENT` (`0x1003`) keine Zeile; ob GSP-RM `NV2080_NOTIFIERS_HOTPLUG` gemeldet
    hat und ob es weitergereicht wurde, zeigt das Log deshalb nicht.
  - Beim Start legte der Kernel-Client (NVKMS) sechs `0x7e`-Events an (86,38 s, alle Status 0). Daneben 3×
    `0x73136a` (`NV0073_CTRL_CMD_DP_SET_MSA_PROPERTIES`) „unknown to the tables“, wie schon in nvdiag 11.
  - Schluss [ANN]: Der Fehler liegt vor dem Modeset. Ein Hotplug-Ereignis erreicht NVKMS nicht, ob von GSP-RM nicht
    gemeldet oder auf unserer Seite verloren. Das erklärt auch DP-2 nach Strom-aus/DPMS: Der VG249Q5A meldet sich ab
    und wieder an, ohne dass NVKMS neu trainiert; die VG249 halten HPD im Ruhezustand. Nächster Schritt: Trace-Zeilen
    für `POST_EVENT` und die Hotplug-Zustellung, dann nvdiag 19/23 erneut.

- **[HW] Befund, Angabe des Nutzers (ohne Logs):** Nach dem versehentlichen Ziehen des Stromkabels erschien der Monitor
  am X-Ausgang DP-2 (rechts, `+3840+0`, eigene Timings 2080×1157 / 346,5 MHz, die anderen zwei 2000×1157 / 332,88 MHz)
  nicht wieder im Bild. Dasselbe früher nach DPMS (Bildschirm aus, Maus bewegt); die anderen zwei Monitore kamen dabei
  wieder. Build `02504067`. nvdiag 19 wurde dabei abgebrochen (Teil-Tarball angefordert). Vermutung [ANN]: Der Monitor
  an DP-2 meldet sich beim Ausschalten per HPD ab, die anderen im Ruhezustand nicht; nach dem Wiederanmelden kommt
  kein neuer Modeset bzw. kein Link-Training. Ob es an der Erkennung (HPD-Ereignis) oder am Modeset liegt, soll
  nvdiag 23 trennen (Zustand in X und sysfs, Neuaktivieren per `xrandr`, mit GSP-Trace).

- **[HW] nvdiag 18 (615-4 A1 auf dem laufenden Desktop)**, 18:09–18:11. Build: Repo `02504067`, geladenes Modul =
  Repo-Modul, srcversion `2E71E326A95E9E40835A283`; Kernel 7.3.1_1; Stack `nvidia_rs` + Bridge + Stock-`nvidia-modeset`
  / `nvidia-drm` 615. Quelle: `nvrs-diag18.tar.gz`.
  - Bild: 3 Monitore (X: DP-0, DP-4 primär, DP-2; 5760×1080), je 1920×1080 bei 143,85 / 143,98 / 143,85 Hz. 1920×1080
    ist auch der erste (bevorzugte) EDID-Modus aller drei DRM-Connectors (`card0-DP-1..3`, EDID 256 B). Die Modi setzt
    die `xorg.conf` (Anmerkung des Nutzers). HDMI-A-1/2 nicht angeschlossen. Die DRM-Connectors zeigen
    `enabled=disabled`, weil der X-Treiber über NVKMS ausgibt, nicht über DRM-KMS (erwartet).
  - GL: `glxinfo -B` als gee: direct rendering, OpenGL 4.6.0 / ES 3.2 NVIDIA 615.71.09, 24564 MB. Vulkan: `vulkaninfo`
    RTX 4090, API 1.4.351, Treiber 615.71.9.0, conformance 1.4.3.3.
  - Vsync: `glxgears` 144,16 / 142,46 FPS mit, 5461 / 5479 FPS ohne. `vkcube` 10 s durchgelaufen (rc 124).
  - Antworten des Nutzers: alle Monitore korrekt **j**, glxgears/vkcube ohne Flackern/Artefakte **j**.
  - Gesundheit: Taint 12288 vorher und nachher, kein D-Prozess. Kernel-Log im Lauf: nur `0x90960101` → `0x80` (1×).
    In der ganzen Sitzung (seit Boot) nur bekannte Antworten: `0x20808546` → `0x56` 8×, `0x2080014b` → `0x57` 3×,
    `0x90960101` → `0x80` 2×, `0x12a` → `0x56` 2×, `0x20801357` → `0x56` 1×. Kein Oops, kein Xid, keine Ablehnung.

- **[OFF] `pr/gmc-vblank-v2` `2f881c70`** (Review-Runde: Import/internes Dup unter NV9010 abgelehnt, Client-Free ohne
  Listenplatz gibt alles Blatt zuerst frei): Review-Gate Run 49136340607 grün. Vorige Stände: `a29038aa` Run
  49133393218, `b8e22fc4` Run 49130229170, GitHubs Merge-Commit für #1481 `aab856fb` Run 49127800144. In `wip-stuff2`
  gemergt `7c2cbe77`.
- **[HW] nvdiag 17** (laufender Desktop): UUID CUDA = Vulkan (MATCH); NVDEC zero-copy scheitert nur am Void-mpv-Build
  (ohne `cuda-hwaccel`/`cuda-interop`). Build: nicht festgehalten. Quelle: `nvrs-diag17.tar.gz`.
- **[HW] nvdiag 15:** `mpv --hwdec=nvdec-copy` dekodiert auf der GPU; zero-copy mit OpenGL und Vulkan „Could not create
  device“. Kernel-Trace durch Ringpuffer-Überlauf verloren. Build: nicht festgehalten. Quelle: `nvrs-diag15`.
- **[HW] nvdiag 14:** `vdpauinfo` findet NVIDIA VDPAU 615.71.09 mit allen Decodern; `mpv --hwdec=vdpau-copy` auf der GPU.
  Build: nicht festgehalten. Quelle: `nvrs-diag14`.
- **[HW] nvdiag 11/12/13, dritter Lauf, Build `881639a3`:** `cuInit` 0, `cuda_basic` 9 Läufe rc 0 (1 mit strace, 5
  nacheinander, 3 parallel), Taint unverändert; mpv-Vulkan: `vkCreateDevice` gelingt, Display-Sync 143,85 Hz; H2 und
  hwmon wie im zweiten Lauf. Ursache des vorherigen `cuInit` 999: fehlendes `/sys/module/nvidia_uvm`
  (`uvm_sysfs_compat=1`, Fix `a4daa9e6`).
- **[HW] nvdiag 11/12/13, zweiter Lauf, Build `1073d3dc`:** H2: `uvm_mm_check.py` 9/9 OK (`UVM_MM_INITIALIZE` 0 statt
  `0x10006`, zweites mm-File `0x40`, auf dem VA-Space-fd `0x17`, nach dem Schließen `0x5d`, 200 Bind/Close-Zyklen),
  Taint 12288 vorher und nachher, kein D-Prozess; `pageableMemAccess` 0 (bis H3). hwmon: erster Lesezugriff leer, danach
  Temperatur/Leistung/Takt/P-State alle 5 s gültig, auch mit `hwmon_poll_ms=5000`; `temp1_max/crit`, `in0` `-ENODATA`.
- **[OFF] Gate `wip-stuff2`** (gemeldet vom Nutzer bzw. Review-Prüfung): `0abcb7e8` grün (mit H2); `6203229b` Run
  49118257731, `2ba67313` Run 49118425389, `1073d3dc` Run 49120458031, `038a1596` Run 49122907636, `43190430` Run
  49124816127, alle grün.

### 2026-12-12

- **Struktureller Bruch:** `wip-stuff2` neu aufgebaut von `master` `6a82d2f0`; alle eigenen Änderungen als `pr/*-v2`
  neu geschnitten. Alle [HW]-Belege bis hier gelten für `wip-stuff` (Abschnitt 1: „neu zu belegen“).

### 2026-12-10 (`wip-stuff`)

- **[HW] Stage-1-Desktop** (`nvsddm`, `xorg.conf` mit Composition Pipeline, `wip-stuff` mit NV9010-Fix): rote Monitore,
  sddm-Greeter auf allen drei Monitoren, Anmeldung, Openbox, Chromium; Xorg ohne `(EE)`, kein Oops, kein RM-Fehler in
  den letzten 800 Kernel-Zeilen.
- **[HW] Vsync** (`nvdisp`, `wip-stuff` mit `29f9f7c5`, ohne Composition Pipeline): glxgears 144,3 / 143,9 FPS (vorher
  3 Frames in 13,8 s); je X-Start drei `vblank cb add` über 0x9010, ~432 Dispatches/s = 3 Heads × 144 Hz; beim Beenden
  wieder abgemeldet.
- **[HW] Stress, Teillauf** (nvdiag 10 auf `42cbc998`): glmark2 26009; `vulkaninfo` (Vulkan 1.4.351), `vkcube` 20 s;
  10 X-Neustarts sauber; max. 58 °C, 157 W; Taint 12288 vorher und nachher.
- **[HW] OpenGL ohne root** (`nvstrace` Lauf 11, `9b12c03e`): `glxinfo -B` als gee OpenGL 4.6.0, direct rendering; 82
  `share`-Zeilen Status 0.
- **[HW] Vulkan/Proton:** MTG Arena ~30 min (Angabe des Nutzers, ohne Logs).

### 2026-12-09 (`wip-stuff`)

- **[HW] 615-H H0** (`run-20261209-155907`, ab `bb3f223d`, `ga10x_replayable_faults=1`): Fault-Puffer bei GSP-RM
  (0x54000 B, Status 0), ein Batch bedient (raw=128, mapped=1, replays=1), `uvm_managed_ok` und alle Parity-Digests =
  Stock 615. Abweichung: Replay per VF-Register statt Host-Push.
- **[HW] 615-1 Compute-Trial** (`run-20261209-135225`, `GSP_RM=615`, Code `af04a89a`, Modul `46791da3…`): GSP-RM
  615.71.09 bootet; nvidia-smi `-L/-q`, `cuda_basic`, Parity-Suite mit allen Digests = Stock 615; HBM D2D 918 GB/s
  (Stock 806–828), FP16 169,7–172,4 TFLOPS (Stock 170–173); Taint 12288 unverändert. `result=fail` nur wegen der
  FB-Sonde (später behoben).
