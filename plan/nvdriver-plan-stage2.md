---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 22.12.2026, master b2e8705d"
---

**Ziel:** 615.71.09 auf der RTX 4090 (AD102) erst in **Stage 1**, dann in **Stage 2** belegt und alltagstauglich.
Danach folgt der Profilwechsel auf 621.73.03.

- **Stage 1:** `nvidia_rs.ko` + Modeset-Bridge + Stock-`nvidia-modeset.ko`/`nvidia-drm.ko`.
- **Stage 2:** `nvidia_rs.ko` + `nvidia_rs_modeset.ko` + `nvidia_rs_drm.ko`, kein Stock-Modul.

## Meilensteine

```mermaid
timeline
    section Stage 1 · Code
        M1 Warteschlange leer : 8 PRs gemergt : r620-Sammel-PR
        M2 Event-Kette fertig : Serie A Teil 2+3 : RC-Folge a
        M3 rm-share da : #1206 (sddm) : Masken, Debugger
    section Stage 1 · Hardware
        M4 master auf der Karte : Ada-Trial 615 : nvsuite-Grundlauf
        M5 HMM nutzbar : H1–H3 : malloc auf GPU
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code : nvkms-ABI 615 : modeset + drm
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Wichtigster neuer Befund.** `docs/PARITY_AND_UNLOCKS.md` hält fest: *Die master-Form (das
> Treiberprofil-Framework, #692 und später) lief noch nie auf Hardware; jeder 615-Trial nutzte die Branches
> `nv615`/`nv615-renew`.* Alles, was seit dem 20.12. upstream gegangen ist, ist auf der Karte damit nur indirekt
> belegt. **M4** zieht diesen Lauf deshalb nach vorn, vor die großen Serien.

---

## 1. Überblick: Phasen und Abhängigkeiten

```mermaid
flowchart TD
    subgraph P2a["Phase 2a · Stage-1-PRs"]
        direction LR
        Q["8 approved PRs"] --> A2["Serie A Teil 2"] --> A3["Serie A Teil 3<br/>vblank"]
        Q --> RCa["RC-Folge a"]
        T["r620-Sammel-PR"]
        FU["Follow-up-Listen"]
    end
    subgraph EXT["Fremd"]
        direction LR
        R1206["#1206 rm-share"] --> MASK["Masken / Debugger"]
    end
    subgraph P2b["Phase 2b · Lücken"]
        direction LR
        H1["HMM H1"] --> H2["H2"] --> H3["H3"] --> H4["H4"]
        SUS["Suspend/S3"]
        C2["Compute 615-2"]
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
    EXT --> P2c
    P2b --> P2c
    P2c --> P3
```

---

## 2. Phase 2a: Stage 1 fertigmachen (PRs)

### Schritt 1: Merge-Warteschlange (jetzt)

Sieben PRs sind von CodeRabbit approved, #2243 ist im Review. Alle sind voneinander unabhängig und konfliktfrei mit master.

| PR | Inhalt | Typ |
|---|---|---|
| #2219 | README-Umbau, Doku nach `docs/` verteilt | Doku |
| #2228 | EVENT_POST_EVENT wie `_kgspRpcPostEvent` (**Serie A, Teil 1**) | Code |
| #2229 | RC-Record eines freigegebenen Kanals weckt dessen DMA | Code |
| #2231 | Desktop-Skripte ohne Profilquellen im Checkout (#2166-Folge) | Tools |
| #2232 | PREEMPT_RT-Annahme der vblank-Wartezeit dokumentiert | Kommentar |
| #2236 | SD-32: belegter Notifier hält spätere RC-Records (Divergenz-Ledger) | Doku |
| #2242 | Kanal ohne Error-Context erbt den der TSG | Code |
| #2243 | **HMM H1** (Review läuft) | Code |

### Schritt 2: Serie A „GSP-Events“ (gestapelt)

```mermaid
flowchart LR
    S1["#2228<br/>post-event-target<br/>approved"] --> S2["rpc-first-profile-v7<br/>Gate grün, ungeöffnet"] --> S3["disp-event-actions-v7<br/>Gate grün, ungeöffnet"]
    S1 --> SA["rc-single-arm-order<br/>Gate grün, wartet"]
    S1 --> SB["Folge: OS-Post bei voller Queue<br/>+ SINGLE bei abgelehnter Aufnahme"]
