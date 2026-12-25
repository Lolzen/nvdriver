---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 25.12.2026 (abends), master aeeee340"
---

**Ziel:** 615.71.09 auf der RTX 4090 (AD102) erst in **Stage 1**, dann in **Stage 2** belegt und alltagstauglich.
Danach folgt der Profilwechsel auf 621.73.03.

- **Stage 1:** `nvidia_rs.ko` + Modeset-Bridge + Stock-`nvidia-modeset.ko`/`nvidia-drm.ko`.
- **Stage 2:** `nvidia_rs.ko` + `nvidia_rs_modeset.ko` + `nvidia_rs_drm.ko`, kein Stock-Modul.

## Meilensteine

```mermaid
timeline
    section Stage 1 · Code
        M1 Warteschlange leer ✓ : 8 PRs gemergt : r620-Sammel-PR (#2178)
        M2 Event-Kette fertig ✓ : Serie A (#2228/#2319, #2393, #2395, #2387) : RC-Folgen (#2229, #2242)
        M3 rm-share da ✓ : #2227 (Neuschnitt von #1206) : Befunde über #2582, #2680
    section Stage 1 · Hardware
        M4 master auf der Karte : Ada-Trial 615 : nvsuite-Grundlauf
        M5 HMM nutzbar : H1–H4, H4f-1 #2704 gemergt : H4f-2 in Arbeit, dann H4f-3
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code : nvkms-ABI 615 : modeset + drm
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Stand 25.12. abends.** Phase 2a ist gemergt, seit dem letzten Stand auch #2704 (HMM H4f-1). Im Review ist nur
> noch #2714 (#2071-4, Runde 4, master-Merge nach Konflikt mit dem Pascal-Ring). Fertig mit grünem Gate, PR noch
> nicht geöffnet: Producer-Mutex pro GPU und #2071-2c (Mode 3 ohne `nv_rs_uvm_lock`). In Arbeit: H4f-2. Der
> wichtigste nächste Schritt bleibt
> **M4**: `docs/PARITY_AND_UNLOCKS.md` hält fest, dass die master-Form (Treiberprofil-Framework, #692 und später) noch
> nie auf Hardware lief. Alles seit dem 20.12. Gemergte ist auf der Karte nur indirekt belegt; seit dem 24.12. kamen
> dazu die Fault-Service-Umbauten (#2708, #2713), die nur offline und im Gate geprüft sind.

---

## 1. Überblick: Phasen und Abhängigkeiten

```mermaid
flowchart TD
    subgraph P2a["Phase 2a · Stage-1-PRs (fertig bis auf Follow-ups)"]
        direction LR
        DONE["Warteschlange, Serie A, RC-Folgen,<br/>rm-share, Reload-Paar, Installer ✓"]
        OPEN["#2714 Legacy-Ring<br/>nach own=false<br/>Producer pro GPU · 2c (PR öffnen)"]
        FU["offene Follow-ups<br/>(Abschnitt 2.3)"]
        DONE ~~~ OPEN ~~~ FU
    end
    subgraph P2b["Phase 2b · Lücken"]
        direction LR
        H13["HMM H1–H4 ✓"] --> H4f1["H4f-1 #2704 ✓"] --> H4b["H4f-2 (in Arbeit) · H4f-3"]
        SUS["Suspend/S3"]
        C2["Compute 615-2"]
        SUS ~~~ C2
    end
    subgraph P2c["Phase 2c · Evidenz Stage 1"]
        direction LR
        M4["M4 master auf der Karte"] --> NS["nvsuite komplett"] --> PAR1["PARITY Stage 1"]
    end
    subgraph P3["Phase 3 · Stage 2"]
        direction LR
        ABI["nvkms-ABI 615"] --> NAT["modeset + drm 615"] --> EV2["Evidenz Stage 2"]
    end
    P2a --> P2c
    P2b --> P2c
    P2c --> P3
