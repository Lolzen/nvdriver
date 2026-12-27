---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 27.12.2026"
---

`staging` (Fork Lolzen/nvdriver) ist upstream-master plus alles, was fertig ist. Der Branch ist selbst kein PR. Er steht
auf 54f94b51, Basis ist master 4b7278a5, alle drei Gates sind grün. Der Hauptplan ist `nvdriver-plan-stage2.md`.

## 1. Inhalt

<div class="spalten">
<div class="spalte">

| PR | Branch | Stand |
|---|---|---|
| #2975 | `pr/uvm-r620-mode3-lock` | 18fb3844 |
| #3150 | `pr/uvm-fault-take-owed` | fca099b2 |
| #3151 | `pr/rc-notifier-wait` | 985be474 |
| #3536 | `pr/nvkms-client-615` | 537e500a |
| #3537 | `pr/drm-prime-after-removal` | 762af302 |
| #2978 (gemergt) | `pr/uvm-hmm-migrate-gpu` | 78f041fd |
| #3594 (gemergt) | `review/gsp-sleep-gmc` | 74cc91b5 |

</div>
<div class="spalte">

| Noch kein PR | Branch | Stand |
|---|---|---|
| Follow-up zu #2975, #3047 | `pr/uvm-hmm-deferred-fairness` | 6336cc6c |
| H4f-3 (3a bis 3c-2) | `pr/uvm-hmm-accessed-map` | f81ed672 |
| #2978 LL2, #2994 | `review/uvm-service-lost` | c7db633e |
| Stage 2 in den Skripten | `pr/desktop-stage2-profiles` | a75fd5eb |
| S3 für AD10x, mit HMM-Teil | `s3-ad10x` | 4e6c6cc2 |
| `reload_stage1.sh` mit HMM-Parametern | direkt auf `staging` | 0405482e |

</div>
</div>

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase) und `general/plan`. Die neueren Fixes der offenen PRs und der
aktuelle master fehlen noch.

## 2. Offene Punkte

| Punkt | Stand |
|---|---|
| master und die neuen PR-Stände hineinmergen | offen |
| HMM-Migration in Blöcken (`review/hmm-migrate-blocks`) | Code da, zwei Testfehler offen. Test 26 mit Migration: Stock 2,3 s, wir 3,7 s; 16 MiB auf der CPU zurücklesen: 17 ms gegen 71 ms |
| S3 mit HMM als eigener PR | erst nach #2975 und S3 für AD10x. Grenze: Holt der Kernel während des Schlafs eine Seite zurück, deren Seitentabelle im Videospeicher liegt, enden die Programme |
| `0x90e70113` (`BBX_GET_LAST_FLUSH_TIME`): 0x55 statt 0x56 | erst REA |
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
- **Nicht umgesetzt:** 3DVISION; `dpyOutputColor` in `VALIDATE_MODE` wird ignoriert (SD-3536).

### Sonst

- #2975 RR4 bis RR6, #2978 LL2, #2994, #2020-10; 615-Prüfung von MemoryMapper, Display-Instmem und GPU-Nice (#3538).

</div>
</div>

## 4. Konflikte und Pflege

<div class="spalten">
<div class="spalte">

| Konflikt | Lösung |
|---|---|
| `src/nvidia/Makefile`, Exportliste | Liste der Zielseite plus die neuen Namen |
| H4f-3: Zielbaum | `UVM_MIGRATE` nimmt auch eine GPU mit zurückgezogenem Fault-Service (scheitert dann), ein Accessed-By-Mapping nicht |
| H4f-3: `UVM_MIGRATE` in `va_space.rs` | Prüfungen einzeln lassen, damit der Status stimmt; die Policy-Ioctls nehmen `pageable_span` |
| H4f-3: `nv_rs_uvm_hmm_migrate_api` | Accessed-By-Mappings erst nach der Fehlerbehandlung |
| H4f-3: Retire-Funktionen | CPU-Invalidation über `retire_unmap`/`retire_release`, Policy über `retire_mask` |

</div>
<div class="spalte">

- Review-Fixes kommen zuerst in den PR-Branch, dann per Merge ins Follow-up und in `staging`. Kein Cherry-Pick, kein
  Force-Push.
- Vor dem Vorspulen laufen auf `review/staging` Build-Gate, Unit-Tests und die QEMU-Gäste ohne und mit `--iommu`.
- Neue Arbeit entsteht auf einem eigenen Branch ab `staging`, damit sie später ein einzelner PR werden kann.
- Vor dem PR für H4f-3: prüfen, dass keine Änderung unter `reports/` dabei ist.

</div>
</div>
