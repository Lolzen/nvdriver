---
title: "nvdriver: Plan von master bis Stage 2 (615.71.09, RTX 4090)"
subtitle: "Stand 26.12.2026 (morgens), master 8cd42514"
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
        M5 HMM nutzbar : H1–H4, H4f-1 #2704 gemergt : H4f-2 #2978 approved, H4f-3a/3b fertig, 3c offen
        M6 Stage 1 belegt : nvsuite komplett : PARITY Stage 1
    section Stage 2
        M7 Stage-2-Code : nvkms-ABI 615 : modeset + drm
        M8 Stage 2 belegt : nvt29, nvsuite : Daily Driver
```

> **Stand 26.12. morgens.** Seit dem letzten Stand gemergt: #2714 (Fault-Ring-Rückgabe), #2974 (Producer pro GPU) und
> drei Follow-ups dazu (#2986, #2987, #2994). Drei PRs sind von CodeRabbit approved und warten auf den Merge: #2975
> (#2071-2c, Mode 3 ohne `nv_rs_uvm_lock`; ein menschlicher Thread von her2604d ist noch offen), #2978 (H4f-2) und
> #3047 (HMM-PTEs beim Ende einer GPU, auf 8769022a erneut approved). #3097 (Profil-Checkliste, Q3) ist approved.
> H4f-3 (Policy auf pageable Speicher): 3a und 3b sind fertig und gate-grün (`pr/uvm-hmm-policy`,
> `pr/uvm-hmm-residency`), 3c ist offen. **Erster Fremdbeleg auf Hardware:** gigeconomystudio hat #2975 und #2978 auf einer RTX 3090 (GA102,
> 580.178.04 GSP-RM, 620.85.02 Userspace) getestet: Prefetch- und Fault-Test 10/10, CUDA-IPC 10/10, Taint
> unverändert. Der wichtigste nächste Schritt bleibt **M4** auf der RTX 4090: `docs/PARITY_AND_UNLOCKS.md` hält fest,
> dass die master-Form (Treiberprofil-Framework, #692 und später) dort noch nie lief.

---

## 1. Überblick: Phasen und Abhängigkeiten

```mermaid
flowchart TD
    subgraph P2a["Phase 2a · Stage-1-PRs (fertig bis auf Follow-ups)"]
        direction LR
        DONE["Warteschlange, Serie A, RC-Folgen,<br/>rm-share, Reload-Paar, Installer ✓"]
        OPEN["#2975 2c · #2978 H4f-2<br/>#3047 GPU-Ende<br/>(alle approved)"]
        FU["offene Follow-ups<br/>(Abschnitt 2.3)"]
        DONE ~~~ OPEN ~~~ FU
    end
    subgraph P2b["Phase 2b · Lücken"]
        direction LR
        H13["HMM H1–H4 ✓"] --> H4f1["H4f-1 #2704 ✓"] --> H4b["H4f-2 #2978 · H4f-3a/3b ✓ · 3c offen"]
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

### 2.1 Gemergt seit dem letzten Stand (25.12.)

| Bereich | PRs |
|---|---|
| Fault-Service | #2714 (#2071-4: Stock-`nvidia-uvm.ko` gibt den Fault-Ring zurück, er wird ab dem Hardware-GET wieder bedient), #2974 (ein Producer-Mutex pro Push-Port einer GPU) |
| Follow-ups dazu | #2986 (#2714 BB1/BB5: ein bei der Rückgabe verworfener Cancel gibt RC keine Identität), #2987 (#2974: das Producer-Token entsteht erst nach dem Mutex, Port-Tabellen gleich groß), #2994 (ein bestätigter Cancel, dessen Flush scheitert, gibt RC seine Identitäten) |
| UVM | #3017 (H2-Folge: ein 610.43.03-Aufrufer latcht seine libcuda-Release beim UVM-Open, `INIT_FLAGS_MASK_R610`) |
| Fremd, aber relevant | #3018 (SD-278: Videospeicher-Allokation wartet auf den Scrub ohne den RM-API-Lock), #3051 (`test_uvm_node_lock_order.py` ohne O(N²)-Scans), #3045 (gemeinsame Header-Prototypen, `-Wmissing-prototypes`), #3052/#3058 (Kernel-Warnungen, `extern "C"`-Blöcke zusammengefasst) |

### 2.2 Offen im Review