```

---

## 2. Phase 2a: Stage 1 fertigmachen (PRs)

### 2.1 Gemergt seit dem letzten Stand (24.12.)

| Bereich | PRs |
|---|---|
| Seit master e1ae1912 | #2704 HMM H4f-1 (09f08376). Fremd, aber für uns relevant: #2263 (Entry-Gate für RM-API- und UVM-Dateien, zu während des System-Sleeps), #2900 (Pascals Replayable-Fault-Ring, `RingModel` in `replayable_faults.rs`), #2799 (kein globaler Cancel für Pakete eines freigegebenen Channels), #2760 (Managed-Speicher idler Programme in den Systemspeicher und zurück), die Sleep-Serie (#2647, #2663, #2735, #2747, #2766, #2822: `sleep_save_vram`, `s2idle_keep_gpu`) |
| Phase-2a-Rest | #2536 Reload-Paar (#2020-1/-3/-6), #2598 (Stub der Paar-Prüfung in den Reload-Tests) |
| Installer | #2593 (#2020-5, -9, -13; -11, -12, -14 lehnt `reload_stage1.sh` seit #2536 ab), #2699 (sync um den Modul-Tausch, laufende Stage-1-Bridge bleibt für ihren Boot) |
| HMM | #2537 H4 (Migration in den Videospeicher, `uvm_hmm_migration`, Standard aus), #2596 (Invalidation wartet nicht mehr auf ein endendes GPU), #2645 (Turing pusht Kopie und Fill über `uvm_kchan`), #2654 (Linux 7.4), #2687 (geleerte Roots eines entfernten Device zurück), #2688 (eigene residente Device-Page wird wieder gemappt) |
| Fault-Service (#2071-2) | #2708 2a: Pushes über einen Port pro GPU unter dem Producer-Mutex; #2713 2b: der R620-Service läuft unter eigenem Mutex ohne RM-API-Lock, mit `close` ab der ENDING-Markierung. Darin dokumentiert: #2071-1 (SD-173 Push-Timeout 4 s), #2071-5 (SD-174 REGISTER ohne Antwort), SD-175 (ein Mutex für alle GPUs) |
| rm-share | #2582 (#2227: Ersetzen nutzt die freigegebenen Slots, jeder Share-Typ über den Share-Callback des Objekts), #2680 (fremd: Argumente vor dem Objekt-Lookup geprüft) |
| RC | #2588 (#1992-7: 580-Fast-Path setzt den Fehlertext-Marker zurück), #2577 (RC-Fehlerzähler und -Record wie Stock) |
| Kleinkram | #2590 (c1717c56, Zitat `kernel_channel.c:705-716`), #2711 (keine Slice-Kopien und `starts_with` mehr im Kernel, `nv_rs_core::le::idx`) |

### 2.2 Offen im Review

| PR | Inhalt | Stand |
|---|---|---|
| #2714 | #2071-4: ein von Stock-`nvidia-uvm.ko` zurückgegebener Fault-Ring (`own_page_fault_intr(own=false)`) wird wieder bedient, ab dem Hardware-GET; Besitz pro GPU, Zähler der bedienten Ringe | Runde 3 in a6bc4891 (`hw_get` statt Lesen bei der Übergabe, kein Nachholen bei zweiter Übernahme, alter Cancel wird beim Resync zum Replay). CodeRabbit Runde 4: keine neuen Inline-Befunde, Stand weiter CHANGES_REQUESTED; offen Z2 und AA1, dazu R4-1/R4-2 (Abschnitt 2.3). old-llm: LGTM offline. master-Merge 53b8e64d (Konflikt mit #2900: `resync` liest die Cursor jetzt je Ringmodell, `read_cursors`), Gate läuft |
| (PR noch zu öffnen) | `pr/uvm-kchan-producer-per-gpu` (f31d8ca5): ein Producer-Mutex pro Push-Port einer GPU statt einer für alle (Hinweis aus #2708, Stock `UVM_LOCK_ORDER_CHANNEL` pro Channel-Pool) | Gate grün, Titel `[FIX] uvm_kchan: one producer mutex per GPU's push port` |
| (PR noch zu öffnen) | `pr/uvm-r620-mode3-lock` (20ee3fb1), #2071-2c: Mode 3 beantwortet pageable Faults ohne `nv_rs_uvm_lock`, nur aus HMMs Deferred-Tabelle unter eigenem Leaf-Mutex (`Lock::HmmDeferred`, Rang 13); die VA-Space-Prüfung macht der HMM-Pass; ein Fault außerhalb von HMM wird einen Replay später gecancelt (SD-175) | Gate grün (51705385558) |

