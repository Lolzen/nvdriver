---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 02.01.2027"
---

`staging` (Fork Lolzen/nvdriver) ist upstream-master plus alles, was fertig ist. Der Branch ist selbst kein PR. Er steht
auf **a9bce51c**, am 02.01. von Grund auf neu gebaut, Basis ist master cc6892d7. Build-Gate, Kernel-Units, QEMU-Gäste und
der Build mit den GPL-Schaltern sind grün. Auf Hardware lief dieser Stand noch nicht; vom Vorgänger 2a1e95f7 liefen
`nv615`, `nvtneu` und `nvts3`, die Auswertung steht aus. Der Hauptplan ist `nvdriver-plan-stage2.md`.

Archiviert: `staging-62e07a23` (Stand a0500138), `staging-4b7278a5` (vor dem 28.12.) und `staging-7b50e31f` (2a1e95f7 plus
die neuen Punkte, Stand 7338ffed).

**GPL-Schalter:** master baut seit Januar ohne alles, was der Kernel nur GPL-Modulen gibt: kein HMM, kein
`/dev/nvidia-uvm-tools`, kein hwmon, kein dma-buf, kein Runtime-PM. Wer das braucht, baut mit
`make modules KCFLAGS="-DNV_RS_GPL_HMM=1 -DNV_RS_GPL_MM_REF=1 …"`; `nvbuild`, `nvstaging` und `nv615` tun das.

## 1. Inhalt

Der alte `staging` wurde als Ganzes auf den neuen #2975-Branch gemergt. Die Themen-Branches ohne
PR stehen noch auf dem alten master und werden gehoben, wenn ihr PR dran ist. Die Review-Fixes der offenen PRs sind noch
nicht in `staging`.

| Thema | Branch | Stand | PR |
|---|---|---|---|
| Mode 3 ohne `nv_rs_uvm_lock`, neu auf master | `review/uvm-r620-mode3-pass` | in master | #5617, gemergt; ersetzt #2975 |
| Follow-up zu #2975 und #3047, schneller Fault-Takt | `review/uvm-hmm-deferred-fairness` | a8bd072d | nach #5625 und #5627 |
| H4f-3: Policy für Pageable-Speicher | `review/uvm-hmm-pageable-policy` | a7143718 | #5625, in der Merge-Queue |
| S3 mit HMM | `review/uvm-hmm-saved-sleep` | 7dcc7138 | #5627, offen |
| HMM-Migration in Blöcken | `review/uvm-hmm-migrate-blocks` | 3b97feda | nach dem Follow-up und H4f-3 |
| HMM wie Stock: Seiten bleiben, `UVM_MIGRATE` in Blöcken (SD-172, SD-279) | `review/uvm-hmm-stock-residency` | 9caedc46 | zuletzt |
| Reload: Module erst einbauen, wenn sie laufen | `pr/reload-core-target` | 3c6e2309 | jederzeit |
| Kompression mit 615 (SD-109), auch über S3 | `review/ga10x-compression-615`, `-sleep` | a3a2b9f9, b0d6e878 | nach der Messung |
| Speichergrenzen je cgroup (`0x3d0f`) | `review/memacct` | 16355733 | jederzeit |
| `/dev/nvidia-caps` schon beim Boot (für `0xc640`) | `review/boot-caps-nodes` | 0c34436d | #5673, offen |
| I2C-Objekt in GSP-RM (`0x402c`) | `review/i2c-gsp` | 11066681 | #5671, offen |
| `/dev/nvidia-uvm-tools` (SD-252) | `review/uvm-tools-node` | aa901b5c | jederzeit |
| RC-Watchdog (SD-196) | `review/rc-watchdog` | 908e33d6 | jederzeit; der Fix der Sperre im Worker (40b07454) gehört dazu |

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase) und `general/plan`.

## 2. Offene Punkte

| Punkt | Stand |
|---|---|
| Neuen Stand auf der RTX 4090 testen | offen: `nv615`, `nvtpunkte` (die neuen Punkte), `nvtneu`, `nvts3`, nach einem Start in Stage 1 `nvd39` |
| HMM-Migration in Blöcken | auf `staging`, Gates grün, Wirkung nicht gemessen. Vorher, Test 26 mit Migration: Stock 2,3 s, wir 3,7 s; 16 MiB auf der CPU zurücklesen: 17 ms gegen 71 ms |
| S3 mit HMM als eigener PR | erst nach #2975. Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme |
| Dokumentierte und undokumentierte Abweichungen von Stock prüfen | offen, unabhängig von den PRs (Hauptplan, Abschnitt 6) |
| Stage-2-Desktop (E10) | braucht die Karte |

## 3. Erledigt

<div class="spalten">
<div class="spalte">

### S3 auf AD10x mit 615

- `nvts3` am 27.12.: CUDA, HMM und Desktop bestanden, je 20 s echtes S3, 8,9 GiB belegt, alle Daten richtig. Sichern
  0,6 s, Zurückholen 0,9 s.
- Angemeldete Sitzung (`nvd22`): Xorg und `glxgears` laufen weiter, Monitore und Bild unverändert.
- `sleep_save_vram=1` sichert nur mit CUDA-Programm, `2` immer. Gesichert wird nur belegter Speicher; so viel RAM muss
  frei sein, plus einige hundert MiB.

