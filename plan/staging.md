---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 28.12.2026"
---

`staging` (Fork Lolzen/nvdriver) ist upstream-master plus alles, was fertig ist. Der Branch ist selbst kein PR. Er steht
auf **2a1e95f7**, am 28.12. von Grund auf neu gebaut, Basis ist master 7b50e31f. Build-Gate, Kernel-Units und QEMU-Gäste
sind grün. Auf Hardware lief dieser Stand noch nicht; vom Vorgänger lief nur Compute 615-2 (mit 89160e02). Der Hauptplan
ist `nvdriver-plan-stage2.md`.

Archiviert: `staging-62e07a23` (Stand a0500138) und `staging-4b7278a5` (vor dem 28.12.).

## 1. Inhalt

In dieser Reihenfolge zusammengeführt. Jeder Branch hat für sich ein grünes Gate und enthält #2975.

| Thema | Branch | Stand | PR |
|---|---|---|---|
| Mode 3 ohne `nv_rs_uvm_lock` | `pr/uvm-r620-mode3-lock` | b54272e0 | #2975, offen |
| Follow-up zu #2975 und #3047, schneller Fault-Takt | `pr/uvm-hmm-deferred-fairness` | a95041b3 | nach #2975 |
| H4f-3: Policy für Pageable-Speicher | `review/uvm-hmm-pageable-policy` | 198116f4 | nach #2975 |
| S3 mit HMM | `review/uvm-hmm-saved-sleep` | df977dfe | nach #2975 |
| HMM-Migration in Blöcken | `review/uvm-hmm-migrate-blocks` | 3b97feda | nach dem Follow-up und H4f-3, braucht beide |

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase) und `general/plan`.

## 2. Offene Punkte

| Punkt | Stand |
|---|---|
| Neuen Stand auf der RTX 4090 testen (CUDA, HMM, S3) | offen |
| HMM-Migration in Blöcken | auf `staging`, Gates grün, Wirkung nicht gemessen. Vorher, Test 26 mit Migration: Stock 2,3 s, wir 3,7 s; 16 MiB auf der CPU zurücklesen: 17 ms gegen 71 ms |
| S3 mit HMM als eigener PR | erst nach #2975. Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme |
| Dokumentierte und undokumentierte Abweichungen von Stock prüfen | offen, unabhängig von den PRs (Hauptplan, Abschnitt 6) |
| Stage-2-Desktop (E10) | braucht die Karte |

### Fertig, noch nicht auf `staging`

Jeder Branch hat für sich ein grünes Gate, wo nichts anderes steht. Auf Hardware lief davon noch nichts.

| Thema | Branch | Stand | PR |
|---|---|---|---|
| Follow-up zu #2975: Wartezeit nach Zeit, letzte Prüfung ohne Warten auf Datenträger, Test mit dem echten `nv_rs_uvm_hmm_cleared` | `pr/uvm-hmm-deferred-fairness` | 998b14b5 | nach #2975 |
| HMM wie Stock: Seiten bleiben, wo sie sind, `UVM_MIGRATE` in Blöcken (SD-172, SD-279) | `review/uvm-hmm-stock-residency` | 9caedc46 | zuletzt, nach den anderen HMM-PRs |
| Reload: neue Module erst einbauen, wenn sie laufen, und für die GPU, die nvidia_rs betreibt | `pr/reload-core-target` | 3c6e2309 | jederzeit |
| Kompression mit 615 (SD-109) | `review/ga10x-compression-615` | a3a2b9f9 | nach der Messung `nvtneu` |
| Kompression über S3 | `review/ga10x-compression-sleep` | b0d6e878 | mit der Kompression |
| Speichergrenzen je cgroup (`0x3d0f`) | `review/memacct` | 16355733 | jederzeit |
| `/dev/nvidia-caps` schon beim Boot (für `0xc640`) | `review/boot-caps-nodes` | 1fc96d25 | jederzeit |
| I2C-Objekt in GSP-RM (`0x402c`) | `review/i2c-gsp` | 8e4270aa | jederzeit |
| `/dev/nvidia-uvm-tools` (SD-252) | `review/uvm-tools-node` | aa901b5c | jederzeit |
| RC-Watchdog (SD-196) | `review/rc-watchdog` | im Gate | jederzeit |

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
| H4f-3: Retire-Funktionen | CPU-Invalidation über `retire_unmap`/`retire_release`, Policy über `retire_mask` |

</div>
<div class="spalte">

- Review-Fixes kommen in den PR-Branch, dann per Merge ins Follow-up; in `staging` erst mit dem Neuaufbau. Kein
  Cherry-Pick. Der Neuaufbau ersetzt `staging` erst, wenn der alte Stand als `staging-<master-Hash>` gesichert ist.
- Vor dem Vorspulen laufen auf einem eigenen `review/`-Branch Build-Gate, Unit-Tests und die QEMU-Gäste ohne und mit `--iommu`.
- Neue Arbeit entsteht auf einem eigenen Branch, damit sie später ein einzelner PR werden kann.
- Beim Neuaufbau kommen die Branches aus Abschnitt 1 und aus „Fertig, noch nicht auf `staging`“ dazu.
- H4f-3 als PR, sobald #2975 gemergt ist: master mergen, Konflikte in `uvm_node.c`, `hmm_adapter.c` und im Makefile wie auf
  `staging` lösen, `test_hmm_adapter.py` anpassen, Gate. Es darf keine Änderung unter `reports/` dabei sein.

</div>
</div>