| PR | Inhalt | Stand |
|---|---|---|
| #2975 | #2071-2c: Mode 3 beantwortet pageable Faults ohne `nv_rs_uvm_lock`, aus HMMs Deferred-Tabelle unter eigenem Leaf-Mutex (`Lock::HmmDeferred`); Anteil pro VA-Space (16 von 64), `forget_gpu` für übersprungene GPUs, Schreib-Cancel nur für Writes/Atomics (SD-175) | CodeRabbit APPROVED auf 8f761a5e (Runde 8), Gate grün. Offen: menschlicher Thread 5057568242 (her2604d, `uvm_node.rs:11545`, Antwort „will incorporate“). Architekturbefunde SS1/SS2 und RR4–RR6 als Follow-ups (Abschnitt 2.3) |
| #2978 | H4f-2: GPU-Ziel von `UVM_MIGRATE` direkt migriert und gemappt (SD-172 Punkt 1) | APPROVED auf 721b115e, alles grün, „RTM“. Auf RTX 3090 getestet: mit `uvm_hmm_migration=1` laufen die Kernel danach mit 0,05 ms statt 12 ms; Prefetch ~175 ms für 4096 Seiten (Seite für Seite) |
| #3047 | HMM: beim Ende einer GPU werden ihre pageable PTEs abgebaut (`uvm-hmm-end-unmap`) | APPROVED auf 8769022a (6513353034), keine Threads. Befunde VV1 (Test für unbestätigten Flush) und VV2 (Retry-Frist erst ab Lock) als Follow-up |
| #3097 | Q3: Checkliste „neues Profil“ bis zur Evidenz (`docs/DRIVER_PROFILES.md`) | APPROVED auf 56097230 (6513327449), alle Threads (TT1, TT2, UU1) aufgelöst |
| (PR noch zu öffnen) | `pr/uvm-hmm-policy`: H4f-3a, Policy-Ioctls auf pageable Speicher (Abschnitt 3) | baut auf #2978 auf; öffnen nach dessen Merge (mit master-Merge) |
| (PR noch zu öffnen) | `pr/uvm-hmm-residency`: H4f-3b, Residenz eines GPU-Faults nach der Policy (Abschnitt 3) | baut auf `pr/uvm-hmm-policy` auf, Gate grün (c4c9f4dc); öffnen nach dessen Merge |

### 2.3 Offene Follow-ups (Abgleich mit master 8cd42514)

| Quelle | Punkt | Vorgehen |
|---|---|---|
| #2975 (gigeconomystudio) | Kommentar `uvm_node.rs:8381` veraltet: Resolving-Einträge gehen auch über `channel_released` und `forget_gpu`, ohne `nv_rs_uvm_lock`; der Code ist sicher (`resolved()` ignoriert fehlende Einträge) | nach dem Merge, nur Kommentar |
| #2975 (gigeconomystudio) | Erstberührung 16 MiB in Mode 3 ~20 % langsamer als master (583–609 ms statt ~500 ms) wegen des Anteils von 16 Seiten pro VA-Space | nach dem Merge: Anteil nur unter Konkurrenz, sonst die ganze Tabelle; SD-175 nachziehen |
| #2975 SS1 | Fehlgeschlagene Antworten halten gemeinsame Plätze, solange die haltenden GPUs ihre Pässe mit Fehler beenden und ihre kchans bereit bleiben; andere VA-Spaces werden nicht mehr zugelassen | nach dem Merge, REA zuerst: Altern/Freigabe bei erfolgreichen Pässen, Rückgewinnung bei der Zulassung, Teardown |
| #2975 SS2 | Ein Channel-Release verwirft auch die wartenden Faults eines lebenden Geschwister-Channels im selben VA-Space (Cleanup läuft auch ohne Treffer in der Instanz-Tabelle) | nach dem Merge: Cleanup auf die freigegebene Registrierung beschränken |
| #2975 RR4–RR6 | RR4: seitenweite Ablehnung nach einem Engine-Cancel; RR5: eine frühere HMM-Ablehnung cancelt einen inzwischen bedienbaren Fault; RR6: Zulassung vor der Pageable-Prüfung | mit SS2 prüfen; CodeRabbit: „bounded follow-up“ |
| #2975 → #3047, #3003 | Die Unmap-Pfade rufen `nv_rs_uvm_hmm_clear_pte` direkt; nach #2975 sollten sie `nv_rs_uvm_hmm_cleared` nehmen, sonst bleibt eine Mapped-Antwort bis zum nächsten Fault (ein unnötiger Replay) | per master-Merge in die Branches, nie Cherry-Pick |
| #3047 | Der Retry beim GPU-Ende (`nv_rs_uvm_hmm_gpu_unmap`, `NV_RS_UVM_HMM_END_MS`) hält RM-API-Lock und `nv_rs_uvm_lock` über seine `msleep`s | eigener PR nach dem Merge; Locks der Aufrufer per REA zuerst |
| #2978 LL2 | Nach einem Copy-Timeout ist der pageable Fault-Service der GPU zurückgezogen; andere Aufrufer erfahren das nur als frühes `NV_OK` | Follow-up: allen Nutzern der GPU melden, dass der Service Recovery braucht |
| #2714 BB3/BB4 | BB3: ein bei der Übernahme gescheiterter Replay lehnt die Übernahme ab wie ein geschuldetes GET; BB4: abgeschlossene Cancels an RC liefern, auch wenn Stock den Ring gerade hat | ein PR; Daten dazu aus E14 |
| #2714 BB2/AA6 | Managed-mmap entscheidet eager/demand pro Seite neu; eine Übernahme mitten im mmap hinterlässt ein gemischtes Mapping | eigener PR: eine Entscheidung pro mmap |
| #2994 (trivial) | Scheitert der FB-Flush wiederholt, kann dieselbe Fehler-Identität zweimal an RC gehen (doppeltes Xid, kein zweiter Cancel); `first_unqueued` unterscheidet nicht „nie gequeued“ von „schon an RC“ | optional |
| H4f-3c | Effekte beim Setzen der Policy, Accessed-By-Mappings nach `UVM_MIGRATE` (SD-279) | nach 3b, Abschnitt 3 |
| #3047 VV1/VV2 | Test für eine unbestätigte TLB-Invalidierung beim Zurückziehen; die 1-s-Frist von `nv_rs_uvm_hmm_gpu_unmap` erst ab gehaltenem Lock (passt zu #65) | nach Merge von #3047 |
| SD-32 | Ein belegter Notifier hält alle späteren RC-Records der GPU (Head-of-Line). Die Ordnung über alle Records ist Absicht (SINGLE-Aktionen, Subdevice-Reihenfolge) | nur mit Designvorschlag (neues Ordnungsmodell) |
| #2020-2 | GPU-Removal: neue RMAPI-Opens ab der Modeset-Removal-Markierung abweisen | **mit Phase 3** |
| #2020-10 | PRIME-Export bei nativem DRM: disownte Sysmem-Objekte über die Host-Seiten bedienen | **mit Phase 3** |
| #2140 | Native (V100-)Retain ohne VA-Space-Prüfung (`rmapi_node::lookup_channel`), Retain ohne Instanz-Eintrag, Link-Reihenfolge | zurückgestellt: ohne Hardware nicht belegbar |