### 2.3 Offene Follow-ups (Abgleich mit master aeeee340)

| Quelle | Punkt | Vorgehen |
|---|---|---|
| #2714 R4-1 / AA1 | Ein beim Übernehmen noch geschuldeter Cancel wird in `hand_over` als globaler Cancel (alle PDBs, alle VAs) abgesetzt und kann fremde gestallte Faults treffen | **Entscheidung nötig:** Vorschlag (auch old-llm) `hand_over` veröffentlicht nur das GET, der Cancel bleibt bis zum Resync und wird dort zum Replay; Gegengewicht: ein Channel bleibt über das Besitzfenster gestallt |
| #2714 R4-2 / Z2 | Scheitern GET-Schreiben und Wiederholung bei der Übernahme, bekommt Stock einen Ring, dessen GET auf ein von uns schon gelesenes Paket zeigt; `hand_over` meldet keinen Fehler | Antwort: `hw_get` deckt das Zurückgeben ab; ob die Übernahme dann abgelehnt werden soll (Status an Stock), ist offen |
| #2714 AA5 | Nach dem Resync gehen die Identitäten des nie abgesetzten Cancels mit `mmu_already_cancelled=true` an RC (`uvm_node.c` ~355), RC überspringt seinen MMU-Cancel | eigenes Ergebnis „unbestätigt“ an RC durchreichen, ohne einen alten globalen Cancel zu erlauben; Follow-up oder in #2714 |
| #2714 AA6 | Managed-mmap entscheidet eager/demand pro Seite neu (`takes_eager_managed_mappings`); eine Übernahme mitten im mmap hinterlässt ein gemischtes Mapping | Follow-up: eine Entscheidung pro mmap bis zur Veröffentlichung, oder Nachziehen, wenn sie sich ändert |
| H4f-2 | GPU-Ziel von `UVM_MIGRATE` direkt migrieren (H4c-Migration ohne Fault): schließt SD-172 Punkt 1 und den Hinweis Y2 aus #2704 (Semaphore vor Residenz) | **in Arbeit** (`review/uvm-hmm-migrate-gpu`); Plan in `reports/hmm-rea/README.md` §14 |
| H4f-3 | Policy-Ioctls auf CDMM (`SET_PREFERRED_LOCATION`, `SET_ACCESSED_BY`, Read-Duplication) | nach H4f-2, REA zuerst |
| SD-32 | Ein belegter Notifier hält alle späteren RC-Records der GPU (Head-of-Line). Die Ordnung über alle Records ist Absicht (SINGLE-Aktionen, Subdevice-Reihenfolge) | nur mit Designvorschlag (neues Ordnungsmodell) |
| #2020-2 | GPU-Removal: neue RMAPI-Opens ab der Modeset-Removal-Markierung abweisen | **mit Phase 3** |
| #2020-10 | PRIME-Export bei nativem DRM: disownte Sysmem-Objekte über die Host-Seiten bedienen | **mit Phase 3** |
| #2140 | Native (V100-)Retain ohne VA-Space-Prüfung (`rmapi_node::lookup_channel`), Retain ohne Instanz-Eintrag, Link-Reihenfolge | zurückgestellt: ohne Hardware nicht belegbar |

**Weggefallen** (auf master erledigt oder als Stock-Parität belegt):