```

- **Ablauf:** Jeder Teil wird nach dem Merge seines Vorgängers per Cherry-Pick der eigenen Commits auf master gesetzt,
  durchs Gate geschickt und dann geöffnet.
- **Teil 3 ist der vblank-Pfad von nvidia-drm.** NVKMS 615 armiert RG_SEM per REPEAT, und der C6-HAL von AD10x läuft
  auf RG-Semaphore-Interrupts. Ohne Teil 3 fehlt also der vblank unter Stage 1.
- **Folge zu #2228 braucht eine Designentscheidung.** Stock kennt keine begrenzte Queue, die eine Zustellung ablehnen
  kann. Zu klären ist, wie eine abgelehnte Aufnahme behandelt wird, ohne dass SINGLE ins Leere läuft.

### Schritt 3: fertige, ungeöffnete Branches

| Branch | Inhalt | Stand |
|---|---|---|
| `pr/uvm-r620-table-v1` (121aae4f) | Instanztabelle für jeden GA10x-Kanal (Sammel-PR aus der #2140-Folge) | 1 Commit, konfliktfrei, **sofort öffnbar** |
| `pr/gsp-rpc-first-profile-v7` | siehe Serie A | nach #2228 |
| `pr/disp-event-actions-v7` | siehe Serie A | nach Teil 2 |
| `pr/rc-single-arm-order` | siehe Serie A | nach #2228 |

### Schritt 4: Follow-up-Listen (`wip/followup-*.md`)

| Liste | Offene Punkte | Bündel |
|---|---|---|
| #1924 | 1: native Teardown-Freigabe an die GSP-RM-Bestätigung koppeln | ein PR |
| #1992 | 3: RC-Parser für Records von 36–47 B · 4: Doku-Verweis `GSP_EVENTS.md` · 6–10: ECC-ACK-Fragen gegen OGKM | zwei PRs (Parser + Doku, ECC-ACK) |
| #2020 | 1, 3, 6: Live-Reload/Rollback der Bridge · 2: GPU-Removal und Modeset-Referenzen · 5, 9, 11, 12: Installer bei Form-Wechsel/Downgrade · 10: PRIME-Export bei nativem DRM | drei PRs (Reload, Installer, Removal; 10 gehört zu Stage 2) |
| #2071 | 1: Push-Timeout · 2: Pässe unter dem Node-Lock · 3: Log-Level · 4: Legacy-Ringe · 5: REGISTER ohne Antwort · 6: `uvm_faults` und Offline-Regeneration | laut Liste zur Managed-Stufe; 3 und 6 als kleiner PR vorab |
| #2138 | 1: Einzel-Free eines aufgezeichneten Legacy-Shares | ein PR |
| #2140 | 1: veraltete replayable Pakete nach übersprungenem Release-Flush | **REA zuerst** |

### Fremd, blockierend

- **#1206 rm-share** (Will Sparks), **Pflicht für sddm**. Ohne den PR bleibt der Greeter schwarz
  (`X_GLXMakeCurrent`/`BadAlloc`). Upstream wurde er kürzlich aktualisiert, wir warten auf den Merge.
  - Danach zwei mögliche Folgen, beide im WIP-Handoff beschrieben:
    - **Masken:** Share-Ziele und ALL-Share speichern ihre `accessMask` (Befunde aus #2227).
    - **Debugger-Recht:** `RS_ACCESS_DEBUG` statt Dup-Recht. Dafür braucht es zuerst einen cuda-gdb-Capture, siehe
      Abschnitt 5.
  - `pr/rm-share-v4` (#2227) bleibt Draft.
- **#2017** (Guest-ACPI): Unser `pr/test-guest-acpi-power-stub` bleibt deshalb ungeöffnet.

---

## 3. Phase 2b: Lücken in Stage 1

### Serie B „HMM“ (Regel: jeder Schritt neu auf master, erst nach dem Merge des Vorgängers)

```mermaid
flowchart LR
    H1["H1 Environment<br/>#2243 im Review"] --> H2["H2 VA-Space hält mm<br/>UVM_MM_INITIALIZE = NV_OK"]
    H2 --> H3["H3 pageable Faults<br/>H3a Facilities · H3b Deferred-Pass<br/>H3c Invalidierung · H3d Schalter"]
    H3 --> H4["H4 Migration<br/>H4a Device-Private · H4b CE-Kopie<br/>H4c GPU-Fault → Migration<br/>H4d CPU-Fault zurück · H4e Evict"]
    H3 -.->|"malloc()-Speicher<br/>auf der GPU"| GOAL(("HMM nutzbar"))
    H5["H5 Tests: Mocks, QEMU,<br/>Trial gegen Stock 615"] -.-> H1 & H2 & H3 & H4
