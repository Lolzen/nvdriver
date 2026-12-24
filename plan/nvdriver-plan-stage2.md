---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 24.12.2026, master 58a17cef"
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
        M3 rm-share da ✓ : #2227 (Neuschnitt von #1206) : Masken-Befunde offen
    section Stage 1 · Hardware
        M4 master auf der Karte : Ada-Trial 615 : nvsuite-Grundlauf
        M5 HMM nutzbar : H1–H3 gemergt, H4 #2537 : malloc auf GPU
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code : nvkms-ABI 615 : modeset + drm
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Stand 24.12.** Der Stage-1-Code aus Phase 2a ist bis auf zwei offene PRs gemergt (#2536 Reload-Paar, #2537 HMM
> H4). Der wichtigste nächste Schritt ist damit **M4**: `docs/PARITY_AND_UNLOCKS.md` hält fest, dass die master-Form
> (Treiberprofil-Framework, #692 und später) noch nie auf Hardware lief. Alles seit dem 20.12. Gemergte ist auf der
> Karte nur indirekt belegt.

---

## 1. Überblick: Phasen und Abhängigkeiten

```mermaid
flowchart TD
    subgraph P2a["Phase 2a · Stage-1-PRs (fast fertig)"]
        direction LR
        DONE["Warteschlange, Serie A,<br/>RC-Folgen, rm-share ✓"]
        OPEN["#2536 Reload-Paar<br/>#2537 HMM H4"]
        FU["offene Follow-ups<br/>(Abschnitt 2.3)"]
        DONE ~~~ OPEN ~~~ FU
    end
    subgraph P2b["Phase 2b · Lücken"]
        direction LR
        H13["HMM H1–H3 ✓"] --> H4["H4 #2537"] --> H4b["H4 Teil 2<br/>(SD-108)"]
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

### 2.1 Gemergt seit dem letzten Stand (22.12.)

| Bereich | PRs |
|---|---|
| Warteschlange vom 22.12. | #2219, #2228 (mit #2319), #2229, #2231, #2232, #2236, #2242, #2243 |
| Serie A „GSP-Events“ | #2319 Display-Event-Actions, #2393 RPC-Interface des ersten Profils, #2395 spätes RC nur an vorher armierte Actions, #2387 Action-Tabelle wächst (damit entfällt die „abgelehnte Aufnahme“ samt SINGLE-Frage) |
| Kleine Folgen | #2400 (#2071-3), #2401 und #2407 (#1992-3/-10), #2403 (#2071-6), #2405 (#1992-5/-6/-8/-9) |
| Fremd, ehemals blockierend | #2227 rm-share (Neuschnitt von #1206), #2534 Einzel-Free eines Legacy-Shares (#2138-1) |
| HMM | #2243 H1, #2364 H2, #2517 H3 |

### 2.2 Offen im Review

| PR | Inhalt | Stand |
|---|---|---|
| #2536 | `reload_stage1`: Provider und Importeure als passendes Paar installieren, laden, wiederherstellen (#2020-1, -3, -6) | Runde 1 behoben (ce8936d9), wartet auf CodeRabbit |
| #2537 | HMM H4: Migration in den Videospeicher, hinter `uvm_hmm_migration` (Standard aus) | Merge von master drin, Gate-Fix für den neuen procfs-Harness (#1631) läuft |

### 2.3 Offene Follow-ups (Abgleich mit master 58a17cef)

Die Listen `wip/followup-*.md` auf `wip5-testing` sind damit überholt. Diese Tabelle ist die aktuelle Liste.

| Quelle | Punkt | Vorgehen |
|---|---|---|
| #2020-5, 9, 11–14 | Installer bei Form-Wechsel, Downgrade und Abbruch: Stage 2 ohne Bridge veröffentlichen, Paar gemeinsam umbenennen, native Head-Module beim Stage-1-Downgrade zurückhalten, Recovery mit dem vorherigen Core | **ein PR nach #2536**, nutzt `nv_rs_publish_pair` und die Paar-Prüfung mit mehreren Providern |
| #2227 | (1) Ersetzen eines Shares braucht einen freien Slot (sonst NO_MEMORY); (2) ein Policy-Typ im gültigen Bereich, aber ohne Auswertung, wird angenommen; dazu: PID-only-Delegation fehlt bei DRM-Fence-Import und UVM-Bridge, Kosten des gemeinsamen Slabs | **erst gegen Stock 580/615 prüfen**, nur Divergenzen beheben. Die Descendant-Reichweite eines einfachen ALL-Shares ist Stock-Parität. |
| #1992-7 | Der 580-ECC-Fast-Path (`ROBUST_CHANNEL_FAST_PATH_ERROR`) kehrt zurück, ohne den Marker des letzten Fehlertext-Logs zurückzusetzen (`ga10x_gsp.rs`, `Event::RcTriggered`) | REA `_kgspRpcRCTriggered` (580) zuerst, dann kleiner PR oder Notiz |
| #2139 | Ein Notifier-Slot, der über zwei Seiten reicht | REA bzw. OGKM: wie schreibt Stock (`krcErrorSetNotifier`) einen solchen Slot; dann prüfen, ob `nv_rs_rmapi_os_kernel_write` ihn teilt |
| SD-32 | Ein belegter Notifier hält alle späteren RC-Records der GPU (Head-of-Line) | dokumentierte Divergenz, Status „Open“; nur mit Designvorschlag angehen |
| c1717c56 | Kommentar-Zeilenbereich in `kernel_channel.c` (704–711 → 705–716) | liegt auf `review/legacy-share-free-v1`, im nächsten passenden PR mitnehmen |
| #2020-2 | GPU-Removal: neue RMAPI-Opens ab der Modeset-Removal-Markierung abweisen | berührt das DRM-Removal-Thema, **mit Phase 3** |
| #2020-10 | PRIME-Export bei nativem DRM: disownte Sysmem-Objekte über die Host-Seiten bedienen | Stage 2, **mit Phase 3** |
| #2071-1, 2, 4, 5 | Push-Timeout und REGISTER ohne Antwort abgleichen, Waits aus dem Node-Lock ziehen, Legacy-Ringe nach `own_page_fault_intr(own=false)` | Managed-Stufe, **nach H4** |
| #2140 | Native (V100-)Retain ohne VA-Space-Prüfung (`rmapi_node::lookup_channel`), Retain ohne Instanz-Eintrag, Link-Reihenfolge | bewusst zurückgestellt: ohne Hardware nicht belegbar |

**Weggefallen** (auf master erledigt oder als Stock-Parität belegt):

- **Stock-Parität:**
  - #1924-1: Stock gibt die CPU-Mappings vor dem Free-RPC frei und löscht das Objekt unabhängig vom RPC-Status (`rs_client.c:839-848`).
  - #2140-1: ist über #2140 auf master (`flush_owed`): Ein ausgefallener Release-Flush läuft vor dem nächsten Pass.
- **#1992:** Punkt 4 (Doku-Verweis) ist auf master korrigiert, 3/5/6/8/9/10 über #2252, #2401, #2405, #2407.
- **#2071-3 und -6:** über #2400 und #2403.
- **#2020:** Punkte 4, 7 und 8 in #2020 selbst; der Major zu NOTIFY_VBLANK/FLIP über #2141.
- **#2138-1:** über #2534.
- **#2166-Folgen:** über #2181, #2183 und #2231. Q1b (Ada-Trial ohne feste Releases) über #2224.
- **Kleinere Folgen:**
  - #2137 (PREEMPT_RT-Notiz): #2232.
  - TSG-Error-Context: #2242.
  - SINGLE-Neuarmierung: #2395.
- **Ältere Aufgaben:**
  - RUSD `0xde` ist auf master (`rmapi::rusd`, `rusd_session_begin`).
  - Die Profile 620.85.02 und 621.73.03 liegen unter `src/nvidia/src/profile/`.
- **#2017 (Guest-ACPI):** geschlossen, der Fix wurde anders gemergt. `pr/test-guest-acpi-power-stub` entfällt.

---

## 3. Phase 2b: Lücken in Stage 1

### Serie B „HMM“

```mermaid
flowchart LR
    H1["H1 Environment<br/>#2243 ✓"] --> H2["H2 VA-Space hält mm<br/>#2364 ✓"]
    H2 --> H3["H3 pageable Faults<br/>#2517 ✓"]
    H3 --> H4["H4 Migration<br/>#2537 im Review<br/>H4a Device-Private · H4b CE-Kopie<br/>H4c GPU-Fault → Migration<br/>H4d CPU-Fault zurück · H4e Evict"]
    H4 --> H4T2["H4 Teil 2<br/>Evict bei GPU-Removal (SD-108)"]
    H3 -.->|"malloc()-Speicher<br/>auf der GPU"| GOAL(("HMM nutzbar"))
    H5["H5 Tests: Mocks, QEMU,<br/>Trial gegen Stock 615"] -.-> H3 & H4
```

- **H1 bis H3 sind gemergt.** Ab H3 funktioniert `malloc()`-Speicher auf der GPU (`pageable_memory_access`), auf
  der Karte aber noch nicht im master-Build belegt (E6).
- **H4 (#2537)** bringt die Migration in den Videospeicher, standardmäßig aus (`uvm_hmm_migration=0`).
  - **Teil 2** folgt nach dem Merge: Evict beim Entfernen einer GPU (SD-108 in `docs/STOCK_DIVERGENCES.md`).
  - **Danach:** die H4-Kartenbelege auf dem gerebasten Build neu aufnehmen, mit Stock-Vergleich.
- **Belege:** OGKM 615 `kernel-open/nvidia-uvm/` (`uvm_va_space_mm.c`, `uvm_hmm.c`, `uvm_migrate*.c`).
- **H5 ist kein eigener PR,** sondern die Tests, die jeden Schritt begleiten, plus der abschließende Trial.

### Suspend/S3

- **Stand** (`wip-stuff2` 615-4, nvdiag 21/22 am 14.12.): Die GPU übersteht S3, die Client-Objekte von
  nvidia-modeset und Xorg aber nicht, dazu ein fbdev-WARN.
- **PARITY-Doku:** Ein zweiter 615-Boot nach Suspend/Resume lief noch nie auf Hardware.
- **Neu auf master:** #1932 bringt RTD3 (Runtime-D3cold, opt-in über `rtd3_enable`). Das ist nicht S3, berührt aber
  denselben Pfad `nv_power_management`.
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
| E6 | H3 jetzt, H4 nach #2537 | H2: `UVM_MM_INITIALIZE`; H3: `malloc` auf GPU; H4: Migration (`uvm_hmm_migration=1`) | HMM | nvdiag 12, `nvt24`, `nvt26`, `hmm_check.py` |
| E7 | nach H3 | Compute: FB-Probe gegen Stock (Heap-Abstand) | 615-2 | nvsuite `fb_stats`, nvdiag 10 |
| E8 | vor dem Suspend-PR | S3 mit laufendem Desktop, zweiter Boot nach Resume | Suspend | nvdiag 21/22 |
| E9 | Ende Phase 2 | **Spur A2**: Spiele-Benchmarks (Vulkan/Proton) | 615-5 | `ada_gaming_bench.py` |
| E10 | Phase 3 | Stage 2: Desktop, Video, Entladen | Stage 2 | `nvt29`, nvsuite Stage 2 |
| E11 | zurückgestellt | cuda-gdb mit ioctl-Capture | Debugger-Recht | braucht CUDA-Toolkit |
| E12 | nach #2536 | Live-Reload Stage 1 (Paar-Prüfung, Abbruch zwischen den Kopien, Rollback) | #2020-1/-3/-6 | `tools/reload_stage1.sh` |

E1 bis E5 können in einem Lauf zusammengefasst werden: ein master-Build, erst der Trial, dann der Desktop.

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

## 8. Aufräumen im Fork

Gemergt oder überholt; vor dem Löschen wird jeder Branch einzeln geprüft:

- Event-Kette `*-v5`, `*-v6` und `*-v7` (`pr/gsp-rpc-first-profile-v7`, `pr/disp-event-actions-v7`), `pr/rc-single-arm-order`
- `pr/gmc-vblank-v5`, `pr/modeset-user-copy-before-kms-ref`, `pr/uvm-r620-instances-v6`, `pr/uvm-r620-table-v1`, `pr/desktop-interrupt-v1`
- `pr/scripts-profile-release`, `pr/profile-modinfo-v1`, `pr/desktop-sandbox-profiles-v1`
- `pr/rm-share-v3`, `pr/rm-share-v4`, `review/rm-share-v4`, `pr/readme-restructure`
- `pr/legacy-share-free`, `review/legacy-share-free-v1` (erst nachdem c1717c56 übernommen ist)
- `pr/uvm-hmm-h3`, `review/uvm-hmm-h3`, `review/uvm-hmm-h3-v1`, die alte `review/uvm-hmm-h4`
- `pr/test-guest-acpi-power-stub` (#2017 geschlossen)
- nach den Merges: alle `review/*` der gemergten PRs