- **Seit 24.12. erledigt:**
  - #2020-5, -9, -13 über #2593; -11, -12, -14 lehnt `reload_stage1.sh` seit #2536 ab.
  - #2227 (1) und (2) über #2582, Argumentprüfung über #2680. Nicht ausdrücklich behandelt: PID-only-Delegation bei
    DRM-Fence-Import und UVM-Bridge, Kosten des gemeinsamen Slabs (nur wieder aufnehmen, wenn ein Befund kommt).
  - #1992-7 über #2588; c1717c56 über #2590.
  - #2071-1 und -5 als SD-173/SD-174 in #2713 dokumentiert; #2071-2a/2b über #2708/#2713.
  - H4f-1 über #2704. Producer-Mutex pro GPU und #2071-2c sind fertig (Abschnitt 2.2, PR noch zu öffnen).
  - `pr/installer-durable` und `pr/hmm-dead-roots` sind inhaltsgleich auf master (#2699, #2687).
- **#2139 (Notifier-Slot über zwei Seiten): keine Änderung nötig.** Stock (`krcErrorWriteNotifier_CPU`,
  `notifyFillNotifierMemoryTimestamp`) schreibt über `KernelVAddr` bzw. `memmgrMemBeginTransfer`. Bei uns geht der
  Sysmem-Pfad von `write_notifier_slot` über `nv_rs_rmapi_os_kernel_write`: vmap der ganzen Allokation,
  Pending-Unmap-Prüfung über den Seitenbereich, DMA-Sync pro Seite. Der VRAM-Pfad ist nur zusammenhängend.
- **Stock-Parität:**
  - #1924-1: Stock gibt die CPU-Mappings vor dem Free-RPC frei und löscht das Objekt unabhängig vom RPC-Status (`rs_client.c:839-848`).
  - #2140-1: ist über #2140 auf master (`flush_owed`): Ein ausgefallener Release-Flush läuft vor dem nächsten Pass.
- **#1992:** Punkt 4 (Doku-Verweis) ist auf master korrigiert, 3/5/6/8/9/10 über #2252, #2401, #2405, #2407.
- **#2071-3 und -6:** über #2400 und #2403.
- **#2020:** Punkte 4, 7 und 8 in #2020 selbst; der Major zu NOTIFY_VBLANK/FLIP über #2141.
- **#2138-1:** über #2534.
- **#2166-Folgen:** über #2181, #2183 und #2231. Q1b (Ada-Trial ohne feste Releases) über #2224.
- **Kleinere Folgen:** #2137 (PREEMPT_RT-Notiz) über #2232, TSG-Error-Context über #2242, SINGLE-Neuarmierung über #2395.
- **Ältere Aufgaben:** RUSD `0xde` ist auf master; die Profile 620.85.02 und 621.73.03 liegen unter `src/nvidia/src/profile/`.
- **#2017 (Guest-ACPI):** geschlossen, der Fix wurde anders gemergt.

### 2.4 Review-Entscheidungen: Stock-Parität, nicht ändern

Befunde, die geprüft und bewusst so gelassen wurden. Kommt einer davon wieder, gilt die Begründung hier.

| PR | Befund | Warum so |
|---|---|---|
| #2704 U1 | `fatal_signal_pending` in den Populate-Schleifen (`hmm_adapter.c`) | Stock `handle_fault` (`uvm_populate_pageable.c:49-70`) prüft es auch nicht. GUP bricht selbst mit `-EINTR` ab (16-Seiten-Batches); ein kurzer Count nach einem Signal wird wie bei Stock `-ENOMEM`. CodeRabbit hat zurückgezogen. |
| #2704 Y1 | Halter des VA-Space-fd kann das gebundene mm eines anderen Prozesses befüllen | Stock `uvm_api_migrate` nimmt das gebundene mm (`uvm_va_space_mm_or_current_retain_lock`, `uvm_migrate.c:879`), ohne `current->mm` zu vergleichen; der einzige mm-Vergleich ist in `mmap` (`uvm.c:786`). |
| #2704 Y2 | Semaphore eines asynchronen GPU-Migrate signalisiert vor der GPU-Residenz | SD-172 Punkt 1, bis H4f-2. |
| #2713 V1/W4 (Rest, Minor) | Ein Pass kann noch laufen, wenn die GPU schon ENDING ist | `close` steht direkt nach der ENDING-Markierung und wartet den Pass ab, bevor irgendetwas abgebaut wird: dieselbe Reihenfolge wie vorher unter dem RM-API-Lock. |
| #2714 X2 | Ring erst nach erfolgreichem Resync als bedient zählen | Er zählt sofort, damit der Worker läuft; der Worker ist es, der den offenen Resync (`needs_resync`) vor jedem Pass wiederholt. |

