# `wip-rebase4`: Neuaufbau v4, Stand und Plan

Gilt **nur für den Branch `wip-rebase4`** im Fork `Lolzen/nvdriver` (vorher `wip-rebase3`, als Rückfall unverändert). `wip-rebase3` ersetzte `wip-stuff2` (dort: Geschichte,
v2-Branches und das vollständige Logbuch bis 2026-12-15, `git show origin/wip-stuff2:WIP_STUFF_HANDOFF.md` und
`git show origin/wip-stuff2:WIP_EVIDENCE.md`). Diese Datei ist der Einstieg für jeden Agenten, der hier weiterarbeitet.
Sie geht nie in einen Upstream-PR.

| | |
|---|---|
| Zuletzt aktualisiert | 2026-12-21 abends (instances-v6, #2020-Folge-PR und Event-Kette v5 auf upstream `bbc2e7cb` geschnitten); vorher 2026-12-21 (#1992, #2020, #2071 gemergt); vorher 2026-12-20 (#1992/#2071 SAFETY-Kommentare, #2020 Runde 11); vorher 2026-12-20 (#2021 gemergt, #2071 faults-v5 eröffnet, vblank-v5 grün); vorher 2026-12-20 (`pr/drm-removal` grün, bis Stage 2 zurückgehalten; `nvt29` auf `wip-tools`); vorher 2026-12-19 (v4-PR-Branches aus `wip-rebase4` geschnitten, Schritt 13; Relay-Session läuft); vorher 2026-12-19 (Kartentests auf `76db3b6d` ausgewertet; `nvsuite` und Branch `evidence` statt `WIP_EVIDENCE.md`; r620-Flags in `reload_stage1.sh` erlaubt); vorher 2026-12-19 (Plan `wip-rebase4`), 2026-12-16 (v3) |
| Basis | upstream `master` `cf32ce4b` (2026-12-19) |
| Aufbau | siehe „Aufbau `wip-rebase4`“ unten (Schritte 1–8 ☑) |
| Nächster Schritt | **Nutzer:** Gate auf `check/wip-rebase4` (neuer Kopf), dann `git pull`, `nvbuild`, `nvsuite` (ein Befehl; Ergebnis als JSON/Zip auf `evidence`). **Agent:** nach grünem Gate PR-Reihenfolge „Danach“ (wartet auf Merges #1924/#1992) |

## Stand 2026-12-20 und Plan `wip-rebase4` (neuester Einstieg; gilt vor allem anderen hier)

**`wip-rebase3` ist überholt** (209 master-Commits und alle Review-Fixes vom 18./19. fehlen; ein Nachziehen ergab
26 Konfliktdateien). Ab jetzt wird **`wip-rebase4`** gebaut und getestet; `wip-rebase3` bleibt als Rückfall unverändert.

### HMM-Serie: Regel (Nutzer, 2026-12-22)

Jeder HMM-Schritt (H1, H2, H3, H4 …) wird erst begonnen, wenn sein Vorgänger in master gemergt ist, und dann **neu auf
dem aktuellen master implementiert**, nicht aus `review/uvm-hmm-h4` per Cherry-Pick mitgeschleppt. Die alte Serie
(`review/uvm-hmm-h4` 64cdadf9) und `reports/hmm-rea/` sind nur Referenz für Stock-Belege [OGKM 615] und
Hardware-Erfahrung. Stand: H1 als `review/uvm-hmm-h1` (e8a6a2d6, Neuaufbau auf master b2e8705d); H2 erst nach dessen
Merge.

### Zurückgestellt bis zum Merge von #1206 (Nutzer, 2026-12-22)

Beide Punkte bauen auf #1206 (rm-share, Will Sparks) auf: erst nach dessen Merge angehen.

1. **#2227 `pr/rm-share-v4`** (bbd44af7, Draft; Neuaufbau von #1206 auf master b2e8705d). Runde 1 (Review
   6453305593) hat Sicherheitsbefunde: `share_object` liest die `accessMask` (+12) nicht, Share-Ziele und ALL-Share
   speichern keine Maske. Stock (OGKM 580.178.04): jede Policy trägt eine Maske, ein neuer Share vereinigt, Revoke
   zieht ab, leere Policy fällt weg (`rs_access_map.c` `rsShareListInsert`/`Remove`); ohne COMPOSE wird die Liste
   vorher geleert (`rs_client.c` `clientShareResource_IMPL`); fremde Rechte = Vereinigung passender Allow-Masken minus
   fehlgeschlagener Require-Masken (`_rsAccessGetSharedRights`), Liste: eigene geänderte, sonst Vorfahr, sonst
   Server-Default. Wenn #1206 das nicht selbst löst, als Folge-PR nach dessen Merge.
2. **Debugger-Recht auf master** (kein PR, keine Branch). `Server::debugger_target` (`server.rs`) prüft
   `may_dup_from`; das lässt Eigentümer, Admin, gleiche PID, ALL-Share und PID-Share (ohne Maske) durch. Stock
   verlangt `RS_ACCESS_DEBUG` (Bit 2; `kernel_sm_debugger_session.c:274-301`, CPU-RM-Zweig): Eigentümer ja
   (`ALLOW_OWNER`), Admin nein (kein `ALLOW_PRIVILEGED`, `rs_access_rights.c`), gleiche PID nein (Default-PID-Policy
   nur `DUP_OBJECT`, `sharing.c` `serverInitGlobalSharePolicies`), sonst nur über eine Share-Policy mit Bit 2
   (`NV_ESC_RM_SHARE` oder 0xd04). **Offen:** wie libcuda/`libcudadebugger` `DEBUG` teilt (Typ, Weg, Maske); ohne das
   bricht ein stock-genauer Fix cuda-gdb/compute-sanitizer. Beleg [T] per nvdiag: Mini-CUDA-Programm unter `cuda-gdb`
   mit `nv_ioctl_capture.so` auf dem Stock-Treiber (der Nutzer hat derzeit kein CUDA-Toolkit). Danach Fix: Rechte als
   Maske prüfen (Dup Bit 0, Debugger Bit 2), Admin und gleiche PID kein Freibrief für `DEBUG`, Tests.

### Zurückgestellt bis der Plan bis auf Kleinigkeiten gemergt ist (Nutzer, 2026-12-22)

**`GR_GET_CTX_BUFFER_SIZE` (0x20801218): Recherche und Entscheidung zurückgestellt.** Grund des Nutzers: großes
Unterfangen, zwei Baustellen sind bereits offen. Stand der Recherche, damit beim Wiederaufnehmen nichts neu entsteht:

- Befund [O] (nvdiag 37, `nvrs-capdecode.py`): Stock 615 meldet pro CUDA-Kanal 44.146.688 B, nvidia_rs 39.890.944 B
  (−0x40F000), bei allen 8 Aufrufen gleich. Die Eingangswerte sind identisch: `FIFO_GET_ENGINE_CONTEXT_PROPERTIES`
  (0x801707) liefert unter beiden Treibern dieselbe Größe und Ausrichtung für alle 26 Puffer-Typen (nvdiag 39).
- nvidia_rs (`kernel/gsp_route.rs`, `0x2080_1218` → `objs::channel_info`): MAIN/PM/PATCH auf 4 KiB gerundet plus
  globale IDs 3, 4, 5, 6, 9, 10, 11, einfach summiert.
- Stock (OGKM 615): `subdeviceCtrlCmdKGrGetCtxBufferSize_IMPL` (`kernel_graphics.c`) sortiert die Puffer aus
  `kgrctxGetCtxBuffers` (MAIN, PATCH, PM nur falls angelegt, jeder angelegte globale Puffer) nach Ausrichtung und
  zählt die Ausrichtung bei jedem Wechsel einmal dazu. Pro Puffer zählt er `align_up(ActualSize, Ausrichtung)`, die
  Ausrichtung ist `align_up(memdesc Alignment, Seitengröße)` (`kgrctxFillCtxBufferInfo`).
  - Globale Puffer: Ohne MIG gibt es keinen GR-Pufferpool (`kgraphicsInitCtxBufPool` nur aus
    `kernel_mig_manager.c:7396`). Die Seitengröße ist dann die Vorgabe aus `memmgrSetMemDescPageSize_GM107`: 2 MiB
    bei Größe ≥ 2 MiB und 2 MiB-ausgerichteter physischer Adresse, sonst 64 KiB bei Größe ≥ 64 KiB (oder
    komprimierbarer Art) und 64 KiB-Ausrichtung, sonst 4 KiB. **Sie hängt also von der Platzierung durch PMA ab.**
  - MAIN/PATCH kommen aus dem TSG-Pufferpool (`kernel_channel_group_api.c:258`, Bare-Metal, nicht-interne Clients):
    Seitenvergabe über `ctxBufPoolGetSizeAndPageSize` → `memmgrAllocDetermineAlignment`, **nicht zu Ende verfolgt**.
- Modellsuche: Mit 4 KiB für alle Puffer passt keine Auswahl. Genau eine Klasse trifft 44.146.688: MAIN mit 2 MiB,
  PATCH mit 64 KiB, PM angelegt mit 4 KiB, globale Puffer mit 64 KiB, zwei Priv-Access-Maps, FECS-Event und
  GFXP-Kontrollblock. Das passt zur Zahl, ist aber nicht hergeleitet.
- Offen: Seitenvergabe des TSG-Pools; legt Stock für CUDA einen PM-Puffer an; welche globalen Puffer gezählt werden
  (FECS-Event, GFXP-Kontrollblock, dritte Priv-Access-Map).
- Kern der Entscheidung: Weil die Seitengröße von der physischen Platzierung abhängt, ist Gleichheit im **Wert** nicht
  erreichbar, nur in der **Regel**. Optionen: Regel-Parität umsetzen (mehrere Stunden REA plus Umbau) oder als
  bekannte Abweichung SD-33 in `docs/STOCK_DIVERGENCES.md` dokumentieren. Kein bekannter Einfluss auf die Leistung.

**Weitere Parity-Punkte, zurückgestellt (Nutzer, 2026-12-22).** Gemessen unter nvdriver auf `wip4-testing` eae78e70
(Stage 1 lief; nvdiag 39 und Attribut-Einzeiler, RTX 4090, Profil 615.71.09), gegen Stock 615.71.09 [O]:

- **Attribut 113** (`CU_DEVICE_ATTRIBUTE_READ_ONLY_HOST_REGISTER_SUPPORTED`): Stock 0, nvdriver 1. Nicht die
  params-Tabelle (seit #2312 gleich bis auf `ModifyDeviceFiles`, `RmProfilingAdminOnly`, `EnableResizableBar`).
  Kandidaten: (1) die zwei Unlock-Werte `RmProfilingAdminOnly 0` / `EnableResizableBar 1` (Modulparameter
  `unpriv_profiling=1`, `enable_resizable_bar=1`); Gegenlauf: Stage 1 ohne beide, dann Einzeiler. (2) eine RM- oder
  Kernel-Antwort, etwa der `0x71`-Pfad für angeheftete Benutzerseiten (schreibgeschützte Seiten). Quelle unbekannt.
- **Fehlende 615-Fähigkeiten:** `profiler-device`, `profiler-context`, `trace-device`, `wpps-access` (Stock
  `/proc/driver/nvidia-caps/sys-minors` 4324–4327, Knoten unter `/proc/driver/nvidia/capabilities/`). nvidia_rs hat
  nur `fabric-imex-mgmt` 4323 und `mig/config`, `mig/monitor`. Für Profiling-Werkzeuge (Nsight).
- **`/dev/nvidia-uvm-tools` fehlt** (Stock 508:1; CUDA macht unter Stock 4× `stat`). Für Profiling-Werkzeuge.
- **`/proc/devices`:** nvidia_rs `nvidia-gpu`/`nvidia-ctl` statt `nvidia`/`nvidiactl`; es fehlen `nvidia-nvlink`,
  `nvidia-nvswitch`, `nvidia-caps-imex-channels`; UVM ist Misc (10:268, `/dev/nvidia-uvm` ist ein Symlink) statt
  eigener Major `nvidia-uvm`. Betrifft Werkzeuge, die die Major-Nummer per Name lesen (`nvidia-modprobe`,
  Container-Runtimes).
- **CUDA-Start liest öfter:** `mig/config` und `mig/monitor` (je 2 statt 1 `access`, 6 statt 2 `open`),
  `/sys/module/nvidia/initstate` (5 statt 3), `nvidia_uvm/initstate` (4 statt 2). Deutet auf einen wiederholten
  Teil der Initialisierung; Grund unbekannt.
- Unverändert offen (Features): Attribut 17 (RC-Watchdog) 0 statt 1, Attribut 88 (HMM) 0 statt 1.

### Commit-Trailer (Nutzer, 2026-12-23)

Neue Commits ohne `Co-Authored-By: Claude …` und ohne `Claude-Session: …`, nur mit `Signed-off-by: Lolzen` (Anlass:
Review-Kommentar auf #2313). Bestehende PRs behalten ihre Commits; nur #2313 wurde umgeschrieben.

### Beschlossen, wartet auf Merges (Nutzer, 2026-12-23)

- **Aktionstabelle wachsend** (nach dem Merge von #2228 und #2319): `NONSTALL_ACTIONS` (`gsp_route.rs`, fest 128,
  geteilt über alle GPUs und Clients) wird ein `KernelVec`, das beim Scharfschalten wächst. Stock hält die Aktionen
  pro Objekt (`Subdevice::notifyActions[202]`, Display-API `pNotifyActions` je Subdevice beim Anlegen,
  `disp_objs.c` [OGKM 615]) und lehnt das Scharfschalten nie mangels Platz ab. Dazu: der Host-Non-Stall-Pfad von
  `0x2080_0301` speichert bei voller Tabelle still nichts und meldet 0 (vorher schon so) -> dieselbe Prüfung.
- **Serie `/dev/nvidia-uvm-tools`** (T1-T3, Plan in `reports/uvm-tools-rea/README.md` auf `review/uvm-tools-t1`):
  PRs vorerst nicht nötig, falls die Serie sehr groß wird; erst Branches.
- **Spätere Serie: Managed-Memory-Pfad auf AD10x** (Nutzer 2026-12-23, nach HMM und uvm-tools). Ziel:
  `cudaMallocManaged` wie bei Stock, mit Fehlerbehandlung, Migration und Überbelegung des VRAM (Auslagern).
  Das ist der Hebel für KI-Modelle größer als der VRAM (z. B. llama.cpp `GGML_CUDA_ENABLE_UNIFIED_MEMORY=1`), nicht
  HMM. Stand: Managed-Bereiche werden fest und vollständig abgebildet (`uvm_managed`), der R620-Servicer bedient im
  Modus 3 nur HMM-Adressen (H3b). Bausteine im Master: das Modell `nv_rs_core::uvm::managed` (S1-S6,
  CE-Migration), `r620_service` Modus 3 (`service_fault`/`service_fault_block`), `uvm_kchan`. Der „pending S4-S7
  managed/KChan kernel stack" anderer Autoren (#1556) ist öffentlich nicht auffindbar; vor dem Start prüfen, ob
  jemand daran arbeitet. Vorarbeiten: HMM H4 (Gerätespeicher-Seiten und CE-Kopie über `uvm_kchan`) teilt sich die
  Kopier- und Migrationsmechanik.

### PR-Stand upstream (nvdriver/nvdriver)

| PR | Branch (Fork) | Stand |
|---|---|---|
| #1978 (2a RPC-Profil), #1975 (Test-Fix), #1919, #1920, #1921, #1923 | – | gemergt |
| #1570 gmc-hwmon | `pr/gmc-hwmon-v2` 0a426ce2 | gemergt 2026-12-20 (upstream `bc682389`) | CodeRabbit approved; Sample 128 B (RUSD-Zeiten u32 ms), Pin-Telemetrie von upstream |
| #1924 rmapi-free-no-alloc | `pr/rmapi-free-no-alloc-v3` fc53c4d6 (master gemergt; Tiefentest an #2083 angepasst) | **gemergt 2026-12-20** (upstream `5a7d3f91`, squash); approved auf fc53c4d6; danach `pr/rmapi-internal-children-v4` (ersetzt #1927) und vblank-v5 statt #1481. Runde 1 nach dem Merge (2026-12-20) behoben: `LimitedVec` mit echter Kapazität, GSP-RM-Vorab-Auswahl als servereigene, mit `order` reservierte Liste (`free_roots`, `reserve_free_lists`), vollständige Liste überspringt beide Sweeps; zwei mitgeführte Minors schon früher beantwortet. #1927 (`pr/rmapi-internal-children-v3`): Reservierung steckt inzwischen in #1924, eigen bleiben nur `keeps_internal_child` (Legacy-Shares bleiben nach gescheitertem Kanal) + 3 Tests, erhalten in `pr/rmapi-internal-children-v4` 484d5709. Vorher: approved; Review-Bot-Fund "alles oder nichts" (2026-12-20) per Antwort: Absicht seit 3a2bee79, Kernel-Tabelle unbegrenzt |
| (ungeöffnet) internal-children | `review/rmapi-internal-children-v5` 845add7e (484d5709 auf master `800aeb6f` gepickt; Fehlerpfad behält master-Statusabbildung Tiefe → INVALID_OBJECT_PARENT) | ersetzt #1927; v4 trägt die alten #1924-Commits |
| #1481 gmc-vblank | `pr/gmc-vblank-v2` a422746c (master gemergt) | Runde 1 nach dem Merge (Review 6431652157): die drei alten ga10x_events-Threads + neuer Slab-Scan-Fund in `reserve_internal_children` (alte Fassung mit `reserve_extra`; aktuelle #1924-Fassung ist O(8)); alles in v4/v5 bzw. #1924 behoben, **Nutzer 2026-12-20: pausiert lassen**, wird nach #1924 durch v5 ersetzt. Vorher: CodeRabbit approved (2026-12-20); Bot-Fund Free aus `pProc` per Antwort (Stock-`pProc` plant nur einen Timer) |
| #1925 stage1-extra-args | `pr/stage1-extra-args-v3` 6d4100b0 | gemergt 2026-12-20 (upstream `4a9e9ab5`); Folge `1c3309c7` als `pr/stage1-uvm-extra-args` (#2105) gemergt 2026-12-20 (upstream `1282346b`) |
| #1992 2b gsp-event-decode | `pr/gsp-event-decode` 449dafca (master gemergt, Runde 1 behoben; §1.5-SAFETY-Kommentare auf Maintainer-Wunsch, Gate 50666235379 grün, ff, continue) | **gemergt 2026-12-21** (upstream `7649b91c`, squash); approved 2026-12-20; Maintainer hielt den Merge für die SAFETY-Kommentare an (erledigt); Folgeliste `wip/followup-1992.md` (Scrubber-Regression 580-Fast-Path u. a.) |
| Guest-Fix | `pr/test-guest-acpi-power-stub` b1409664 | **nicht eingereicht:** #2017 (Tomcatt) behebt dasselbe; Stub nur in `check/*` und `wip-rebase4`, bis #2017 in master ist |
| #2020 modeset-bridge-615 | **gemergt 2026-12-21** (upstream `82d71d49`, squash; offener Major VBLANK/FLIP-User-Kopie → `wip/followup-2020.md`). `pr/modeset-bridge-615-v4` 6e1cac65 → Runde 12 `8b11b184` (PRIME-Fence bleibt im Disown-Hand-off pending, EDID-Override ohne KMS-Referenz; Gate 50691530084 grün, ff, continue); Runde 11 `c5fefa36` + `15267ad5` (Unload übergibt Sysmem-Backings an das Core-Modul, Removal wartet auf laufende SEMSURF-Cancels, PRIME-Poll liest disownte Host-Kopie, neue Fixture, Offline-Harness-Mock; Gate 50689673442 grün, ff, continue). Vorher (master gemergt; Runde 9: SEMSURF-Waiter vor `close_device`, Zwei-Besitzer-DMA, Async-Flip ohne KMS, 4 VM-Fixtures; Gate 50664674574 grün, ff, continue) | Runde 8 (Review 6431654196): Nutzer 2026-12-20 „In #2020 übernehmen“: native DRM-Removal (`pr/drm-removal` a5e00890/c52b96e9 → 2cada15f/f7760e16, stock `nv_drm_remove` gibt das KMS-Gerät sofort frei) gegen den Major „offenes DRM-File blockiert Removal“; Checker prüft Release des stock `nvidia-modeset.ko` (4590dd84); Architektur-Funde → `wip/followup-2020.md` 1/6. `pr/drm-removal` damit überholt. Vorher: CodeRabbit approved 2026-12-19 (5 Runden: Removal gibt dateigehaltene KMS-Geräte frei, Markierung auch für Geräte, die während der Removal entstehen); in `wip-rebase4` gemergt. Native DRM-Removal (68ff943e-Serie) als eigener Branch `pr/drm-removal` `c52b96e9` (auf v4, Gates grün inkl. `check/drm-removal`), **zurückgehalten bis Stage 2** (Nutzer 2026-12-20): ändert nur den nativen Stack (`nvidia_rs_modeset` + `nvidia_rs_drm`), Stage 1 nutzt stock `nvidia-drm` über die Bridge; nicht in `wip-rebase4` gemergt. Evidenz dann mit `nvt29` (Fall 29 auf `wip-tools` `ceba7865`: nativer Stack auf laufendem `nvidia_rs`, Client hält Karte + DMA-BUF-mmap, Unbind). Offen dabei: `nv_rs_gem_zap_mappings` trifft nur `dev->anon_inode`, ein DMA-BUF-mmap (BAR1) könnte die Removal überleben (betrifft auch #1525-Widerruf; ungeprüft gegen Kernelquelle, `nvt29` zeigt es als `dmabuf_map after`). Bis dahin "Not yet as stock" in `docs/PARITY_AND_UNLOCKS.md`. **Stand 2026-12-20 nachmittags:** auf master gemergt (`bacb5a2d`), Runden 6-8 (Bridge-Release aus `MODULE_VERSION`, 580-Installer prüft Bridge-Form, GRUB-Fixture), CodeRabbit **approved** auf `bceac5de`, bereit zum Merge; Folgeliste `wip/followup-2020.md` |
| #2021 uvm-kchan | `pr/uvm-kchan-v4` 4abbdcf9 | **gemergt** 2026-12-20 (Squash `14985dfd`) |
| #2071 uvm-r620-faults | `pr/uvm-r620-faults-v5` a08680e4 (master gemergt, Profil-Konflikte als Vereinigung; §1.5-SAFETY-Kommentare für `uvm_r620.rs` und `fault_poll_r620` auf Maintainer-Wunsch, Gate 50667049732 grün, ff, continue) | **gemergt 2026-12-21** (upstream `5c791236`, squash); approved 2026-12-20; Nutzer bestätigt erneut „2071 approved“; CodeRabbit approved 6431821477 (18:35Z), Relay hat #2071 aus der Schleife genommen; Architektur-Fund → `wip/followup-2071.md` 6; danach `pr/uvm-r620-instances-v5` (#2105 schon gemergt, `1282346b`; instances-v5 kollidiert mit master in den 3 Profil-Facts und `ga10x_objects.rs`). Eröffnet 2026-12-20 (Stage 1), an Relay übergeben; Runden 1-4 behoben (Coherence-Pin, Abandon, Poll-Worker mit zwei Gründen + Legacy-Drain, fatale Prefetches/alle unbekannten Instanzen vor dem Flush, ein Cancel pro Instanzblock, REGISTER gibt Seiten nur bei echter Ablehnung frei), wartet auf Runde 5; Folgeliste `wip/followup-2071.md`; auf master nach #2021 neu gepickt (Konflikte `ga10x.rs`/`ga10x_kchan.rs` wie in `wip-rebase4` gelöst), Gates grün 50579441052/50579442487. Danach `pr/uvm-r620-instances-v5` 5bf882b9 (Gates grün 50579443924/50579445374) |
| (ungeöffnet) gmc-vblank | `pr/gmc-vblank-v5` 23c003a7; `review/gmc-vblank-v5` 8696b9e1 (master `800aeb6f` gemergt, `server.rs`: childless-parent + Tiefenlimit #2083 beide) | ersetzt #1481 (Nutzer 2026-12-20: #1481 hat Merge-Konflikte). v4-Vblank-Commits direkt auf master (ohne #1924/internal-children), Gates grün 50563236761/50563238329; Commit-Text nennt noch #1924 als Basis. Nutzer: vorerst nicht einreichen, #1481/#1927 im Relay pausiert |

**[HW] Nutzer 2026-12-19:** nvdriver (`wip-rebase3`-Stand mit Hotplug-Fix) über Nacht ohne sichtbare oder spürbare
Fehler; Hotplug-/DPMS-Fix damit im Alltag bestätigt (Eintrag in der eingefrorenen Legacy-Evidenz auf `evidence`).

### Aufbau `wip-rebase4` (Reihenfolge)

1. ☑ Basis upstream master (`cf32ce4b`, 2026-12-19).
2. ☑ Merge der PR-Köpfe oben (alle ohne Konflikt).
3. ☑ Nr. 7 internal-children: Netto-Diff `6fa5e696..51c5bb65` per `git apply -3`; Fehlerpfad mit `release_empty` (#1924).
4. ☑ Event-Kette per Cherry-Pick (nur eigene Commits, mit Sign-off): 2c a257accc, 2d 2e06117d d694ab7c 8a74a3e6,
   2h 3402611e 39446382 8cd91540, first-profile 2fc24e7f, disp-event-actions 6a0b4130 (Konflikt: Post-Pfad entfällt,
   `record_notify_action(..., true)` in `pre()`), vblank 75016286.
5. ☑ Profile neu erzeugt (`b604b02f`); die 36 Reviews des ersten Profils neu gebunden (`driver profiles: re-bind …`):
   für jeden Punkt ergibt die Evidenz ohne Layouts genau den alten Digest, nur die Layouts aus #1978 kamen hinzu;
   31 mit gleichem bzw. ohne Layout, 5 mit Layoutänderung (GFM_STATE_CHANGE, TRAFFIC_QUIESCE, GRID_DISPLAYLESS: neu
   ab 615 und nicht gelesen; TRIGGER_BUGCHECK `bugCode` +0 = Decoder; RC_TRIGGERED 615-Felder +44…+56 = Decoder),
   deren Begründung ergänzt. `open_items` 0 in allen Profilen. Gehört beim PR-Schnitt in first-profile.
6. ☑ UVM-Kette (808c7b09 … c802afc4) als `d6d8783c`…`fe56c52a` mit Sign-off. Konflikte: `ga10x.rs` (Teardown neben
   masters hwmon-I2C-Resets, `uvm_kchan::bring_up`/`uvm_r620::link` vor masters Takt-/TGP-Sync statt des alten
   `apply_boot_clock_offsets_locked`), Profildaten (RUSD-Telemetrie aus master + `uvm_faults`, neu erzeugt, `--check`
   sauber). TSG: masters Ansatz (#1911, GSP-RM wählt alle IDs, `ENCODE_INTERNAL_TSG_ID = false`) übernommen, unser
   #1848 (`pr/ga10x-tsg-ids-v3`) entfällt damit; nvdriver-Code nutzt keine der entfernten Funktionen mehr.
   Auffällig in master [OGKM]: `tsg_alloc` löscht `internalFlags` nur bei 32 B (R620); 615 hat 28 B mit
   `internalFlags` bei +24 (`kernel_channel_group_api.c:125-126` löscht immer) → Kandidat master-Fix.
7. ☑ modeset-bridge-615 (a638bc32 … e9920064) als `90fb7a38`…`9d542e18` mit Sign-off; Konflikte nur in den
   `-u`-Listen (Makefile, `build_guest_test.sh`): die Zusätze der Commits in masters Liste eingefügt.
8. ☑ `wip-tools` (`74bbe4c1`) gemergt, Hotplug-Trace `4a64dc93` als `d32b3d42`, `WIP_HANDOFF.md`, `WIP_EVIDENCE.md`
   (Bruch v4 eingetragen, alle Meilensteine neu zu belegen) und `wip/` (PR-RELAY, followup-1992, pr-texts-group1)
   aus `wip-rebase3`.
9. ☑ #1206 rm-share (`f16774f8`, fremder PR von Will Sparks, upstream offen) als `2073e6ca` nachgezogen: ohne ihn
   blieb sddm auf `wip-rebase4` schwarz mit sichtbarem Cursor (Nutzer, 2026-12-19), derselbe Vorfall wie auf
   `wip-rebase3` am 2026-12-17 (Greeter scheitert an `X_GLXMakeCurrent`/`BadAlloc`, weil `NV_ESC_RM_SHARE` fehlt).
   Konflikt nur `server.rs`: `reserve_internal_children` (Schritt 3) behalten, alle `Resource`-Literale auf
   `Resource::new` (Feld `shared_pid` → `share_targets`).
10. ◐ Gate auf `check/wip-rebase4`: erster Lauf rot nur im QEMU-EDU-Gast (`ld: cannot find vm_rust_backing`: beim
   Pick von modeset-bridge-615 stand `nv_rs_modeset_retire_gpu` ohne `-u` in `build_guest_test.sh`), behoben
   `5cb6a4ec`, Lauf 50492412328 grün (`7749186a`, ohne rm-share); mit rm-share Lauf 50494865907 (`c77a2743`,
   Ergebnis meldet der Nutzer), dann Kartentest durch den Nutzer (Gate grün abwarten): zuerst sddm/X (`nvd18`),
   dann `nvr12` (CUDA), `nvr13` (hwmon RUSD), `nvd23` (Hotplug DP-2), `nvr28` (UVM-Kernel-Kanal + r620,
   Cancel-VA). `review/general` ist **nicht** gemergt: der volle Prüflauf geht über `check/wip-rebase4`
   (= `wip-rebase4` + `review/general`).
11. ☑ Kartentests auf `76db3b6d` (srcversion `32A7920EDEB3EE425B83095`, Nutzer 2026-12-19, nvdiag-Archive):
   sddm/Desktop wieder da (rm-share wirkt); diag12 CUDA 9/9 Status 0, `uvm_mm_check` FAIL 6 = erwartet
   (`UVM_MM_INITIALIZE` → `WARN_NOTHING_TO_DO`: HMM H1–H4 sind weder in v3 noch in v4, master ohne VA-Space-mm);
   diag13 hwmon Werte plausibel (erste Lesung direkt nach dem Laden ohne Daten, ab +5 s da; `temp1_max/crit`,
   `in0` ohne Wert wie bisher); diag18 Monitore/GL/Vulkan/Vsync 144 FPS korrekt (Nutzer j/j); diag23 Hotplug DP-2
   Strom aus/an und DPMS: Bild jeweils zurück (Nutzer j). **diag28 lief nicht:** `reload_stage1.sh` (Allowlist aus
   #1925) lehnte `uvm_kchan=1 uvm_r620_faults=2` ab; das Archiv enthielt die Dateien vom 2026-12-18 (nvdiag packte
   bei übersprungenem Fall das alte Verzeichnis, behoben in `wip-tools`). Allowlist erweitert (`1c3309c7`, Werte je
   Schalter: Booleans, `uvm_r620_faults` nur 0/2). Gehört beim PR-Schnitt zur UVM-Kette.
12. ☑ `nvsuite` (`wip/nvsuite.py`, `wip/nvsuite_check.py`, Helfer in `wip/nvlib.sh`): Tests mit Bedarf (Umgebung
   any/x/xown/greeter/nox, Modul-Flags, Werkzeuge); Planer lädt je Flag-Satz einmal neu, stellt sddm/eigenen Xorg
   her, bricht bei D-Zustand/Oops-Taint ab, rechnet jedes Urteil selbst aus; Ausgabe Zip + JSON, Commit und Push
   auf `evidence`. Neu dabei: Greeter-Bild nicht schwarz (xwd), DPMS und xrandr-Wiedereinschalten mit Vsync-Probe.
   Erster Lauf 2026-12-19 15:21 (b8572a82, Modul 76db3b6d): 20 PASS, 1 FAIL = Prüferfehler (kchan erwartete
   rpc-Debugzeilen; Kanal lief, 28 Faults abgebrochen), nach Review PASS:
   `evidence/ad10x/nvrs-suite-2026-12-19_1521-615.71.09-32A7920E-b8572a82-dirty.json`. Danach behoben (`ac8ae294`):
   kchan-Urteil, Greeter-Bild ohne xwd (Xlib), Build-ID statt srcversion im Namen, Kernel-Log nur des Laufs,
   Seriennummern maskiert, Push nur mit `--publish`.

13. ☑ **v4-PR-Branches** (2026-12-19): alle noch nicht eingereichten Stücke aus `wip-rebase4` linear geschnitten,
   Nachbesserungen in die betroffenen Commits gefaltet; keiner der v3-Branches hatte etwas, das `wip-rebase4` fehlte.
   Gegenprobe: master + offene PR-Köpfe + v4-Branches + `1c3309c7` + rm-share + Hotplug-Trace ergibt außerhalb von
   `WIP_HANDOFF.md`/`wip/` exakt den Baum von `wip-rebase4`; danach v4-Spitzen per `merge -s ours` als Vorfahren
   eingetragen (`647933e2`).

   | v4-Branch | Basis | Inhalt / gefaltet |
   |---|---|---|
   | `pr/rmapi-internal-children-v4` | #1924 `91b88008` | `cd68ca28` (ersetzt #1927, das noch auf altem #1924 steht) |
   | `pr/gmc-vblank-v4` | internal-children-v4 | `3cc5e4a0` |
   | `pr/gsp-rc-notifier-v4` | #1992 `dd849ca8` | 2c |
   | `pr/gsp-rc-clients-v4` | rc-notifier-v4 | 2d (3 Commits) |
   | `pr/gsp-post-event-target-v4` | rc-clients-v4 | 2h (3 Commits) |
   | `pr/gsp-rpc-first-profile-v4` | post-event-target-v4 | ein Commit: Review + Neubindung (`0e424d97`) + Profile neu erzeugt (`b604b02f`) |
   | `pr/disp-event-actions-v4` | first-profile-v4 | `5eaa33d7` |
   | `pr/uvm-kchan-v4` | master | `d6d8783c` + rustfmt + clippy + Doorbell VF+0x30000 (`d1b0d400`, im Text erklärt) |
   | `pr/uvm-r620-faults-v4` | kchan-v4 | `8f96727d`, `d48f3119` (Profil: nur `uvm_faults`, ohne #1570-Telemetrie; Bericht 620 neu erzeugt = gleich) |
   | `pr/uvm-r620-instances-v4` | faults-v4 | `4bf6d9e8`, `fe56c52a` |
   | `pr/modeset-bridge-615-v4` | master | 7 Commits, `5cb6a4ec` (Gast `-u`) in „a removal waits for its opens“ gefaltet |

   Nicht in v4: `1c3309c7` (Allowlist `uvm_kchan`/`uvm_r620_faults`) braucht #1925 → nach dessen Merge oben auf
   uvm-r620-faults-v4; #1925 steht auf altem master, daher die UVM-Kette nicht darauf. rm-share bleibt #1206 (fremd).
   Gates (pr/ und check/ = Spitze + upstream master + `review/general`) für die vier Stapelspitzen angestoßen:
   50500317209/50500318862 (vblank), 50500320570/50500322579 (event), 50500324505/50500326386 (uvm),
   50500328285/50500330162 (modeset). Zwischenstufen der Stapel ungeprüft einzeln.
14. ◐ **#1481-Befunde in `pr/gmc-vblank-v4`** (`d748ffb6`, Relay-Runde 1: drei offene Threads 4905853864/-872/-877
   auf `ga10x_events.rs`): Batch trägt seinen Flankenstand (615: Callbacks im ISR-Durchlauf, der den Zähler hob,
   kern_disp.c:1755-1803); Flankeneintrag gehört der GPU, solange sie eine Registrierung hat (nicht mehr bei `stop`
   freigegeben); kein VBLANK-Enable ohne Display-Vektor. `PendingModeset` 48 B (C-Spiegel in rmapi_node.c).
   Gates 50501025654/50501027636, in `wip-rebase4` gemergt. Antworttexte an #1481 erst, wenn der Nutzer #1481 durch
   v4 ersetzt oder die Fixes dorthin sollen. Gates grün (alle check/ mit Stub-Fix nachgezogen: 50502255435,
   50502257441, 50502259228, 50502260991; `check/wip-rebase4` 50501102739).
15. ☑ #2020 (`pr/modeset-bridge-615-v4`) und #2021 (`pr/uvm-kchan-v4`) vom Nutzer eröffnet, an die Relay-Session
   übergeben. Rest wartet auf #1924 (internal-children-v4, vblank-v4) und #1992 (Event-Kette); #1925-Bot-Einwand
   (`modeset=1`) unbegründet, `restore_module` unverändert (`reload_stage1.sh:330-331`).

16. ☑ **Neuschnitt nach den Merges 2026-12-21** (alle auf upstream/master `bbc2e7cb`):
   - `pr/uvm-r620-instances-v6` `5838849a` (ersetzt das nie eröffnete instances-v5; Konflikt `ga10x_objects.rs`:
     master-`alloc_pending` behalten, unsere `in_subctx`/`subctx` dazu; Profile `--check` aktuell), Gate 50723946871
     grün. Bereit zum Eröffnen.
   - `pr/modeset-user-copy-before-kms-ref` `2883e781` (Folge-PR zum Major aus #2020s approving Review: NOTIFY_VBLANK-
     Antwort und FLIP-Kopfzeile vor der KMS-Referenz; Offline-Test), Gate 50724076524 grün. Bereit zum Eröffnen.
   - Event-Kette v5 (`review/…-v5`, Gates 50724755229/-57936/-60331/-62377/-64335 alle grün, `pr/…-v5` angelegt; Stapel, PRs nacheinander): `gsp-rc-notifier-v5` `58696bf5`, `gsp-rc-clients-v5`
     `dfbdb598`, `gsp-post-event-target-v5` `ad03d2af`, `gsp-rpc-first-profile-v5` `eb086eac`,
     `disp-event-actions-v5` `6e79f12c`. Konflikte mit master #2045 (`dc360358`, `PostedEvent.ev_data`/
     `ev_data_words` statt Plug-Masken): `deliver_gsp_post` nutzt die #2045-Felder; #2045s Test
     `posted_event_data_reaches_the_kernel_callback` auf Stock-Zustellung umgestellt (Listenpost an Subdevice mit
     REPEAT, ohne `bNotifyList` kein eventData); der alte „nie NULL“-Commit 87844e35 ist auf den Rest geschrumpft
     (`ad03d2af`): Listenpost mindestens ein Wort (eventData ist Flexible Array, `g_rpc-structures.h:1495-1506`),
     `osNotifyEvent` weiter NULL (`os.c:1587`), Callback-Puffer 16 B (`FrameLockEvent`).
   - Zusammenführbarkeit geprüft (`git merge-tree`, 2026-12-21): instances-v6, user-copy, Event-Kette, gmc-vblank-v5 und
     internal-children-v5 sind untereinander und mit master konfliktfrei.
   - Offen: Folge-PR zu #1992 (`wip/followup-1992.md` 9/10, 3, 5-8).

### Danach (PR-Reihenfolge)

- Nach Merge #1924: `pr/rmapi-internal-children-v4` (ersetzt Draft #1927), dann `pr/gmc-vblank-v4`.
- Nach Merge #1992: Folge-PR zu #1992, dann die v4-Kette rc-notifier → rc-clients → post-event-target → first-profile → disp-event-actions.
- UVM-Kette (`pr/uvm-*-v4`) nach #1556 und mit TSG 0, plus `1c3309c7` nach #1925; modeset-bridge-615 als `pr/modeset-bridge-615-v4`; rm-share nach #1206 (in `wip-rebase4` seit Schritt 9, Pflicht für sddm); modeset-bridge-615 bei Gelegenheit.
- v2 schließbar: #1408, #1239; #1481 nach gmc-vblank, #1482 nach modeset-bridge, #1589/#1596/#1597 nach der Kette.

### Arbeitsweise (bewährt)

- CodeRabbit-Runden über die Relay-Session: Anleitung `wip/PR-RELAY.md`.
- `check/<name>` = review + `review/general` (+ upstream master, wenn der PR-Branch älter als ein master-Test-Fix
  ist). `review/general` bringt Kernel-Unit-Tests, validate_all und QEMU, die das master-CI nicht hat; deren
  master-Fehler (#1975, Guest-Build) zeigen sich nur dort.
- Kernel-Objekt: `HwmonSample` > 128 B führt zu `memcpy`/`memset` (Modul-Gate); Fixture-Fehler nur lokal mit
  `cc`/`clang` gezielt prüfen, keine Treiber-Builds lokal.

## Strategie v3 (Nutzer, 2026-12-16)

- **Kleine, thematisch saubere Branches**, je einer pro Thema; lieber mehrere PR-Phasen als ein großer PR (CodeRabbit
  braucht für große Reviews sehr lange, Sammelmerges nehmen sie seltener mit).
- **v2 ist nur Referenz.** Jede Änderung wird einzeln geprüft: steckt sie (auch teilweise oder anders gelöst) schon in
  `master`? Stimmt sie mit Stock überein? Doppelt sie Code (AGENTS.md §4)?
- **615 umsetzen, immer gegen 620 vergleichen** (dort wird parallel gemergt), 621 nachziehen, wenn nötig.
- **Reihenfolge:** wichtigste Bausteine zuerst, eins nach dem anderen.
- **Zusammenlegen erlaubt (Nutzer, 2026-12-16):** Passt etwas aus einer späteren Analyse oder einem späteren Branch
  thematisch zu einem früheren, kommt es dorthin; nicht alles muss gesplittet sein. Frische Branches sind dafür in
  Ordnung (statt Force-Push).
- **Umstrukturieren am Schluss (Nutzer, 2026-12-16):** Die v3-Branches dürfen jederzeit nachträglich umgeschichtet
  werden; vorgehen wie bisher und **am Ende ein Review-Durchgang**, der daraus geordnete, aktuelle PR-Branches macht
  (auf dem dann aktuellen `master`, linear, Fixes in die Commits gefaltet, die sie betreffen), die der Nutzer einreicht.
  Kandidaten werden in 2.6 gesammelt. Dazu gehört auch die **Bereinigung von master** (Nutzer, 2026-12-16): was bei
  der Stock-Prüfung an Fehlern in master auffiel, wird als eigene kleine PRs eingereicht, getrennt von unseren Themen.
- **Stock-Quelle:** OGKM 615.71.09, 620.85.02, 621.73.03 von `github.com/NVIDIA/open-gpu-kernel-modules` (Tags; im
  Container als Sparse-Checkout geholt). Ohne REA MCP ist das der Beleg [OGKM], und das wird offen gesagt.

## 0. Pflege dieser Datei (Pflicht)

- Nach jedem Arbeitsschritt im selben Commit: Kopfblock, Tabellen in Abschnitt 2 und 4 und das Logbuch (Abschnitt 7).
  Erledigtes abhaken, Falsches korrigieren statt danebenschreiben, Veraltetes löschen.
- **Evidenz getrennt halten** (AGENTS.md §1.3): **[HW]** auf der Karte des Nutzers gelaufen; **[OFF]** offline geprüft
  (Build, Gate, Unit-Tests); **[OGKM]** aus dem Quellcode der Open-GPU-Kernel-Module abgeleitet; **[ANN]** Annahme.
- **Evidenz (Nutzer, 2026-12-19; ersetzt `WIP_EVIDENCE.md`):** [HW]-Belege liegen als Dateien auf dem verwaisten
  Branch **`evidence`** im Fork: `evidence/<arch>/<stem>.json` (Urteil je Test, Build-Identität: RM-Release,
  `srcversion` des geladenen Moduls, Commit, dirty-Flag) und `fulllogs/<stem>.zip` (alle Logs), `<stem>` =
  `nvrs-suite-<datum>-<release>-<srcversion>-<commit>`. Erzeugt und gepusht von `nvsuite` auf der Maschine des
  Nutzers (`wip/nvsuite.py`, Aliase `nvsuite`, `nvsuite-liste`, `nvsuite-plan`, `nvsuite-ergebnis`). **Der Nutzer
  lädt die Zip in die Session hoch (Nutzer 2026-12-19, kein GitHub-Zugang auf seinem Rechner); die Session prüft sie
  auf private Daten (UUID, MAC, Seriennummern, Hostname, Home-Pfad, Boot-Log), legt Zip und JSON auf `evidence` und
  pusht.** Prüferfehler ändern die aufgezeichneten Urteile nicht, sondern kommen als `post_review` ins JSON.
  Aufbau und Felder: `git show origin/evidence:README.md`. Sessions schreiben keine Belege von Hand, sie lesen die
  JSON-Dateien (`git fetch origin evidence; git ls-tree -r --name-only origin/evidence`).
  - Ein ☑ in Abschnitt 2 oder 4 nennt den JSON-Pfad. Er gilt für einen Code-Stand nur, wenn `srcversion_loaded` der
    Build dieses Stands ist und `worktree_dirty` false; sonst „☐ Evidenz fehlt“ und der Kopfblock nennt den Lauf.
  - Strukturelle Änderungen (Neuaufbau, Neuschnitt, Release-Wechsel, Umbau eines belegten Subsystems) machen alte
    JSON-Belege nicht falsch, aber nicht mehr zutreffend: ab dem Bruch zählt nur ein neuer Lauf. Den Bruch hier im
    Logbuch festhalten.
  - [OFF]-Belege (Gate-Läufe) bleiben als Run-ID im Handoff; [OGKM] als Datei:Zeile im Commit oder Handoff.
  - Alter Stand: `git show origin/evidence:legacy/WIP_EVIDENCE-wip-rebase4-2026-12-19.md` (eingefroren), davor
    `git show origin/wip-rebase3:WIP_EVIDENCE.md`, `git show origin/wip-stuff2:WIP_EVIDENCE.md`.
- **Karten-Tests:** zuerst `nvsuite` (alle gängigen Tests ohne Nachfragen, Umgebung und Modul-Flags je Test, lädt
  selbst neu). `nvdiag` (`nvdNN`/`nvrNN`/`nvtNN`) nur noch für Bring-up und Fälle mit Nachfragen (z. B. Monitor
  physisch aus/an: `nvd23`).

## 1. Schnellstart und Arbeitsregeln

```bash
cd /home/user/nvdriver
git fetch -q origin
git fetch -q https://github.com/nvdriver/nvdriver master:refs/remotes/upstream/master   # kein Remote „upstream“
git rev-list --count origin/wip-rebase3..upstream/master   # >0: master ist weiter
```

Der Container klont flach: vor Vergleichen mit `master` (Merge-Base, `rev-list`) erst `git fetch --unshallow origin`,
sonst stimmen Zahlen und Merge-Basen nicht (2026-12-16 so passiert).

Lesen: `AGENTS.md`, `CLAUDE.md`, diese Datei, `origin/evidence` (README und neueste JSON), dann `HANDOFF.md`, `docs/PARITY_AND_UNLOCKS.md`,
`docs/DRIVER_PROFILES.md`, `docs/GSP_EVENTS.md`. PR-Plan im Detail: `git show
origin/series-cleanup:reports/pr-plan-handover-2026-12-09.md`.

- **Sprache:** Antworten an den Nutzer auf Deutsch.
- **Sign-off für den Nutzer (Erlaubnis des Nutzers, 2026-12-17):** Commits auf PR-Branches bekommen
  `Signed-off-by: Lolzen <327588+Lolzen@users.noreply.github.com>` (`git commit -s` geht nicht: die Session-Identität
  ist Claude; Zeile selbst anhängen, vor den Co-Authored-By-/Claude-Session-Zeilen). Autor und SSH-Signatur bleiben die
  der Session (GitHub „Verified“); die Zeile ändert daran nichts. Nur die noreply-Adresse, nie eine private.
- **PR-Titel mit Tag (Regel des Nutzers, 2026-12-17):** jeder vorgeschlagene PR-Titel beginnt mit einem Tag in
  eckigen Klammern, dann Bereich und Satz wie upstream: `[FIX] ga10x: …`. Tags: `[FIX]` (Fehler, auch Parität zu
  Stock), `[FEATURE]` (neue Funktion/Unterstützung), `[REFACTOR]` (Umbau ohne Verhaltensänderung, Dubletten),
  `[TEST]` (nur Tests/Fixtures), `[TOOLS]` (Skripte unter `tools/`), `[DOCS]`, `[CI]` (nur nach Nennung, `.github` ist
  Do-not-touch). Mehrere nur, wenn der PR wirklich beides ist (`[FIX][TEST]`). Commit-Betreffzeilen bleiben ohne Tag.
- **Diagnose-Skripte und Aliase (Regel des Nutzers, 2026-12-13):**
  - **Ort:** Branch `wip-tools` (nur `wip/`: `nvdiag.sh`, `aliases`, Hilfsskripte `*.py`). Jede Änderung dort
    committen und pushen, dann `wip-tools` nach `wip-rebase3` mergen und pushen. Der Nutzer macht nur `git pull` in
    `/home/gee/nvdriver` (auf `wip-rebase3`); `~/.bashrc` bindet `wip/aliases` ein. Nie Skripte als Datei in den Chat,
    nie in einen Upstream-PR. `nvhelp` zeigt die Übersicht (Fall `help` in `nvdiag.sh`, bei jeder Änderung nachführen).
  - **Kurze Aliase:** jeder Test ist ein einziger Alias, der alles selbst macht (Laden, Prüfen, Test, Archiv mit
    maskierten UUIDs unter `/home/gee/nvrs-diagNN[-stock].tar.gz`). Mehrschrittige Abläufe nie als Anleitung, sondern
    als neuer Alias bzw. Fall.
  - **Konsolen-Tests (TTY):** Alias `nvtNN` → `nvdiag.sh tty NN [hmm]`. Lädt Stage 1 selbst, prüft das Laden (Modul,
    `/dev/nvidia-uvm`, bei `hmm` `ga10x_replayable_faults=Y`, kein „lost RPCs“), läuft den Fall, schreibt das Archiv
    (bei Fehler mit vollem `dmesg`) und **startet danach immer neu**, ob der Test gelang oder nicht. Neustart normal
    mit 15 s Wartezeit; hängt ein Treiber-Task im D-Zustand, über `tools/emergency_reboot.sh --confirm` (sysrq).
    Mehrere Konsolen-Fälle nie mit `&&` verketten (jeder startet neu), sondern als Liste in einem Lauf:
    `nvdiag.sh tty "12 24" hmm` (Alias `nvtall`): einmal laden, Fälle nacheinander, je Fall ein Archiv plus
    `/home/gee/nvrs-ttyNN-MM.tar.gz` mit allen, ein Neustart.
  - **Neu laden aus der laufenden nvdriver-Sitzung:** Alias `nvrNN` → `nvdiag.sh reload NN [hmm]`, abgekoppelt. Wie
    `tty`, aber ohne `sv stop sddm` und **ohne Neustart** (X-Sitzung endet mit dem Reload, Login kommt wieder). Nur
    für Fälle ohne eigenes X: 12, 13, 24. Gewünscht vom Nutzer, wenn er auf nvdriver ist und X erhalten bleibt.
  - **X11-Tests (laufende Sitzung):** Alias `nvdNN`, kein Neustart. Je Test in Alias-Kommentar und `nvhelp` angeben:
    „nur nvdriver“ oder „nvdriver oder Stock“. Unter Stock (`nv_preflight any`) heißt das Archiv `…-stock` und dient
    als Vergleichsbasis; Trace-Schalter von `nvidia_rs` entfallen dort (`nv_trace`). Stand: 17, 18, 19, 22, 23,
    24 (`nvd24`; unter nvdriver nur mit Replayable Faults geladen) nvdriver oder Stock; 12, 13, 20 nur nvdriver.
  - **Hilfsskripte** (`uvm_mm_check.py`, `uuid_check.py`, `uuid_check_running.py`, `hmm_check.py`, `nvrs-perf.py`,
    `ffmpeg_check.sh`)
    liegen in `wip/` auf `wip-tools`; `nv_helper` nimmt sie von dort (Rückfall `/home/gee`). Neue Hilfsskripte ebenso.
- **Voller Prüflauf für PR-Branches (Nutzer, 2026-12-17):** Der erweiterte Gate (`review/general`: Codegen-Audit,
  Kernel-Archiv-Tests, QEMU-EDU-Gäste, IBT, `validate_all.sh --offline`, Bubblewrap-Offline-Tests) steckt in
  `.github/workflows/build.yml`, das ein PR nicht ändern darf (AGENTS §3 Do-not-touch). Daher je PR-Branch einen
  Prüf-Branch `check/<name>` = PR-Kopf + `origin/review/general` gemergt, dort den Gate anstoßen; der PR-Branch bleibt
  ohne `.github`-Änderung. `wip-rebase3` hat `review/general` gemergt.
  Erster voller Lauf (2026-12-17): (1) `tests/kernel-unit/ffi.c` doppeltes `nv_rs_pci_gpu_id` = Fork-master hinter
  upstream (#1772, `285e9789`), in `wip-rebase3` und `check/*` gepickt; (2) Kernel-Test
  `gsp_posts_wake_only_events_on_the_posting_gpu` rot = mein Testfehler aus v3-2h (zählte nur Plain-Posts, Zustellung
  ist seit 2h ein Datenpost): behoben auf `pr/gsp-post-event-target-v3` `39446382`, nach `wip-rebase3` gemergt.
  `check/ga10x-tsg-ids-v3` `48c49e33` voll grün (Run 50119436601: Modul, actionlint/ruff, Offline-Python, validate
  --offline, Cargo/Kernel-Unit, QEMU EDU beide): #1848 Checkliste komplett bis auf Sign-off; [HW] noch `nvr28`.
  Nutzer hat signiert (`d5789cf9`, Inhalt = `863b0284`), Gate auf den neuen Kopf angestoßen. `wip-rebase3` `c9c51e02`
  voller Gate grün (Nutzer). Nächster Kartentest: `nvr28` (mit TSG-Fix).
  `nvr28` (2026-12-17 19:19) wieder `0x63`: der CE-Scrubber legt seinen Kanal mit `internalFlags 0x16` ohne
  `INTERNAL_TSG_ID` an, GSP-RM nimmt TSG 1 der CE-Runlist, unsere Tabelle gibt dem UVM-Kanal dann ebenfalls 1. Fix
  `e0e4d76c` auf #1848 (Scrubber nimmt seine ID aus der Tabelle), in `check/` und `wip-rebase3` (`10be1ac6`) gemergt,
  Gates angestoßen. CUDA im selben Lauf: `cuCtxCreate` 210 (vor dem Fix, Ursache offen; nach neuem Lauf prüfen).
  **#1848 vor „ready for review“:** Summary um den Scrubber ergänzen, Evidenz-Zeile mit `nvr28`-Ergebnis, Draft weg.
  `nvr28` (2026-12-17 ~20:00, Repo `6a1ac5c8`): TSG-Fix wirkt [HW]: Kanal gebaut (chid 1, TSG 2), kein neues `0x63`,
  CUDA/X wieder ok, `fault_check` PASS (Fault noch von GSP-RM bedient, Xid 31). Init-Push Timeout (Semaphore 0): Doorbell
  falsch (0xB80090 statt Usermode VF+0x30000 = 0xBB0090, wie Scrubber). Fix `pr/uvm-kchan-v3` (Konstante des Scrubbers),
  nach `pr/uvm-r620-faults-v3` und `wip-rebase3` (`f75e7dff`) gemergt, Gates angestoßen.
  **`nvr28` (2026-12-17 ~20:10, Repo `f0ec094d`) ☑ [HW]:** Kanal gebaut, Init-Push errno 0, Replayable-Puffer
  registriert (0x54000 B, 0x2a00 Faults), Fault auf 0x103000 von `uvm_r620` gecancelt (global per Instanz, 7a-3 fehlt
  noch), danach GSP-RM-RC/Xid 31 wie bei Stock-Cancel; `fault_check` PASS, `cuda_basic` rc 0. v3-7a-1/2 auf der Karte
  belegt.
  Schluss-Review: die Nachfolger von 2h (`pr/gsp-rpc-first-profile-v3`, Trace) auf den neuen 2h-Kopf heben.
- **Tests IMMER über den Build gate (Regel des Nutzers, 2026-12-12):** Geprüft wird ein Stand, indem er gepusht und
  der Build gate dafür angestoßen wird: `gh api -X POST repos/Lolzen/nvdriver/actions/workflows/build.yml/dispatches
  -f ref=<branch>` (`build.yml` läuft per Push nur auf `master`; die PR-Branches bleiben ohne Workflow-Änderung).
  Ergebnis: `gh api "repos/Lolzen/nvdriver/actions/workflows/build.yml/runs?event=workflow_dispatch&per_page=5"`,
  Fehler in den Job-Logs (`.../actions/jobs/<id>/logs`). Keine lokalen Testsuiten (`cargo test`, `validate_all.sh`,
  `tools/test_kernel_unit.sh` und die anderen `tools/test_*.sh`-Fixtures usw.; vom Nutzer am 2026-12-13 erneut
  eingeschärft: "wir haben github tests"). Auch zum reinen Kompilieren nach einem Fix: pushen und Gate starten. Lokal nur, was der Gate nicht liefert und zur Diagnose nötig ist, z. B. `make -C src/nvidia` und
  `objdump -dr kernel-open/nvidia/nv-rust.o_binary`, um den Aufrufer eines `memcpy` zu finden (der Gate meldet nur
  den Namen und lädt das Objekt nicht hoch), sowie `cargo fmt --all` und `python3 tools/driver_profile.py generate`
  zum Erzeugen. Eine Basis ohne `workflow_dispatch` (alte Upstream-PR-Basis, HTTP 422) erst auf `master` heben.
- **Jeder Fix an einem Branch mit offenem PR (auch Draft) läuft über `review/<pr-branch>` (Nutzer, nachgeschärft
  2026-12-17, nach einem Direkt-Push von `e0e4d76c` auf `pr/ga10x-tsg-ids-v3`):** `review/<name>` = PR-Kopf + Fix
  (vorspulbar), dazu `check/<name>` = `review/<name>` + `origin/review/general` für den vollen Gate; bei Grün
  `pr/<name>` per Fast-Forward auf `review/<name>` (nie auf `check/`, das trägt `.github`). Nie direkt auf einen
  `pr/*`-Branch mit offenem PR committen. Ohne offenen PR darf direkt auf `pr/*` gearbeitet werden.
- **Review-Fixes an offenen PRs (Freigabe des Nutzers, 2026-12-12):** auf `review/<pr-branch>` pushen, dort den Build
  gate anstoßen, und sobald er grün ist, den PR-Branch per Fast-Forward darauf vorspulen (`git push origin
  <sha>:refs/heads/<pr-branch>`, kein Force-Push), ohne erneut zu fragen. Abgelehnte Befunde bekommen eine
  Antwort mit Beleg (Stock-OGKM), die der Nutzer postet. `review/*`-Branches löscht der Nutzer.
- **Überholte Gate-Läufe abbrechen (Regel des Nutzers, 2026-12-17):** Sobald für einen Branch ein neuerer Gate
  angestoßen ist, die älteren laufenden/wartenden Läufe desselben Branches gleich abbrechen
  (`gh api -X POST repos/Lolzen/nvdriver/actions/runs/<id>/cancel`), ohne zu fragen. Ausnahme: Läufe, die der Nutzer
  oder der Agent ausdrücklich weiterlaufen lässt (dann im Logbuch nennen). Ein Lauf gilt als überholt, wenn der neuere
  denselben Code plus mehr prüft (reine Handoff-Commits zählen nicht als neuer Code).
- **Kein lokales Bauen/Prüfen, was der Gate ohnehin tut (Nutzer, 2026-12-17, „Gate bauen lassen“; Tokens):** keine
  lokalen `make -C src/nvidia`, `cargo check/clippy/test`, `objdump`-Läufe zur Kontrolle; pushen, Gate anstoßen,
  Ergebnis vom Nutzer. Lokal nur, was der Gate nicht liefert: Generatoren (`driver_profile.py generate`,
  `gmc_facts.py`) und gezielte Diagnose, wenn ein Gate-Fehler sonst nicht zu verorten ist (z. B. der Aufrufer eines
  `memcpy`). Auch `cargo fmt` prüft der Gate (`--check`): kein eigener Lauf, ein roter fmt-Job wird dann behoben.
  Kartentest-Anleitungen beginnen mit „Gate grün abwarten“.
- **`validate_all.sh --offline` (Nutzer, 2026-12-17):** nur für PR-Branches, die geöffnet sind oder geöffnet werden
  sollen, muss dieser Job grün sein (damit alle Boxen im PR-Text stimmen). Für Zwischenschritte (wip, Trace,
  Kartentest-Stände) reicht der Rest des Gates; auf diesen Job wird dort nicht gewartet.
- **Gate-Ergebnis meldet der Nutzer (2026-12-12):** Nach dem Anstoßen nicht selbst auf das Ergebnis warten oder es
  abfragen, außer der Nutzer bittet darum. Er meldet „grün“ oder „rot“, dann geht es weiter (Vorspulen, Merge).
  Ausnahme: Den Gate auf `review/*`-Branches darf der Agent selbst prüfen und bei Grün den PR-Branch vorspulen.
- **`review/general` (2026-12-12):** eigener Branch auf `master` mit zusätzlicher Gate-Abdeckung: Kernel-Unit-Tests
  (`tools/test_kernel_unit.sh`, sonst nur in `validate_all.sh`) als Schritt in `build.yml` und Lifecycle-Tests des
  GMCAPI-Bootversuchs (`src/nvidia/kernel/ga10x_boot_tests.rs`). Jeder `review/<pr-branch>` bekommt nach den Fix-Commits
  einen Merge von `review/general` obendrauf, dann den Gate. Bei Grün wird der PR-Branch nur auf den letzten
  Fix-Commit vorgespult (nicht auf den Merge), damit weder die Workflow-Änderung noch die Tests im PR landen. Neue
  allgemeine Tests kommen auf `review/general`.
- **Hardware:** keine Aktion durch den Agenten (kein Neustart, kein GPU-Reset, kein mmiotrace). Alle Läufe macht der
  Nutzer.
- **Treiberlogik nie raten:** ohne REA MCP ist der Stock-OGKM-Quellcode (615: `kernel-open/`, `src/nvidia/`) der Beleg,
  und das wird offen gesagt.
- **Pushen:** nie Force-Push ohne ausdrückliches OK (dann nur `--force-with-lease`); nie auf Branches, die der Nutzer
  für „clean für CodeRabbit“ erklärt hat. **PRs:** keiner ohne Auftrag; der Agent kann auf `nvdriver/nvdriver` keine
  anlegen (GitHub-Zugriff nur auf den Fork). Kein Merge ohne CodeRabbit-Freigabe (AGENTS.md §3).
- **Commit-Trailer:** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` und `Claude-Session: <eigene
  Session-URL>`. Keine Modell-IDs; die E-Mail des Nutzers bleibt privat.
- **Commit-Identität (Nutzer 2026-12-20, AGENTS.md §3 „commit with `git commit -s` using the identity of the human"):**
  ab jetzt `git -c user.name=Lolzen -c user.email=327588+Lolzen@users.noreply.github.com commit -s`, plus die beiden
  Trailer oben. Bestehende Commits werden nicht umgeschrieben. PR-Texte tragen `model-family: Claude`.
- **Captures und Trial-Tarballs enthalten die GPU-UUID:** nie in PRs anhängen, UUIDs maskieren.
- **Upstream squash-mergt** mit „(#N)“ im Titel: Enthaltensein über `git log upstream/master --grep "(#N)"` und je Hunk
  (`git apply -R --check` gegen `master`) prüfen, nicht über Vorfahren.

## 2. v3-Branches

Status: ☐ offen · ◐ in Arbeit · ☑ erledigt · ⛔ blockiert. Gate = `build.yml` per `workflow_dispatch`, Ergebnis meldet
der Nutzer.

### 2.1 v3-1: Boot-Grundlagen (aus `pr/ga10x-gmcapi-boot-v2`)

| Branch | Kopf | Inhalt | Stock / 620 | Gate | In `wip-rebase3` |
|---|---|---|---|---|---|
| `pr/ga10x-firmware-initfs-v3` | `55325492` | Firmware-Suche für `ga10x_gsp_rm=auto` wie der Lader des Kernels (≤7.2 `init_task.fs`, ab 7.3 `scoped_with_init_fs()`/`userspace_init_fs`), `live_control_test.py` mit `openat2(RESOLVE_IN_ROOT)` | Kernel-Kompat (Linux `fs/kernel_read_file.c` v7.2/v7.3), kein RM-Code | ☑ grün (Run 49832370624) | ☑ `59f86d1b` |
| `pr/ga10x-gmcapi-boot-v3` | `abebdcb6` | **zusammengelegt aus** `pr/ga10x-hs-binary-deadline-v3` (`0c1a56e9`) und `pr/ga10x-boot-refusals-v3` (`ec84bee5`), beide GMCAPI-Boot in `ga10x_gsp.rs`: EXEC_HS_BINARY-Waits und Core-Resume auf die Drain-Frist gedeckelt; GMCAPI-Profil nur AD10x, abgelehnt vor DMA/Bus-Master (`gmc_family_check`); Signatur-Patch vor `launch_reached` (`runs_hs`) | Fristen: **Abweichung** (Stock: jeder Wait eigenes `GPU_TIMEOUT_DEFAULT`, `kernel_gsp_falcon_ga102.c:311-414`, 615 = 620), Begründung im Commit; Rest nvidia_rs-intern, Fixture-Test neu | ☑ grün (Run 49838338628; Einzel-Branches 49833095551/49833595713 grün) | ☑ `d4af9600` |
| `pr/gsp-route-binapi-v3` | `e18368cd` | NV2082 in GSP-RM (auch über 0x28), Parent-Mirror nur vom eigenen Owner auf der GPU des Objekts (`find_parent`), Rollback als `post_alloc_or_drop` | `resource_list.h` 615 = 620; Profile 615/620/621 gleich (Flags `0xa273`) | ☑ grün (Run 49833901019) | ☑ `f15169c9` |

Die Einzel-Branches `pr/ga10x-hs-binary-deadline-v3` und `pr/ga10x-boot-refusals-v3` sind durch
`pr/ga10x-gmcapi-boot-v3` ersetzt (Löschen: Nutzer).

### 2.2 Bei v3-1 gefundene Fehler in v2 (nicht übernommen)

- `pr/ga10x-gmcapi-boot-v2` `491924ba` (master-Merge 2026-12-16) definiert `fn transport_running` in `ga10x.rs` zweimal
  (master hat sie seit #1161): baut so nicht.
- `run_prepare` prüfte `turing()`, `run` aber `tu_falcons()`: auf GA100 hätte `run_prepare(3)` den Booter über
  `hs_patch` gepatcht, obwohl `run(3)` dort den Turing-Falcon-Weg nimmt. In v3 ein gemeinsames Prädikat.
- AD10x-Prüfung und Rollback-Block je zweimal (AGENTS.md §4): in v3 je ein Helfer.

### 2.3 Zurückgestellt / entfallen

- **Verlorener RPC stoppt den Boot** (v2 `81847695`, `rpc_failures`): entfällt (Entscheidung des Nutzers 2026-12-16:
  „wie Stock weiter“). Stock „soldiers on“ bei RPC-Timeouts (`kernel_gsp.c:3405-3407` 615) und macht nur mit
  Stall-Erkennung einen fatalen Timeout daraus (`_kgspHandleFatalTimeout`, `bFatalError`); master bleibt bei seiner
  Prüfung, ob der Transport noch läuft (`boot_transport_check`).
- **RM_FREE meldet GSP-RM-Status** (v2 `ae1a016b`): entfällt. master gibt den Status von GSP-RM schon zurück (`err(r)`
  bei `Ok(st)`); übrig wäre nur die Abbildung eines Transportfehlers (`0x8000_00xx` → `INVALID_STATE`), und Stock
  meldet dort `NV_ERR_RESET_REQUIRED`/`NV_ERR_GPU_IS_LOST` (`kernel_gsp.c:366-397`): keine Variante = Stock.
- **`desktop-boot-615-v2`**: entfällt, als #1571 gemergt (Rest in master weiterentwickelt).

### 2.4 Plan danach (Reihenfolge)

| # | Thema | Quelle v2 | Abhängigkeit in master |
|---|---|---|---|
| v3-2 | GSP-RPC je Release, zerlegt (siehe 2.5) | #1589 (13.600 Z., davon ~9.000 generiert), #1596, #1597 | #1205, #1536 (Xid, `gsp_xid.rs`), #1542, #1626; `gsp_rpc_codec.rs` |
| v3-3 | ☑ `pr/disp-event-actions-v3` `6a0b4130` (auf v3-2-Abschluss), Gate ☑ grün (Run 49923198791), in `wip-rebase3` gemergt: `0xc3700901` CPU-seitig wie `dispapiCtrlCmdEventSetNotification_IMPL` (Prüfreihenfolge, Bindung), RG_SEM/WIN_SEM nur an Display-APIs mit Action, SINGLE verbraucht (`notify_by_actions`, gemeinsam mit Subdevices); **Kartentest Vsync** (`nvd18`) nötig | v3-2 |
| v3-4 | ✔ `pr/modeset-bridge-615-v3` `7f60a012` (von master), Gate grün, in `wip-rebase3` gemergt: Bridge zur Stock-`nvidia-modeset.ko` 615 (v2 `d3f95f79`, `0c967d6b`, `0aba6d48`, `fdc866cf`, `a25541e1` gepickt, Konflikte: master-Felder/Exporte behalten, `remove_gpu_id`/`nv_rs_rmapi_lock_acquire`) + Fix `void`-Deklaration in `pci_driver.c` (#1564). Stock geprüft: `nv-modeset-interface.h` 580↔615 nur `reset_aware`, 615=620=621; `is_soc_disp` Offset 13; `nvidia_dev_get/put` | master-Desktopskripte (#1571) verlangen schon `NV_RS_MODESET_RELEASE=615.71.09`, das master-Bridge-Build kannte es nicht |
| v3-5 | ✔ in drei Branches (Kette, je auf dem vorigen), alle Gates grün, `pr/gmc-vblank-v3` (mit 5a/5b) in `wip-rebase3` gemergt: 5a `pr/rmapi-free-no-alloc-v3` `0ff34ebe` (Free braucht keine Allokation, Client-Free räumt Reste), 5b `pr/rmapi-internal-children-v3` `0e2f463e` (interne Kinder alles oder nichts; Legacy-Shares bleiben wie Stock 615 `kchangrpapiSetLegacyMode`), 5c `pr/gmc-vblank-v3` `75016286` (NV9010-Objekt, Drain, Edge-Zählung) | `gmc-vblank-v2` (22 Commits gesquasht, `32b066d1` nicht: master braucht ihn nicht mehr) | #1641 |
| v3-6 | ◐ `pr/gmc-hwmon-v3` `1ffbc76c` (von master), Gate angestoßen: #1570 (`pr/gmc-hwmon-v2`, 7 Commits) auf master gepickt und zu einem Commit gefasst; einziger Konflikt die `-u`-Liste (`ga10x_hwmon_session` ergänzt). Stock geprüft: RUSD-Sektionsoffsets per `gmc_facts.py --emit` aus 615/620 identisch, `NV00DE_SHARED_DATA` 615=620, `RusdReadData` 10 Versuche, Kernelmaske an der Stelle der `permanentPolledDataMask` | #1570 (offen, CodeRabbit approved, [HW] belegt; bleibt) | master hat nur pre-GSP-hwmon (#1488), nichts aus RUSD; v3-6 nur für `wip-rebase3` |
| v3-7 | HMM H0–H4, je ein Branch, auf #1232/#1556/#1230 aufgesetzt | `uvm-hmm-v2`…`h4` | master hat keine HMM-Anbindung (`Environment::PROPRIETARY_BUILD` in `uvm_node.rs`), nur Bausteine |
| v3-8 | Rest: RM-Share-Trace (fremder #1206), Dubletten, MMU v1 (Maxwell) | diverse | — |

### 2.5 Zerlegung v3-2 (Analyse 2026-12-16, [OGKM] 580.178.04/615.71.09/620.85.02)

Befund: `EVENT_POST_EVENT` 0x1003, `RC_TRIGGERED` 0x1004, `OS_ERROR_LOG` 0x1006 in allen drei gleich; neu ab 615:
`TRIGGER_BUGCHECK` 0x1023 (580: andere Belegung), `PMU_HALTED` 0x1029. `rpc_rc_triggered_v17_02` ist bis
`mmuFaultAddrHi` gleich (master `gsp_xid.rs` dekodiert 615/620 also richtig), ab 615 folgen `rcChannelInfoType`,
`instblkAddrLo/Hi` statt `rcJournalBuffer`: der Kanal kommt dann über den Instanzblock, das fehlt in master.

| Stück | Inhalt | Vorher in master prüfen |
|---|---|---|
| v3-2a | ☑ `pr/gsp-rpc-profile-v3` `99f08ed0` (Gate 49836979749 rot: eigene Testzusicherung `request("rpc_ecc_notifier_write_ack")`, die Struktur gibt es in keinem Release; Fix `99f08ed0`, per Merge an 2b/2c weitergegeben), Gate ☑ grün (Run 49842669946), in `wip-rebase3` gemergt (`c91517b9`): Generator + Daten je Release (neu aus den OGKM-Tags extrahiert, byte-gleich mit v2), Typen `gsp_event` ohne Decoder, Report Abschnitt 8; Tests prüfen die Handtabellen gegen die Extraktion und fanden 2 Fehler in master (Codec: `TRIGGER_BUGCHECK` als 580 markiert, Fkt. 58 `RESERVED_58` statt `RESET_CURRENT_GR_CONTEXT`), behoben | erledigt: Handtabellen bleiben, durch Tests an die Extraktion gebunden |
| v3-2b | ☑ `pr/gsp-event-decode-v3` `fc66b518` (gestapelt auf v3-2a; Gate 49840577682 rot nur durch den 2a-Test), Gate ☑ grün (Run 49842675895), in `wip-rebase3` gemergt (`6a060d64`): Decoder `gsp_event::decode` (Namen, je Release), `gsp_xid`-Parser als Wrapper darüber; `Ga10xGsp::event` dekodiert alles, master-Pfade unverändert; **v3-2f und v3-2g hier mit drin**: ECC-Ack (asynchron, 8 Retries), PMU_HALTED/FORCED_DRIVER_SHUTDOWN → `fatal` (kein Senden, kein GSP_SUSPEND), TRIGGER_BUGCHECK → `panic` wie Stock, RECOVERY_ACTION-Flags, FECS/Trace, Absent einmal notiert | `gsp_xid` (dedupliziert), `send_gmc_until`/`rpc_gmc` (Sperre), Suspend |
| v3-2c | ☑ `pr/gsp-rc-notifier-v3` `7e626693` (auf v3-2b), Gate ☑ grün (Run 49842683917), in `wip-rebase3` gemergt (`d785a75b`): ab 615 schreibt CPU-RM den Error-Notifier des PF-Kanals (Kanal über chid oder Instanzblock, CHID-Manager-Prüfung wie Stock 615:734-744), über den #1205-Schreiber (`write_error_notifiers`, gemeinsam mit SET_ERROR_NOTIFIER) | #1205 (genutzt, nicht dupliziert) |
| v3-2d | ☑ **mit v3-2e** `pr/gsp-rc-clients-v3` `2e06117d` (auf v3-2c), Gate ☑ grün (Run 49845413723), in `wip-rebase3` gemergt (`ee0bd93a`): `krcErrorNotifyClients` in 580- und 615-Form (Context-DMA, ab 615 Kanal-RC-Event, dann `NV2080_NOTIFIERS_RC_ERROR` an Subdevices mit Action-Prüfung, SINGLE → DISABLE); CPU-seitige Actions nach weitergeleitetem SET_NOTIFICATION (Übergangsregel wie Stock), beim Freigeben des Subdevice gelöscht; 580-RCs werden jetzt auch zugestellt | master `NONSTALL_ACTIONS` (eine Tabelle für beide), #1626 |
| v3-2e | → in v3-2d | | |
| v3-2f | → in v3-2b | | |
| v3-2g | → in v3-2b | | |
| v3-2h | ☑ `pr/gsp-post-event-target-v3` `3402611e` (auf v3-2d), Gate ☑ grün (Run 49920396896), in `wip-rebase3` gemergt: POST_EVENT wie `_kgspRpcPostEvent` je Release (Event muss existieren; ohne `bNotifyList` nur das hEvent; mit: Subdevices nach CPU-Action, ab 615 bei Nicht-Subdevice die Liste des Notifiers); Zustellsemantik `Delivery` (osNotifyEvent vs. Listenpfad); behebt Callback-`Data` der RC-Listenpfade aus 2d | master-Zustellung ignorierte `bNotifyList`, gab hEvent-0-Records per Index weiter (Stock verwirft) |
| v3-2i | `GPU_EXEC_REG_OPS` (0x20800122) host-seitig (User-Pointer) | eigenes Thema (Plan-PR 6 Regops) |

Fixes aus #1596 und der Profil-Review aus #1597 gehen in das jeweils passende Stück.

| v3-2-Abschluss | ◐ `pr/gsp-rpc-first-profile-v3` `2fc24e7f` (auf v3-2h), Gate angestoßen: Vergleich erstes Profil (615) gegen die 580-RPC-Schnittstelle, 37 Punkte in `615.71.09/reviewed.json` (Digests = #1597, jede Begründung gegen v3-Code geprüft, 5 auf v3-Namen umgeschrieben); alle Profile `open_items 0` | — |

Bei v3-2a festgestellt:
- **Kopplung Daten ↔ Reviews:** `profile_tests.rs:50`/`abi_tests.rs:503` verlangen `open_items == 0`. Der Vergleich
  „erstes Profil (615) gegen 580“ aus #1597 erzeugt 37 Punkte, deren Begründungen fast alle Decoder-Code nennen
  (`Event::…`, `gsp_event::ABSENT`). Er kommt deshalb erst mit v3-2b, zusammen mit den Begründungen, die dann stimmen;
  jedes weitere Stück schließt seine Punkte.
- **`references.json` in master veraltet:** master zitiert 48 Stock-Funktionen, die nicht in `references.json` stehen
  (aus anderen PRs). v3-2a nimmt nur die eigene neue Referenz (`osBugCheck`) auf. Kandidat für einen eigenen kleinen PR
  („references.json neu erzeugen“), braucht die vollen OGKM-Bäume (im Container vorhanden).
- **Vergleich „erstes Profil gegen 580“ (#1597)** kommt erst nach v3-2c und v3-2h: zwei seiner 37 Punkte
  (RC_TRIGGERED: Kanal über Instanzblock; POST_EVENT: Ziel nach Notifier-Klasse ab 615) sind erst dann wahrheitsgemäß
  zu schließen.
- **Bei v3-2b:** Decoder toleriert abschließende Byte-Arrays bis zu ihrem Offset (POST_EVENT `eventData` bei 29,
  `sizeof` 32; OS_ERROR_LOG mit gekürztem `errString`), wie master vorher las; ob GSP-RM gekürzt schickt, ist ohne REA
  offen [ANN]. TRIGGER_BUGCHECK löst wie Stock einen Kernel-`panic` aus (auf der Karte des Nutzers: Neustart).
- **Eigene kleine Themen aus #1589, nicht in v3-2a:** `tools/check_kernel_module.py` erkennt GOT-Relokationen über den
  Relokationstyp statt über den Namen; Doku `gsp_abi` gegenüber Profilen (`docs/DRIVER_PROFILES.md`).

### 2.8 v3-7 HMM: Abgleich mit master (2026-12-16)

master (`48190952`, upstream 13 Commits weiter, nichts davon UVM-Fault) hat **reine Modelle ohne Kernel-Anbindung**
(11,7 kLoC, kein Aufrufer in `kernel/` oder `kernel-open/`): `r620_faults` (Probe, GMMU-Static-Info,
REGISTER/UNREGISTER `0x20800a9b/9c`, VF-Register, Ada-Paketdecoder, Ring), `r620_service` (Registrierung mit Seiten,
Instanztabelle, Service-Pass, Batch-Pipeline #1556), `r620_nonreplay` (Shadow-Puffer = unser 2b), `r620_irq`,
`r620_poll`, `managed` (S1–S6, CE-Migration, #1232), `lock_order`, `hmm.rs` (Skelett). Stock-Bezug dort 620.73.04.
#1556 nennt einen „pending S4–S7 managed/KChan kernel stack“ anderer Leute; öffentlich nicht auffindbar (PR-Köpfe
≥1550 und Branches geprüft).

| v2-Stück | Inhalt | in master |
|---|---|---|
| H0 `6c1ed2da` | AD10x-Replayable-Faults: Registrierung, VF-Ring, Replay, Poll; Kernel `ga10x_faults.rs` | **parallel als Modell** (`r620_faults`/`r620_service`), Kernelseite fehlt; v2-Kern (`replayable_faults.rs` +300) dupliziert es |
| H1 `8b2ba459` | `Environment` aus Profil/Kernel | `Environment` da, nur `PROPRIETARY_BUILD` |
| H2 `e45541df` | VA-Space hält mm, Shutdown | `mm_initialize`-Modell da, mm-Lebensdauer nicht |
| H3a–d | Pageable Faults (`hmm_range_fault`, Notifier, Deferred-Pass) | nur `hmm.rs`-Skelett |
| H4a–e | Device-Private-Pages, CE-Kopie, Migration | `managed` S5 CE-Migration als Modell; Kernel fehlt |
| 2b `89eb0123` | Non-Replayable-Shadow | **parallel als Modell** (`r620_nonreplay`) |
| `48ea87fc` | Stock-Batching (256, BATCH_FLUSH) | teils in `r620_service` (#1556) |
| `abf37edf`, `efca9498` | TSG-ID je Runlist; kein eigenes RC bei Cancel | nein |

Stock 615↔620 [OGKM]: `uvm_turing/ampere_fault_buffer.c`, `uvm_va_space_mm.c`, `kern_gmmu_tu102.c` gleich;
`uvm_gpu_replayable_faults.c` (620: Prefetch-Faults nie fatal, ATS-PTE-Fixup), `uvm_hmm.c` (263 Zeilen),
`kern_gmmu.c` (Sysmem-Faultpuffer immer uncached), `nv_gpu_ops.c` (250) unterschiedlich.

**Vorschlag:** v3-7 baut die Kernelseite auf die master-Modelle (keine zweite Implementierung, AGENTS §4), je
Schritt ein Branch: 7a H0 = Kernel-Anbindung `r620_faults`/`r620_service` für 615 und 620 (Unterschiede aus dem
Profil), 7b H1+H2, 7c H3, 7d H4 auf `managed`, 7e Non-Replayable auf `r620_nonreplay`. v2 bleibt Referenz für die
Kernelseite (Adapter, Locks, [HW]-Erfahrungen). Offen: Entscheidung Nutzer (Abstimmung mit den Autoren des
S4–S7-Stacks?).

#### 7a: was die master-Modelle von der Kernelseite verlangen (Analyse 2026-12-16)

`r620_service` (S3) verlangt per `ServiceIo` Replay, Cancel-VA und Cancel-Global als **Pushes auf dem
UVM-Kernel-Channel** (Stock: `uvm_hal_turing_replay_faults` / `cancel_faults_va` = `C46F MEM_OP` TLB-Invalidate,
`cancel_faults_global` = `C076 FAULT_CANCEL` mit Instanzzeiger, uvm_turing_host.c:494-650 [OGKM 615]);
`may_register` wartet auf „channel ready“, `lock_order` beschreibt einen Kernel-Stack (`uvm_r620::poll`,
`nv_rs_uvm_kchan_mutex`, `managed_sem`), den master nicht hat. master hat `ga10x_kchan.rs` (CE-Channel-Builder,
ungebunden). Zwei Wege:

- **A, Kernel-Channel (Stock-genau):** `ga10x_kchan` binden, Push/Wait, dann `r620_service` anschließen. Groß und
  genau das Gebiet des unveröffentlichten S4–S7-Stacks.
- **B, VF-Register (Abweichung, v2-H0 auf der Karte belegt):** `ServiceIo` über `NV_VIRTUAL_FUNCTION_PRIV_MMU_INVALIDATE`
  (`0x30b0` im VF-Fenster): Replay START/START_ACK_ALL und Cancel-VA-Global haben ein Registeräquivalent zum
  `MEM_OP`-Push (gleiche TLB-Invalidate-Operation); **Cancel-Global mit Instanzzeiger hat keins** – nur
  `REPLAY_CANCEL_GLOBAL` (alle Faults) oder `CANCEL_TARGETED` (Client/GPC), so wie CPU-RM selbst cancelt
  (`kgmmuFaultCancelIssueInvalidate_GP100`, kern_gmmu_gp100.c:236-290). Service-Lock = RM-API-Node-Lock (wie v2).

#### 7a: Stand (2026-12-17, Weg A gewählt)

- **7a-1** `pr/uvm-kchan-v3` `3039a1f4` (von master): UVM-Kernel-Channel auf `ga10x_kchan` + `uvm_push`
  (`channel_init`, Tracking-Semaphore, GPFIFO, GP_PUT, Doorbell `0xb80090`), Parameter `uvm_kchan` (Standard 0).
  Kern-Test `uvm_kchan_tests`. Gate angestoßen.
- **7a-2** `pr/uvm-r620-faults-v3` `378d4444` (auf 7a-1): `kernel/uvm_r620.rs` = Kernelseite von `r620_service`
  (Register/Unregister, VF-GET/PUT, Pakete, Replay/Cancel als Pushes, Pass im Fault-Poll-Worker), Parameter
  `uvm_r620_faults` (Standard 0, 2 = cancel-only). Instanztabelle noch leer → jeder Fault Cancel-Global per Instanz.
  Gate angestoßen. Lokal: Kern `cargo check` und `libnv_rs_kernel.a` sauber; C nur im Gate.
- **Gates rot (Clippy `assertions_on_constants` im 7a-1-Test)**, behoben `e4472596`, nach 7a-2 gemergt (`842ef528`);
  Modulbau war grün. Gates neu.
- **Prefetch-Fatalität per Profil (Nutzer: „wie 615“)** `0c3ee529` auf 7a-2: `gmc_facts.py` `PROFILE_SOURCE_CHOICE`
  liest `uvm_faults.prefetch_fatal` aus der Codeform (615 true, 620/621 false; 580 true = Fall ohne Profil);
  `DecodeCtx::prefetch_fatal`; Profile + 620-Report neu (informativ, open_items 0). Gate angestoßen.
- **Kartentest `wip-rebase3` `4860b181` (Nutzer 2026-12-17, srcversion `69334553CB906B5AC674779`) [HW]:**
  - Desktop mit #1206 wieder da (sddm, 3 Monitore). Taint unverändert (12288) in allen Fällen.
  - nvdiag 12: CUDA 5× seriell, 3× parallel rc 0; `uvm_mm_check` 6 FAIL = erwartet (H2 fehlt in v3, `0x10006`).
  - nvdiag 13: hwmon über RUSD liest Temperatur, Leistung, 500-W-Cap, GPC/MEM-Takt, P-State; temp max/crit, in0
    `-ENODATA` (wie `wip-stuff2`); erste Ablesung direkt nach dem Laden noch ganz `-ENODATA`.
  - nvdiag 18: alle Monitore, glxgears 144 Hz mit Vsync (NV9010 v3-5 ☑), vkcube 10 s, direct rendering.
  - nvdiag 19: Hotplug-Ereignisse kommen jetzt von GSP-RM an (POST_EVENT Index 1 an Subdevice `10002`, CPU-RM-Action
    an), Masken unplug `0x3000`/plug `0x1000`; DP-2 aber „ab nach Timeout (connected)“, Bild nach Wiedereinstecken
    nicht ok; später kamen alle Monitore zurück (Nutzer). Offen: was NVKMS mit dem Ereignis macht.
  - nvdiag 23: DP-2 bleibt nach Strom-aus und DPMS dunkel bis `xrandr` (wie `wip-stuff2`), offen.
  - nvdiag 28: UVM-Kernel-Channel **nicht gebaut**: GSP-RM lehnt den Channel mit `0x63` NV_ERR_STATE_IN_USE ab (feste
    TSG-ID kollidiert, master-Fehler im Builder). Fix `pr/ga10x-tsg-ids-v3` `863b0284` (v2 `abf37edf` ohne HMM-Teile),
    Gate angestoßen, in `wip-rebase3` gemergt (`5e3b15f5`, baut, 0 memcpy). Fault ohne r620 von GSP-RM bedient (Xid
    31, ILLEGAL_ADDRESS in 0,01 s); `fault_check` Schritt 3 war ein Testfehler (Sticky-Fehler im selben Prozess),
    jetzt in neuem Prozess (`wip-tools` `2b2c3d0a`). Nächster Lauf: `nvr28`.
- **Hotplug/DPMS DP-2 (2026-12-17, Analyse nvdiag 23 [HW]):** DP-2 (VG249Q5A, die anderen beiden VG249 kommen
  wieder) bleibt nach DPMS/Strom-aus dunkel, auch nach langer Abwesenheit (Nutzer). Das Hotplug-POST_EVENT (Index 1)
  kommt an und trifft die CPU-RM-Subdevice-Action („actions on 1“), aber NVKMS ruft danach nie
  `NV0073_CTRL_CMD_SYSTEM_GET_HOTPLUG_UNPLUG_STATE` (0x73012c) und macht kein Link-Training (`DP_CTRL` 0x731343) –
  erst `xrandr --off/--auto`. Also läuft `ReceiveHotplugEvent` (NVKMS 615 `nvkms-rm.c:1805`, CALLBACK_EX auf dem
  Subdevice, Action REPEAT) nicht. Diagnose-Trace `wip/hotplug-trace-v3` `4a64dc93` (Ziel-Prüfung je Action, Treffer
  im Ereignis-Table, CALLBACK_EX-Ausführung), in `wip-rebase3`. Nächster Lauf: `nvd23` (und `nvd19`).
  **nvd23 mit Trace (2026-12-18, Repo `b968941f`):** einzige Action für Index 1 ist `(c1d00000, 0x10013)` =
  NVKMS' Display-Objekt (RG_SEM, Index 1 im Display-Namensraum), „target 0“; die Subdevice-Action für HOTPLUG fehlt.
  Ursache: die CPU-RM-Action nach weitergeleitetem SET_NOTIFICATION wurde nur bei vorhandenem GSP-Route-Mirror
  eingetragen; nvidia-modesets Subdevice (Kernel-Client) hat keinen. Fix auf `pr/gsp-rc-clients-v3` (v3-2d, kein PR)
  `subdevice_gpu`: Mirror, sonst `node.classes` (Kind Subdevice), gemergt in `wip-rebase3` (`41451921`), Gates
  angestoßen. Nebenbei: die Trace-Zeile „subdevice actions on“ zählt auch Display-Actions (irreführend, aufräumen).
  Nächster Lauf nach grünem Gate: bauen, `nvstartx`, `nvd23`.
  **nvd23 mit `dab85271` (2026-12-18): unverändert.** Die Annahme „kein Mirror“ war falsch: Subdevice `0x10002` hat
  einen (BUS_GET_INFO geht an GSP-RM), NVKMS meldet keinen „Failed to register display hotplug handler“. Echte Ursache:
  `2e06117d` (v3-2d) trug die Action in `post()` ein, das für eine von `pre()` an GSP-RM weitergeleitete Control nie
  läuft (rmapi_node kehrt bei `pre() == Some` zurück); damit wurde **keine** Subdevice-Action je eingetragen. v2
  (`b7e29455`, `wip-stuff2`) trug sie in `pre()` direkt nach der GSP-RM-Antwort ein – beim v3-Port verschoben.
  Fix `pr/gsp-rc-clients-v3` `8a74a3e6`: Eintrag in `pre()` nach `route_control_copyback` (Stock-Reihenfolge,
  `subdeviceCtrlCmdEventSetNotification_IMPL`), `d694ab7c`/`subdevice_gpu` zurückgenommen; in `wip-rebase3` `ac55ab11`.
  Gates: `pr/gsp-rc-clients-v3` 50200860201 **grün**, `wip-rebase3` 50200863123 **grün**. nvd23 von 02:16 lief noch auf `dab85271` (Modul 02:14, ohne Fix): unverändert, nur Action `10013`; „atomic“-Fehler beim startx nicht im dmesg (Xorg-seitig, Text vom Nutzer erfragt).
- **nvd23 Stock-Referenz (2026-12-18, [T] Stock 615.71.09):** DP-2 bei „strom-aus“ `disconnected`, bei „strom-an“
  wieder `connected` und Bild da; DPMS ebenso ohne xrandr. Unter nvdriver (alter Build) blieb DP-2 bei Strom aus
  `connected` – NVKMS bekam das Unplug nie, passt zur fehlenden Subdevice-Action. EDID des VG249Q5A (DP, 1.4, CTA-Ext.)
  unauffällig. Offen: nvd23 unter nvdriver mit `8a74a3e6` (Hinweis: `srcversion` deckt nur die C-Quellen ab, sagt
  nichts über den Rust-Teil). Atomic-Meldung beim startx: nicht in Xorg-/sddm-Logs, nächster Start mit `tee`.
- **Oops mit `8a74a3e6` (2026-12-18, [HW] nvidia_rs, Nutzer-PC):** beim Laden von nvidia-modeset NULL-Deref in
  `ReceiveDPIRQEvent` (kworker `nv_rs_rmapi_events_retry_fn` → `KcbQueue::dispatch`), danach Flip-Timeouts
  („atomic“-Meldungen von nvidia-drm). Ursache: jetzt erreicht GSP-RMs DP_IRQ-Post (eventData 4 B, displayId) NVKMS'
  Callback; nvdriver übergab bei < 8 B eventData NULL, Stock übergibt immer `rpc_params->eventData`
  (kernel_gsp.c:632-708). Fix `pr/gsp-post-event-target-v3` `8cd91540`: eventData-Worte allgemein, Zeiger nie NULL
  (16-B-Puffer). Achtung: die Fixes von 2d (`8a74a3e6`) und 2h (`8cd91540`) gehören bei der Umstrukturierung zusammen
  (2d allein oopst).
- **Hotplug DP-2 gelöst ☑ (2026-12-18, nvd23 auf `9ec1ed0e`):** Verhalten wie Stock, kein Oops (Legacy-Evidenz).
  Die mitgeschickten `nvstartx*.log` waren noch die alten Dateien (identisch zum Oops-Lauf).
- **#1848 CodeRabbit (2026-12-18):** „TSG-ID nach unbestätigter Alloc (Timeout) behalten“. Stock 615 tut das nicht:
  `kchangrpapiConstruct_IMPL` gibt bei jedem RPC-Fehler über `failed:` → `kchangrpDestroy` →
  `kfifoChidMgrFreeChannelGroupHwID` die grpID frei; ein NVOC-Ctor-Fehler ruft kein `serverFreeResourceRpcUnderLock`
  (kein RPC_FREE). Antwort mit Stock-Paritätsbegründung an den Nutzer gegeben, kein Code-Change.
  Gate `wip-rebase3` `f75e7dff` war rot nur in `ac_unplug_helpers` (`validate_all --offline`), ohne Bezug zu den
  Änderungen (nur `ga10x_scrub.rs`, `uvm_kchan.rs`, Handoff seit dem grünen `c9c51e02`); Re-Run zugunsten des neuen
  Laufs abgebrochen.
- **Schwarzer Bildschirm nach `nvstartx` (2026-12-17):** bekannt aus `wip-stuff2`: ohne #1206 scheitert der
  sddm-Greeter (`X_GLXMakeCurrent`/`BadAlloc`). #1206 v3: `pr/rm-share-v3` `f16774f8` (v2-Stand auf master gesquasht;
  `may_dup_from` mit Ziel-Client auch für masters `debugger_target` und die Modeset-Dup-Prüfung), Gate angestoßen,
  in `wip-rebase3` gemergt (`01d45203`). Außerdem fehlte `NV_RS_EXTRA_ARGS` in `reload_stage1.sh` (v2
  `fix/stage1-extra-args` `ca3ac437`): `pr/stage1-extra-args-v3` `0314e2b6`, gemergt (`5be57e06`); ohne das reicht
  `nvdiag` seine Modus-Parameter (z. B. `r620`) nicht weiter. **Gates grün** (`pr/rm-share-v3`, `pr/stage1-extra-args-v3`, `wip-rebase3`
  `5be57e06`, Nutzer 2026-12-17). Nächstes: Kartentest-Plan oben, beginnend mit `nvstartx`.
- **Noch nicht in v3 (Stand 2026-12-17):** HMM H1–H4 und 7a-3; `pr/guideline-cleanliness-v2` (Cleanup, für die
  Cleanup-Serie); `pr/uvm-map-confirmed-v2` (Maxwell MMU v1, nicht für die 4090); native nvidia-modeset/drm aus v2
  (bewusst nicht, Stage 1 braucht sie nicht). In master (über Fork-master) schon: #1409 Konsolengröße, #1567
  CPU-RM-Reserve, #1568 ZERO_FB_REGION. Fork-master 34 hinter upstream.
- **#1570 Upstream-Merge (Nutzer):** `review/gmc-hwmon-v2-up` `1807bf22` (upstream `c25c91a1` gemergt, Konflikt nur
  `-u`-Liste: upstream + `ga10x_hwmon_session`), Gate grün, `pr/gmc-hwmon-v2` per Fast-Forward auf `1807bf22`
  vorgespult (Nutzer). `review/gmc-hwmon-v2-up` kann der Nutzer löschen.
- **Fehler aus v3-4 (Nutzer beim Laden, 2026-12-17):** `reload_stage1.sh` lehnte die korrekte 615-Bridge ab
  („built for 615…, not a 580 release“): die aus v2 `0aba6d48` übernommene Prüfung war für den alten 580-only-Helper
  geschrieben, master (#1571) lädt auch 615. Behoben auf `pr/modeset-bridge-615-v3` `e9920064` (Prüfung nur bei
  `NV_RS_FORM=580`), nach `wip-rebase3` gemergt (`fdd5f32e`), Gate angestoßen.
- **Kartentest-Plan (2026-12-17, Nutzer baut `wip-rebase3`):** `nvr12` (CUDA, Standardlast ohne neue Parameter),
  `nvr13` (hwmon über RUSD, v3-6), `nvd18` (Display/Vsync, v3-5 NV9010), `nvd19` (Hotplug, Trace), `nvd23` (DP-2
  nach Monitor-aus), dann `nvr28` (v3-7a, neuer Fall 28: lädt mit `uvm_kchan=1 uvm_r620_faults=2`, `fault_check.py`).
  Optional `nvd28` unter Stock als Vergleich. **Nicht** `nvt24/26/27`, `nvr24/26`, `nv1hmm`, `gputest`: die setzen den
  v2-Parameter `ga10x_replayable_faults`, den v3 nicht hat (insmod lehnt unbekannte Parameter ab).
- **7a-1/7a-2 grün** und in `wip-rebase3` gemergt (Konflikte nur in Profildaten/`driver_profile.py`: telemetry +
  uvm_faults vereint, Profile neu erzeugt, `--check` sauber, `libnv_rs_kernel.a` baut). Kartentest steht aus.
- **Kartentest (Nutzer), wenn grün:** Laden mit `uvm_kchan=1` (erwartet klog „uvm kchan: built …“ und „init push
  (errno 0 …)“), dann zusätzlich `uvm_r620_faults=2` („replayable buffer registered …“); ein CUDA-Zugriff auf eine
  ungültige Adresse muss mit Cancel enden statt zu hängen.
- **7a-3 Analyse (Instanztabelle, 2026-12-17):** Ein Eintrag (`r620_faults::InstanceEntry`) braucht Instanzblock
  + Apertur, Runlist, TSG, Subcontext (`in_subctx`, `subctx_id`, `tsg_max_subctx`), ChID und „va_space“ = PDB des
  Baums für Cancel-VA. GA10x hat: `Chan.inst` (Kernel-VRAM, Apertur Vid), `chid`, TSG, Runlist
  (`objs::channel_info`), `Chan.vas`; **kein** VEID/Subcontext je Channel (nur `Tsg.subctx`). PDB: UVM-Baum
  (`find_tree(gpu_va_space)`), dessen Wurzel **standardmäßig im VRAM** liegt (`uvm_page_table_location` unset = vid),
  das master-Modell hat aber `PDB_APERTURE = Sys` fest. Nötig: (a) Modelländerung – PDB-Apertur je Eintrag (z. B.
  `Phys` statt `u64` als VA-Space-Schlüssel), (b) VEID je Channel aus `hContextShare` mitführen, (c) Einfügen bei
  UVM_REGISTER_CHANNEL / Entfernen bei Unregister, VA-Space-Ende, Client-Ende, vorher `buffer_flush` wie Stock
  (`uvm_deferred_free_object_channel`). Ohne 7a-3 bleibt Cancel-Global je Instanz (funktional, gröber).
- **7a-3 umgesetzt (2026-12-18):** `pr/uvm-r620-instances-v3` `1dbb0bd7` (auf 7a-2), in `wip-rebase3` (`adca1731`).
  Rein: UVM_REGISTER_CHANNEL eines GA10x-Kanals → `uvm_r620::channel_retained` mit `objs::uvm_instance`
  (Instanzblock Vid, Runlist, TSG-Slot, ChID; Subcontext nur GR + eigener Context-Share, `subctx` = Share-ID,
  `tsg_max_subctx` = `gr_max_subctx`, SMC-Offset 0; Stock nv_gpu_ops.c:10179-10346 [OGKM 615]); Schlüssel =
  `va_space_key` der UVM-Baumwurzel (Adresse | Bit 0 = Vid). Raus: `release_channel` (UVM), `chan_release` (RM
  frei zuerst), Baum-Ende (`remove_pdb`); bei GR danach `buffer_flush` (uvm_va_space.c:2043-2068). Modell:
  `PDB_APERTURE` fest Sys ersetzt durch `va_space_key`/`va_space_pdb`, `remove_pdb` → `(n, gr)`. Gates angestoßen.
  **Kartentest ☑ (nvr28, 2026-12-18):** Cancel-VA im VRAM-PDB 0x5ea208000, `fault_check` PASS (Legacy-Evidenz).
- **Modus 3, Analyse (2026-12-18):** master-Modell verlangt für `uvm_r620_faults=3` (`r620_faults::service_mode`)
  `uvm_managed` 1..=4 (Block-Tabelle des `managed`-Modells, 10 kLoC, S1/S4b/S5/S6, **ohne Kernelanbindung**) und
  `uvm_r620_kchan=2` (master-Name; unser 7a-1 heißt `uvm_kchan`, bool → angleichen?). nvdrivers heutiges Managed =
  „Modus 0“ (`MANAGED_RANGES`, eager 4-KiB-Seiten im Sysmem, on-demand nur auf Volta über
  `is_replayable_fault_buffer_enabled`); das Modell schließt Modus 0 ausdrücklich vom Servicing aus. Bausteine für
  den Kernel sind da: `uvm_push::tlb_invalidate_va` (Stock `tlb_batch_flush_invalidate_per_va`, depth 4 für 4 KiB,
  Membar NONE), `map_page_4k_in`, Volta-`ManagedFaultMapper`. Entscheidung Nutzer: A) master-treu `managed`-Modell
  anbinden (Modus 1 eager-Blöcke, dann S4b lazy + Modus 3), B) Abkürzung auf `MANAGED_RANGES` (widerspricht dem Modell).
- **Nutzer: Weg A (2026-12-18).** Bauplan aus `lock_order.rs` (master): eigener 13-Lock-Stack (`managed_sem`,
  64 Block-Mutexe, `pt_mutex`, kchan-Producer, Fault-IRQ …), Servicer ohne RM-Node-Lock. Vorschlag Schritte:
  7b-1 `uvm_managed`-Parameter + Modus 1 (Block-Tabelle, `managed::map_window` über `WindowTables` auf
  `SysmemPageTree`, eager Sysmem) statt `MANAGED_RANGES`; 7b-2 Non-Replayable-Shadow (`r620_nonreplay`, Voraussetzung
  von `tree_ready`); 7b-3 S4b lazy (Modus 2) + `uvm_r620_faults=3` `service_fault`; danach S5/S6. Service-Lock
  vorerst weiter der RM-Node-Lock (dokumentierte Abweichung wie 7a), Lock-Split später eigener Schritt.
- **Nutzer (2026-12-18): Managed-Stack/Modus 3 zurückgestellt**, bis #1556 (bzw. der angekündigte S4–S7-Stack)
  sichtbar ist. Fokus jetzt: Schluss-Review der fertigen v3-Branches (2.6) → kleine, geordnete PRs.
- **Schluss-Review Gruppe 1 (kleine Einzelfixes, 2026-12-18):** 8 Branches gegen upstream master `5f5be83e`
  (44 Commits weiter): alle konfliktfrei, nichts davon upstream, upstream-Änderungen an denselben Dateien sind andere
  Themen. `check/<name>-v3` = upstream master + `review/general` + PR-Kopf, volle Gates angestoßen.
  Befunde: (1) **keiner der Commits hat Sign-off** (vor der Erlaubnis entstanden) → Umschreiben nötig (Force-Push auf
  noch nicht eingereichte `pr/*-v3`, Freigabe Nutzer); (2) `pr/rm-share-v3` ist #1206 von **Will Sparks** gesquasht,
  Autorschaft fehlt im Commit → Autor wiederherstellen/Co-authored-by; #1206 ist sein offener PR (Abstimmung);
  (3) `pr/ga10x-gmcapi-boot-v3` = ältere Bündelung von boot-refusals + hs-binary-deadline → verwerfen.
- **Gruppe 1, Nutzerentscheide (2026-12-18):** (1) Force-Push erlaubt → 7 Branches mit Sign-off neu signiert (Bäume
  byte-gleich, `--force-with-lease`): boot-refusals `b88f4468`, firmware-initfs `f92c9c31`, hs-binary-deadline
  `7d450d82`, gsp-route-binapi `cdaaa908`, rmapi-free-no-alloc `bc766960`, rmapi-internal-children `03667520`,
  stage1-extra-args `8a1509ae`. Ein zweiter Force-Push (Beispielzeile im stage1-Commit) wurde vom Klassifikator
  geblockt → bleibt, PR-Text nennt `gsp_route_trace=1`. (2) `pr/rm-share-v3` wartet: wenn er unser einziger offener
  Fix-PR ist und #1206 noch offen, als Stack auf #1206 (Draft) einreichen, sobald #1206 gemergt ist; Autor Will Sparks
  dann wiederherstellen. (3) `pr/ga10x-gmcapi-boot-v3` verworfen. PR-Texte: `wip/pr-texts-group1.md`
  (Reihenfolge: 1–6 unabhängig, 7 internal-children nach 5). Gates `check/*-v3` laufen (rm-share abgebrochen).
- **Gates Gruppe 1 rot (2026-12-18), nur Job „offline python tests (py3.12)“**, alle anderen grün (fmt/clippy/tests,
  Modulbau, QEMU EDU ±IOMMU, validate_all --offline). Ursache upstream: #502 (`a818b1ff`) lässt `install.sh`
  `tools/stage_ad102_firmware.sh` einbinden, der bwrap-Test `test_install_pre_gsp_firmware.py` kopiert es nicht → 14
  Fälle. Master-Bug: Fix `pr/test-install-stage-ad102-stub` `649efb54` (Stub wie für extract_gv100), Gate
  `check/test-install-stage-ad102-stub` angestoßen; PR-Text als Nr. 8 in `wip/pr-texts-group1.md`.
- **Upstream master `0ec167a0` (2026-12-18, +3 CI-Commits, u. a. #1909 Workflow-Security-Policy):**
  `review/general` daran angepasst (`0ec21cb5`, Konflikt nur `build.yml`: Bubblewrap-Schritt + Policy-Check beide
  behalten), Gate angestoßen. Test-Fix-PR: `review/test-install-stage-ad102-stub` `d10d79c3` (master gemergt,
  Sign-off im Merge), `check/…` `11825bcd`; nach Grün FF von `pr/test-install-stage-ad102-stub`. Gruppe-1-Checks
  liefen noch auf `5f5be83e`; beim Öffnen ggf. derselbe master-Merge über `review/`.
- **Gruppe-1-Gates mit Test-Fix (2026-12-18):** grün: gsp-route-binapi, ga10x-firmware-initfs; rot nur
  `validate_all --offline` Schritt `ac_unplug_helpers` (rmapi-internal-children, ga10x-hs-binary-deadline) – derselbe
  flackernde Test wie 2026-12-17 (`tests/vm/test_ac_unplug_log_helpers.sh`, ~50 sleep/timeout, systemd-Units), ohne
  Bezug; fehlgeschlagene Jobs neu angestoßen. master-Bereinigung: Test entflackern bzw. `validate_all` das Schritt-Log
  bei FAIL ausgeben lassen. Test-Fix: `review/…` grün, `check/…` und `review/general` laufen (FF nach Grün).
- **Gruppe 1 alle Gates grün (Nutzer, 2026-12-18)**; vor dem Öffnen upstream master `0ec167a0` in die 7 Branches
  gemergt (Sign-off im Merge, FF-Push): boot-refusals `2c216ffd`, firmware-initfs `f76985b7`, hs-binary-deadline
  `781dd0ee`, gsp-route-binapi `8cd4d9de`, rmapi-free-no-alloc `12963999`, rmapi-internal-children `92737330`,
  stage1-extra-args `486353eb` (Delta zu den Checks: nur 3 CI/Doku-Commits von upstream). Test-Fix-PR auf `d10d79c3`.
  Bereit zum Öffnen (Nutzer), Texte `wip/pr-texts-group1.md`.
- **PRs geöffnet (Nutzer, 2026-12-18):** Test-Fix = **#1919** (security-scan rot: Dependency-Review 403 Forbidden bei
  Fork-PRs, Upstream-Workflow #1855, advisory; Kommentartext dem Nutzer gegeben). CodeRabbit zu boot-refusals:
  Scrubber-Image bei fehlgeschlagenem `run` nicht freigeben (wie `fwsec_frts`, `free_all` bei `fini`) → Fix
  `review/ga10x-boot-refusals-v3` `da32f939`, Gates review + `check/…` `b41682ad` laufen; nach Grün FF.
- **CodeRabbit hs-binary-deadline (2026-12-18):** (a) Waits mit absolutem Ende (`poll_sleep_until`), (b) gestarteter
  Handoff behält eigene GPU_TIMEOUT_US (kein Transportverlust durch Drain-Deadline). Fix `review/ga10x-hs-binary-deadline-v3`
  `09fa3d79`, `check/…` `81b1e87e`, Gates laufen; PR-Text Nr. 3 angepasst (Nutzer muss ihn im PR ersetzen).
- **CodeRabbit stage1-extra-args (2026-12-18):** Zeilenumbrüche als Trenner; Extras vor dem Abbau gelesen, Namen der
  festen Parameter/Release-Selektoren abgelehnt (`-`/`_` gleich). Fix `review/stage1-extra-args-v3` `e310803b`,
  `check/…` `48b4aff3`, Gates laufen; PR-Text Nr. 6 angepasst.
- **hs-binary-deadline, CodeRabbit Runde 2 (2026-12-18):** Architektur-Finding trifft den Ansatz selbst: GSP-RM hat
  sich bei EXEC_HS_BINARY schon suspendiert (`wait_processor_suspend` → reset → load → start_cpu → halt →
  core_resume, gsp_gmc.rs:2003-2058); jede Deadline-Ablehnung mitten im Datensatz (auch vor SEC2-Start) lässt GSP
  hängen → Transport weg (ENODEV, bei GSP_INIT keine GPU). Stock (`kgspLoadAndExecuteHsBinary_GA102`) hat keine
  Deadline, nur je Schritt GPU_TIMEOUT_DEFAULT. Einzig sichere Varianten: wie Stock (PR zurückziehen) oder Datensatz
  außerhalb des RPC-Waits abarbeiten (eigenes, größeres Thema). Empfehlung: PR schließen. Entscheidung Nutzer.
  stage1-extra-args: `check/` zweimal rot nur `ac_unplug_helpers`; lokal nicht reproduzierbar (kein User-systemd,
  rc 77).
- **Nutzer (2026-12-18): hs-binary-deadline-PR schließen, Stock-Verhalten behalten.** In `wip-rebase3` per Revert von
  `14906d55` zurückgenommen (Gate angestoßen). `pr/ga10x-hs-binary-deadline-v3`/`review/…` bleiben als Referenz.
  PR-Text Nr. 3 entfällt. Möglicher späterer Ansatz (eigenes Thema): EXEC_HS_BINARY außerhalb des RPC-Waits.
- **CodeRabbit firmware-initfs (2026-12-18):** `vfs_path_lookup` (privat bis 6.6) → `file_open_root()` (wie der
  Loader, ab 5.15 mit `struct path`), Öffnen + S_ISREG; `firmware_class.path` im Loader-Blick gelesen; Doku relative
  Pfade ab 7.3; Live-Test: Standardverzeichnisse entscheiden trotz unbekanntem cwd, mehrdeutige Versionsprüfung als
  „indeterminate“ gemeldet (auch in run_live_control). `review/ga10x-firmware-initfs-v3` `2f03ec98`, `check/…`
  `2ba9b45b`, Gates laufen; PR-Text Nr. 2 angepasst.
- **CodeRabbit rmapi-free-no-alloc (2026-12-18):** übersprungenes internes Kind nach erfolgreichem Konstruktor →
  Pending-Free-Platz für Objekt + INTERNAL_PER_REQUEST Kinder vor dem Konstruktor reserviert. Fix
  `review/rmapi-free-no-alloc-v3` `ef5a0d5a`, `check/…` `efa63f2e`, Gates laufen. Zweites (unverifiziertes) Finding
  zur Abbau-Reihenfolge über Tiefe 16: keine Regression (Nachfahren blieben vorher in der Tabelle), Antworttext.
  Achtung: Nr. 7 (internal-children) danach auf neuen Kopf ziehen (Überschneidung erwartet).
- **Stand 2026-12-18 nachmittags:** FF erledigt: boot-refusals `da32f939`, hs-binary-deadline `09fa3d79` (PR wird
  geschlossen), stage1-extra-args `e310803b`, firmware-initfs `2f03ec98`. Neue Runden: free-no-alloc rustfmt
  `fb39deed`; stage1 Release-Selektoren immer geschützt + Anführungszeichen/Backslash abgelehnt `35965a5e`;
  firmware-initfs O_NONBLOCK, `firmware_class.path` nur von sysfs (SYSFS_MAGIC, Rückfall auf Aufrufer-/sys), Python
  „unbekannt“ statt Aufrufer-Wert `601da347`. Ein Wächter (`ffwatch.sh`) setzt alle drei FFs bei Grün.
- **stage1-extra-args umgebaut (2026-12-18):** Sperrliste → Erlaubnisliste `RS_EXTRA_ALLOWED=(gsp_route_trace
  open_trace)`, Wert 0/1/Y/N, vor dem Abbau geprüft; Retry/Rollback-Änderungen zurückgenommen (Laden wie master).
  `review/…` `c7fcd3dc`, Gates laufen, Wächter FF. **Folge für wip-rebase3/7a:** nvdiag nutzt
  `uvm_kchan=1 uvm_r620_faults=2` über NV_RS_EXTRA_ARGS → 7a-Branches müssen ihre Schalter in RS_EXTRA_ALLOWED
  eintragen, bevor dieser Stand nach wip-rebase3 kommt. PR-Titel Nr. 6 geändert.
- **free-no-alloc Runde 2 (Nutzer: Nr. 5 selbst reparieren):** `reserve_internal_children()` (Slab-Plätze +
  Listenplatz, sonst 0 Kinder, nie Ablehnung der ganzen Allokation) von Nr. 7 nach Nr. 5 verschoben; Pflaster
  `ef5a0d5a` ersetzt. `review/rmapi-free-no-alloc-v3` `527a4090`; Nr. 7 darauf gemergt `3ed6ec0a` (behält Rollback
  bei nicht einfügbarem Kind + `keeps_internal_child`). Gates laufen, Wächter FF für beide.
  `mirror_gsp_placeholder` hat in master keinen Produktionsaufrufer (nur gpu_tests) → Antwort entsprechend.
  firmware-initfs: initialer PID-Namespace per Inode (`c1bc8e59`), Wächter läuft.
- **Gruppe 1, Stand Abend 2026-12-18 (alle FF gesetzt):** #1919 `d10d79c3`, boot-refusals `da32f939`,
  firmware-initfs `7c161d86`, stage1-extra-args `c7fcd3dc` (Erlaubnisliste), free-no-alloc `8c4160ee`
  (Kinderplatz nach Slab-Hinweis, Listenplatz vor Wachstum), internal-children `61465922`, gsp-route-binapi
  unverändert, hs-binary-deadline wird geschlossen. Offen: `ac_unplug_helpers` flackert wiederholt (5×) →
  master-Fix: `validate_all.sh` soll bei FAIL das Schritt-Log ausgeben.
- **#1848 vs. upstream #1911 (2026-12-18):** Upstream hat `ad128cba` (#1911, ChrisMythos) gemergt: dasselbe 0x63
  anders gelöst – GSP-RM vergibt TSG-IDs selbst (internalFlags 0, `tsg_ids`-Bitmap entfernt, kchan TSG 0). Stock 615
  (`kernel_channel_group_api.c:124` löscht, `:445-455` setzt für GSP-Client TSG_ID|VALID mit CPU-RM-grpID) = #1848.
  Upstream-Merge in #1848 nicht gemacht (Konflikte = gegensätzliche Ansätze). Entscheidung Nutzer: #1848 schließen
  (+ Issue zur Stock-Abweichung) oder auf master neu (kehrt #1911 um, Abstimmung nötig).
- **Nutzer (2026-12-18): #1848 schließen.** Abschlusskommentar + Issue-Text (Stock-Abweichung von #1911) gegeben.
  Folge: 7a-Branches (`uvm-kchan`, `uvm-r620-*`) nutzen `take_tsg_id` aus #1848 → beim nächsten Nachziehen auf den
  master-Ansatz (TSG 0, GSP-RM vergibt) umstellen. `wip-rebase3` behält vorerst #1848.
- **Danach:** Modus 3 / H1–H3.

### 2.7 Später: Regeln für schnell wechselnden Code, dann Cleanup-Serie (Nutzer, 2026-12-16)

Noch nicht beginnen. Reihenfolge: erst die eigenen PRs (Schluss-Review 2.6), dann
1. **Strukturierte Arbeitsweise / Revision von AGENTS.md:** Regeln, die das Pflegen von schnell änderndem Code
   erleichtern (zuerst für uns selbst, später eventuell als Vorschlag upstream). Anknüpfungspunkte aus v3: Stock-Fakten
   aus extrahierten Daten statt Handtabellen (RPC-Profile + Konsistenztests), Release-Unterschiede über Profildaten bzw.
   Record-Form statt Versionsvergleich, ein gemeinsamer Helfer statt Zweitkopie (§4), Belege [OGKM] mit Release und
   Zeile im Commit.
2. **Komplettscan des Codes** gegen Stock und diese Regeln.
3. Daraus eine **Cleanup-Serie** in thematischen Teilbereichen (je klein genug für CodeRabbit).

### 2.6 Kandidaten für den Schluss-Review (Umstrukturierung)

- v3-2a: Testfix `99f08ed0` in den 2a-Commit falten; die beiden Codec-Korrekturen (`TRIGGER_BUGCHECK`-Markierung,
  Funktion 58) eventuell als eigener kleiner PR vor 2a.
- v3-2b/2c: die Merge-Commits (2a → 2b → 2c) linearisieren; je PR auf den dann gemergten Vorgänger rebasen.
- v3-1: `pr/ga10x-hs-binary-deadline-v3` und `pr/ga10x-boot-refusals-v3` sind durch `pr/ga10x-gmcapi-boot-v3` ersetzt
  (löschen).
- Kleine Themen aus #1589 (GOT-Prüfung in `check_kernel_module.py`, Doku `gsp_abi`) und das Nachziehen von
  `references.json` in master: je eigener kleiner PR oder zu einem passenden Branch.
- Vergleich „erstes Profil gegen 580“ (#1597): mit dem letzten Event-Stück (nach 2d/2e/2h) zusammen.
- v3-2c/2d: 2d baut `rc_set_error_notifier` (2c) zu `rc_triggered` um; im Schluss-Review eventuell als ein PR
  „RC_TRIGGERED: CPU-RM-Hälfte wie Stock“ oder 2c vor 2d belassen (CodeRabbit-Größe abwägen).
- **master-Bereinigung (gefunden):** Codec `TRIGGER_BUGCHECK` als 580 markiert, Funktion 58 falsch benannt (in v3-2a
  behoben); `references.json` veraltet (48 zitierte Funktionen fehlen); 580-RCs wurden an keinen Client zugestellt
  (in v3-2d); Actions für Nicht-Non-Stall-Indizes fehlten CPU-seitig (in v3-2d); Free konnte mangels Speicher
  Ressourcen auslassen und interne Kinder wurden still übersprungen (v3-5a/5b); `slab::free_slots_capped` ist nach 5b
  ungenutzt (entfernen).
- v3-5c ist mit ~1000 Zeilen ohne Tests groß; Edge-Zählung (ga10x_events + `seen_edge`) wäre als 5d abtrennbar, wenn
  CodeRabbit es verlangt.

Offene Upstream-PRs #1589/#1596/#1597: Vorschlag, durch die v3-2-Stücke zu ersetzen; #1570 bleibt (approved, Nutzer
2026-12-16), `pr/gmc-hwmon-v3` entfällt im Schluss-Review, sobald #1570 in master ist.

## 3. Was auf der Karte läuft [HW]

Stand und Belege: Branch `evidence` (JSON je Lauf); bis 2026-12-19 `legacy/WIP_EVIDENCE-wip-rebase4-2026-12-19.md` dort. Mit dem Neuaufbau ist jeder [HW]-Beleg **neu zu belegen**; vorher belegt auf
`wip-stuff2` (Compute 615, H0/H2/H3e, Stage-1-Desktop, Vsync, OpenGL ohne root, CUDA im Desktop, mpv-Vulkan,
VDPAU/NVDEC/NVENC, hwmon, Entladen).

## 4. Phasenplan (Nutzer, 2026-12-21; ersetzt `wip-stuff2` §5 „615, dann 620, dann 621“)

Ziel: Research mit 615 abschließen (Evidenz „alles passt“), dann auf **621.73.03** wechseln (620 entfällt als eigene
Stufe; bleibt Basis von 621 in der Profilkette), dort alles belegen und als Daily Driver nutzen. Querschnitt: neue
Profile so leicht wie möglich anlegen und einbinden.

| Phase | Inhalt | Stand |
|---|---|---|
| 1 | Upstream-Basis 615 (Profile, GMCAPI-Boot, RMAPI/UVM 615, Bridge #2020, kchan #2021, r620 #2071, Events #1992, hwmon #1570, Stage-1-Skripte, #1924) | ☑ 2026-12-21 |
| 2a | Rest-PRs Stage 1: eröffnet 2026-12-21 #2137 vblank-v5, #2138 internal-children-v5, #2139 rc-notifier-v5, #2140 instances-v6, #2141 user-copy (an Relay übergeben); #2138 und #2141 am 2026-12-21 gemergt; danach Event-Kette rc-clients → post-event-target → first-profile → disp-event-actions je nach Merge (nach rc-notifier neu schneiden), Folge-PR #1992; fremd: rm-share #1206 (Pflicht für sddm), #2017 | ◐ 3 offen (#2137, #2139, #2140), 4 warten |
| 2b | Lücken Stage 1 615: HMM H1–H4 neu auf master (`review/uvm-hmm-h4`, Stand 12-15) + H5; Suspend/S3; Compute-Reste 615-2 (Stand prüfen); Follow-ups #2020/#2071 mit Stage-1-Bezug | ☐ |
| 2c | Evidenz Stage 1: `nvsuite` auf reinem master-Build (alle Fälle inkl. kchan/r620, HMM, Suspend, Spur-A2), `docs/PARITY_AND_UNLOCKS.md` 615 auf [HW] | ☐ |
| 3 | Stage 2 615: nativer `nvidia_rs_modeset`/`nvidia_rs_drm` für die 615-Form, nvkms-ABI als Profildaten, `pr/drm-removal`, Installer-Stage-2, Evidenz (`nvt29`, nvsuite Stage 2) | ☐ |
| 4 | Profilwechsel 621.73.03: Stock-621 installieren, Trial, nvsuite Stage 1 + 2, PARITY, Daily Driver | ☐ |
| Q | Neue Profile leicht: Skripte release-frei (`desktop_release.sh`, `reload_stage1.sh`, `ada_single_gpu_trial.sh` kennen nur 580/615), nvsuite-Erwartungen je Profil, Checkliste „neues Profil“ bis Evidenz in `docs/DRIVER_PROFILES.md`, Stage-2-ABI von Anfang an je Profil | ☐ |

Priorität (Nutzer, 2026-12-21): erst die 9 PRs aus 2a durchbringen; Q1 (Skripte release-frei) nur in Wartezeiten.

Profilstand master 2026-12-21: 615.71.09, 620.85.02, 621.73.03 eingebaut, `open_items` 0 in allen; 620.85.02-Bericht
38 zu portierende Punkte (alle in `reviewed.json` geschlossen), 621.73.03 gegen 620 keine eigenen. Auf dem Silizium
belegt ist nur 615.

## 5. Fakten für die Arbeit am Code

- Neue `#[no_mangle] nv_rs_*`-Exports in die `-u`-Liste in `src/nvidia/Makefile`.
- Kernel-Code: Stack ≤ 1024 B, kein Floating Point, kein `memcpy`/`memset`/`memmove`/`memcmp` (String-`==`/`match`
  erzeugt `memcmp` über die GOT, `copy_within` `memmove`; stattdessen `le::idx::{copy, zero, fill, eq, copy_within}`
  bzw. `gsp_event::name_eq`). Große `Copy`-Structs per Wert erzeugen `memcpy` (Beispiel #1206: `Resource` mit zwei
  16er-Listen).
- Profile `src/nvidia/src/profile/v*.rs` und der Block `// BEGIN profiles` … `// END profiles` sind generiert; neue
  Fakten in `tools/gmc_facts.py`, Review-Entscheidungen in `analysis/driver-profiles/<rel>/reviewed.json`.
  Release-Unterscheidung nur über Profildaten oder Tabellenzeilen.
- Stock-Status: INVALID_ARGUMENT 0x1f, INSUFFICIENT_PERMISSIONS 0x1b, INVALID_PARAM_STRUCT 0x3a, INVALID_STATE 0x40,
  NOT_SUPPORTED 0x56, STATE_IN_USE 0x63.
- Maschine des Nutzers: RTX 4090 (AD102, `0000:0d:00.0`), einzige GPU und Anzeige; Void Linux, Kernel 7.3.1, IBT an,
  `CONFIG_MODVERSIONS` aus, X11; installiert 615.71.09. Kernel 7.x: Firmware-Prüfung über `userspace_init_fs`, nicht
  `init_task.fs` (Fix im #863-Branch).

## 6. Nebenprojekt: Bring-up-Testsuite (Idee des Nutzers, 2026-12-14)

Ziel: aus `wip/nvdiag.sh` und den Hilfsskripten eine Testsuite machen, die die Prüfungen nach und nach selbst
durchgeht, **möglichst ohne Neustarts**, und am Ende ein maskiertes Sammelarchiv mit einer Übersicht liefert. Gedacht
auch für andere Leute beim Bring-up auf ihrer Karte (nicht nur RTX 4090/Void). Noch nicht begonnen; bis dahin gilt
weiter `nvdiag.sh` mit den Aliasen (§1).

- **Reihenfolge nach Kosten:** (1) im laufenden Desktop ohne Neuladen (heute 13, 17, 18, 19, 23, 24 und 12 unter
  nvdriver; 17, 18, 19, 22, 23, 24 auch unter Stock als Vergleich); (2) Neuladen aus dem Desktop ohne Neustart
  (`reload`, heute 12, 13, 24); (3) Konsole mit **einem** Neustart am Ende für alle Konsolen-Fälle zusammen (heute
  `tty "<Liste>"`, z. B. 10, 11, 14, 15, 21); Suspend und Entladen (20, 21, 22) zuletzt.
- **Fortsetzen nach Neustart/Reload:** Zustandsdatei (welche Stufe, welche Fälle erledigt, Build/srcversion), damit
  ein Aufruf nach dem Neustart dort weitermacht; jeder Fall prüft vorher, dass das geladene Modul der erwartete Build
  ist (`nv_env`-Warnung heute).
- **Werkzeuge erkennen, Ersatz wählen:** je Prüfung die verfügbaren Programme feststellen und SKIP statt FAIL, wenn
  eines fehlt; Ersatzwege wie heute in Fall 17 (ffmpeg, sonst mpv; `nvd17 mpv` zusätzlich). Ebenso `vdpauinfo`,
  `vulkaninfo`, `glxinfo`, `glmark2`, Python-ctypes für CUDA.
- **Ergebnisformat:** jede Prüfung `OK/FAIL/SKIP/INFO` mit Messwert und Sollwert, Ergebnis je Fall `RESULT`; eine
  Gesamtübersicht (Fall, Treiber, Build, Ergebnis). Stock-Lauf derselben Suite als Vergleichsbasis.
- **Prüfungen messen, nicht nur laufen lassen:** bitgleich wo möglich (NVDEC gegen Software, CUDA-Rundlauf),
  sonst mit Schwelle (PSNR nach Bildindex, Vsync-FPS). Messmethode vorher mit einem bekannten Fall prüfen (Lehre aus
  der ersten PSNR-Messung, s. Logbuch 2026-12-14).
- **Sicherheit:** UUID-Maskierung vor jeder Ausgabe und im Archiv (beide Formen, mit und ohne Bindestriche);
  Gesundheitsprüfung (Taint, D-Prozesse) vor und nach jedem Fall, Abbruch statt Weitermachen bei einem D-Prozess;
  Neustart nur über den bestehenden Weg (`nv_reboot`, bei hängendem Treiber sysrq).
- **Entschieden (Nutzer, 2026-12-14; vorerst nur Notizen, nichts bauen):**
  - **Ort:** upstream unter `tools/`.
  - **Keine Konfigurationsdatei:** nichts Maschinenspezifisches fest einbauen (heute `/home/gee`, PCI-Adresse,
    sddm/runit), sondern selbst ermitteln: Benutzer und Sitzung (`DISPLAY`/`XAUTHORITY` aus der laufenden Sitzung),
    GPU über sysfs/`lspci`, Pfade relativ zum Repo. Möglichst allgemeine Werkzeuge ohne feste Anbindung; wo etwas
    unbedingt eine Abhängigkeit braucht, mehrere Fälle abdecken (z. B. Init-System: systemd, runit, OpenRC, sysvinit;
    Display-Manager: sddm, gdm, lightdm, keiner).
  - **Ausgabe:** Englisch.

## 7. Logbuch (neueste oben)

### 2026-12-16
- **Neuaufbau v3 begonnen.** `wip-rebase3` von `master` `48190952`, `wip-tools` gemergt (`3697581d`). Inhaltsprüfung aller
  v2-Branches gegen master (je Hunk und je Thema): nur `desktop-boot` ganz in master (#1571); GSP-RPC-Stapel überschneidet
  sich mit #1205/#1536/#1542/#1626; HMM ist in master nicht angebunden (nur `uvm/hmm.rs`-Modell von 2026-11-30, #1232,
  #1556, #1230 als Bausteine).
- **v3-1a–d geschnitten** (2.1), Gates angestoßen; v2-Fehler in 2.2, Zurückgestelltes in 2.3.
- **Regel Nutzer:** thematisch Zusammengehöriges darf zusammengelegt werden (Strategie). Angewandt: v3-1b + v3-1c →
  `pr/ga10x-gmcapi-boot-v3` (`abebdcb6`), Gate angestoßen. v3-2b nimmt den Vergleich des ersten Profils (#1597) mit auf.
- **Gates (Nutzer):** v3-1a, `pr/ga10x-gmcapi-boot-v3` (und seine Einzel-Branches), v3-1d grün → in `wip-rebase3`
  gemergt. v3-2a/2b rot nur durch eine falsche Zusicherung in meinem v3-2a-Test (ECC-Ack hat keine Nutzdaten-Struktur);
  Fix `99f08ed0`, per Merge nach 2b (`fc66b518`) und 2c (`7e626693`), Gates neu.
- **Vorfall (Agent):** Der Merge von v3-3 nach `wip-rebase3` hatte einen Konflikt; mein Skript hat danach mit
  `git commit -a` trotzdem committet und gepusht (`160d7138` mit Konfliktmarkern in `gsp_route.rs`). Ohne Force-Push mit
  `c1c3b43b` aufgelöst (beide Blöcke behalten), Gate neu. **Regel:** nach `git merge` den Rückgabewert prüfen und bei
  Konflikt abbrechen; nie `commit -a` im selben Schritt wie ein Merge.
- **v3-6 geschnitten** (`pr/gmc-hwmon-v3`), Gate angestoßen. **Entscheidung Nutzer:** #1570 (`pr/gmc-hwmon-v2`)
  bleibt unverändert: [HW]-Beleg nachgereicht, Merge-Konflikt eingereicht, CodeRabbit hat approved. v3-6 dient nur
  `wip-rebase3` (Stand auf aktuellem master), kein eigener PR; nicht an `pr/gmc-hwmon-v2` rühren.
  v3-5 grün (alle drei) und in `wip-rebase3` gemergt (`07ef6c19`), Gate angestoßen.
- **v3-5 geschnitten** (5a/5b/5c, siehe 2.4), Gates angestoßen. Stock geprüft [OGKM]: `resource_list.h` NV9010
  615=620 (Parents Device/Subdevice, kernel-privilegiert); `vblcbConstruct/Destruct_IMPL` 615=620, nur
  `vblcbCtrlSetVBlankNotification` ändert sich in 620 (Interrupt-Zustand neu einlesen) – Control ist nicht
  implementiert (nvidia-modeset ruft ihn nicht). Edge-Filter begründet mit `PERSISTENT | SPECIFIED_VBLANK_NEXT` und
  ISR-Bearbeitung (`kernel_head.c:145`). Eine Abweichung, im Code genannt: unter NV9010 keine Kinder. §4-Fund in v2
  behoben (`copy_from_slice` in `refuse_forward_onto_reservation`, jetzt `set_word`). `pr/modeset-bridge-615-v3` grün und
  gemergt; `wip-rebase3` grün (Nutzer).
- **v3-4 geschnitten** (`pr/modeset-bridge-615-v3`, 6 Commits), Gate angestoßen. Nicht darin (eigene Themen, später):
  native nvidia-modeset/nvidia-drm aus v2 (`68ff943e`, `6059f7fa`, `b8a26f39`, `5287ae56`, `b9d81efb`, `03728262`,
  `4ef7ac6d`, `2a8bd408`, `dd25e196`; Überschneidung mit master #1566) – für Stage 1 (Stock-Module) nicht benutzt.
- **v3-3 geschnitten** (`pr/disp-event-actions-v3` `6a0b4130`), Gate angestoßen. Änderung für den Kartentest: RG_SEM
  (Vblank von nvidia-drm über NVKMS) und WIN_SEM gehen nur noch an Display-APIs, deren Action NVKMS gesetzt hat.
- **v3-2 abgeschlossen** (bis auf Gate): `pr/gsp-rpc-first-profile-v3` `2fc24e7f`. Die v3-2-Serie ersetzt #1589, #1596,
  #1597 vollständig (2a Profile, 2b Decoder + Aktionen, 2c RC-Notifier, 2d/e RC an Clients + Actions, 2h POST_EVENT,
  erstes Profil). Nächstes Code-Stück laut 2.4: v3-3 (NvDispApi `0xc3700901`, auf v3-2).
- **`wip/hotplug-trace-v3` grün** (Run 49921340633) und in `wip-rebase3` gemergt (`e8857adb`; Diagnose, kein PR).
  **Nächster Kartentest (Nutzer)** auf `wip-rebase3`: Repo umstellen (`git fetch && git checkout wip-rebase3`, bisher
  `wip-stuff2`), `nvbuild`, laden (`nvr12` aus dem Desktop: Reload + CUDA), dann `nvd18` (Display, Vsync), `nvd19`
  (Hotplug, Trace schaltet der Fall selbst ein), `nvd23` (DP-2 nach Monitor-aus). Erster [HW]-Lauf auf dem v3-Stand.
- **Gates grün:** `pr/gsp-post-event-target-v3` Run 49920396896 → in `wip-rebase3` gemergt; `wip-rebase3` `fa2e9ff5`
  (bis v3-2d/e) Run 49846529463. `wip/hotplug-trace-v3` läuft noch (Run 49921340633), Merge folgt bei Grün.
- **Hotplug-Trace neu auf v3** (Nutzer: „hol den Trace-Commit nach wip-rebase3“): `wip-stuff2` `8883b2e3` ließ sich
  nicht picken (sitzt auf dem v2-Zustellcode aus #1589). Dieselben Trace-Zeilen auf v3 neu gebaut:
  `wip/hotplug-trace-v3` `a9b320c8` (auf v3-2h, kein PR, nur `gsp_route_trace=1`), Gate angestoßen. Kommt **zusammen mit
  v3-2h** nach `wip-rebase3`, sobald beide Gates grün sind (Merge von `wip/hotplug-trace-v3` bringt 2h mit). Danach
  Kartentest nvdiag 19/23 mit `gsp_route_trace=1`: Anlass nvdiag 19 (Abziehen kommt nicht an) und nvdiag 22
  („SET_NOTIFICATION not routed (no GSP-RM object)“ für das nvidia-modeset-Subdevice `10002`/`c1d00000`, danach
  „Failed to disable hotplug notifications (error 0x1)“). Vermutung [ANN]: Ursache liegt vor der Zustellung (GSP-RM wird
  für Hotplug nicht scharfgeschaltet, weil das Subdevice keinen GSP-RM-Mirror hat).
- **v3-2h geschnitten** (`pr/gsp-post-event-target-v3` `3402611e`), Gate angestoßen. **Kartentest nötig** [HW]: die
  Zustellung von GSP-Events an Clients ändert sich (Display/Hotplug: `nvd18`, `nvd19`; Vsync: `nvd18`; CUDA: `nvd12`),
  weil `bNotifyList`-Posts jetzt an alle Subdevices mit Action gehen und hEvent-0-Records verworfen werden. Testlücke
  [OFF]: kein eigener Kernel-Unit-Test für die Listenziele (braucht GpuClasses-Einträge für Subdevices); bestehender
  Test auf Stock-Verhalten angepasst.
- **Gates grün (Nutzer):** `pr/gsp-rc-clients-v3` Run 49845413723 → gemergt `ee0bd93a`; `wip-rebase3` `c4434ce4`
  (mit v3-2a–c) Run 49843882418.
- **v3-2d+e geschnitten** (`pr/gsp-rc-clients-v3` `2e06117d`), Gate angestoßen. Offen/abweichend: Notifier-Speicher des
  Subdevice (`SET_MEMORY_NOTIFIES`) wird bei RC_ERROR nicht gefüllt; Bearbeitung im nächsten Event-Pass statt im Drain.
- **v3-2a–c grün** (Runs 49842669946/49842675895/49842683917) und in `wip-rebase3` gemergt (`c91517b9`, `6a060d64`,
  `d785a75b`); Gate `wip-rebase3` `e32c5e4b` (v3-1) grün (Run 49842787947).
- **v3-2d Befund [OGKM 615/580]:** `krcErrorNotifyClients_KERNEL` = je Kanal im Scope (Kanal/TSG): Events des
  Error-Context-DMA (`notifyEvents`, Index 0), sonst (erst ab 615) `kchannelNotifyEvent(rcNotifierIndex)` der Kanalklasse;
  dann `gpuNotifySubDeviceEvent(NV2080_NOTIFIERS_RC_ERROR, info32 = exceptType, info16 = partitionAttributionId)`.
  Letzteres prüft die **CPU-seitigen** `pSubdevice->notifyActions` (DISABLE/SINGLE/REPEAT; SINGLE wird zurückgesetzt).
  Stock `subdeviceCtrlCmdEventSetNotification_IMPL` leitet SET_NOTIFICATION als FW-Client an GSP-RM weiter **und**
  führt die Action selbst (Übergang nur aus DISABLE, sonst `INVALID_STATE`). master hält Actions nur für
  Non-Stall-Engine-Indizes (`NONSTALL_ACTIONS`) und reicht alle anderen nur durch: für RC_ERROR fehlt die CPU-Seite.
  Deshalb v3-2d und v3-2e (Action-Tabelle je Subdevice, v2 `rmapi::notify_action`) **zusammen** in einem Branch.
  Abweichung durch die verzögerte Bearbeitung (RC im Event-Pass statt im Drain): eine Action-Änderung dazwischen
  wirkt schon; v2 hielt dafür Fenster je Änderung, das prüfe ich beim Umsetzen gegen Stock.
- **v3-2c geschnitten** (`pr/gsp-rc-notifier-v3` `a257accc`): Befund [OGKM]: 615 `_kgspRpcRCTriggered` schreibt den
  Error-Notifier in der CPU-RM selbst (580 nur mit CC); ohne das bekommt ein 615-Client einen Kanalfehler evtl. nie
  mit. `krcErrorNotifyClients` (RC-Events an Kanal/Subdevice) bleibt v3-2d.
- **v3-2b geschnitten** (`pr/gsp-event-decode-v3`, 2 Commits `291c8984` Core, `823bfef5` Kernel), v3-2f/g
  hineingenommen; Gate angestoßen.
- **v3-2a geschnitten** (`pr/gsp-rpc-profile-v3` `548c60c0`), Gate angestoßen; Befunde in 2.5.
- **Entscheidung Nutzer:** bei einem verlorenen RPC während der optionalen Boot-Controls läuft der Boot wie Stock weiter;
  v2 `81847695` wird nicht übernommen.
