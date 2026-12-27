---
title: "nvdriver: Branch staging"
subtitle: "Arbeitsstand, solange die PRs offen sind · Stand 27.12.2026"
---

Gehört zum Hauptplan `nvdriver-plan-stage2.md`, wird aber getrennt gepflegt.

`staging` (auf `origin`, Fork Lolzen/nvdriver) ist der aktuelle upstream-master plus alles, was fertig ist. Dort geht
die Arbeit weiter, bis die offenen PRs (Hauptplan, Abschnitt 2.2) gemergt sind. Der Branch ist selbst kein PR.

## 1. Inhalt

Basis: upstream/master 4b7278a5 (27.12.2026). `staging` steht auf 54f94b51 (debd941e plus Doku), alle drei Gates grün.
Auf der Karte gemessen sind 1a9a3a41 (alles) und bd9125cc (Tempo der HMM-Faults). Alle Branches unten liegen auf `origin`. Direkt auf `staging` liegt 0405482e:
`reload_stage1.sh` nimmt `uvm_r620_faults=3` und `uvm_hmm_migration` an (gehört später zum HMM-Follow-up).

| Reihenfolge | PR | Branch | Stand in `staging` | Inhalt |
|---|---|---|---|---|
| 1 | #2975 | `pr/uvm-r620-mode3-lock` | 18fb3844 | Mode 3 ohne `nv_rs_uvm_lock` |
| 1 | noch keiner (nach #2975) | `pr/uvm-hmm-deferred-fairness` | 6336cc6c | Follow-up zu #2975 und #3047, dazu der schnelle Fault-Takt |
| 2 | #3150 | `pr/uvm-fault-take-owed` | fca099b2 | Take durch Stock, nichts geschuldet |
| 3 | #3151 | `pr/rc-notifier-wait` | 985be474 | RC-Notifier wartet DMA-Unmap ab (SD-32) |
| 4 | #2978 (gemergt) | `pr/uvm-hmm-migrate-gpu` | 78f041fd | H4f-2 |
| 5 | noch keiner | `pr/uvm-hmm-policy` | bf28a2db | H4f-3a |
| 5 | noch keiner | `pr/uvm-hmm-residency` | c4c9f4dc | H4f-3b |
| 5 | noch keiner | `pr/uvm-hmm-preferred-unmap` | f5229f12 | H4f-3c-1 |
| 5 | noch keiner | `pr/uvm-hmm-accessed-map` | f81ed672 | H4f-3c-2 (enthält 3a bis 3c-1) |
| 6 | noch keiner | `review/uvm-service-lost` | c7db633e | #2978 LL2 (SD-92) und #2994 |
| 8 | #3594 (gemergt) | `pr/gsp-sleep-615`; in `staging` als `review/gsp-sleep-gmc` | 74cc91b5 | GSP-RM 615 sichert sich auf GA10x und AD10x (Selbsttest) |
| 9 | #3536 | `pr/nvkms-client-615` | 537e500a | Stage 2: 615- und 621-Clients, Display-Events für jedes Release |
| 10 | noch keiner (nach #3536) | `pr/desktop-stage2-profiles` | a75fd5eb | Stage 2 in Installer und Reload für jedes Treiberprofil |
| 11 | #3537 | `pr/drm-prime-after-removal` | 762af302 | #2020-10: PRIME-Export von Systemspeicher nach dem GPU-Removal |
| 12 | noch keiner | `pr/s3-ad10x-615`, ohne den HMM-Teil; in `staging` als `s3-ad10x` | 4e6c6cc2 | S3 für AD10x mit 615 (`sleep_save_vram` 1 und 2), nur belegter Speicher |

Nicht enthalten: `wip-tools` (nvsuite, nvdiag, Aliase; wird getrennt geholt), `general/plan` (Hauptplan und diese Datei) und
`pr/rc-busy-head-divergence` (durch #3151 überholt). Alle anderen `pr/*`-Branches sind schon in master.

## 2. Gelöste Konflikte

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

## 3. Pflege

- Neue Review-Fixes kommen zuerst in den PR-Branch, dann per Merge ins Follow-up und in `staging`. Nie Cherry-Pick,
  nie Force-Push auf `staging`.
- upstream/master wird regelmäßig hineingemergt („Merge master into staging“). Ist ein PR gemergt, bringt master ihn
  mit; in der Tabelle oben wird er dann gestrichen.
- Vor dem Vorspulen von `staging` laufen auf `review/staging`: das Build-Gate, die Kernel-Unit-Tests und die
  QEMU-Gäste (ohne und mit `--iommu`).
- Neue Arbeit entsteht auf einem eigenen Branch ab `staging` und wird hineingemergt. So lässt sie sich später als
  einzelner PR auf master setzen.

## 4. Arbeitsliste auf `staging`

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
Abschnitt 5 des Hauptplans.

**Danach Stage 2 (Hauptplan, Abschnitt 4):**

| # | Punkt | Stand |
|---|---|---|
| 6 | OGKM-Vergleich 580 gegen 615: `nvkms-api.h`, `nvkms-kapi.h`, `nv-modeset-interface.h`; was von #1966 (620-Clients) wiederverwendbar ist | erledigt (siehe unten) |
| 7 | 615-Clients in `nvidia_rs_modeset` bedienen (deckt Q4 ab) | fertig, in `staging` (`nvkms-client-615`) |
| 8 | `nvidia_rs_drm` in der 615-Form | erledigt: keine Anpassung nötig (siehe unten) |
| 9 | GPU-Removal bei nativem DRM | fertig, in `staging`: nur #2020-10 war übrig (`drm-prime-after-removal`) |
| 10 | Stage-2-Eintrag für Profile in `install_desktop_boot` und beim Reload | fertig, in `staging` (`desktop-stage2-profiles`), nur offline geprüft |

Damit ist an Stage 2 offline nichts mehr offen. Als Nächstes braucht es die Karte: Kartenlauf **E10** (Stage 2 mit dem
615-Profil). E16 (Sleep-Selbsttest) ist bestanden.

**Kartenläufe vom 27.12. (4090, 615.71.09, `staging` 1a9a3a41):** Field Report ist #3574 (gemergt).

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
