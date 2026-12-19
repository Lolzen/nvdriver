# `wip-rebase4`: Evidenz der Meilensteine

Gilt nur für den Branch `wip-rebase4` (vorher `wip-rebase3`) im Fork `Lolzen/nvdriver` und geht nie in einen Upstream-PR. Hier steht, **womit**
ein Meilenstein belegt ist: Lauf, Build, Quelle, Ergebnis, Datum. `WIP_HANDOFF.md` sagt, was zu tun ist; diese Datei
sagt, was bewiesen ist. Ältere Belege: `git show origin/wip-rebase3:WIP_EVIDENCE.md`, `git show origin/wip-stuff2:WIP_EVIDENCE.md`.

## 0. Regeln

- **Kategorien** (AGENTS.md §1.3, wie im Handoff): **[HW]** auf der Karte des Nutzers gelaufen; **[OFF]** offline
  (Build gate, Unit-Tests, Review-Gate); **[OGKM]** aus dem Stock-Quellcode abgeleitet; **[ANN]** Annahme. Nicht mischen:
  ein [OFF]-Beleg ersetzt keinen [HW]-Beleg.
- **Ein Eintrag** im Log (Abschnitt 2) hat: Datum, Meilenstein, Kategorie, **Build** (Commit des geladenen Moduls, bei
  [HW] auch `srcversion`, wenn bekannt; sonst ausdrücklich „nicht festgehalten“), **Quelle** (Trial-Tarball,
  `nvdiag`-Fall und Tarball, Gate-Run-ID), **Ergebnis** (Zahlen, Status, was fehlte) und, wenn es eine gibt, die
  Abweichung von Stock.
- **Gültigkeit** (Abschnitt 1): je Meilenstein der letzte Beleg und sein Stand. „belegt“ heißt: auf dem heutigen
  Aufbau von `wip-rebase4` gelaufen. „neu zu belegen“: der letzte Beleg stammt von einem Stand vor einer strukturellen
  Änderung (Neuaufbau, Neuschnitt, Release-Wechsel). „offen“: nie belegt.
- Trial- und Diagnose-Tarballs enthalten die GPU-UUID: hier nur Dateinamen, nie Inhalte mit UUID.
- Falsches wird korrigiert, nicht gelöscht: alter Eintrag bleibt, mit „ersetzt durch <Datum>“.

## 1. Gültigkeit je Meilenstein (Stand 2026-12-19)

