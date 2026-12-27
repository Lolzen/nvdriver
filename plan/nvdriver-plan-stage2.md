---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 27.12.2026, master dcbbc22d"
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
        M5 HMM nutzbar : H1–H4, H4f-1 gemergt : H4f-2 approved, H4f-3 fertig
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code ✓ (offline) : nvkms-ABI 615 : modeset, Skripte
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Stand 27.12.** Sieben PRs sind offen: #2975, #2978, #3150, #3151, #3536, #3537, #3574 (Abschnitt 2.2); #3538 ist gemergt. Das Follow-up zu #2975 und
> H4f-3 (3a bis 3c-2) sind fertig, aber noch ohne PR. Weil die Merges upstream dauern, geht die Arbeit auf dem Branch
> **`staging`** weiter: aktueller master plus alles Fertige, samt gelöster Konflikte (**Abschnitt 9**). Der nächste
> Hardware-Schritt bleibt **M4** auf der RTX 4090: die master-Form lief dort noch nie
> (`docs/PARITY_AND_UNLOCKS.md`); erster Fremdbeleg auf einer RTX 3090 (#2975, #2978) ist grün.

---

## 1. Überblick: Phasen und Abhängigkeiten

```mermaid
flowchart TD
    subgraph P2a["Phase 2a · Stage-1-PRs (fertig bis auf Follow-ups)"]
        direction LR
        DONE["Warteschlange, Serie A, RC-Folgen,<br/>rm-share, Reload-Paar, Installer,<br/>#3047 GPU-Ende ✓"]
        OPEN["#2975 2c · #2978 H4f-2<br/>#3150 Take · #3151 RC-Notifier<br/>#3536 · #3537 · #3574"]
        FU["offene Follow-ups<br/>(Abschnitt 2.3)"]
        DONE ~~~ OPEN ~~~ FU
    end
    subgraph P2b["Phase 2b · Lücken"]
        direction LR
        H13["HMM H1–H4 ✓"] --> H4f1["H4f-1 #2704 ✓"] --> H4b["H4f-2 #2978 · H4f-3 ✓"]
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
        ABI["nvkms-ABI 615 ✓"] --> NAT["modeset 615 ✓"] --> EV2["Evidenz Stage 2"]
    end
    P2a --> P2c
    P2b --> P2c
    P2c --> P3
```

---

## 2. Phase 2a: Stage 1 fertigmachen (PRs)

### 2.1 Gemergt seit dem letzten Stand (25.12.)

| Bereich | PRs |
|---|---|
| Fault-Service | #2714 (#2071-4: Stock-`nvidia-uvm.ko` gibt den Fault-Ring zurück, er wird ab dem Hardware-GET wieder bedient), #2974 (ein Producer-Mutex pro Push-Port einer GPU) |
| Follow-ups dazu | #2986 (#2714 BB1/BB5: ein bei der Rückgabe verworfener Cancel gibt RC keine Identität), #2987 (#2974: das Producer-Token entsteht erst nach dem Mutex, Port-Tabellen gleich groß), #2994 (ein bestätigter Cancel, dessen Flush scheitert, gibt RC seine Identitäten) |
| UVM | #3017 (H2-Folge: ein 610.43.03-Aufrufer latcht seine libcuda-Release beim UVM-Open, `INIT_FLAGS_MASK_R610`) |
| Fremd, aber relevant | #3018 (SD-278: Videospeicher-Allokation wartet auf den Scrub ohne den RM-API-Lock), #3051 (`test_uvm_node_lock_order.py` ohne O(N²)-Scans), #3045 (gemeinsame Header-Prototypen, `-Wmissing-prototypes`), #3052/#3058 (Kernel-Warnungen, `extern "C"`-Blöcke zusammengefasst) |
| 615 | #3538 (25ffe49c: `internalFlags` der Kanalgruppe auch unter 615 löschen, ein Client kann GSP-RM keine Gruppen-ID vorgeben) |

### 2.2 Offen im Review

| PR | Inhalt | Stand |
|---|---|---|
| #2975 | #2071-2c: Mode 3 beantwortet pageable Faults ohne `nv_rs_uvm_lock`, aus HMMs Deferred-Tabelle unter eigenem Leaf-Mutex (`Lock::HmmDeferred`); Schreib-Cancel nur für Writes/Atomics (SD-175) | Head 18fb3844, Gate grün. CodeRabbit APPROVED (6519231361), keine offenen Threads. Offen: Änderungswunsch von JoshyDo (6514536578) |
| #2978 | H4f-2: GPU-Ziel von `UVM_MIGRATE` direkt migriert und gemappt (SD-172 Punkt 1) | Head 78f041fd, Gate grün. Approved von CodeRabbit (6519509441) und randomchaos7800-hub (6520006032). Offen: nur der Änderungswunsch von JoshyDo (6514531051); der Kartenbeleg ist gepostet |
| #3150 | `pr/uvm-fault-take-owed`: #2714 BB2–BB4, beim Take durch Stock bleibt nichts geschuldet | CodeRabbit APPROVED (6518022870). Hardware-Hold von JoshyDo (Beleg E14) |
| #3151 | `pr/rc-notifier-wait`: SD-32 geschlossen, RC-Notifier und Kernel-Zugriffe auf Client-Speicher warten ein überlappendes DMA-Unmap ab | CodeRabbit APPROVED (6516621013). Hardware-Hold von JoshyDo |
| #3536 | `pr/nvkms-client-615`: 615- und 621-Clients in `nvidia_rs_modeset` | Head 537e500a, Gate grün, CodeRabbit APPROVED (6520049453). Es fehlt ein Review eines Menschen |
| #3574 | `pr/field-report-4090-615-round2`: Field Report der Kartenläufe vom 27.12. (nur Doku) | Head 05e64655. CodeRabbits vier Doku-Befunde (6520043942) sind umgesetzt, das Re-Review fehlt |
| #3537 | `pr/drm-prime-after-removal`: #2020-10, PRIME-Export von Systemspeicher nach dem GPU-Removal | Head 762af302, CodeRabbit APPROVED (6519984571). randomchaos7800-hub (6519869320) ist umgesetzt, das Re-Review fehlt. Removal-Test auf der 4090 bestanden (`nvt29`) |
| (PR nach #2975) | `pr/uvm-hmm-deferred-fairness`: Follow-up mit den Punkten aus 2.3 | fertig, mit den Fixes aus #2975 gemergt, Gate grün (b103a583); dazu 062ea506, nur Doku (Hinweis aus CodeRabbits Review 6519230908 zu #2975), und 6336cc6c, der schnelle Fault-Takt (Abschnitt 9, Punkt 11) |
| (PR nach #2978) | `pr/uvm-hmm-policy`: H4f-3a, Policy-Ioctls auf pageable Speicher (Abschnitt 3) | fertig, Gate grün (bf28a2db) |
| (PR danach) | `pr/uvm-hmm-residency`: H4f-3b, Residenz eines GPU-Faults nach der Policy | baut auf 3a auf, Gate grün (c4c9f4dc) |
| (PR danach) | `pr/uvm-hmm-preferred-unmap`: H4f-3c-1, eine bevorzugte GPU verliert beim Setzen ihre Systemspeicher-Mappings | baut auf 3b auf, Gate grün (f5229f12) |
| (PR danach) | `pr/uvm-hmm-accessed-map`: H4f-3c-2, Accessed-By-Mappings beim Setzen und nach `UVM_MIGRATE` zur CPU | baut auf 3c-1 auf, Gate grün (f81ed672) |

### 2.3 Follow-ups

Fertig in `pr/uvm-hmm-deferred-fairness` (und damit in `staging`):

| Quelle | Punkt |
|---|---|
| #2975 (gigeconomystudio) | Veralteter Kommentar zu Resolving-Einträgen; Anteil pro VA-Space nur noch unter Konkurrenz, sonst die ganze Tabelle |
| #2975 SS1 | Fehlgeschlagene Antworten geben ihren Platz in einer vollen Tabelle ab, wenn kein Cancel mehr fertig wird |
| #2975 SS2 | Ein Channel-Release verwirft die wartenden Faults eines lebenden Geschwister-Channels nicht mehr |
| #3047, #3003 | Der Retry beim GPU-Ende hält RM-API-Lock und `nv_rs_uvm_lock` nicht mehr über seine Pausen; die Unmap-Pfade nehmen `nv_rs_uvm_hmm_cleared` |

Offen:

| Quelle | Punkt | Vorgehen |
|---|---|---|
| #2020-10 | PRIME-Export bei nativem DRM: Systemspeicher eines entfernten GPUs über die Host-Seiten bedienen | im Review: #3537 |
| #2140 | Native (V100-)Retain ohne VA-Space-Prüfung (`rmapi_node::lookup_channel`), Retain ohne Instanz-Eintrag, Link-Reihenfolge | zurückgestellt: ohne Hardware nicht belegbar |

Seit dem letzten Stand erledigt (auf `staging`, Abschnitt 9.4): #2975 RR4 bis RR6, #2978 LL2 und #2994. #2020-2 entfällt:
Stock 615 nimmt normale Opens während `nvidia_modeset_remove` ebenfalls noch an. Nur die nichtblockierenden,
verzögerten Opens weist es dann ab (`is_accepting_opens`, `nv.c:2102`); die gibt es bei uns nicht.

### 2.4 Review-Entscheidungen: Stock-Parität, nicht ändern

Befunde, die geprüft und bewusst so gelassen wurden. Kommt einer davon wieder, gilt die Begründung hier.

| PR | Befund | Warum so |
|---|---|---|
| #2704 U1 | `fatal_signal_pending` in den Populate-Schleifen (`hmm_adapter.c`) | Stock `handle_fault` (`uvm_populate_pageable.c:49-70`) prüft es auch nicht. GUP bricht selbst mit `-EINTR` ab (16-Seiten-Batches); ein kurzer Count nach einem Signal wird wie bei Stock `-ENOMEM`. CodeRabbit hat zurückgezogen. |
| #2704 Y1 | Halter des VA-Space-fd kann das gebundene mm eines anderen Prozesses befüllen | Stock `uvm_api_migrate` nimmt das gebundene mm (`uvm_va_space_mm_or_current_retain_lock`, `uvm_migrate.c:879`), ohne `current->mm` zu vergleichen; der einzige mm-Vergleich ist in `mmap` (`uvm.c:786`). |
| #2704 Y2 | Semaphore eines asynchronen GPU-Migrate signalisiert vor der GPU-Residenz | SD-172 Punkt 1, bis H4f-2. |
| #2713 V1/W4 (Rest, Minor) | Ein Pass kann noch laufen, wenn die GPU schon ENDING ist | `close` steht direkt nach der ENDING-Markierung und wartet den Pass ab, bevor irgendetwas abgebaut wird: dieselbe Reihenfolge wie vorher unter dem RM-API-Lock. |
| #2978 LL3 | Daten bereits verschobener Seiten nach einem Kanalbruch | Wiederherstellung folgt den Evict-Regeln (SD-114), auch eine genullte Seite, wenn kein Zurückkopieren geht; eine datenerhaltende Politik betrifft jeden HMM-Migrationspfad. Standard aus (`uvm_hmm_migration=0`). |
| #2978 (Stock-Vergleich) | Stock 620 migriert pageable Speicher bei `UVM_MIGRATE` nicht auf die GPU | Stock 620 auf x86 setzt `uvm_disable_sam_migration` standardmäßig (`uvm_va_space.c:50-54`), `UVM_MIGRATE` geht dann zur CPU (`uvm_migrate.c:985-988`); genau das macht `uvm_hmm_migration=0`. |
| #1924-1 | Native Teardown gibt Mappings frei und löscht das Objekt unabhängig vom Free-RPC | Stock gibt die CPU-Mappings vor dem Free-RPC frei und löscht das Objekt unabhängig vom RPC-Status (`rs_client.c:839-848`). |
| #2139 | Notifier-Slot über zwei Seiten | Stock (`krcErrorWriteNotifier_CPU`, `notifyFillNotifierMemoryTimestamp`) schreibt über `KernelVAddr` bzw. `memmgrMemBeginTransfer`; unser Sysmem-Pfad (`nv_rs_rmapi_os_kernel_write`) mappt die ganze Allokation, der VRAM-Pfad ist nur zusammenhängend. |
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
    H4F1 --> H4F2["H4f-2 GPU-Ziel direkt<br/>#2978 offen"] --> H4F3["H4f-3 Policy-Ioctls<br/>3a–3c-2 fertig, in staging"]
    H4F2 --> END["#3047 PTEs beim<br/>GPU-Ende ✓"]
    H3 -.->|"malloc()-Speicher<br/>auf der GPU"| GOAL(("HMM nutzbar"))
    H5["H5 Tests: Mocks, QEMU,<br/>Trial gegen Stock 615"] -.-> H3 & H4
```

- **H1 bis H4 sind gemergt.** Ab H3 funktioniert `malloc()`-Speicher auf der GPU (`pageable_memory_access`), ab H4
  wandert er in den Videospeicher, standardmäßig aus (`uvm_hmm_migration=0`). Evict beim Entfernen einer GPU und beim
  Suspend ist Teil von #2537. Auf der Karte ist beides im master-Build noch nicht belegt (E6).
- **H4f** (`reports/hmm-rea/README.md` §14): `UVM_MIGRATE` über pageable Speicher.
  - **H4f-1 (#2704):** Stocks Prüfungen, CPU-Ziel befüllt, Opt-out pro VA-Space. Ein GPU-Ziel wandert erst beim
    ersten GPU-Fault (SD-172 Punkt 1).
  - **H4f-2 (#2978, offen):** GPU-Ziel direkt im Ioctl, über die H4c-Migration ohne Fault. Auf RTX 3090 belegt
    (Fremdtest): Kernel danach mit Videospeicher-Tempo; der Prefetch kopiert Seite für Seite (~43 µs pro Seite).
  - **H4f-3** (`reports/hmm-rea/README.md` §15): die Policy-Ioctls auf CDMM (`SET/UNSET_PREFERRED_LOCATION`,
    `SET/UNSET_ACCESSED_BY`, Read-Duplication).
    - **3a-1 (fertig, Gate grün):** die Policy-Tabelle pro Datei (`HmmPolicies`, 64 Spans).
    - **3a-2 (fertig, Gate grün, `pr/uvm-hmm-policy`):** die Ioctls nehmen pageable Spans an, Prüfungen in Stocks
      Reihenfolge, Read-Duplication `NV_OK`, Policy in der Tabelle, gelöscht bei Unmap/Clear über einen eigenen
      Interval-Notifier.
    - **3b (fertig, Gate grün, `pr/uvm-hmm-residency`):** ein GPU-Fault wählt die Residenz nach
      `block_select_processor_residency` (`select_residency`): Systemspeicher, wenn die CPU bevorzugt ist oder die
      Seite dort bekannt ist und die GPU in `accessed_by` steht; sonst die fault-ende GPU. Die CPU-Residenz wird pro
      Block wie bei Stocks `populate_region`/`remove_cpu_chunks` geführt. `UVM_MIGRATE` liest keine Policy für die
      Residenz (Stock: explizites Ziel). Kein Thrashing-Pin (SD-279).
    - **3c-1 (fertig, Gate grün, `pr/uvm-hmm-preferred-unmap`):** wo `UVM_SET_PREFERRED_LOCATION` den Ort ändert, verliert
      die neue bevorzugte GPU ihre Systemspeicher-Mappings (`preferred_location_unmap_remote_pages`).
    - **3c-2 (fertig, Gate grün, `pr/uvm-hmm-accessed-map`):** Accessed-By-Mappings auf Systemseiten: beim Setzen von
      Accessed-By (bekannte Seiten und erste Seite je Block), für eine alte bevorzugte GPU in ihrem eigenen
      Accessed-By und nach `UVM_MIGRATE` zur CPU. Was noch abweicht, steht in SD-279 (u. a. keine Mappings
      weiterer GPUs nach einem Fault, keine Peer-Mappings).
  - **#3047 ✓ (gemergt):** HMM-PTEs einer GPU werden bei ihrem Ende abgebaut.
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
  - Display-Instmem, GPU-Nice und MemoryMapper `0xfe` sind gegen die 615-Quellen geprüft (Abschnitt 9.4).

---

## 4. Phase 3: Stage 2 für 615

```mermaid
flowchart LR
    A["nvkms-ABI 615 extrahieren<br/>(nvkms-api.h, kapi) als Profildaten"] --> B["nvidia_rs_modeset für die 615-Form"]
    A --> C["nvidia_rs_drm: geprüft,<br/>keine Anpassung nötig"]
    B --> D["PRIME-Export nach<br/>GPU-Removal (#2020-10)"]
    C --> D
    B --> E["install_desktop_boot / reload:<br/>Stage-2-Eintrag für Profile"]
    D --> F["Evidenz: nvt29, nvsuite Stage 2"]
    E --> F
    F --> G["PARITY 615 Stage 2 · Daily Driver"]
```

- **Stand:** Der Code ist offline fertig und liegt auf `staging` (Einzelheiten in Abschnitt 9.4, Punkte 6 bis 10). Es
  fehlt jeder Lauf auf einer Karte: Stage 2 mit einem Treiberprofil hat noch keine Hardware gesehen. Für die 580-Form
  gibt es einen Field-Report RTX 4060 (AD107) mit 580.196.07.
- **Clients:** `nvidia_rs_modeset` bedient 580-, 615- und 620/621-Clients mit den Layouts ihres Releases.
- **`nvidia_rs_drm`** braucht keine 615-Form: Ioctls und Strukturen sind in 580, 615, 620 und 621 binär gleich.
- **`pr/drm-removal`** ist überholt: Seine sechs eigenen Commits sind mit #2020 auf master gelandet. Übrig war nur
  #2020-10.
- **Desktop-Skripte:** Installer und Reload bieten Stage 2 jetzt für jedes Treiberprofil an.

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
| E6 | **jetzt** (H4 gemergt) | H2: `UVM_MM_INITIALIZE`; H3: `malloc` auf GPU; H4: Migration (`uvm_hmm_migration=1`); `cudaMemPrefetchAsync` auf `malloc`-Speicher (CPU- und GPU-Ziel), nach #2978 mit 16 MiB, 256 MiB, 1 GiB. Auf GA102 schon fremd belegt (#2975/#2978), auf AD102 offen | HMM | nvdiag 12, `nvt24`, `nvt26`, `hmm_check.py` |
| E7 | nach H3 | Compute: FB-Probe gegen Stock (Heap-Abstand) | 615-2 | nvsuite `fb_stats`, nvdiag 10 |
| E8 | vor dem Suspend-PR | S3 mit laufendem Desktop, zweiter Boot nach Resume | Suspend | nvdiag 21/22 |
| E9 | Ende Phase 2 | **Spur A2**: Spiele-Benchmarks (Vulkan/Proton) | 615-5 | `ada_gaming_bench.py` |
| E10 | nach E2 und E16, Code ist in `staging` | Stage 2 mit dem 615-Profil: Login, Moduswechsel, DPMS, Hotplug, vblank, Video, Entladen, danach zurück auf Stage 1 | Stage 2 unter 615, erster Lauf | `install_desktop_boot.sh`, `nvt29`, nvsuite Stage 2 |
| E15 | vor dem Merge von H4f-3b (3b ist nur offline aus OGKM abgeleitet) | Stock 615: `cudaMemAdvise` (`SetPreferredLocation`, `SetAccessedBy`, `SetReadMostly`) auf `malloc`-Speicher, mit und ohne folgendes Prefetch: UVM-Ioctl-Folge und Status ([O], nur Userspace-Capture) | H4f-3 | `tools/ioctl_capture/capture_stock.sh` |
| E16 ✓ | erledigt am 27.12. | 615 auf der 4090: `nvidia_rs` mit `gsp_sleep_selftest=1` laden, danach nvidia-smi und ein kurzer CUDA-Test | S3 (Abschnitt 9.4) | dmesg: `sleep self-test: PASSED if 1, 0` mit 1 und 0 |
| E11 | zurückgestellt | cuda-gdb mit ioctl-Capture | Debugger-Recht | braucht CUDA-Toolkit |
| E12 | **jetzt** (#2536, #2593, #2699 gemergt) | Live-Reload Stage 1 (Paar-Prüfung, Abbruch zwischen den Kopien, Rollback) | #2020-1/-3/-5/-6/-9 | `tools/reload_stage1.sh` |
| E13 | **jetzt** (#2708, #2713, #2974 gemergt); nach #2975 nochmal mit `uvm_r620_faults=3` | R620-Faults unter Last: CUDA mit Managed Memory und HMM, dazu Desktop; danach GPU entladen. Im Log: kein `push timed out` (SD-173), kein `REGISTER … not answered` (SD-174). Mit 2c: pageable Faults auch während UVM-Ioctls bedient | Fault-Service ohne RM-API-Lock | nvdiag 12, `gsp_route_trace=1` |
| E14 | **jetzt** (#2714, #2986 gemergt) | V100 (VFIO-VM): Stock-`nvidia-uvm.ko` über die Bridge laden und wieder entladen, danach Managed-Faults auf dem nativen Legacy-Ring | #2071-4 | `tools/vm/run_vfio_guest.py --bdf <bdf>` |

**Reihenfolge mit einem `staging`-Build** (Werkzeuge: `nvpull`, `nvtests` von `wip-tools`):

1. Stock-Referenzen S2, S4 und S8 (`nvd24`, `nvd26`, `nvd27`; `nvd18`, `nvd19`, `nvd23`; `e4-rc`), S6 zuletzt.
2. `ada_single_gpu_trial.sh prepare`, dann im Test-Boot der Trial (E1, E7) und in einem zweiten Test-Boot der
   Sleep-Selbsttest (E16) über `EXTRA_INSMOD="gsp_sleep_selftest=1"`. Bis dahin nichts pullen oder bauen: `run` verlangt
   genau den vorbereiteten Stand.
3. Stage-1-Desktop (E2, E3, E5, E12): `nvbuild`, `stage1`, `nvsuite`, danach `nvd18`, `nvd19`, `nvd23`.
4. HMM (E6, E13): `nvthmm` ohne Migration (#2975), `nvthmmmig` mit `uvm_hmm_migration=1` (#2978).
5. Advise-Läufe (Gegenstück zu S7, H4f-3) und Kanal-Fault (E4, #3151) mit HMM geladen, ohne Desktop.
6. Stage 2 (E10): zuerst `nvt29` auf der Konsole. Der Stage-2-Desktop braucht Wayland oder Xorgs `modesetting`-Treiber;
   mit `nvidia_drv.so` endet Xorg mit `No valid modes` (`docs/DESKTOP.md`).

### 5.1 Stock-Referenzläufe (jetzt, unter Stock 615.71.09)

Die Vergleichsbasis für E5 bis E8, E13 und E15 läuft unter Stock, ohne Neuladen und ohne nvidia_rs. Jeder Lauf liegt
danach als `nvrs-diagNN-stock.tar.gz` bzw. unter `~/nvdriver-baseline/` vor; der spätere master-Lauf wird dagegen
gehalten. Evidenzkategorie [O] (Stock beobachtet, nur Userspace), getrennt von den nvidia_rs-Läufen.

| # | Für | Was | Befehl (aus dem Stock-Desktop) | Ergebnis |
|---|---|---|---|---|
| S1 | Q2, alle E | nvsuite-Referenz der Release auffrischen (fb.heap, Erwartungen je Test) | `nvsuite` | `~/nvdriver-baseline/nvsuite-stock/615.71.09/` |
| S2 | E6, H4f-2/-3 | HMM: CUDA auf `malloc`, Migration, Prefetch (Xid-Zahl, wo die Seiten liegen) | `nvd24`, `nvd26`, `nvd27` | `nvrs-diag24/26/27-stock` |
| S3 | E7 | Heap-Lücke: FB-Region und CUDA-Heap | `nvd25` | `nvrs-diag25-stock` |
| S4 | E5 | Monitore, Modi, Vsync; Hotplug, DPMS; DP nach Monitor-aus | `nvd18`, `nvd19`, `nvd23` | `nvrs-diag18/19/23-stock` |
| S5 | E3, E5 | UUID CUDA = Vulkan, NVDEC/NVENC | `nvd17` | `nvrs-diag17-stock` |
| S6 | E8 | Suspend mit Desktop | `nvd22` (zuletzt, Desktop geht weg) | `nvrs-diag22-stock` |
| S7 ✓ | E15 | `cuMemAdvise` mit und ohne folgendes Prefetch, auf `malloc`- und Managed-Speicher: UVM-Ioctl-Folge, Status, Attribute | `capture_stock.sh run e15-<mem>-<mode> -- …/uvm-prefetch-advise-test 0000:0d:00.0 --memory <mem> --mode <mode>` je `malloc`/`managed` × `full`/`advise-only` | `captures/e15-*.jsonl`, JSON-Zeile mit `failed_calls` |
| S8 | E4, #3151 | provozierter Kanal-Fault: Fehlercode, Xid, Erholung im selben Prozess | `capture_stock.sh run e4-rc -- …/cuda-rc-recovery-parity` (ohne weiteres Argument); dazu `dmesg \| grep Xid` | `captures/e4-rc.jsonl`, Xid-Zeilen |

- **Reihenfolge:** S1 zuerst (fasst S2 bis S5 teils schon ab), S6 zuletzt.
- **S7:** `tools/uvm_prefetch_advise_test.c` (`wip-tools`) kann `--memory malloc` und `--mode advise-only`. Auf
  `malloc`-Speicher bricht ein abgelehnter Advise-, Attribut- oder Prefetch-Aufruf den Lauf nicht ab, sondern landet mit
  Status in `failed_calls`; „passed“ entscheiden dort nur die Kernel-Daten. Bauen wie im Kopf der Datei.
- **S7 erledigt (26.12., Stock 615.71.09, AD102, [O]):** alle vier Läufe bestanden, Kernel-Daten gleich. Ergebnis:
  - libcuda gibt die Advises auch für `malloc` an UVM weiter, in derselben Folge wie für Managed:
    `SET_PREFERRED_LOCATION`, `SET_ACCESSED_BY`, `ENABLE_READ_DUPLICATION`, `SET_PREFERRED_LOCATION` (halbe Range,
    CPU), `DISABLE_READ_DUPLICATION`, `UNSET_ACCESSED_BY`, `UNSET_PREFERRED_LOCATION`. Jeder Aufruf: `rc=0`,
    `rmStatus=NV_OK`, auch `ENABLE_READ_DUPLICATION` auf HMM (passt zu H4f-3: `uvm_hmm_set_read_duplication` tut
    nichts).
  - Prefetch wird auf beiden Speicherarten `UVM_MIGRATE` (8 Aufrufe in `full`, alle `NV_OK`); `advise-only` hat keinen.
  - `cuMemRangeGetAttribute` hat keinen UVM-Ioctl: auf `malloc` meldet libcuda nach jedem Advise und Prefetch die
    Ausgangswerte (`read_mostly 0`, `preferred -2`, `last_prefetch -2`), auf Managed die gesetzten.
  - Nur Managed: `DISABLE_READ_DUPLICATION` vor dem ersten Advise und die UNSETs beider Puffer beim `cuMemFree`.
  - `PAGEABLE_MEM_ACCESS` = 1, `MM_INITIALIZE` = `NV_OK`.
  - Für den nvidia_rs-Lauf: dieselben vier Läufe, die Folge muss gleich sein und jeder Status `NV_OK`.
- **Offen vor S8:** `cuda_rc_recovery_parity.c` lädt SM70-Kernel; ob sie auf AD102 laufen (PTX statt SASS), zuerst
  ohne Capture prüfen. Den ECC-ACK-Pfad aus dem #3151-Hold provoziert S8 nicht; der braucht einen GSP-RM-Lauf unter
  nvidia_rs.
- **Nicht unter Stock:** der #3150-Hold (Fault-Ring-Übergabe an stock nvidia-uvm.ko) ist nur unter nvidia_rs
  messbar und bleibt bei E14.

---

## 6. Querschnitt Q: neue Profile leicht machen

| | Punkt | Stand |
|---|---|---|
| Q1 | Skripte release-frei | ☑ #2166, #2224, #2231 |
| Q2 | nvsuite-Erwartungen je Profil | ☑ `wip-tools` 7c9d4271 (aus dem Stock-Lauf derselben Release; `fb.heap` je Release) |
| Q3 | Checkliste „neues Profil“ bis zur Evidenz in `docs/DRIVER_PROFILES.md` | ✓ #3097 gemergt |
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
- **Neue `nv_rs_*`-Exporte** gehören in die `-u`-Liste in `src/nvidia/Makefile`, sonst entfernt `--gc-sections` sie.
  C-Harnesses, die `nv_rs_uvm_ioctl`, `_open` oder `_release` aus `uvm_node.c` übernehmen
  (`test_uvm_node_lock_order.py`, `test_uvm_procfs_deferred_remove.py`), brauchen Stubs für jeden neuen Aufruf.
- **Lock-Ränge** (`lock_order.rs`): RmapiNode → MmapLock → Uvm → FaultService → … → Producer. Den
  FaultService-Mutex halten nur `link`, `poll`, `close`, `unlink`, `with_table`, `abandon` (`uvm_r620.rs`); kein
  HMM-Invalidation-Pfad nimmt ihn. Mit 2c kommt `HmmDeferred` (Rang 13) als strikter Leaf dazu: der Pass nimmt ihn
  unter FaultService, der HMM-Pass unter Uvm; `nv_rs_uvm_lock` nimmt der Pass in keinem Modus mehr. Stock nimmt sie
  in derselben Reihenfolge: erst den ISR-Lock, dann mm und VA-Space (`uvm_gpu_replayable_faults.c:2069-2071`).
- **Fault-Ring seit #2900:** zwei Ringmodelle (`RingModel::Gv100`/`Gp100`). Neue Registerzugriffe im Ring nur über
  `self.read_put`, `self.write_get`, `self.read_cursors`, nie direkt über die GV100-Konstanten.
- **Stock-Belege:** OGKM-Bäume 580.178.04, 615.71.09, 620.70.06, 620.85.02, 621.73.03. Befunde gegen 615 prüfen,
  bevor ein Review-Punkt umgesetzt wird (Abschnitt 2.4).

## 9. Branch `staging`: Arbeitsstand, solange die PRs offen sind

`staging` (auf `origin`, Fork Lolzen/nvdriver) ist der aktuelle upstream-master plus alles, was fertig ist. Dort geht
die Arbeit weiter, bis die offenen PRs (Abschnitt 2.2) gemergt sind. Der Branch ist selbst kein PR.

### 9.1 Inhalt

Basis: upstream/master 4b7278a5 (27.12.2026). `staging` steht auf 54f94b51 (debd941e plus Doku), alle drei Gates grün.
Auf der Karte gemessen sind 1a9a3a41 (alles) und bd9125cc (Tempo der HMM-Faults). Alle Branches unten liegen auf `origin`. Direkt auf `staging` liegt 0405482e:
`reload_stage1.sh` nimmt `uvm_r620_faults=3` und `uvm_hmm_migration` an (gehört später zum HMM-Follow-up).

| Reihenfolge | PR | Branch | Stand in `staging` | Inhalt |
|---|---|---|---|---|
| 1 | #2975 | `pr/uvm-r620-mode3-lock` | 18fb3844 | Mode 3 ohne `nv_rs_uvm_lock` |
| 1 | noch keiner (nach #2975) | `pr/uvm-hmm-deferred-fairness` | 6336cc6c | Follow-up zu #2975 und #3047, dazu der schnelle Fault-Takt |
| 2 | #3150 | `pr/uvm-fault-take-owed` | fca099b2 | Take durch Stock, nichts geschuldet |
| 3 | #3151 | `pr/rc-notifier-wait` | 985be474 | RC-Notifier wartet DMA-Unmap ab (SD-32) |
| 4 | #2978 | `pr/uvm-hmm-migrate-gpu` | 78f041fd | H4f-2 |
| 5 | noch keiner (nach #2978) | `pr/uvm-hmm-policy` | bf28a2db | H4f-3a |
| 5 | noch keiner | `pr/uvm-hmm-residency` | c4c9f4dc | H4f-3b |
| 5 | noch keiner | `pr/uvm-hmm-preferred-unmap` | f5229f12 | H4f-3c-1 |
| 5 | noch keiner | `pr/uvm-hmm-accessed-map` | f81ed672 | H4f-3c-2 (enthält 3a bis 3c-1) |
| 6 | noch keiner (nach #2978) | `review/uvm-service-lost` | c7db633e | #2978 LL2 (SD-92) und #2994 |
| 8 | #3594 (offen) | `pr/gsp-sleep-615` (neu auf master, 3f38ecdd); in `staging` als `review/gsp-sleep-gmc` | 74cc91b5 | GSP-RM 615 sichert sich auf GA10x und AD10x (Selbsttest) |
| 9 | #3536 | `pr/nvkms-client-615` | 537e500a | Stage 2: 615- und 621-Clients, Display-Events für jedes Release |
| 10 | noch keiner (nach #3536) | `pr/desktop-stage2-profiles` | a75fd5eb | Stage 2 in Installer und Reload für jedes Treiberprofil |
| 11 | #3537 | `pr/drm-prime-after-removal` | 762af302 | #2020-10: PRIME-Export von Systemspeicher nach dem GPU-Removal |
| 12 | noch keiner (nach #3594) | `pr/s3-ad10x-615` (neu auf master, 44d39811), ohne den HMM-Teil; in `staging` als `s3-ad10x` | 4e6c6cc2 | S3 für AD10x mit 615 (`sleep_save_vram` 1 und 2), nur belegter Speicher |

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase; wird getrennt geholt), `general/plan` (dieser Plan) und
`pr/rc-busy-head-divergence` (durch #3151 überholt). Alle anderen `pr/*`-Branches sind schon in master.

### 9.2 Gelöste Konflikte

Dieselben Konflikte kommen beim Merge der PRs in master wieder; `staging` ist dafür die Vorlage.

| Merge | Stelle | Lösung |
|---|---|---|
| alle | `src/nvidia/Makefile`, `-u nv_rs_*`-Liste | Liste der Zielseite plus die neuen Namen des Branches |
| #2978 auf #2975 | Block anlegen (`uvm_node.c`) | Fault-Worker und Ablehnung nehmen `nv_rs_uvm_hmm_block_mutex` nur per Trylock; belegt heißt: nächster Durchgang |
| #2978 auf #2975 | `nv_rs_uvm_hmm_resolved` (`uvm_node.rs`) | `vma_ok` aus #2975 und `write_hmm_pte` aus #2978 zusammen |
| H4f-3 auf #2978 | Zielbaum (`hmm_migrate_tree`, `nv_rs_uvm_hmm_policy_target`) | `UVM_MIGRATE` nimmt auch eine GPU mit zurückgezogenem Fault-Service als Ziel, egal in welchem Zustand ihr Baum ist (der Aufruf scheitert dann); ein Accessed-By-Mapping nicht. Der Service-Zustand wird je Entscheidung einmal gelesen (`PageableService`), `SysmemPageTree::takes_hmm_maps` sagt nur etwas über den Baum |
| H4f-3 auf #2978 | `UVM_MIGRATE` in `va_space.rs` | Die Prüfungen bleiben einzeln, damit der Status bei zurückgezogenem Service stimmt; die Policy-Ioctls nehmen `pageable_span` |
| H4f-3 auf #2978 | `nv_rs_uvm_hmm_migrate_api` | Accessed-By-Mappings nach einer Migration zur CPU, hinter #2978s Fehlerbehandlung |
| H4f-3 auf #3047 | Retire-Funktionen | CPU-Invalidation über `retire_unmap`/`retire_release`, Policy-Unmap über `retire_mask` |

### 9.3 Pflege

- Neue Review-Fixes kommen zuerst in den PR-Branch, dann per Merge ins Follow-up und in `staging`. Nie Cherry-Pick,
  nie Force-Push auf `staging`.
- upstream/master wird regelmäßig hineingemergt („Merge master into staging“). Ist ein PR gemergt, bringt master ihn
  mit; in der Tabelle oben wird er dann gestrichen.
- Vor dem Vorspulen von `staging` laufen auf `review/staging`: das Build-Gate, die Kernel-Unit-Tests und die
  QEMU-Gäste (ohne und mit `--iommu`).
- Neue Arbeit entsteht auf einem eigenen Branch ab `staging` und wird hineingemergt. So lässt sie sich später als
  einzelner PR auf master setzen.

### 9.4 Arbeitsliste auf `staging`

**Stage 1 abschließen (ohne M4 und ohne Kartenläufe):**

| # | Punkt | Stand |
|---|---|---|
| 1 | #2978 LL2: nach einem Copy-Timeout allen Nutzern der GPU melden, dass ihr pageable Fault-Service Recovery braucht | fertig, in `staging` (SD-92) |
| 2 | #2975 RR4 und RR6 gegen den heutigen Code prüfen | erledigt: RR4 verhält sich wie Stock, RR6 deckt der Anteil je VA-Space im Follow-up ab (SD-175) |
| 3 | #2994: dieselbe Fehler-Identität nicht zweimal an RC geben | fertig, in `staging` |
| 4 | Suspend/S3: abgleichen, was die fremde Sleep-Serie (#2263, #2647, #2663, #2735, #2747, #2766, #2822) schon löst; den Rest per REA/OGKM | Selbsttest für AD10x mit 615 fertig, in `staging`; echtes S3 ist umgesetzt (Punkte 12, 15, 16, 17) und auf der 4090 bestanden (`nvts3`, 27.12.), auch in der angemeldeten Sitzung (`nvd22`, 27.12.) |
| 5 | Compute 615-2: Display-Instmem, GPU-Nice und MemoryMapper `0xfe` im 615-Modus offline prüfen; `FB_STATS_GET` nur bei Bedarf | erledigt, ein Fehler gefunden und behoben (siehe unten) |

Zu 4: Die Sleep-Serie ist ganz in master. Sie sichert nur GB20x mit der 580-GSP-RM; Turing gibt es nur als
Selbsttest (`gsp_sleep_selftest=1`), AD10x und die 615-GSP-RM sind ausgenommen. Stock 615 nutzt auf AD10x dieselben
HALs wie Turing (`kgspBootstrap_TU102`, `kgspTeardown_TU102`, `kgspPrepareSuspendResumeData_TU102`), dazu
`kgspExecuteScrubberIfNeeded_AD102` beim Aufwachen. `GspFwSRMeta` ist in 580 und 615 gleich, `GSP_ARGUMENTS_CACHED`
nicht. Der Selbsttest läuft jetzt auch auf GA10x und AD10x mit 615: GMCAPI `GSP_SUSPEND`, Booter Unload und Load mit
`GspFwSRMeta`, dann `GSP_RESUME_DONE`. **Kartenlauf dazu:** `nvidia_rs` mit `gsp_sleep_selftest=1` laden; im Log muss
`sleep self-test: PASSED if 1, 0` mit den Werten 1 und 0 stehen. Das ist seit E16 erfüllt, echtes S3
ist jetzt frei (Punkt 12). Davon hängt auch ab, ob die Client-Objekte von nvidia-modeset und Xorg S3 mit
laufendem Desktop überstehen (nvdiag 21 und 22).

Zu 5: MemoryMapper (`cl00fe.h`, `ctrl00fe.h`, `mem_mapper.c`) und Display-Instmem (`disp_inst_mem_0300.c`, `0x20800a49`)
verhalten sich in 580 und 615 gleich. Die GPU-Nice-Kommandos (`ctrla06c.h`) sind identisch; `PREEMPT` geht in 615 nicht
mehr über das Routing-Flag, sondern über einen eigenen Handler, der dasselbe Kommando an GSP-RM schickt. Dabei fiel auf:
`NV_CHANNEL_GROUP_ALLOCATION_PARAMETERS` hat in 615 28 Byte mit `internalFlags` an +24. nvdriver löschte das Feld nur
in der 32-Byte-Form von 620, ein 615-Client konnte GSP-RM also eine Gruppen-ID vorgeben. Fix: 00e46ac7 (#3538, gemergt).

Vor dem PR für H4f-3: Der REA-Abschnitt 15 in `reports/hmm-rea/README.md` muss aus den Branches heraus. AGENTS.md §3
verbietet Handänderungen unter `reports/`, und das Review zu #2978 hat genau das beanstandet.

Zurückgestellt bleibt der Rest von #2140 (braucht Hardware). Die Kartenläufe E1 bis E16 und S1 bis S8 stehen in
Abschnitt 5.

**Danach Stage 2 (Abschnitt 4):**

| # | Punkt | Stand |
|---|---|---|
| 6 | OGKM-Vergleich 580 gegen 615: `nvkms-api.h`, `nvkms-kapi.h`, `nv-modeset-interface.h`; was von #1966 (620-Clients) wiederverwendbar ist | erledigt (siehe unten) |
| 7 | 615-Clients in `nvidia_rs_modeset` bedienen (deckt Q4 ab) | fertig, in `staging` (`nvkms-client-615`) |
| 8 | `nvidia_rs_drm` in der 615-Form | erledigt: keine Anpassung nötig (siehe unten) |
| 9 | GPU-Removal bei nativem DRM | fertig, in `staging`: nur #2020-10 war übrig (`drm-prime-after-removal`) |
| 10 | Stage-2-Eintrag für Profile in `install_desktop_boot` und beim Reload | fertig, in `staging` (`desktop-stage2-profiles`), nur offline geprüft |

Damit ist an Stage 2 offline nichts mehr offen. Als Nächstes braucht es die Karte: Kartenlauf **E10** (Stage 2 mit dem
615-Profil). E16 (Sleep-Selbsttest) ist bestanden.

**Kartenläufe vom 27.12. (4090, 615.71.09, `staging` 1a9a3a41):** Field Report ist #3574.

- Bestanden: Compute-Trial, Sleep-Selbsttest (E16: 1 und 0), nvsuite 25/25, `nvd18`/`19`/`23`, Kanalfehler (1162 ioctls
  wie Stock), HMM ohne und mit Migration, Prefetch, Advise (590/582/600/592 ioctls wie Stock), DRM-Removal (`nvt29`).
- `nvt29` zeigt nebenbei: Die nativen Module bringen alle drei Monitore auf 1920×1080 hoch (Link-Training fertig).
- Damit frei: S3 für AD10x (Punkt 12) und E10.

**Neue Punkte daraus:**

| # | Punkt | Stand |
|---|---|---|
| 11 | HMM-Faults waren langsam: Der Worker schlief nach jedem Durchgang einen Timer-Takt, gemessen 2,0 ms zwischen zwei Paketen. Der Migrationstest brauchte 4,1 s, mit Migration 8,8 s, unter Stock 1,7 s | umgesetzt in 6336cc6c (Follow-up nach #2975), in `staging`. Der Worker läuft sofort weiter, solange Faults beantwortet werden, danach bis 2 ms lang alle 20–30 µs, sonst je Jiffy. Eine Ablehnung verfällt nach Zeit (2 ms) statt nach Durchgängen. Kartenlauf auf bd9125cc bestanden: 1,7 s ohne Migration (gleich schnell wie Stock), 3,7 s mit Migration (vorher 8,8 s). Stock mit Migration (`uvm_disable_sam_migration=0`): 2,3 s; siehe Punkt 14 |
| 12 | S3 mit AD10x und 615 | **bestanden auf der 4090** (27.12., debd941e). Wie Stock (`kgspInitRm_IMPL`) wartet der Start nach dem Stromverlust auf GFW-Boot und stellt die GPU-Uhr; das Scrubber-Image wird schon vor dem Schlaf geladen (36585c07). Erster Lauf von `nvts3` am 27.12.: Abbruch schon in der Probe ohne Stromverlust, weil nvdriver die Adresse des Channel-RAM von GR0 nur aus der 580-Tabelle nahm und die GPU unter 615 immer für beschäftigt hielt; behoben in 495e7d86. `nvts3` als Sammeltest: alle drei Fälle im ersten Durchgang bestanden, je Probe und 20 s echtes S3, 8,9 GiB belegt, alle Daten richtig, keine Warnung im Kernel-Log. Sichern 0,6 s, Zurückholen 0,9 s |
| 13 | `0x90e70113` (`BBX_GET_LAST_FLUSH_TIME`): nvidia_rs antwortet 0x55, Stock 615 auf AD102 0x56 | offen, erst REA |
| 14 | HMM-Migration in größeren Blöcken. Stock 615 auf der 4090: Test 26 mit Migration 2,3 s, wir 3,7 s (je 1 s davon ist eine feste Pause im Test, also 1,3 s gegen 2,7 s). 16 MiB auf der CPU zurücklesen: Stock 17 ms, wir 71 ms mit 4097 Faults | offen, reines Tempo, Ergebnisse sind gleich. Wir verschieben je Fault eine 4-KiB-Seite (`migrate_vma` über eine Seite in `hmm_adapter.c`); Stock nimmt bei Faults über seine Prefetch-Heuristik Nachbarseiten im 2-MiB-Block mit (`uvm_perf_prefetch_get_hint_va_block`, nur anonymer Speicher) |
| 15 | S3 nur mit Desktop: `sleep_save_vram=2` sichert die GPU, egal wer sie nutzt (`1`: nur mit CUDA-Programm) | umgesetzt in 5b518125, bestanden mit dem X-Server des Login-Bildschirms (`nvts3`): Xorg und `glxgears` laufen weiter (143 FPS), Monitore unverändert. In der angemeldeten Sitzung (`nvd22`, 27.12., debd941e, 20 s) ebenso: Xorg derselbe Prozess, `glxgears` 144 FPS, drei Monitore unverändert, keine Kernelfehler; Sicherung 0,3 s, Wiederherstellung 0,5 s. X gibt vor dem Schlaf einen Teil seines Videospeichers selbst frei (Konsolenumschaltung). Bild danach in Ordnung (Fenster, Hintergrund, alle Monitore). **Erledigt** |
| 16 | S3 mit HMM (`uvm_r620_faults`) | umgesetzt in b7aa0f55, bestanden (`nvts3`): alle 32768 Seiten blieben im Videospeicher, neue Faults nach dem Aufwachen gehen. Wie `uvm_suspend`/`uvm_resume`: Kanäle anhalten, Fault-Puffer leeren, Dienst anhalten; danach GET/PUT neu lesen und weiter. Der Puffer bleibt angemeldet, GSP-RM schaltet ihn selbst ab und an (`kgmmuStateUnload_IMPL`, `kgmmuStateLoad_IMPL`). Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme. Eigener PR erst nach #2975 (braucht `r620_hmm_gpu_skipped`) und Punkt 12: der HMM-Teil von b7aa0f55 |
| 17 | Beim Schlaf nur belegten Videospeicher sichern (Stock: `memmgrSavePowerMgmtState_KERNEL`) | umgesetzt in b7aa0f55, bestanden (`nvts3`), neuer Speicher ist nach dem Aufwachen genullt. Freie Lücken ab 2 MiB bleiben weg und werden nach dem Aufwachen neu genullt. Nötig ist freier RAM in Höhe des belegten Speichers plus einige hundert MiB |

Zu 6, Ergebnis des Vergleichs (580.178.04, 615.71.09, 620.70.06):

- **Kommandonummern:** 615 und 620 sind identisch. Gegenüber 580 fehlen `CHECK_LUT_NOTIFIER` (13),
  `EXPORT_VRR_SEMAPHORE_SURFACE` (56) und `VRR_SIGNAL_SEMAPHORE` (64); neu sind 63 und 64
  (`(UN)REGISTER_VBLANK_INTR_CALLBACK`). Die Abbildung aus #1966 (`CMD_620_TO_580`) gilt also auch für 615.
- **Damalige Lücke:** `nvidia_rs_modeset` erkannte nur `620.` als neue Form. Ein 615-Client wurde wie 580 bedient und
  landete ab Kommando 13 beim falschen Handler. Behoben mit Punkt 7.
- **Eigene Strukturen von 615** (weder 580 noch 620): `ALLOC_DEVICE`-Antwort, alle Events (615 hat `dispHandle` noch,
  620 nicht mehr, dazu die zwei Content-Protection-Events), Antwort auf `QUERY_DPY_DYNAMIC_DATA` (ohne `allmCapable`),
  `VALIDATE_MODE(_INDEX)`, `SET_MODE` und `FLIP`. Größen und Offsets müssen aus dem 615-Header kompiliert werden.
- **`nvkms-kapi.h`** spielt nur eine Rolle, wenn Stock-Module gemischt werden. `nvidia_rs_modeset` und `nvidia_rs_drm`
  sprechen untereinander `nv_rs_kms_abi.h`.
- **`nv-modeset-interface.h`:** `open_gpu` und `close_gpu` haben in 615 (und 620) einen dritten Parameter
  `reset_aware`. Die Bridge für das Stock-nvidia-modeset kann das schon.

Zu 7: Der Client wird jetzt nach Release geführt (580, 615, 620, 621). Größen und Offsets stammen aus den kompilierten
Headern jedes Releases; 620.73.04, 620.85.02 und 621.73.03 sind gleich. Dazu kommen Events, `SET_MODE` und `FLIP`, die
auch 620-Clients bisher fehlten. 3DVISION bleibt abgelehnt. Nicht umgesetzt: `dpyOutputColor` in `VALIDATE_MODE(_INDEX)`
wird ignoriert, Stock prüft den Modus dagegen (SD-3536).

Zu 8: Die Ioctls 0x19 bis 0x1e sind in 615 neu, davon bedient Stock nvidia-drm nur 0x1d und 0x1e; beide gibt es bei uns
schon. Stock 615 legt zusätzliche DRM-Properties an, `nvidia_rs_drm` legt auch für 580 keine `NV_*`-Properties an.

Zu 9: Nach dem GPU-Removal bleiben die Systemseiten eines GEM-Objekts bis zu dessen letzter Referenz erhalten. Pin,
sg-Tabelle und vmap verlangten aber das KMS-Device und gaben `-ENODEV`; jetzt nehmen sie die Seiten des Objekts, wie
Stock 615 (`nvidia-drm-gem-nvkms-memory.c:371-392`). Videospeicher ist nach dem Removal weg und gibt weiter `-ENODEV`.