**Weggefallen** (auf master erledigt oder als Stock-Parität belegt):

- **Seit 25.12. erledigt:**
  - #2714 gemergt; R4-1/R4-2 (AA1/Z2) sind damit aus der Liste genommen (kommt ein Befund wieder, am Code von
    master nachprüfen). AA5 (= BB1/BB5) über #2986.
  - Producer pro GPU über #2974, dessen Härtung über #2987; #2071-2c liegt in #2975.
  - H4f-2 liegt fertig in #2978.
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
| #2978 LL3 | Daten bereits verschobener Seiten nach einem Kanalbruch | Wiederherstellung folgt den Evict-Regeln (SD-114), auch eine genullte Seite, wenn kein Zurückkopieren geht; eine datenerhaltende Politik betrifft jeden HMM-Migrationspfad. Standard aus (`uvm_hmm_migration=0`). |
| #2978 (Stock-Vergleich) | Stock 620 migriert pageable Speicher bei `UVM_MIGRATE` nicht auf die GPU | Stock 620 auf x86 setzt `uvm_disable_sam_migration` standardmäßig (`uvm_va_space.c:50-54`), `UVM_MIGRATE` geht dann zur CPU (`uvm_migrate.c:985-988`); genau das macht `uvm_hmm_migration=0`. |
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
    H4F1 --> H4F2["H4f-2 GPU-Ziel direkt<br/>#2978 approved"] --> H4F3["H4f-3 Policy-Ioctls<br/>3a ✓ · 3b ✓ · 3c"]
    H4F2 --> END["#3047 PTEs beim<br/>GPU-Ende · approved"]
    H3 -.->|"malloc()-Speicher<br/>auf der GPU"| GOAL(("HMM nutzbar"))
    H5["H5 Tests: Mocks, QEMU,<br/>Trial gegen Stock 615"] -.-> H3 & H4
