---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 28.12.2026, master ae40ebf6"
---

**Ziel:** 615.71.09 auf der RTX 4090 (AD102) erst in **Stage 1**, dann in **Stage 2** belegt und alltagstauglich.
Danach folgt der Profilwechsel auf 621.73.03.

- **Stage 1:** `nvidia_rs.ko` + Modeset-Bridge + Stock-`nvidia-modeset.ko`/`nvidia-drm.ko`.
- **Stage 2:** `nvidia_rs.ko` + `nvidia_rs_modeset.ko` + `nvidia_rs_drm.ko`, kein Stock-Modul.

## Meilensteine

```mermaid
timeline
    section Stage 1 · Code
        M1–M3 erledigt ✓ : Warteschlange, Event-Kette, rm-share
    section Stage 1 · Hardware
        M4 master auf der Karte : Ada-Trial 615 : nvsuite-Grundlauf
        M5 HMM nutzbar : H1–H4, H4f-1, H4f-2 gemergt : H4f-3 fertig
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code ✓ (offline) : nvkms-ABI 615 : modeset, Skripte
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Stand 28.12.** Zwei PRs sind offen (Abschnitt 1), S3 für AD10x ist in master (#3712). Stage 1 und S3 sind auf der
> RTX 4090 mit dem alten Stand von `staging` bestanden, vom neuen erst Compute 615-2 (eigene Datei: `staging.md`). Es
> fehlen derselbe Lauf mit einem reinen master-Build (**M4**) und Stage 2 mit Desktop (**E10**).

<div class="seite">

## Übersicht: Was ist erledigt?

Alle Werte sind grob geschätzt. 100 % heißt: gemergt bzw. auf der Karte belegt; fertiger Code ohne Merge zählt weniger.
Der Wert einer Phase ist das gewichtete Mittel ihrer Punkte (`uebersicht.py`).

![Geschätzter Fortschritt je Phase](uebersicht.svg)

</div>

## 1. Phase 2a: PRs

<div class="spalten">
<div class="spalte">

### Offen im Review

| PR | Inhalt | Es fehlt |
|---|---|---|
| #2975 | Mode 3 beantwortet pageable Faults ohne `nv_rs_uvm_lock` (SD-175) | Freigabe von JoshyDo (Änderungswunsch 6514536578 ist umgesetzt); CodeRabbit hat freigegeben |
| #3833 | Stage 2 in Installer und Reload für 615, 620, 621; überschneidet sich mit #1968 (nur 620) | Merge nach dem letzten Prüfdurchgang; CI grün, CodeRabbit hat freigegeben. Kartenlauf danach (E10) |

</div>
<div class="spalte">

### Nächste PRs, in dieser Reihenfolge

| # | Inhalt | Branch | Wann |
|---|---|---|---|
| 1 | H4f-3: `cudaMemAdvise` auf `malloc()`-Speicher | `review/uvm-hmm-pageable-policy` | zuerst nach #2975: beide ändern `uvm_node.c`, Konflikte nur einmal lösen |
| 2 | Follow-up zu #2975 und #3047, schneller Fault-Takt | `pr/uvm-hmm-deferred-fairness` | nach #2975, baut darauf auf |
| 3 | S3 mit HMM | auf `staging` | nach #2975 |
| 4 | HMM-Migration in Blöcken | auf `staging` | nach H4f-3 |

</div>
</div>

<div class="spalten">
<div class="spalte">

### Zuletzt gemergt

| Bereich | PRs |
|---|---|
| Fault-Service, UVM | #2714, #2974, #2986, #2987, #2994, #3017, #3150, #3741, #3832 |
| HMM | #2243, #2364, #2517, #2537, #2704, #2978, #3047, #3709 |
| 615, Compute-Reste, S3, Doku, Tests | #3538, #3594, #3817, #3574, #3712, #3836 |
| RC-Notifier, PRIME-Export, nvkms 615/621 | #3151, #3537, #3536 |

**Zurückgestellt:** der Rest von #2140 (natives V100-Retain ohne VA-Space-Prüfung), ohne Hardware nicht belegbar.

</div>
<div class="spalte">

### Bewusst so gelassen (Stock verhält sich gleich)

- **#2704 U1:** kein `fatal_signal_pending` in den Populate-Schleifen (`uvm_populate_pageable.c:49-70`).
- **#2704 Y1:** das mm des VA-Space-fd wird nicht mit `current->mm` verglichen (`uvm_migrate.c:879`).
- **#2978 LL3:** Daten verschobener Seiten nach einem Kanalbruch folgen den Evict-Regeln (SD-114).
- **#2978:** `uvm_hmm_migration=0` entspricht Stocks `uvm_disable_sam_migration` (`uvm_va_space.c:50-54`).
- **#1924-1:** Teardown löscht das Objekt unabhängig vom Free-RPC (`rs_client.c:839-848`).
- **#2714 X2:** der Ring zählt sofort als bedient, damit der Worker den Resync wiederholt.

</div>
</div>

## 2. Phase 2b: Lücken in Stage 1

<div class="spalten">
<div class="spalte">

### HMM

- **In master:** H1 bis H4, H4f-1 und H4f-2. `malloc()`-Speicher läuft auf der GPU und wandert mit
  `uvm_hmm_migration=1` in den Videospeicher (Standard aus).
- **H4f-3, fertig ohne PR:** `SET/UNSET_PREFERRED_LOCATION`, `SET/UNSET_ACCESSED_BY` und Read-Duplication auf
  `malloc()`-Speicher, Residenz nach der Policy, Accessed-By-Mappings. Abweichungen von Stock: SD-279.
- **Migration in Blöcken, fertig auf `staging`:** nimmt wie Stock Nachbarseiten mit, statt je Fault eine 4-KiB-Seite zu
  verschieben. Die Wirkung ist noch nicht gemessen; ohne sie dauert Test 26 bei uns 3,7 s, bei Stock 2,3 s.

</div>
<div class="spalte">

### Suspend/S3

- **Bestanden auf der 4090** (`staging`): mit CUDA-Programm, mit HMM, mit Desktop, auch in der angemeldeten Sitzung.
- **In master:** GSP-RM 615 sichert sich selbst (#3594), S3 für AD10x (#3712). **Offen:** der HMM-Teil (nach #2975).
- **Offen:** ein Lauf mit Hibernation.

### Compute 615-2

- **Heap wie Stock:** 24 739 904 KiB auf beiden Seiten, kein Abstand mehr.
- **In master (#3817):** `FB_STATS_GET` (`0x2080132f`), Ende des nutzbaren
  Speichers in `0x20801320` wie Stock, `0x90e70113` antwortet 0x56.
- **Auf der 4090 bestanden** (28.12., `nv615`): alle vier Werte wie Stock. Kleinere Unterschiede zu
  Stock: Abschnitt 6.

</div>
</div>

## 3. Phase 3: Stage 2 für 615

- **Code:** offline fertig. `nvidia_rs_modeset` bedient 580-, 615-, 620- und 621-Clients (#3536), `nvidia_rs_drm`
  braucht keine Anpassung, Installer und Reload bieten Stage 2 für jedes Treiberprofil an.
- **Karte:** bisher nur `nvt29`: alle drei Monitore an, GPU-Removal unter einem DRM-Client sauber.
- **Es fehlt:** der Desktop-Lauf E10, danach nvsuite für Stage 2, PARITY und der Alltagsbetrieb.

## 4. Phase 4: 621.73.03

Das Profil ist in master, ebenso die Checkliste für neue Profile (`docs/DRIVER_PROFILES.md`). Danach: Stock 621.73.03
installieren, Trial mit `GSP_RM=621.73.03`, nvsuite für Stage 1 und Stage 2, PARITY.

## 5. Kartenläufe

<div class="spalten">
<div class="spalte">

### Offen

| # | Was | Werkzeug |
|---|---|---|
| E1, E2 | Trial und nvsuite mit einem **reinen master-Build** (M4) | `ada_single_gpu_trial.sh`, `nvsuite` |
| E9 | Spiele-Benchmarks (Vulkan/Proton) | `ada_gaming_bench.py` |
| E10 | Stage-2-Desktop: Login, Modi, DPMS, Hotplug, vblank, Video, Entladen, zurück auf Stage 1 | `install_desktop_boot.sh`, nvsuite |
| E12 | Live-Reload: Abbruch zwischen den Kopien, Rollback | `reload_stage1.sh` |
| E14 | V100: Fault-Ring an Stock-`nvidia-uvm.ko` und zurück (#3150) | `run_vfio_guest.py` |
| – | Hibernation | – |

E10 braucht Wayland oder Xorgs `modesetting`-Treiber; mit `nvidia_drv.so` endet Xorg mit `No valid modes`.

</div>
<div class="spalte">

### Bestanden auf der 4090 (`staging`, 27. und 28.12.)

| # | Was |
|---|---|
| E1 | Compute-Trial, alle 28 Digests wie Stock |
| E2, E3, E5 | nvsuite 25/25, Login-Bildschirm, DPMS, Monitor aus und an |
| E4 | Kanalfehler: 1162 ioctls wie Stock |
| E6 | HMM ohne und mit Migration, Prefetch |
| E7 | Compute 615-2: Heap, FB-Region, `FB_STATS_GET`, `0x90e70113`, belegtes BAR1 wie Stock (`nv615`) |
| E8, E16 | S3 mit Desktop, Sleep-Selbsttest |
| E15 | Advise und Prefetch: ioctl-Zahl und Ergebnis wie Stock |

Einzelheiten im Field Report (#3574). Die Vergleichsläufe unter Stock 615.71.09 liegen als `nvrs-diagNN-stock` und unter
`~/nvdriver-baseline/` vor.

</div>
</div>

<div class="neueseite"></div>

## 6. Abweichungen von Stock

<div class="spalten">
<div class="spalte">

Diese Arbeit hängt an keinem PR und keinem Meilenstein und kann jederzeit beginnen, auch in Teilen.

### Bekannt, noch offen

| Punkt | Stock | nvdriver |
|---|---|---|
| `0x3d0f`, Speicher je cgroup | 1, danach `0x3d0e` mit 0x56 | 0 (kein Dienst) |
| Klasse `0xc640` (SMC-Monitor) | legt `nvidia-smi -q` an | wird nicht angelegt |
| Klasse `0x402c` (I2C) | Objekt auch in GSP-RM | nur bei uns; braucht ein Gegenstück in GSP-RM (FINN-Serialisierung) |
| `0x0202`, `0x0205`: `gpuFlags` | 9 | erst 8, dann 9 (Bit 0: in Benutzung); bei Stock lief der Desktop, nachmessen |
| `nvidia-smi -q`: BAR1 belegt | 524 MiB mit Desktop | auf der Karte wie Stock bis auf rund 5 MiB eigene Abbildungen (SD-161) |
| S3 mit mehreren GPUs (#3712) | sichert jede | sichert eine; mit `s2idle_keep_gpu=1` kann eine GPU, die an bleibt, den Platz belegen |
| `FB_STATS_GET`: Besitzer | einzeln | ein Block (SD-177) |
| Freigabe eines InfoROM-Objekts ohne Bestätigung von GSP-RM (#3817) | noch prüfen | Objekt ist weg, kein zweiter Versuch; Aufräumen mit dem Client |

</div>
<div class="spalte">

### Dokumentierte Abweichungen prüfen

`docs/STOCK_DIVERGENCES.md` auf `staging` hat 232 Einträge. Je Eintrag: Stimmt er noch, ist der Grund noch gültig, geht
es heute wie Stock? Was wegfällt, wird mit dem Commit als **Closed** markiert.

### Undokumentierte Abweichungen suchen

Von A bis Z, ein Bereich nach dem anderen, jeweils Funktion für Funktion gegen die Quellen von 580 und 615 und gegen die
Mitschnitte des Stock-Treibers:

1. RM API: Klassen, Controls, Statuscodes, Reihenfolge der Fehler
2. Speicher, BAR1, MMU
3. UVM und HMM
4. FIFO, Kanäle, RC
5. GSP-RM: Transport, Events, Klassen mit Gegenstück
6. Display: nvkms, DRM
7. Takt, Leistung, Lüfter, Suspend

Ergebnis je Fund: angleichen, als SD-Eintrag begründen oder den Teil umbauen, wenn der Aufbau selbst die Ursache ist.

</div>
</div>

## 7. Arbeitsweise

<div class="zweispaltig">

- **Runde pro PR:** Fix auf `review/<name>`, Gate per `workflow_dispatch`, danach `pr/<name>` vorspulen. Reine
  Merge-Konflikte und Doku sofort.
- **Nie aus master cherry-picken,** nur mergen („Merge master into `<name>`“).
- **Makefile-Exportliste:** bei Konflikten masters Liste plus die Namen des Branches. Neue `nv_rs_*`-Exporte müssen
  hinein, sonst entfernt `--gc-sections` sie.
- **C-Harnesses,** die Funktionen aus `uvm_node.c` übernehmen, brauchen Stubs für jeden neuen Aufruf.
- **`cargo fmt`** erfasst `src/nvidia/kernel/*.rs` nicht: Felder, Literale und Importe von Hand prüfen.
- **Tests mit globalem Zustand:** die Tabelle als Typ bauen und eine lokale Instanz prüfen.
- **Kernel-Code:** kein `copy_from_slice`/`starts_with`, stattdessen `nv_rs_core::le::idx`; jedes `unsafe` mit
  `// SAFETY:`.
- **Lock-Ränge** (`lock_order.rs`): RmapiNode → MmapLock → Uvm → FaultService → … → Producer. Mit #2975 kommt
  `HmmDeferred` als Leaf dazu.
- **Fault-Ring:** Register nur über `self.read_put`, `self.write_get`, `self.read_cursors`.
- **Stock-Belege:** Befunde gegen die OGKM-Quellen von 615 prüfen, bevor sie umgesetzt werden.

</div>