### HMM-Tempo

- Der Fault-Worker schläft nicht mehr nach jedem Durchgang (6336cc6c). Ohne Migration 1,7 s wie Stock, mit Migration
  3,7 s statt 8,8 s.

</div>
<div class="spalte">

### nvkms: 580, 615 und 620 im Vergleich

- **Kommandos:** 615 und 620 sind gleich nummeriert. Gegenüber 580 fehlen 13, 56 und 64; neu sind 63 und 64.
- **Nur in 615:** `ALLOC_DEVICE`-Antwort, alle Events (mit `dispHandle`), `QUERY_DPY_DYNAMIC_DATA`, `VALIDATE_MODE`,
  `SET_MODE`, `FLIP`. Größen und Offsets kommen aus dem 615-Header.
- **`open_gpu`/`close_gpu`** haben ab 615 den Parameter `reset_aware`; die Bridge kann das.
- **Nicht umgesetzt:** 3DVISION; als Ausgabefarbe gibt es nur RGB mit 8 oder 10 Bit (SD-3536).

### Sonst

- Compute 615-2 (#3817), auf der 4090 bestanden: Heap-Größe gleich Stock (24 739 904 KiB), belegtes BAR1 387 MiB bei
  388 MiB belegtem Speicher (SD-161). `0x90e70113` kam als feste 0x55 aus der V100-Zeit; das
  InfoROM-Objekt `0x90e7` entsteht jetzt in GSP-RM. `FB_STATS_GET` rechnet die CPU-Seite, den eigenen Teil liefert
  GSP-RM. Wer den Speicher belegt, zeigt Stock je Besitzer, wir als einen Block (SD-177).
- #2975 RR4 bis RR6, #2978 LL2, #2994, #2020-10; 615-Prüfung von MemoryMapper, Display-Instmem und GPU-Nice (#3538).

</div>
</div>

## 4. Konflikte und Pflege

<div class="spalten">
<div class="spalte">

| Konflikt | Lösung |
|---|---|
| `src/nvidia/Makefile`, Exportliste | Liste der Zielseite plus die neuen Namen |
| #2975 und #3741: `uvm_r620.rs`, `poll` | `hmm_lost(slot)` und danach `r620_hmm_gpu_skipped(gpu_id)` |
| #2975 (`Pass::complete`) und Follow-up: `hmm_faults.rs` | `DeferredPages::after_pass`: vollständig, Fehler oder Arbeitslimit |
| #3709 und Blockmigration: `uvm_node.c`, `hmm_adapter.c` | Fassung von `staging`; sie enthält #3709 |
| #2975-Follow-up und master: `test_uvm_fault_worker.py` | Stubs für das Poll-Intervall (c5bc3d6a) |
| S3 mit HMM: `Saved` in `sleep_copy.rs` | kein weiteres Feld, sonst ruft der Rust-Teil `memcpy` auf |
| H4f-3: Zielbaum | `UVM_MIGRATE` nimmt auch eine GPU mit zurückgezogenem Fault-Service (scheitert dann), ein Accessed-By-Mapping nicht |
| H4f-3: `UVM_MIGRATE` in `va_space.rs` | Prüfungen einzeln lassen, damit der Status stimmt; die Policy-Ioctls nehmen `pageable_span` |
| H4f-3: `nv_rs_uvm_hmm_migrate_api` | Accessed-By-Mappings erst nach der Fehlerbehandlung |
| #2975 und master: `State::Cancelling` | entfällt; die fehlgeschlagene Antwort bleibt bis zum Ende des Durchgangs, in dem ihr Cancel fertig war |
| Watchdog-Kanal: RM-Handle | `0xc1e0_f008`; `0xc1e0_f007` hat der D2H-Kanal von master |
| Speichergrenzen: `server.rs` | die festen Antworten von master auf `0x3d0e`/`0x3d0f` entfallen |
| Reload-Skript | `nvidia_rs_dma_retention.ko` wird mit dem Modulpaar vorbereitet und veröffentlicht |
| `Bound::control` | am Limit von 1024 Byte Stack: neue Arme in eigene Funktionen (`#[inline(never)]`) |
| H4f-3: Retire-Funktionen | CPU-Invalidation über `retire_unmap`/`retire_release`, Policy über `retire_mask` |

</div>
<div class="spalte">

- Review-Fixes kommen in den PR-Branch, dann per Merge ins Follow-up; in `staging` erst mit dem Neuaufbau. Kein
  Cherry-Pick. Der Neuaufbau ersetzt `staging` erst, wenn der alte Stand als `staging-<master-Hash>` gesichert ist.
- Vor dem Vorspulen laufen auf einem eigenen `review/`-Branch Build-Gate, Unit-Tests und die QEMU-Gäste ohne und mit `--iommu`.
- Neue Arbeit entsteht auf einem eigenen Branch, damit sie später ein einzelner PR werden kann.
- Beim Neuaufbau kommen die Branches aus Abschnitt 1 dazu.
- H4f-3 als PR, sobald #2975 gemergt ist: master mergen, Konflikte in `uvm_node.c`, `hmm_adapter.c` und im Makefile wie auf
  `staging` lösen, `test_hmm_adapter.py` anpassen, Gate. Es darf keine Änderung unter `reports/` dabei sein.

</div>
</div>