---

## 3. Phase 2b: Lücken in Stage 1

### Serie B „HMM“

```mermaid
flowchart LR
    H1["H1 Environment<br/>#2243 ✓"] --> H2["H2 VA-Space hält mm<br/>#2364 ✓"]
    H2 --> H3["H3 pageable Faults<br/>#2517 ✓"]
    H3 --> H4["H4 Migration<br/>#2537 ✓ (+ #2645, #2687, #2688, #2596)<br/>H4a Device-Private · H4b CE-Kopie<br/>H4c GPU-Fault → Migration<br/>H4d CPU-Fault zurück · H4e Evict"]
    H4 --> H4F1["H4f-1 UVM_MIGRATE auf CDMM<br/>#2704 ✓"]
    H4F1 --> H4F2["H4f-2 GPU-Ziel direkt<br/>(SD-172 Punkt 1) · in Arbeit"] --> H4F3["H4f-3 Policy-Ioctls<br/>auf CDMM"]
    H3 -.->|"malloc()-Speicher<br/>auf der GPU"| GOAL(("HMM nutzbar"))
    H5["H5 Tests: Mocks, QEMU,<br/>Trial gegen Stock 615"] -.-> H3 & H4
```

- **H1 bis H4 sind gemergt.** Ab H3 funktioniert `malloc()`-Speicher auf der GPU (`pageable_memory_access`), ab H4
  wandert er in den Videospeicher, standardmäßig aus (`uvm_hmm_migration=0`). Evict beim Entfernen einer GPU und beim
  Suspend ist Teil von #2537. Auf der Karte ist beides im master-Build noch nicht belegt (E6).
