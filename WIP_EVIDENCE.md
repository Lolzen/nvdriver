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

## 1. Gültigkeit je Meilenstein (Stand 2026-12-13)

Struktureller Bruch zuletzt: **Neuaufbau `wip-stuff` → `wip-stuff2` am 2026-12-12** (alle eigenen Änderungen als
`pr/*-v2` von `master` `6a82d2f0` neu geschnitten, danach integriert). Alles davor ist ein Beleg für `wip-stuff`, nicht
für `wip-stuff2`.

| Meilenstein | Letzter Beleg | Stand des Belegs | Status auf `wip-stuff2` |
|---|---|---|---|
| 615-0 Gate `wip-stuff2` | [OFF] Run 49124816127 grün | `43190430` (2026-12-13) | belegt; spätere Köpfe (`5ee167d8`, `abde7cc8`, `02504067`, `7c2cbe77`) Ergebnis steht aus |
| 615-1 Compute-Trial (GSP-RM 615 bootet, Parity-Digests = Stock, Leistung) | [HW] `run-20261209-135225` | `wip-stuff` `af04a89a` | **neu zu belegen** (Teilbeleg: `cuda_basic` im Desktop, nvdiag 12, s. u.; Parity-Suite und Leistung nicht) |
| 615-H H0 Replayable Faults | [HW] `run-20261209-155907` | `wip-stuff` ab `bb3f223d` | **neu zu belegen** |
| 615-H H2 `va_space_mm` | [HW] nvdiag 12 | `wip-stuff2` `1073d3dc` | belegt |
| hwmon über RUSD | [HW] nvdiag 13 | `wip-stuff2` `1073d3dc` | belegt |
| CUDA im Desktop-Betrieb | [HW] nvdiag 12 | `wip-stuff2` `881639a3` | belegt |
| mpv-Vulkan (libplacebo) | [HW] nvdiag 11 | `wip-stuff2` `881639a3` | belegt |
| VDPAU, NVDEC-Dekodierung | [HW] nvdiag 14/15/17 | `wip-stuff2`, Build nicht festgehalten | belegt (Build-Lücke) |
| Stage-1-Desktop: X, sddm, 3 Monitore, Composition Pipeline | [HW] `nvsddm` | `wip-stuff` mit NV9010-Fix, 2026-12-10 | **neu zu belegen** (Nutzer am 2026-12-13: X11-Sitzung auf `wip-stuff2` läuft, ohne Logs) → nvdiag 18 |
| Vsync 144 Hz (NV9010) | [HW] `nvdisp` | `wip-stuff` `29f9f7c5` | **neu zu belegen** → nvdiag 18 (vblank-PR seither stark umgebaut) |
| OpenGL ohne root (#1206) | [HW] `nvstrace` Lauf 11 | `wip-stuff` `9b12c03e` | **neu zu belegen** → nvdiag 18 (`glxinfo` als gee) |
| Stress: glmark2, vkcube, 10 X-Neustarts | [HW] nvdiag 10 | `wip-stuff` `42cbc998` | **neu zu belegen** |
| Vulkan/Proton (MTG Arena ~30 min) | [HW] Angabe des Nutzers | `wip-stuff`, 2026-12-10 | **neu zu belegen** |
| 615-4 A1 formal (Bild auf allen Ausgängen) | — | — | offen → nvdiag 18 |
| 615-4 Hotplug | — | — | offen → nvdiag 19 |
| 615-4 Sauberes Entladen | — | — | offen → nvdiag 20 |
| 615-4 Suspend ohne / mit Desktop | — | — | offen → nvdiag 21 / 22 (erwartet [ANN]: 22 scheitert, GSP-RM wird beim Resume kalt gebootet) |
| 615-4 A3 (Stage 2) | — | — | verschoben (Stage 2 nur 580) |
| 615-5 Spur-A2-Benchmarks | — | — | offen |

## 2. Log (neueste oben)

### 2026-12-13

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