```

- **H0 entfällt.** Ersetzt durch master's UVM-Kernel-Channel (#2021) und `r620_service` (#2071).
- **H1 bis H3 sind die Pflicht für Stage 1:** Erst ab H3 funktioniert `malloc()`-Speicher auf der GPU
  (`pageable_memory_access`). **H4** bringt die Migration in den Videospeicher.
- **Belege:** OGKM 615 `kernel-open/nvidia-uvm/` (`uvm_va_space_mm.c`, `uvm_hmm.c`, `uvm_migrate*.c`), dazu die alte
  Serie als Referenz. Dort waren H2 und H3 schon auf der Karte belegt (nvdiag 12 und `nvt24`, 13./14.12.).
- **H5 ist kein eigener PR,** sondern die Tests, die jeden Schritt begleiten, plus der abschließende Trial.

### Suspend/S3

- **Stand** (`wip-stuff2` 615-4, nvdiag 21/22 am 14.12.): Die GPU übersteht S3, die Client-Objekte von
  nvidia-modeset und Xorg aber nicht, dazu ein fbdev-WARN.
- **PARITY-Doku:** Ein zweiter 615-Boot nach Suspend/Resume lief noch nie auf Hardware.
- **Vorgehen:** zuerst nvdiag 21/22 auf master wiederholen (Abschnitt 5), dann REA bzw. OGKM für
  `nv_power_management` und das Wiederherstellen der Clients, dann ein PR.

### Compute-Reste 615-2

Laut den alten Handoffs:
- **Weitgehend erledigt in master:**
  - Reserve-Heap wie Stock (#1418),
  - CPU-RM-Reserve am Regionsende (#1567),
  - Zero-FB-Region (#1568),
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
    B --> D["drm-removal neu aufsetzen<br/>(6 eigene Commits aus pr/drm-removal)"]
    C --> D
    B --> E["install_desktop_boot / reload:<br/>Stage-2-Eintrag für Profile"]
    D --> F["Evidenz: nvt29, nvsuite Stage 2"]
    E --> F
    F --> G["PARITY 615 Stage 2 · Daily Driver"]
```

- **Ausgangslage:** Stage 2 läuft heute nur in der 580-Form. Es gibt einen Field-Report RTX 4060 (AD107) mit
  580.196.07. Für Profile legt `desktop_release.sh` bisher nur Stage 1 an („Stage 2's nvkms-api.h is 580's“).
- **ABI als Profildaten:** Die nvkms-ABI wird wie die RM-Tabellen aus dem Release extrahiert
  (`tools/gmc_facts.py`/`driver_profile.py`). So bekommt jedes spätere Profil (621) seine Stage-2-ABI mit, das deckt
  Querschnitt Q4 ab.