```

- **H1 bis H4 sind gemergt.** Ab H3 funktioniert `malloc()`-Speicher auf der GPU (`pageable_memory_access`), ab H4
  wandert er in den Videospeicher, standardmäßig aus (`uvm_hmm_migration=0`). Evict beim Entfernen einer GPU und beim
  Suspend ist Teil von #2537. Auf der Karte ist beides im master-Build noch nicht belegt (E6).
- **H4f** (`reports/hmm-rea/README.md` §14): `UVM_MIGRATE` über pageable Speicher.
  - **H4f-1 (#2704):** Stocks Prüfungen, CPU-Ziel befüllt, Opt-out pro VA-Space. Ein GPU-Ziel wandert erst beim
    ersten GPU-Fault (SD-172 Punkt 1).
  - **H4f-2 (#2978, approved):** GPU-Ziel direkt im Ioctl, über die H4c-Migration ohne Fault. Auf RTX 3090 belegt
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
    - **3c:** Effekte beim Setzen (`preferred_location_unmap_remote_pages`, Accessed-By-Mappings) und die
      Accessed-By-Mappings nach `UVM_MIGRATE` (`uvm_va_block_add_mappings_after_migration`).
  - **#3047 (approved):** HMM-PTEs einer GPU werden bei ihrem Ende abgebaut.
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
| E6 | **jetzt** (H4 gemergt) | H2: `UVM_MM_INITIALIZE`; H3: `malloc` auf GPU; H4: Migration (`uvm_hmm_migration=1`); `cudaMemPrefetchAsync` auf `malloc`-Speicher (CPU- und GPU-Ziel), nach #2978 mit 16 MiB, 256 MiB, 1 GiB. Auf GA102 schon fremd belegt (#2975/#2978), auf AD102 offen | HMM | nvdiag 12, `nvt24`, `nvt26`, `hmm_check.py` |
| E7 | nach H3 | Compute: FB-Probe gegen Stock (Heap-Abstand) | 615-2 | nvsuite `fb_stats`, nvdiag 10 |
| E8 | vor dem Suspend-PR | S3 mit laufendem Desktop, zweiter Boot nach Resume | Suspend | nvdiag 21/22 |
| E9 | Ende Phase 2 | **Spur A2**: Spiele-Benchmarks (Vulkan/Proton) | 615-5 | `ada_gaming_bench.py` |
| E10 | Phase 3 | Stage 2: Desktop, Video, Entladen | Stage 2 | `nvt29`, nvsuite Stage 2 |
| E15 | vor dem Merge von H4f-3b (3b ist nur offline aus OGKM abgeleitet) | Stock 615: `cudaMemAdvise` (`SetPreferredLocation`, `SetAccessedBy`, `SetReadMostly`) auf `malloc`-Speicher, mit und ohne folgendes Prefetch: UVM-Ioctl-Folge und Status ([O], nur Userspace-Capture) | H4f-3 | `tools/ioctl_capture/capture_stock.sh` |
| E11 | zurückgestellt | cuda-gdb mit ioctl-Capture | Debugger-Recht | braucht CUDA-Toolkit |
| E12 | **jetzt** (#2536, #2593, #2699 gemergt) | Live-Reload Stage 1 (Paar-Prüfung, Abbruch zwischen den Kopien, Rollback) | #2020-1/-3/-5/-6/-9 | `tools/reload_stage1.sh` |
| E13 | **jetzt** (#2708, #2713, #2974 gemergt); nach #2975 nochmal mit `uvm_r620_faults=3` | R620-Faults unter Last: CUDA mit Managed Memory und HMM, dazu Desktop; danach GPU entladen. Im Log: kein `push timed out` (SD-173), kein `REGISTER … not answered` (SD-174). Mit 2c: pageable Faults auch während UVM-Ioctls bedient | Fault-Service ohne RM-API-Lock | nvdiag 12, `gsp_route_trace=1` |
| E14 | **jetzt** (#2714, #2986 gemergt) | V100 (VFIO-VM): Stock-`nvidia-uvm.ko` über die Bridge laden und wieder entladen, danach Managed-Faults auf dem nativen Legacy-Ring | #2071-4 | `tools/vm/run_vfio_guest.py --bdf <bdf>` |

E1 bis E6, E12 und E13 können in einem Lauf zusammengefasst werden: ein master-Build, erst der Trial, dann der
Desktop, dann HMM und der Reload.

---

## 6. Querschnitt Q: neue Profile leicht machen

| | Punkt | Stand |
|---|---|---|
| Q1 | Skripte release-frei | ☑ #2166, #2224, #2231 |
| Q2 | nvsuite-Erwartungen je Profil | ☑ `wip-tools` 7c9d4271 (aus dem Stock-Lauf derselben Release; `fb.heap` je Release) |
| Q3 | Checkliste „neues Profil“ bis zur Evidenz in `docs/DRIVER_PROFILES.md` | ◐ #3097 approved (56097230), wartet auf Merge |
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
- gemergt seit 25.12.: `pr/`/`review/` von #2714, #2974 (`uvm-kchan-producer-per-gpu`), #2986
  (`uvm-giveback-cancel-rc`), #2987, #2994 (`uvm-cancel-acked`)
- nach den Merges: alle `review/*` der gemergten PRs
