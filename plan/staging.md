---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 28.12.2026"
---

`staging` (Fork Lolzen/nvdriver) ist upstream-master plus alles, was fertig ist. Der Branch ist selbst kein PR. Er steht
auf a0500138, Basis ist master 62e07a23. Das Build-Gate ist grün; Kernel-Units und QEMU-Gäste liefen zuletzt auf
70f2b078. Auf Hardware lief vom neuen Stand erst Compute 615-2 (mit 89160e02). Der alte Stand vor dem Neubau vom 28.12.
heißt `staging-4b7278a5`. Der Hauptplan ist `nvdriver-plan-stage2.md`.

> **Eingefroren.** `staging` bleibt auf diesem Stand, neue PR-Stände und master kommen nicht mehr hinein. Auf Ansage wird
> der Branch von Grund auf neu gebaut, auf dem master, der dann aktuell ist.

## 1. Inhalt

<div class="spalten">
<div class="spalte">

| Offener PR | Branch | Stand |
|---|---|---|
| #2975 | `pr/uvm-r620-mode3-lock` | 62c6eac7 |
| #3833 (inzwischen gemergt) | `pr/desktop-stage2-every-profile` | 46c4b878 |

</div>
<div class="spalte">

| Noch kein PR | Branch | Stand |
|---|---|---|
| Follow-up zu #2975, #3047 | `pr/uvm-hmm-deferred-fairness` | 6589a4c8 |
| H4f-3: Policy für Pageable-Speicher | `review/uvm-hmm-pageable-policy` | 06d504da |
| S3 mit HMM | direkt auf `staging` | a476b285, c5bc3d6a |
| HMM-Migration in Blöcken | direkt auf `staging` | c39438dc, 3a3cc05f |

</div>
</div>

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase) und `general/plan`.

## 2. Offene Punkte

| Punkt | Stand |
|---|---|
| Neuen Stand auf der RTX 4090 testen (CUDA, HMM, S3) | offen |
| Beim Neuaufbau (master ab ae40ebf6): der neue `tests/offline/test_hmm_adapter.py` (#3423) baut das echte `hmm_adapter.c` | Harness an H4f-3 und die Blockmigration anpassen (neue Parameter, `nv_rs_uvm_hmm_copy_pages`, Policy-Notifier). Für #2975 allein liegt die Anpassung bereit (d80b0ab6, `review/uvm-r620-mode3-lock`). Der Test ist auf master ae40ebf6 selbst rot, ebenso `test_nv_rs_trace.py` (#3445); das beheben wir nicht |
| HMM-Migration in Blöcken | auf `staging`, Gates grün, Wirkung nicht gemessen. Vorher, Test 26 mit Migration: Stock 2,3 s, wir 3,7 s; 16 MiB auf der CPU zurücklesen: 17 ms gegen 71 ms |
| S3 mit HMM als eigener PR | erst nach #2975. Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme |
| Reload nimmt ohne `NV_RS_PCI_TARGET` die GPU `0000:01:00.0`, auch wenn der Boot-Hook eine andere gespeichert hat (#3833, Review 6526735153) | offen: laufendes Ziel übernehmen oder vor dem Abbau ablehnen. Der Default gilt schon auf master |
| Reload veröffentlicht den neuen Kern, bevor der Kernel ihn geladen hat (#3833, Review 6526594476) | offen: scheitert das Laden, booten beide nvidia_rs-Einträge den abgelehnten Kern. Den alten Kern bis zum erfolgreichen Laden behalten. Gilt für Stage 1 schon auf master |
| Bei Compute 615-2 nicht dabei: `0x3d0f`, `0xc640`, `0x402c`, `gpuFlags` | offen, Tabelle im Hauptplan, Abschnitt 6 |
| Follow-up zu #2975: abgelehnte Faults altern je Durchgang statt nach Zeit | offen (Review 6525010827) |
| Follow-up zu #2975: die zweite Prüfung vor dem Ablehnen kann auf Datenträger warten und hält den Worker aller GPUs auf | offen (Review 6525185451) |
| Follow-up zu #2975: `test_uvm_hmm_end_invalidate.py` soll das echte `nv_rs_uvm_hmm_cleared` prüfen, die mm-Referenzen zählen und die Intervall-Sequenz prüfen | offen (Reviews 6525185451, 6525487831, 6527535530) |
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
| H4f-3: Retire-Funktionen | CPU-Invalidation über `retire_unmap`/`retire_release`, Policy über `retire_mask` |

</div>
<div class="spalte">

- Review-Fixes kommen in den PR-Branch, dann per Merge ins Follow-up; in `staging` erst mit dem Neuaufbau. Kein
  Cherry-Pick. Der Neuaufbau ersetzt `staging` erst, wenn der alte Stand als `staging-<master-Hash>` gesichert ist.
- Vor dem Vorspulen laufen auf `review/staging` Build-Gate, Unit-Tests und die QEMU-Gäste ohne und mit `--iommu`.
- Neue Arbeit entsteht auf einem eigenen Branch, damit sie später ein einzelner PR werden kann.
- S3 mit HMM und die Blockmigration liegen nur auf `staging`: ihre Commits (Abschnitt 1) beim Neuaufbau mitnehmen.
- H4f-3 als PR, sobald #2975 gemergt ist: master mergen, Konflikte in `uvm_node.c`, `hmm_adapter.c` und im Makefile wie auf
  `staging` lösen, `test_hmm_adapter.py` anpassen, Gate. Es darf keine Änderung unter `reports/` dabei sein.

</div>
</div>