- **H4f** (`reports/hmm-rea/README.md` §14): `UVM_MIGRATE` über pageable Speicher.
  - **H4f-1 (#2704):** Stocks Prüfungen, CPU-Ziel befüllt, Opt-out pro VA-Space. Ein GPU-Ziel wandert erst beim
    ersten GPU-Fault (SD-172 Punkt 1).
  - **H4f-2 (in Arbeit):** GPU-Ziel direkt im Ioctl, über die H4c-Migration ohne Fault.
  - **H4f-3:** die Policy-Ioctls auf CDMM.
  - **Danach:** die H4-Kartenbelege auf master neu aufnehmen, mit Stock-Vergleich.
- **Belege:** OGKM 615 `kernel-open/nvidia-uvm/` (`uvm_va_space_mm.c`, `uvm_hmm.c`, `uvm_migrate*.c`).
- **H5 ist kein eigener PR,** sondern die Tests, die jeden Schritt begleiten, plus der abschließende Trial.

### Suspend/S3

- **Stand** (`wip-stuff2` 615-4, nvdiag 21/22 am 14.12.): Die GPU übersteht S3, die Client-Objekte von
  nvidia-modeset und Xorg aber nicht, dazu ein fbdev-WARN.
- **PARITY-Doku:** Ein zweiter 615-Boot nach Suspend/Resume lief noch nie auf Hardware.
- **Neu auf master:** #1932 bringt RTD3 (Runtime-D3cold, opt-in über `rtd3_enable`). Das ist nicht S3, berührt aber
  denselben Pfad `nv_power_management`. Seit dem 24.12. dazu eine fremde Sleep-Serie: `sleep_save_vram` hält die
  Programme einer GPU über Suspend und Hibernation (#2647, #2663, #2766), `s2idle_keep_gpu` hält eine Desktop-Sitzung
  über Suspend-to-idle (#2735, #2747, #2822), und #2263 schließt die RM-API- und UVM-Dateien während des Sleeps.
  Vor einem eigenen Suspend-PR prüfen, was davon die Befunde von nvdiag 21/22 schon abdeckt.
- **Vorgehen:**
  1. nvdiag 21/22 auf master wiederholen (Abschnitt 5).
  2. REA bzw. OGKM für `nv_power_management` und das Wiederherstellen der Clients.
  3. Ein PR.

### Compute-Reste 615-2

- **Erledigt in master:**
  - Reserve-Heap wie Stock (#1418),
  - CPU-RM-Reserve am Regionsende (#1567),
  - Zero-FB-Region (#1568; für die alte VGA-Konsole entfällt sie wie bei Stock, #2315),
  - `cuInit` ohne Root unter 615 (`abed8d42`).
- **Noch offen:**
  - **Heap-Abstand:** Ob `total_mem` jetzt Stock entspricht, zeigt erst der nvsuite-FB-Probe. Zuletzt waren es
    414 MiB weniger als Stock, nach den Fixes erwartet: +0x30000.
  - **`FB_STATS_GET`** (`0x2080132f`): nur, wenn eine Anwendung es braucht.
  - **Nie im 615-Modus geprüft:** Display-Instmem, GPU-Nice, MemoryMapper `0xfe`.

---

## 4. Phase 3: Stage 2 für 615

```mermaid
flowchart TD
    A["nvkms-ABI 615 extrahieren<br/>(nvkms-api.h, kapi) als Profildaten"] --> B["nvidia_rs_modeset für die 615-Form"]
    A --> C["nvidia_rs_drm für die 615-Form"]
    B --> D["drm-removal neu aufsetzen<br/>(6 eigene Commits aus pr/drm-removal)<br/>+ #2020-2, #2020-10"]
    C --> D
    B --> E["install_desktop_boot / reload:<br/>Stage-2-Eintrag für Profile"]
    D --> F["Evidenz: nvt29, nvsuite Stage 2"]
    E --> F
    F --> G["PARITY 615 Stage 2 · Daily Driver"]
```

- **Ausgangslage:** Stage 2 läuft heute nur in der 580-Form. Es gibt einen Field-Report RTX 4060 (AD107) mit
  580.196.07. Für Profile legt `desktop_release.sh` bisher nur Stage 1 an („Stage 2's nvkms-api.h is 580's“).
- **Neu auf master:** #1966 bedient 620-NVKMS-Clients (Stock-Kommandonummerierung, vblank-Semaphore). Vor dem
  615-Schnitt prüfen, wie viel davon für die 615-Form wiederverwendbar ist.
- **ABI als Profildaten:** Die nvkms-ABI wird wie die RM-Tabellen aus dem Release extrahiert
  (`tools/gmc_facts.py`/`driver_profile.py`). So bekommt jedes spätere Profil (621) seine Stage-2-ABI mit, das deckt
  Querschnitt Q4 ab.
- **`pr/drm-removal`** enthält 14 Commits. Acht davon sind die alte Bridge-Serie (#2020, gemergt), es bleiben also
  sechs eigene: nvidia-modeset/drm bei GPU-Removal. Diese werden nach Stage-2-Grundlage neu implementiert, zusammen mit
  #2020-2 und #2020-10.
- **Vor dem Schnitt:** per OGKM 580 gegen 615 klären, wie groß der Unterschied in `nvkms-api.h`, `nvkms-kapi.h` und
  `nv-modeset-interface.h` ist.

---

## 5. Was du per nvdiag / nvsuite protokollieren solltest

Alle Läufe auf einem **reinen master-Build**, jeweils mit Stock 615 als Vergleich, wo es geht. Fallnummern wie in
`wip/nvdiag.sh`.

| # | Wann | Was | Belegt | Werkzeug |
|---|---|---|---|---|
| E1 | **jetzt** (M4) | Ada-Trial der master-Form: Boot, `nvidia-smi`, CUDA-Rundlauf, Parity-Suite, Perf | erster HW-Lauf des Profil-Frameworks | `sudo GSP_RM=615.71.09 bash tools/ada_single_gpu_trial.sh run` |
| E2 | **jetzt** (M1 erreicht) | nvsuite-Grundlauf Stage 1 (alle Desktop-Fälle ohne HMM) | Stage-1-Desktop auf master | `nvsuite`, nvdiag 13/17/18/19/23/24 |
| E3 | **jetzt** (#2227 gemergt) | sddm-Greeter, Login, GLX | rm-share, Vorfall 19.12. | nvdiag 2 + Xorg-Log |
| E4 | **jetzt** (#2229/#2242 gemergt) | provozierter Kanal-Fault: Error-Notifier, Error-Context-DMA, Xid | RC-Pfad (#2176/#2229/#2242) | `gpu_fault_probe.py` |
| E5 | **jetzt** (Serie A gemergt) | vblank-Callbacks (RG_SEM), Hotplug, DPMS | Display-Events | nvdiag 18/19, `gsp_route_trace=1` |
| E6 | **jetzt** (H4 gemergt) | H2: `UVM_MM_INITIALIZE`; H3: `malloc` auf GPU; H4: Migration (`uvm_hmm_migration=1`); nach #2704: `cudaMemPrefetchAsync` auf `malloc`-Speicher (CPU- und GPU-Ziel) | HMM | nvdiag 12, `nvt24`, `nvt26`, `hmm_check.py` |
| E7 | nach H3 | Compute: FB-Probe gegen Stock (Heap-Abstand) | 615-2 | nvsuite `fb_stats`, nvdiag 10 |
| E8 | vor dem Suspend-PR | S3 mit laufendem Desktop, zweiter Boot nach Resume | Suspend | nvdiag 21/22 |
| E9 | Ende Phase 2 | **Spur A2**: Spiele-Benchmarks (Vulkan/Proton) | 615-5 | `ada_gaming_bench.py` |
| E10 | Phase 3 | Stage 2: Desktop, Video, Entladen | Stage 2 | `nvt29`, nvsuite Stage 2 |
| E11 | zurückgestellt | cuda-gdb mit ioctl-Capture | Debugger-Recht | braucht CUDA-Toolkit |
| E12 | **jetzt** (#2536, #2593, #2699 gemergt) | Live-Reload Stage 1 (Paar-Prüfung, Abbruch zwischen den Kopien, Rollback) | #2020-1/-3/-5/-6/-9 | `tools/reload_stage1.sh` |
| E13 | **jetzt** (#2708, #2713 gemergt); nach Producer pro GPU und 2c nochmal mit `uvm_r620_faults=3` | R620-Faults unter Last: CUDA mit Managed Memory und HMM, dazu Desktop; danach GPU entladen. Im Log: kein `push timed out` (SD-173), kein `REGISTER … not answered` (SD-174). Mit 2c: pageable Faults auch während UVM-Ioctls bedient | Fault-Service ohne RM-API-Lock | nvdiag 12, `gsp_route_trace=1` |
| E14 | nach #2714 | V100 (VFIO-VM): Stock-`nvidia-uvm.ko` über die Bridge laden und wieder entladen, danach Managed-Faults auf dem nativen Legacy-Ring | #2071-4 | `tools/vm/run_vfio_guest.py --bdf <bdf>` |

E1 bis E6, E12 und E13 können in einem Lauf zusammengefasst werden: ein master-Build, erst der Trial, dann der
Desktop, dann HMM und der Reload.

---

## 6. Querschnitt Q: neue Profile leicht machen

| | Punkt | Stand |
|---|---|---|
| Q1 | Skripte release-frei | ☑ #2166, #2224, #2231 |
| Q2 | nvsuite-Erwartungen je Profil | ☐ |
| Q3 | Checkliste „neues Profil“ bis zur Evidenz in `docs/DRIVER_PROFILES.md` | ☐ |
| Q4 | Stage-2-ABI je Profil | ☐ (Teil von Phase 3) |
| Q5 | Profile 620.85.02 und 621.73.03 im Baum | ☑ auf master |

## 7. Danach: Phase 4

Stock 621.73.03 installieren, Ada-Trial `GSP_RM=621.73.03`, nvsuite für Stage 1 und Stage 2, PARITY, Daily Driver.

## 8. Arbeitsweise (Notizen)

- **Runde pro PR:** Fix auf `review/<name>`, Gate per `workflow_dispatch` (`build.yml`) auf dem review-Branch, erst
  nach grünem Gate `pr/<name>` vorspulen. Reine Merge-Konflikte dürfen sofort vorgespult werden.
- **Nie master in offene PRs cherry-picken,** nur mergen („Merge master into <name>“). Sonst zählt CodeRabbit die
  Picks als Commits des PRs.
- **Lokal nur `cargo fmt`.** Es erfasst `src/nvidia/kernel/*.rs` nicht (kein Cargo-Mitglied): dort Struct-Literale,
  Felder und Import-Reihenfolge von Hand prüfen. Ein neues `SlotState`-Feld ohne Initialisierer in `link` hat das
  Gate von #2713 einmal rot gemacht (E0063).
- **Makefile-Exportliste:** Konflikte in der `-u nv_rs_*`-Liste entstehen bei fast jedem master-Merge; als Vereinigung
  beider Seiten auflösen.
- **Tests mit globalem Zustand:** Tabellen als Typ bauen und im Test eine lokale Instanz prüfen (#2714
  `FaultIntrOwners`), sonst laufen parallele Tests gegeneinander.
- **Kernel-Code:** kein `copy_from_slice`/`starts_with` (`tools/check_rust_hygiene.py`, seit #2711), stattdessen
  `nv_rs_core::le::idx`. Jedes `unsafe` mit `// SAFETY:`.
- **Lock-Ränge** (`lock_order.rs`): RmapiNode → MmapLock → Uvm → FaultService → … → Producer. Den
  FaultService-Mutex halten nur `link`, `poll`, `close`, `unlink`, `with_table`, `abandon` (`uvm_r620.rs`); kein
  HMM-Invalidation-Pfad nimmt ihn. Mit 2c kommt `HmmDeferred` (Rang 13) als strikter Leaf dazu: der Pass nimmt ihn
  unter FaultService, der HMM-Pass unter Uvm; `nv_rs_uvm_lock` nimmt der Pass in keinem Modus mehr. Stock nimmt sie
  in derselben Reihenfolge: erst den ISR-Lock, dann mm und VA-Space (`uvm_gpu_replayable_faults.c:2069-2071`).
- **Fault-Ring seit #2900:** zwei Ringmodelle (`RingModel::Gv100`/`Gp100`). Neue Registerzugriffe im Ring nur über
  `self.read_put`, `self.write_get`, `self.read_cursors`, nie direkt über die GV100-Konstanten.
- **Stock-Belege:** OGKM-Bäume 580.178.04, 615.71.09, 620.70.06, 620.85.02, 621.73.03. Befunde gegen 615 prüfen,
  bevor ein Review-Punkt umgesetzt wird (Abschnitt 2.4).

## 9. Aufräumen im Fork

Gemergt oder überholt; vor dem Löschen wird jeder Branch einzeln geprüft:

- Event-Kette `*-v5`, `*-v6` und `*-v7` (`pr/gsp-rpc-first-profile-v7`, `pr/disp-event-actions-v7`), `pr/rc-single-arm-order`
- `pr/gmc-vblank-v5`, `pr/modeset-user-copy-before-kms-ref`, `pr/uvm-r620-instances-v6`, `pr/uvm-r620-table-v1`, `pr/desktop-interrupt-v1`
- `pr/scripts-profile-release`, `pr/profile-modinfo-v1`, `pr/desktop-sandbox-profiles-v1`
- `pr/rm-share-v3`, `pr/rm-share-v4`, `review/rm-share-v4`, `pr/readme-restructure`
- `pr/legacy-share-free`, `review/legacy-share-free-v1` (c1717c56 ist über #2590 übernommen)
- `pr/uvm-hmm-h3`, `review/uvm-hmm-h3`, `review/uvm-hmm-h3-v1`, die alte `review/uvm-hmm-h4`
- `pr/test-guest-acpi-power-stub` (#2017 geschlossen)
- inhaltsgleich auf master: `pr/installer-durable` (#2699), `pr/hmm-dead-roots` (#2687)
- gemergt seit 24.12.: `pr/`/`review/` von #2704 (`uvm-hmm-migrate`), #2536, #2537, #2582, #2588, #2590, #2593, #2596, #2598, #2645, #2687,
  #2688, #2708 (`uvm-kchan-producer`), #2713 (`uvm-r620-service-lock`)
- nach den Merges: alle `review/*` der gemergten PRs
