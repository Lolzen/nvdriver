---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 28.12.2026"
---

`staging` (Fork Lolzen/nvdriver) ist upstream-master plus alles, was fertig ist. Der Branch ist selbst kein PR. Er steht
auf a0500138, Basis ist master 62e07a23. Das Build-Gate ist grün; Kernel-Units und QEMU-Gäste liefen zuletzt auf 70f2b078. Der alte Stand vor dem Neubau vom 28.12. heißt
`staging-4b7278a5`. Auf Hardware lief vom neuen erst Compute 615-2 (mit 89160e02). Der Hauptplan ist
`nvdriver-plan-stage2.md`.

## 1. Inhalt

<div class="spalten">
<div class="spalte">

| Offener PR | Branch | Stand |
|---|---|---|
| #2975 | `pr/uvm-r620-mode3-lock` | 62c6eac7 |
| #3833 | `pr/desktop-stage2-every-profile` | 46c4b878 |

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
| HMM-Migration in Blöcken | auf `staging`, Gates grün, Wirkung nicht gemessen. Vorher, Test 26 mit Migration: Stock 2,3 s, wir 3,7 s; 16 MiB auf der CPU zurücklesen: 17 ms gegen 71 ms |
| S3 mit HMM als eigener PR | erst nach #2975. Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme |
| Compute-Reste 615-2 (`FB_STATS_GET`, `0x20801320`, `0x90e70113`) | auf der 4090 bestanden (28.12., `nv615`), gemergt (#3817) |
| Belegtes BAR1 bei ReBAR (SD-161), auch in #3817 | auf der 4090 bestanden (28.12.): 387 MiB bei 388 MiB belegtem Speicher |
| SD-175 sagt, ein Durchlauf mit aufgeschobenem Fault ende mit diesem Batch; nach einem präzisen Abbruch im selben Batch holt er noch einen weiteren (#2975, Review 6526957906) | offen: Satz in `docs/STOCK_DIVERGENCES.md` ergänzen, mit dem Follow-up |
| Reload nimmt ohne `NV_RS_PCI_TARGET` die GPU `0000:01:00.0`, auch wenn der Boot-Hook eine andere gespeichert hat (#3833, Review 6526735153) | offen: laufendes Ziel übernehmen oder vor dem Abbau ablehnen. Der Default gilt schon auf master |
| Reload veröffentlicht den neuen Kern, bevor der Kernel ihn geladen hat (#3833, Review 6526594476) | offen: scheitert das Laden, booten beide nvidia_rs-Einträge den abgelehnten Kern. Den alten Kern bis zum erfolgreichen Laden behalten. Gilt für Stage 1 schon auf master |
| Bei Compute 615-2 nicht dabei: `0x3d0f`, `0xc640`, `0x402c`, `gpuFlags` | offen, Tabelle im Hauptplan, Abschnitt 6 |
| Follow-up zu #2975: abgelehnte Faults altern je Durchgang statt nach Zeit | offen (Review 6525010827) |
| Follow-up zu #2975: die zweite Prüfung vor dem Ablehnen kann auf Datenträger warten und hält den Worker aller GPUs auf | offen (Review 6525185451) |
| Follow-up zu #2975: `test_uvm_hmm_end_invalidate.py` soll das echte `nv_rs_uvm_hmm_cleared` prüfen, die mm-Referenzen zählen und die Intervall-Sequenz prüfen | offen (Reviews 6525185451, 6525487831) |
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

- Compute 615-2: Heap-Größe gleich Stock (24 739 904 KiB). `0x90e70113` kam als feste 0x55 aus der V100-Zeit; das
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

- Review-Fixes kommen zuerst in den PR-Branch, dann per Merge ins Follow-up und in `staging`. Kein Cherry-Pick. Ein
  Neuaufbau ersetzt `staging` erst, wenn der alte Stand als `staging-<master-Hash>` gesichert ist.
- Vor dem Vorspulen laufen auf `review/staging` Build-Gate, Unit-Tests und die QEMU-Gäste ohne und mit `--iommu`.
- Neue Arbeit entsteht auf einem eigenen Branch ab `staging`, damit sie später ein einzelner PR werden kann.
- Vor dem PR für H4f-3: prüfen, dass keine Änderung unter `reports/` dabei ist.

</div>
</div>