- **`pr/drm-removal`** enthält 14 Commits. Acht davon sind die alte Bridge-Serie (#2020, gemergt), es bleiben also
  sechs eigene: nvidia-modeset/drm bei GPU-Removal. Diese werden nach Stage-2-Grundlage neu implementiert.
- **Vor dem Schnitt:** per OGKM 580 gegen 615 klären, wie groß der Unterschied in `nvkms-api.h`, `nvkms-kapi.h` und
  `nv-modeset-interface.h` ist.

---

## 5. Was du per nvdiag / nvsuite protokollieren solltest

Alle Läufe auf einem **reinen master-Build**, jeweils mit Stock 615 als Vergleich, wo es geht. Fallnummern wie in
`wip/nvdiag.sh`.

| # | Wann | Was | Belegt | Werkzeug |
|---|---|---|---|---|
| E1 | **jetzt** (M4) | Ada-Trial der master-Form: Boot, `nvidia-smi`, CUDA-Rundlauf, Parity-Suite, Perf | erster HW-Lauf des Profil-Frameworks | `sudo GSP_RM=615.71.09 bash tools/ada_single_gpu_trial.sh run` |
| E2 | nach M1 | nvsuite-Grundlauf Stage 1 (alle Desktop-Fälle ohne HMM) | Stage-1-Desktop auf master | `nvsuite`, nvdiag 13/17/18/19/23/24 |
| E3 | nach #1206 | sddm-Greeter, Login, GLX | rm-share, Vorfall 19.12. | nvdiag 2 + Xorg-Log |
| E4 | nach #2229/#2242 | provozierter Kanal-Fault: Error-Notifier, Error-Context-DMA, Xid | RC-Pfad (#2176/#2229/#2242) | `gpu_fault_probe.py` |
| E5 | nach Serie A Teil 3 | vblank-Callbacks (RG_SEM), Hotplug, DPMS | Display-Events | nvdiag 18/19, `gsp_route_trace=1` |
| E6 | nach jedem HMM-Schritt | H2: `UVM_MM_INITIALIZE`; H3: `malloc` auf GPU; H4: Migration | HMM | nvdiag 12, `nvt24`, `nvt26`, `hmm_check.py` |
| E7 | nach H3 | Compute: FB-Probe gegen Stock (Heap-Abstand) | 615-2 | nvsuite `fb_stats`, nvdiag 10 |
| E8 | vor dem Suspend-PR | S3 mit laufendem Desktop, zweiter Boot nach Resume | Suspend | nvdiag 21/22 |
| E9 | Ende Phase 2 | **Spur A2**: Spiele-Benchmarks (Vulkan/Proton) | 615-5 | `ada_gaming_bench.py` |
| E10 | Phase 3 | Stage 2: Desktop, Video, Entladen | Stage 2 | `nvt29`, nvsuite Stage 2 |
| E11 | zurückgestellt | cuda-gdb mit ioctl-Capture | Debugger-Recht | braucht CUDA-Toolkit |

---

## 6. Querschnitt Q: neue Profile leicht machen

| | Punkt | Stand |
|---|---|---|
| Q1 | Skripte release-frei | ☑ #2166, #2224, #2231 |
| Q2 | nvsuite-Erwartungen je Profil | ☐ |
| Q3 | Checkliste „neues Profil“ bis zur Evidenz in `docs/DRIVER_PROFILES.md` | ☐ |
| Q4 | Stage-2-ABI je Profil | ☐ (Teil von Phase 3) |

## 7. Danach: Phase 4

Stock 621.73.03 installieren, Ada-Trial `GSP_RM=621.73.03`, nvsuite für Stage 1 und Stage 2, PARITY, Daily Driver.

## 8. Aufräumen im Fork

Gemergt oder überholt; vor dem Löschen wird jeder Branch einzeln geprüft:

- Event-Kette `*-v5` und `*-v6`
- `pr/gmc-vblank-v5`, `pr/modeset-user-copy-before-kms-ref`, `pr/uvm-r620-instances-v6`, `pr/desktop-interrupt-v1`
- `pr/scripts-profile-release`, `pr/profile-modinfo-v1`, `pr/desktop-sandbox-profiles-v1`
- `pr/rm-share-v3`, `pr/readme-restructure`
- nach den Merges: alle `review/*` der gemergten PRs