Struktureller Bruch zuletzt: **Neuaufbau `wip-rebase3` → `wip-rebase4` am 2026-12-19** (upstream master `cf32ce4b`,
209 master-Commits und die Review-Fixes vom 18./19. nach der Basis von `wip-rebase3`; eigene Stücke per Merge der
PR-Köpfe bzw. Cherry-Pick neu aufgesetzt, Konflikte u. a. TSG-Vergabe nach #1911). Jeder Beleg ist daher **neu zu
belegen**; die Statusspalte nennt zuerst das, dann den Stand auf `wip-rebase3` (darunter der ältere Bruch v3 vom
2026-12-16).

Davor: **Neuaufbau `wip-stuff2` → `wip-rebase3` am 2026-12-16** (von `master` `48190952`, 133
Upstream-Commits nach der letzten master-Basis von `wip-stuff2`; die eigenen Änderungen werden als kleine `pr/*-v3`
neu geschnitten und einzeln integriert). Jeder Beleg von `wip-stuff2` ist daher neu zu belegen; die letzte
Spalte nennt den alten Stand als Verweis.

| Meilenstein | Letzter Beleg | Stand des Belegs | Status auf `wip-rebase3` |
|---|---|---|---|
| 615-0 Gate `wip-rebase3` (erster Lauf: [OFF] Run 49842787947 grün auf `e32c5e4b`; Spalten rechts: alter Stand) | [OFF] Run 49302482985 grün | `71777ac4` (2026-12-14, master `a7f991b7`) | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt) |
| 615-1 Compute-Trial (GSP-RM 615 bootet, Parity-Digests = Stock, Leistung) | [HW] `run-20261209-135225` | `wip-stuff` `af04a89a` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (Teilbeleg: `cuda_basic` im Desktop, nvdiag 12, s. u.; Parity-Suite und Leistung nicht)) |
| 615-H H0 Replayable Faults | [HW] nvdiag 24 (`nvtall`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`ga10x_replayable_faults=Y`, ~4700 Fault-Batches bedient, GPU-Zugriffe auf Pageable-Speicher korrekt)) |
| 615-H H2 `va_space_mm` | [HW] nvdiag 12 (`nvtall`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`uvm_mm_check` PASS 10/10)) |
| 615-H H3e HMM (CUDA auf `mmap()`-Speicher) | [HW] nvdiag 24 (`nvt24`, 2026-12-14 00:13, korrigierter Test) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`hmm_check` PASS: Zugriff auf CPU-beschriebenen und unberührten privaten Speicher, Invalidierung nach `MADV_DONTNEED`, 10 Runden, read-only → 700 wie Stock und Speicher unverändert). **Abweichung:** Stock schreibt beim read-only-Abbruch 1 Xid-31-Zeile (Text von GSP-RM über `OS_ERROR_LOG`), nvdriver 54 bzw. 106 eigene (s. Log, Stock-Lauf nvdiag 24)) |
| UVM-Kernel-Kanal + Replayable Faults (v3-7a) | [HW] nvdiag 28 (2026-12-17 ~20:10) | `wip-rebase3` `f0ec094d` (Modul 19:37) | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: belegt: Kanal, Init-Push, Registrierung, Cancel; Cancel nur global (7a-3 fehlt) |
| hwmon über RUSD | [HW] nvdiag 13 (2026-12-14 23:54) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: für #1570 (`pr/gmc-hwmon-v2`) belegt (Nutzer 2026-12-16: Kartenbeleg nachgereicht, CodeRabbit approved); `pr/gmc-hwmon-v3` hat denselben Inhalt auf neuerem master, eigener Lauf auf `wip-rebase3` steht aus |
| CUDA im Desktop-Betrieb | [HW] nvdiag 12 (`nvd12`, 2026-12-14 23:56) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt (H2 PASS, 9× `cuda_basic`)) |
| mpv-Vulkan (libplacebo) | [HW] nvdiag 11 (`nvtrest`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (`gpu-next`/Vulkan, Vulkan-Gerät erstellt, Wiedergabe bis Dateiende)) |
| VDPAU, NVDEC-Dekodierung | [HW] nvdiag 17 mit ffmpeg (2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` (im Archiv festgehalten) | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: NVDEC belegt (`-hwaccel cuda` und `h264_cuvid`: 300 Bilder bitgleich mit Software; Transcode NVDEC → hevc_nvenc 300 Bilder). VDPAU belegt (nvdiag 14/11 `nvtrest`: `vdpauinfo` NVIDIA VDPAU 615.71.09, `mpv --hwdec=vdpau-copy` auf der GPU)) |
| NVENC h264/hevc/av1 | [HW] nvdiag 17 (2026-12-14 23:55) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt (PSNR und Größen = Stock)) |
| Stage-1-Desktop: X, 3 Monitore | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt) |
| Vsync 144 Hz (NV9010) | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt (`glxgears` 144,16 / 143,81 FPS)) |
| OpenGL ohne root (#1206) | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt (`glxinfo`, `vulkaninfo`, `vkcube` 10 s)) |
| Stress: glmark2, vkcube, 10 X-Neustarts | [HW] nvdiag 10 (`nvtrest`, 2026-12-14) | `wip-stuff2` `b81865c4` (Treiber-Code = `f3b0c627`), srcversion `9056297F56ABAC1E5FE484D` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (Parity-Suite = Stock außer `total_mem`/`pageable_memory_access`, glmark2 26078/26064, vkcube 20 s, 10 X-Neustarts). CUDA+glmark2 gleichzeitig nicht gelaufen (Skriptfehler, behoben)) |
| Vulkan/Proton (MTG Arena ~30 min) | [HW] Angabe des Nutzers (2026-12-14) | `wip-stuff2` `b81865c4` (Zuordnung über die Zeit: Desktop-Sitzung seit `nvt24`, kein Log) | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: **neu zu belegen** (master-Merge `095e2d66`); vorher belegt (zwei Sitzungen, ~15 und ~30 min, ohne gemeldeten Fehler)) |
| 615-4 A1 formal: Bild auf allen Ausgängen | [HW] nvdiag 18 (2026-12-14 23:53) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt für die 3 DP-Ausgänge; HDMI nicht angeschlossen) |
| 615-4 Hotplug | [HW] Angabe des Nutzers; nvdiag 19 (Teil) | `wip-stuff2` `02504067` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: gelöst auf `wip-rebase3` (nvd23 auf `9ec1ed0e`, 2026-12-18, Abschnitt „Hotplug DP-2“ unten; Dauerbetrieb über Nacht ohne Fehler, Angabe des Nutzers 2026-12-19); vorher: **Befund:** X-Ausgang DP-2 (VG249Q5A) bleibt nach Monitor-aus (Stromkabel, auch DPMS) dunkel. nvdiag 19: Abziehen kommt weder bei DRM noch in X an, also kein Hotplug-Ereignis bei NVKMS; Stock nicht verglichen. Offen: Trace für `POST_EVENT`, dann 19/23 erneut |
| 615-4 Sauberes Entladen | [HW] nvdiag 20 (2026-12-14 23:56) | `wip-stuff2` `83b9dfe2` (PR-Evidenz-Build: alle offenen PR-Köpfe), srcversion `8A6537975B0F1543F286F3F` | **neu zu belegen** (Neuaufbau v4 2026-12-19); auf `wip-rebase3`: **neu zu belegen** (Neuaufbau v3 2026-12-16; letzter Stand auf `wip-stuff2`: belegt (Teardown, WPR2 frei, Neu-Attach, Desktop wieder da)) |
| 615-4 Suspend ohne / mit Desktop | [HW] 21: GPU zurück, Konsole; 22: GPU zurück, X-Sitzung verloren | — | **nicht erfüllt**: nach Resume kalt gebooteter GSP-RM ohne die Objekte der laufenden Clients (nvidia-modeset, Xorg); fbdev-WARN (Taint +512) |
| 615-4 A3 (Stage 2) | — | — | verschoben (Stage 2 nur 580) |
| 615-5 Spur-A2-Benchmarks | — | — | offen |

## 2. Log (neueste oben)

### 2026-12-19
- **[HW] Hotplug-Fix und Dauerbetrieb (Angabe des Nutzers, 2026-12-19):** PC mit nvdriver über Nacht gelaufen,
  danach alles ohne sichtbare oder spürbare Fehler, auch das Bild der Monitore nach der Nacht (Hotplug-/DPMS-Fix aus
  `wip-rebase3`, nvd23 am 2026-12-18 auf `9ec1ed0e`). Build: nicht festgehalten (Stand `wip-rebase3` vom 2026-12-18,
  vor dem Neuaufbau v4). Quelle: Angabe des Nutzers, kein Archiv. Gilt für `wip-rebase3`; auf `wip-rebase4` neu zu
  belegen.
- **Struktureller Bruch: Neuaufbau v4.** `wip-rebase4` = upstream master `cf32ce4b` + PR-Köpfe #1570
  (`pr/gmc-hwmon-v2`), #1924, #1925, #1992 (`pr/gsp-event-decode`), Guest-Fix + internal-children + Event-Kette
  (2c, 2d, 2h, first-profile, disp-event-actions, vblank) + Profile neu (36 offene Punkte im 615-Profil, Neubindung
  steht aus) + UVM-Kette 7a-1/7a-2/7a-3 (auf masters TSG-Vergabe #1911: GSP-RM wählt alle TSG-IDs; der eigene
  TSG-Fix #1848 entfällt) + modeset-bridge-615 + `wip-tools` + Hotplug-Trace. Alle Meilensteine in §1 auf „neu zu
  belegen“ gesetzt. Gate und Kartentest stehen aus.

### 2026-12-16
- **Struktureller Bruch: Neuaufbau v3.** `wip-rebase3` = `master` `48190952` + `wip-tools` (`3697581d`); noch kein
  v3-Branch integriert. Alle Meilensteine in §1 auf „neu zu belegen“ gesetzt (außer den nie erfüllten/offenen). Letzter
  Stand je Meilenstein: `git show origin/wip-stuff2:WIP_EVIDENCE.md` §1 (Stand 2026-12-14/15).
- **[OGKM] Belege für v3-1** (aus den Tags von `NVIDIA/open-gpu-kernel-modules`): NV2082 `RS_FLAGS_ALLOC_RPC_TO_PHYS_RM`,
  `RS_OPTIONAL` (615 `resource_list.h:525-536`, 620 `:535-546`); `kgspLoadAndExecuteHsBinary_GA102` je Wait eigenes
  `GPU_TIMEOUT_DEFAULT` (615 = 620, `kernel_gsp_falcon_ga102.c:311-414`); RPC-Timeout „soldier on“ (615
  `kernel_gsp.c:3405-3407`); `clientFreeResource` löscht nach `serverFreeResourceRpcUnderLock` unabhängig vom Status (615
  `rs_client.c:842-849`, 620 entsprechend). Linux: `kernel_read_file_from_path_initns` v7.2 `file_open_root` auf
  `init_task.fs`, v7.3 `scoped_with_init_fs()`, `userspace_init_fs` `EXPORT_SYMBOL_GPL` (v7.3 `fs/fs_struct.c:229`).
- **[OFF] Gates grün** (gemeldet vom Nutzer, Runs geprüft): `pr/gsp-rpc-first-profile-v3` `2fc24e7f` Run 49922579293,
  `pr/disp-event-actions-v3` `6a0b4130` Run 49923198791, `wip/hotplug-trace-v3` `a9b320c8` Run 49921340633,
  `wip-rebase3` `5e3ec9a5` Run 49922258978; alle in `wip-rebase3` gemergt.
- **[OFF] Gate v3-2h grün** (gemeldet vom Nutzer, Run geprüft): `pr/gsp-post-event-target-v3` `3402611e` Run
  49920396896; in `wip-rebase3` gemergt. **[OFF] Gate `wip-rebase3`** `fa2e9ff5` (bis v3-2d/e) grün, Run 49846529463.
- **[OFF] Gate v3-2d/e grün** (gemeldet vom Nutzer, Run geprüft): `pr/gsp-rc-clients-v3` `2e06117d` Run 49845413723; in
  `wip-rebase3` gemergt (`ee0bd93a`). **[OFF] Gate `wip-rebase3`** `c4434ce4` (master + wip-tools + v3-1 + v3-2a–c)
  grün, Run 49843882418.
- **[OFF] Gates v3-2a–c grün** (gemeldet vom Nutzer, Runs geprüft): `pr/gsp-rpc-profile-v3` `99f08ed0` Run 49842669946,
  `pr/gsp-event-decode-v3` `fc66b518` Run 49842675895, `pr/gsp-rc-notifier-v3` `7e626693` Run 49842683917; in
  `wip-rebase3` gemergt. **[OFF] Gate `wip-rebase3`** `e32c5e4b` (master + wip-tools + v3-1) grün, Run 49842787947.
- **[OFF] Gates v3-1 grün** (gemeldet vom Nutzer, Runs geprüft): `pr/ga10x-firmware-initfs-v3` `55325492` Run
  49832370624, `pr/ga10x-gmcapi-boot-v3` `abebdcb6` Run 49838338628, `pr/gsp-route-binapi-v3` `e18368cd` Run 49833901019
  (ersetzte Einzel-Branches 49833095551, 49833595713 ebenfalls grün). In `wip-rebase3` gemergt. **[OFF] rot:**
  `pr/gsp-rpc-profile-v3` `548c60c0` Run 49836979749 und `pr/gsp-event-decode-v3` `823bfef5` Run 49840577682, beide nur
  `gsp_event::tests::lookups_by_name_and_number` (falsche Zusicherung im neuen Test), sonst alle Lib-Tests grün; Fix
  `99f08ed0`.
- **[OFF] Gates angestoßen** (Ergebnis meldet der Nutzer): `pr/ga10x-firmware-initfs-v3` `55325492`,
  `pr/ga10x-hs-binary-deadline-v3` `0c1a56e9`, `pr/ga10x-boot-refusals-v3` `ec84bee5`, `pr/gsp-route-binapi-v3`
  `e18368cd`.

## Hotplug DP-2 (VG249Q5A) unter nvdriver 615, 2026-12-18 [HW]

- Build `wip-rebase3` `9ec1ed0e` (Fixes `8a74a3e6` v3-2d + `8cd91540` v3-2h), RTX 4090, nvdiag 23.
- Strom aus: DP-2 `disconnected`; Strom an: `connected`, Bild ohne xrandr (j); DPMS an: Bild ohne xrandr (j).
  Gleich wie die Stock-Referenz (nvd23-stock, gleicher Tag).
- Trace: `notify action c1d00000 10002 2 1` (Subdevice-Action REPEAT für HOTPLUG, 8×), CALLBACK_EX-Läufe für
  Hotplug (`1000e`, 2 Worte, z. B. Maske 0x1000) und DP_IRQ (`1000f`, 1 Wort, displayId 0x1000). Kein Oops, keine
  Flip-Timeouts; taint vorher/nachher unverändert (12288).

## v3-7a-3 Instanztabelle auf der Karte, 2026-12-18 [HW]

- Build `1f2840ce` (7a-3 `1dbb0bd7` in `wip-rebase3`; danach nur Bericht/Handoff), RTX 4090, nvr28
  (`uvm_kchan=1 uvm_r620_faults=2`).
- Ungültiger Zugriff auf 0x100000–0x103000: alle 28 Faults mit **Cancel-VA** (kind 1) im VA-Space
  `0x5ea208001` = PDB 0x5ea208000 **im VRAM** (Bit 0 = Vid) – Kanal über die Instanztabelle gefunden. Vor 7a-3:
  Cancel-Global je Instanz. Danach Xid 31 (FAULT_PDE, GPC4) wie bei Stock; `fault_check` PASS (ILLEGAL_ADDRESS in
  0,01 s, neuer Prozess danach rc 0), `cuda_basic` rc 0, kein Oops, taint unverändert.
