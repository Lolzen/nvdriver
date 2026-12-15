# `wip-stuff2`: Stand, Befunde und Plan bis zum Spielen

Gilt **nur für den Branch `wip-stuff2`** im Fork `Lolzen/nvdriver`. Er ersetzt `wip-stuff` (dort: alte Geschichte und
das vollständige Logbuch bis 2026-12-10, `git show origin/wip-stuff:WIP_STUFF_HANDOFF.md`). Diese Datei ist der
Einstieg für jeden Agenten, der hier weiterarbeitet. Sie geht nie in einen Upstream-PR.

| | |
|---|---|
| Zuletzt aktualisiert | 2026-12-15 (eine Session übernimmt ab jetzt alles, auch HMM; `wip-stuff2` `d1327560`: Fault-Batching wie Stock gemergt, Gate Run 49438425252 grün; PR-Evidenz-Report `reports/pr-evidence-2026-12-14-rtx4090.md` `a6e49904`) |
| Basis | `master` `ea6208e6` (Upstream, Stand 2026-12-14: u. a. #1355 BAR1-Rebind, #1217 FB-Flush, #1441 vGPU, #1526, eigene #1409/#1418) |
| Aufbau | nur `master`; die eigenen Änderungen werden als neue `pr/*-v2`-Branches von `master` neu geschnitten (Abschnitt 2) und danach hier integriert |
| Nächster Schritt | **Nutzer:** PR-Evidenz-Texte (im Chat, Link auf den Report) in den acht offenen PRs posten; später nvdiag 19/23 (Hotplug mit `gsp_route_trace=1`), Fall 10, Spur-A2-Benchmarks. **Nutzer:** `nvt26` plus `nvd18`/`nvd12`/`nvt24` auf `65710fec` (TSG-ID-Fix). **Agent:** HMM Schritt 3b Teil 2 nach dem `nvt26`-Lauf; Suspend mit Erhalt der Client-Objekte (615-4, nvdiag 21/22 2026-12-14: GPU übersteht S3, Objekte nicht); 615-2 Heap-Regionsende; nach dem Merge von #1589 die gestapelten Branches rebasen (Force-Push nur mit OK) |

## 0. Pflege dieser Datei (Pflicht)

- Nach jedem Arbeitsschritt im selben Commit: Kopfblock, Tabellen in Abschnitt 2 und 5 und das Logbuch (Abschnitt 9).
  Erledigtes abhaken, Falsches korrigieren statt danebenschreiben, Veraltetes löschen.
- **Evidenz getrennt halten** (AGENTS.md §1.3): **[HW]** auf der Karte des Nutzers gelaufen; **[OFF]** offline geprüft
  (Build, Gate, Unit-Tests); **[OGKM]** aus dem Quellcode der Open-GPU-Kernel-Module abgeleitet; **[ANN]** Annahme.
- **Evidenz-Pflicht (Regel des Nutzers, 2026-12-13):** Belege stehen in `WIP_EVIDENCE.md`, nicht nur hier.
  - Jeder Meilenstein-Beleg (Lauf auf der Karte, `nvdiag`-Fall, Trial, Gate auf `wip-stuff2`, Review-Gate, das einen
    PR-Stand freigibt) bekommt dort im selben Commit einen Eintrag mit Datum, Kategorie, Build (Commit, bei [HW] auch
    `srcversion`, sonst „nicht festgehalten“), Quelle (Tarball, Fall, Run-ID) und Ergebnis, und die Tabelle
    „Gültigkeit“ wird nachgeführt.
  - Ein ☑ in Abschnitt 4 oder 5 ohne Beleg in `WIP_EVIDENCE.md` gilt nicht. Fehlt der Beleg, steht dort „☐ Evidenz
    fehlt“, und der Kopfblock nennt den Lauf, der ihn liefert.
  - **Strukturelle Änderungen** (Neuaufbau oder Rebase dieses Branches wie `wip-stuff` → `wip-stuff2`, Neuschnitt der
    PR-Branches, Upstream-Merge, der einen belegten Pfad berührt, Wechsel des Treiber-Release, Umbau eines belegten
    Subsystems): im selben Commit in `WIP_EVIDENCE.md` den Bruch ins Log schreiben und jeden betroffenen Meilenstein
    auf „neu zu belegen“ setzen, mit Verweis auf den letzten Beleg. Erst ein neuer Lauf auf dem neuen Stand macht ihn
    wieder „belegt“. Der Umbau gilt erst als abgeschlossen, wenn die Gültigkeitstabelle vollständig ist.

## 1. Schnellstart und Arbeitsregeln

```bash
cd /home/user/nvdriver
git fetch -q origin
git fetch -q https://github.com/nvdriver/nvdriver master:refs/remotes/upstream/master   # kein Remote „upstream“
git rev-list --count origin/wip-stuff2..upstream/master   # >0: master ist weiter
```

Lesen: `AGENTS.md`, `CLAUDE.md`, diese Datei, `WIP_EVIDENCE.md`, dann `HANDOFF.md`, `docs/PARITY_AND_UNLOCKS.md`,
`docs/DRIVER_PROFILES.md`, `docs/GSP_EVENTS.md`. PR-Plan im Detail: `git show
origin/series-cleanup:reports/pr-plan-handover-2026-12-09.md`.

- **Sprache:** Antworten an den Nutzer auf Deutsch.
- **Diagnose-Skripte und Aliase (Regel des Nutzers, 2026-12-13):**
  - **Ort:** Branch `wip-tools` (nur `wip/`: `nvdiag.sh`, `aliases`, Hilfsskripte `*.py`). Jede Änderung dort
    committen und pushen, dann `wip-tools` nach `wip-stuff2` mergen und pushen. Der Nutzer macht nur `git pull` in
    `/home/gee/nvdriver` (auf `wip-stuff2`); `~/.bashrc` bindet `wip/aliases` ein. Nie Skripte als Datei in den Chat,
    nie in einen Upstream-PR. `nvhelp` zeigt die Übersicht (Fall `help` in `nvdiag.sh`, bei jeder Änderung nachführen).
  - **Kurze Aliase:** jeder Test ist ein einziger Alias, der alles selbst macht (Laden, Prüfen, Test, Archiv mit
    maskierten UUIDs unter `/home/gee/nvrs-diagNN[-stock].tar.gz`). Mehrschrittige Abläufe nie als Anleitung, sondern
    als neuer Alias bzw. Fall.
  - **Konsolen-Tests (TTY):** Alias `nvtNN` → `nvdiag.sh tty NN [hmm]`. Lädt Stage 1 selbst, prüft das Laden (Modul,
    `/dev/nvidia-uvm`, bei `hmm` `ga10x_replayable_faults=Y`, kein „lost RPCs“), läuft den Fall, schreibt das Archiv
    (bei Fehler mit vollem `dmesg`) und **startet danach immer neu**, ob der Test gelang oder nicht. Neustart normal
    mit 15 s Wartezeit; hängt ein Treiber-Task im D-Zustand, über `tools/emergency_reboot.sh --confirm` (sysrq).
    Mehrere Konsolen-Fälle nie mit `&&` verketten (jeder startet neu), sondern als Liste in einem Lauf:
    `nvdiag.sh tty "12 24" hmm` (Alias `nvtall`): einmal laden, Fälle nacheinander, je Fall ein Archiv plus
    `/home/gee/nvrs-ttyNN-MM.tar.gz` mit allen, ein Neustart.
  - **Neu laden aus der laufenden nvdriver-Sitzung:** Alias `nvrNN` → `nvdiag.sh reload NN [hmm]`, abgekoppelt. Wie
    `tty`, aber ohne `sv stop sddm` und **ohne Neustart** (X-Sitzung endet mit dem Reload, Login kommt wieder). Nur
    für Fälle ohne eigenes X: 12, 13, 24. Gewünscht vom Nutzer, wenn er auf nvdriver ist und X erhalten bleibt.
  - **X11-Tests (laufende Sitzung):** Alias `nvdNN`, kein Neustart. Je Test in Alias-Kommentar und `nvhelp` angeben:
    „nur nvdriver“ oder „nvdriver oder Stock“. Unter Stock (`nv_preflight any`) heißt das Archiv `…-stock` und dient
    als Vergleichsbasis; Trace-Schalter von `nvidia_rs` entfallen dort (`nv_trace`). Stand: 17, 18, 19, 22, 23,
    24 (`nvd24`; unter nvdriver nur mit Replayable Faults geladen) nvdriver oder Stock; 12, 13, 20 nur nvdriver.
  - **Hilfsskripte** (`uvm_mm_check.py`, `uuid_check.py`, `uuid_check_running.py`, `hmm_check.py`, `nvrs-perf.py`,
    `ffmpeg_check.sh`)
    liegen in `wip/` auf `wip-tools`; `nv_helper` nimmt sie von dort (Rückfall `/home/gee`). Neue Hilfsskripte ebenso.
- **Tests IMMER über den Build gate (Regel des Nutzers, 2026-12-12):** Geprüft wird ein Stand, indem er gepusht und
  der Build gate dafür angestoßen wird: `gh api -X POST repos/Lolzen/nvdriver/actions/workflows/build.yml/dispatches
  -f ref=<branch>` (`build.yml` läuft per Push nur auf `master`; die PR-Branches bleiben ohne Workflow-Änderung).
  Ergebnis: `gh api "repos/Lolzen/nvdriver/actions/workflows/build.yml/runs?event=workflow_dispatch&per_page=5"`,
  Fehler in den Job-Logs (`.../actions/jobs/<id>/logs`). Keine lokalen Testsuiten (`cargo test`, `validate_all.sh`,
  `tools/test_kernel_unit.sh` und die anderen `tools/test_*.sh`-Fixtures usw.; vom Nutzer am 2026-12-13 erneut
  eingeschärft: "wir haben github tests"). Auch zum reinen Kompilieren nach einem Fix: pushen und Gate starten. Lokal nur, was der Gate nicht liefert und zur Diagnose nötig ist, z. B. `make -C src/nvidia` und
  `objdump -dr kernel-open/nvidia/nv-rust.o_binary`, um den Aufrufer eines `memcpy` zu finden (der Gate meldet nur
  den Namen und lädt das Objekt nicht hoch), sowie `cargo fmt --all` und `python3 tools/driver_profile.py generate`
  zum Erzeugen. Eine Basis ohne `workflow_dispatch` (alte Upstream-PR-Basis, HTTP 422) erst auf `master` heben.
- **Review-Fixes an offenen PRs (Freigabe des Nutzers, 2026-12-12):** auf `review/<pr-branch>` pushen, dort den Build
  gate anstoßen, und sobald er grün ist, den PR-Branch per Fast-Forward darauf vorspulen (`git push origin
  <sha>:refs/heads/<pr-branch>`, kein Force-Push), ohne erneut zu fragen. Abgelehnte Befunde bekommen eine
  Antwort mit Beleg (Stock-OGKM), die der Nutzer postet. `review/*`-Branches löscht der Nutzer.
- **Gate-Ergebnis meldet der Nutzer (2026-12-12):** Nach dem Anstoßen nicht selbst auf das Ergebnis warten oder es
  abfragen, außer der Nutzer bittet darum. Er meldet „grün“ oder „rot“, dann geht es weiter (Vorspulen, Merge).
  Ausnahme: Den Gate auf `review/*`-Branches darf der Agent selbst prüfen und bei Grün den PR-Branch vorspulen.
- **`review/general` (2026-12-12):** eigener Branch auf `master` mit zusätzlicher Gate-Abdeckung: Kernel-Unit-Tests
  (`tools/test_kernel_unit.sh`, sonst nur in `validate_all.sh`) als Schritt in `build.yml` und Lifecycle-Tests des
  GMCAPI-Bootversuchs (`src/nvidia/kernel/ga10x_boot_tests.rs`). Jeder `review/<pr-branch>` bekommt nach den Fix-Commits
  einen Merge von `review/general` obendrauf, dann den Gate. Bei Grün wird der PR-Branch nur auf den letzten
  Fix-Commit vorgespult (nicht auf den Merge), damit weder die Workflow-Änderung noch die Tests im PR landen. Neue
  allgemeine Tests kommen auf `review/general`. Den master-Testfix `32b066d1` (close wiederholt `free_client`)
  nur picken, wenn die Basis #1181 (`d5e42949`) enthält, aber noch nicht #1526 (`f3d99249`, master-eigener Fix
  derselben Assertion, `before >= 1`, `after == before`). Ab master `ea6208e6` ist er überflüssig und kollidiert
  (Konflikt in `rmapi_node.rs`): nicht picken. Auf Basis `6a82d2f0` macht er
  `rmapi_close_invalidates_fast_nonstall_snapshot_before_gsp_route_teardown` rot (1 statt 2, danach PoisonError in
  drei Folgetests; Runs 49195362721/49195364702).
- **Hardware:** keine Aktion durch den Agenten (kein Neustart, kein GPU-Reset, kein mmiotrace). Alle Läufe macht der
  Nutzer.
- **Treiberlogik nie raten:** ohne REA MCP ist der Stock-OGKM-Quellcode (615: `kernel-open/`, `src/nvidia/`) der Beleg,
  und das wird offen gesagt.
- **Pushen:** nie Force-Push ohne ausdrückliches OK (dann nur `--force-with-lease`); nie auf Branches, die der Nutzer
  für „clean für CodeRabbit“ erklärt hat. **PRs:** keiner ohne Auftrag; der Agent kann auf `nvdriver/nvdriver` keine
  anlegen (GitHub-Zugriff nur auf den Fork). Kein Merge ohne CodeRabbit-Freigabe (AGENTS.md §3).
- **Commit-Trailer:** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` und `Claude-Session: <eigene
  Session-URL>`. Keine Modell-IDs; die E-Mail des Nutzers bleibt privat.
- **Captures und Trial-Tarballs enthalten die GPU-UUID:** nie in PRs anhängen, UUIDs maskieren.
- **Upstream squash-mergt** mit „(#N)“ im Titel: Enthaltensein über `git log upstream/master --grep "(#N)"` und je Hunk
  (`git apply -R --check` gegen `master`) prüfen, nicht über Vorfahren.

## 2. Aufbau

`wip-stuff2` = `master` plus die Branches aus 2.1, sobald sie geschnitten und geprüft sind (Merge-Commit je Branch).
Eigene Fixes gehören in den PR-Branch und werden dann hier gemergt; reine Integrations-Fixups stehen im Logbuch.
Wurde ein ähnlicher Upstream-PR gemergt, kommen unsere Zusätze als eigener Nachzügler-PR.

### 2.1 Neu geschnittene PR-Branches (von `master` `6a82d2f0`, Stand 2026-12-12)

Je ein Commit auf `master` (außer wo „gestapelt“ steht). Die alten Branches bleiben unangetastet (offene PRs: nicht darauf
pushen). Der Nutzer öffnet die PRs; Offline-Checks macht jetzt die GitHub-Action.

| Neuer Branch | Kopf | Inhalt | Alt (Upstream-PR) | An `master` angepasst |
|---|---|---|---|---|
| `pr/gmc-hwmon-v2` | `75c556a2` (Upstream **#1570**; CodeRabbit-Runde 2, Review-Gate Run 49333238769 auf `8584a5d8` läuft, PR-Branch auf Wunsch des Nutzers vorab vorgespult) | hwmon aus dem RUSD-Puffer im GMCAPI-Modus | `pr/gmc-hwmon` `748e9a00` (#1244) | Profile neu erzeugt |
| `pr/uvm-hmm-v2` | `6c1ed2da` | HMM-Architektur (`reports/hmm-rea/`), H0 Replayable Faults auf AD10x | `pr/uvm-hmm` `2871a630` | nutzt `r620_faults` (#1231) und `ga10x_gsp::VF_MMU_INVALIDATE` statt eigener Kopien |
| `pr/uvm-hmm-h1` | `9872e06f` (+ master) | HMM H1: `Environment` aus Profil, Kernel-Config und Stock-Parametern, auf `HmmSupport::NONE` begrenzt (inert) | neu, gestapelt auf `pr/uvm-hmm-v2` | — |
| `pr/uvm-hmm-h2` | `d3f36752` (+ master) | HMM H2: VA-Space hält sein mm (`mmgrab`/`mmget`/`fget`), Shutdown beim Schließen des mm-Files; `UVM_MM_INITIALIZE` → `NV_OK` wie Stock | neu, gestapelt auf `pr/uvm-hmm-h1` | — (Gate grün 2026-12-13; hier gemergt `07723036`) |
| `pr/gmc-vblank-v2` | `6606208c` (Merge upstream `4c0a971c` + `461349c7`, Review-Gate 49405312567 grün) | NV9010_VBLANK_CALLBACK CPU-seitig als RM-Objekt (Reservierung im Namespace, Teardown mit dem Parent, Drain je Registrierung), nicht kopierbar; ohne Provider `NOT_SUPPORTED` | `pr/gmc-vblank-trace` `5e7aebc6` (Upstream #1481) | `EventsTopBus` aus #1310 behalten, nur `disp_masked` ergänzt; CodeRabbit Runde 1–4 (hier gemergt; Runde 4 `2a45a987`: Handle-Kollision über gsp_bringup); danach `d1be14b7`: Free ohne Allokation, Vblank-Flanken je Registrierung; `fa826ce7`: Platz für interne Kinder vor dem Konstruktor, verbrauchte Flanken je Registrierung, Flanken-Eintrag bei der Registrierung; `3a2bee79`: interne Kinder ganz oder gar nicht |
| `pr/gmc-console-mem-size-v2` | **gemergt** als Upstream #1409 (`8e67f3d0`, Squash; Branch gelöscht, letzter Stand `352f3e3f`) | Konsolengröße an GSP-RM wie Stock | `pr/gmc-console-mem-size` `d9fb1c99` | Branch erledigt |
| `pr/fb-heap-gmc-stock-reserve-v2` | **gemergt** als Upstream #1418 (`80df571f`, Squash; Branch gelöscht, letzter Stand `28a8cca8`) | Reserve-Heap: 64-KiB-Big-Pages, Access-Map | `pr/fb-heap-gmc-stock-reserve` `a5d711a3` | Branch erledigt; Nachfolger `pr/fb-heap-cpu-rm-reserved-v2` |
| `pr/fb-heap-cpu-rm-reserved-v2` | **gemergt** als Upstream #1567 (`c84ac413`, 2026-12-14; letzter Branch-Stand `4249c6b3`) (vorher: von master `ea6208e6`: `48ecd482` = `728ce40d`, Fix `4249c6b3`; Review-Gate 49305546382) | CPU-RM-Reserve oben aus der letzten nutzbaren Region wie Stock | `pr/fb-heap-cpu-rm-reserved` `728ce40d` (gestapelt auf #1418, jetzt Konflikte) | Upstream #1567 |
| `pr/gmc-zero-fb-region-v2` | **gemergt** als Upstream #1568 (`c3f58667`, 2026-12-14; letzter Branch-Stand `875bbccd`) (vorher: von master `ea6208e6`; Konflikt nur Nachbarschaft zu #1409, beide Felder behalten; Review-Gate 49297839304) | `RESERVE_ZERO_FB_ADDR_AS_REGION` als HAL-Default (TU10x/TU11x/GA10x/AD10x) | `pr/gmc-zero-fb-region` `edba4c42` | Upstream #1568 |
| `pr/ga10x-gmcapi-boot-v2` | `64a6fc57` (auf master neu aufgesetzt, Force-Push mit OK; Fixes `81847695`, `64a6fc57`) | NV2082-Allokation, Core-Resume-Deadline, `userspace_init_fs` | `pr/ga10x-gmcapi-boot-review-fixes` `c7c0345a` (#863) | `ce_classes`/`ensure_device_info` aus `master` behalten |
| `pr/modeset-bridge-615-v2` | `03728262` (+ master `1f37320d`; Fixes `0aba6d48`, `68ff943e`, `2a8bd408`, `4ef7ac6d`, `03728262`) | Bridge zur Stock-`nvidia-modeset.ko` 615; Entfernen wartet wie Stock auf offene Opens/Closes (`nv_rs_modeset_retire_gpu`); 615 als Modeset-Ziel-ABI aus den Profilen | `pr/modeset-bridge-615` `88e8d626` (#1199) | `NV_RS_MODESET_RELEASE` neben `TARGET_STOCK_ABI` (#1360), Konsistenzprüfung; CodeRabbit-Fixes, von CodeRabbit bestätigt (hier gemergt) |
| `pr/desktop-boot-615-v2` | `58f0d613` (Upstream **#1571**, ohne `fix/stage1-extra-args`; CodeRabbit-Runde 2, Review-Gate gegen master `d801036d` Run 49325433299 grün) | Stage-1-Skripte je Release, runit/Void | `pr/desktop-boot-615` `a4818504` (#1200) | `SAVED_MODESET_ARGS` aus `master` + `\|\| return 1` |
| `pr/gsp-rpc-events-per-release-v2` | `0072fd34` (Upstream **#1589**, geöffnet 2026-12-14; master `d801036d` gemergt 2026-12-14 `a74fd80e`; Fixes für masters neue Tests: `29a996f6` `err_ctxdma` in `channel_alloc`-Aufrufen, `b18b5da6` Stub `nv_rs_ga10x_bug_check` in `tests/kernel-unit/ffi.c`; Review-Gate 49362689994 auf `e5d6bf1a` grün; PR-Text liegt beim Nutzer, öffenbar) | GSP-RPC-Events je Release | `pr/gsp-rpc-events-per-release` `42d3dfc3` (#964) | siehe unten |
| `pr/gsp-rpc-first-profile-review` | `9876f889` (Upstream #1597, gestapelt auf #1589; Vorgänger #1591 geschlossen; CodeRabbit-Fix `9876f889`: `report <erstes Profil>` gibt ID/Digest aus, Review-Gate 49392223879 auf `c3bba8c1` grün; nach dessen Merge auf master rebasen und „Ready for review“) | CodeRabbit-Punkt 6 aus dem RPC-PR: erstes Profil 615 gegen die eingebaute 580-RPC-ABI (`driver_profile.open_items`), 37 Punkte in `analysis/driver-profiles/615.71.09/reviewed.json` mit [S]-Belegen; portiert: `rc_target` verlangt den CHID-Manager (Runlist) auch vor der Instblk-Suche (615 kernel_gsp.c:734-744), Kerneltest | neu, gestapelt auf `pr/gsp-rpc-events-per-release-v2` `0072fd34` | — |
| `pr/gsp-rpc-events-review-fixups` | `661f313e` (Upstream #1596, Draft; Gates 49402230951/49403496198/49406551620 grün) | CodeRabbit-Fixes zu #1589-Code (Runde 1 + erste-Profil-Runde 1): `rc_target` nur bekannte Kanäle, `rpc_items`, GMC-Fatal (`send_gmc_until` ENODEV, GSP_SUSPEND übersprungen, kernel_gsp.c:364-377/488), Legacy-`send_async`, `gsp_rpc_profile.py` (Literale, Defines, Oktal, RATS), RC-Ring: Drains lesen nur bei Platz, Posts nur wenn alle Callbacks passen, SINGLE erst nach Übergabe, RPC-Wait verarbeitet RC inline (`rc_service`, wie `_kgspRpcRecvPoll`) | gestapelt auf #1589 `0072fd34` (auf #1589 selbst wird nichts mehr gepusht) | Konflikt mit #1591 in `rc_target` beim späteren Rebase erwartet (klein); Nested Layouts als Follow-up-Issue |
| `pr/disp-event-actions-v2` | `a160c3c6` (2026-12-14 linear neu geschnitten, Force-Push mit OK: ein Commit auf `pr/gsp-rpc-events-per-release-v2` `b18b5da6`; Review-Gate 49362771538 auf `644df4fb` grün; als Draft „stacked on #1589“ öffnen, nach dessen Merge auf master rebasen) | NvDispApi `0xc3700901` CPU-seitig | `pr/disp-event-actions` `1f775cdf` | gestapelt auf `pr/gsp-rpc-events-per-release-v2`, unverändert |
| `pr/uvm-map-confirmed-v2` | `5037667a` (master `d801036d` gemergt 2026-12-14; Review-Gate 49360779375 auf `9add0c3e` grün; öffenbar; nur Maxwell, für Ada nicht relevant) | nur noch: MMU-v1-PTE-Adressgrenze (`pte_addr_fits`), Maxwell | `pr/uvm-map-confirmed` `12ab5610` (#980) | Rest steckt anders in #811 (Window, bestätigte Clears, Retirement) |
| `pr/guideline-cleanliness-v2` | `259626f8` | Dubletten aus der Zeit vor §4 | `pre-guideline-cleanliness-cleanup` `2bfafb10` (#1006) | `ctrl_common` (#1029) re-exportiert `le::idx::{fill, zero}` |
| `pr/rm-share-trace-v2` | `3a6d1f6c` (+ master) | Zusätze zu #1206: Test CLIENT-Share, Trace `share`/`dup refused` | `wip-stuff` `382e5617`, `6ba9c370` | gestapelt auf #1206 (`upr/1206` `0298c251`); eigenes `shared_client` entfällt (#1206 hat `MAX_SHARED_TARGETS`) |

**Entfallen:** `pr/gmc-compute-mode-host-v2`, weil `master` #1308 ACQUIRE/RELEASE `0x20800145/6` CPU-seitig
(`compute_mode_res_client`), `0x2080_0128`, die Freigabe beim Client-Free, `sync_compute_mode_rules` und den Cache
für `0x131` schon hat.

**#964-v2 an `master` angepasst:** ContextDma als Event-Quelle wie #1218 (ohne Einschränkung auf GSP-GPUs);
jede Änderung der Action-Tabelle erhöht `NONSTALL_ACTION_GEN` (Fast-Path #1310); `push_gmc_record` mit
Sequenz-Argument aus #1224; der CPU-Sequencer-Refuse auf dem GMCAPI-Pfad bleibt; `POSTED_EVENT_RING` 4352 (2048
Kanäle); Profile neu erzeugt: 620/621 jetzt `open_items: 8` (5 RPC-Items, `_issueRpcLarge`,
`vgpuGspSetupBuffers`, `_gpushareddataGetPollDataUnion`), noch nicht in `reviewed.json` geprüft.

**Fremde offene PRs, die `wip-stuff` enthielt** (beim Integrieren hier wieder übernehmen, solange nicht in `master`):
#1205 (NVA06F `GET_CONTEXT_ID`/`SET_ERROR_NOTIFIER` host-seitig), #1206 (`NV_ESC_RM_SHARE` CLIENT/COMPOSE; nötig für
OpenGL ohne root [HW]), #1217 (FB-Flush-Timeout 100 ms). Alle drei sind in `wip-stuff2`. #1205 nur schlank
(`cb3bde23`): `set_error_notifier` nutzt #964s `rc_reaches` + `rc_write_notifier`, ohne eigenen Notifier-Schreiber
und ohne `alloc_seq`/`host_retired`. Der aktuelle Upstream-Stand `upr/1205` (7 Commits) kollidiert großflächig mit #964
(etwa 1.400 Konfliktzeilen). Neu bewerten, sobald einer von beiden auf `master` ist.

**Schon in `master`** (nichts mehr zu tun): #390, #1011, #1025 (über #1215), #1081, #1096, #1104, #1122, #1197
(+#1362), #1198, #1215, #1218, #1225, #1226, #1245, #1246, #1247, #1248, #1254.

**Weiter gültige Sammel-Branches:** `series-cleanup` (Plan-PRs 4–6), `future-wip` (8–10), `ada-desktop` (11–12).

## 3. Prüfstand

| Prüfung | Wer | Ergebnis |
|---|---|---|
| Build gate (`build.yml` per `workflow_dispatch`: fmt, clippy, Lib-Tests, Fixture-Gates, Kernelmodul-Build, Offline-Python-Tests) | Agent stößt an, Nutzer meldet | ☑ grün auf `1c5c51b6` (2026-12-13, Run 49168885749) |
| `cargo test`, `make modules`, `validate_all.sh` | Nutzer | ☐ |

Zuletzt auf `wip-stuff` [OFF]: größter Stack **1016 von 1024 Byte**; bei neuem Code im Auge behalten.

## 4. Was auf der Karte läuft [HW] (RTX 4090, 615.71.09; je Punkt Beleg und Gültigkeit in `WIP_EVIDENCE.md` §1)

- **Compute (615-1, `run-20261209-135225`):** GSP-RM 615 bootet; nvidia-smi, `cuda_basic`, Parity-Suite mit allen
  Digests = Stock 615; Leistung gleich oder besser (HBM D2D 918 GB/s, FP16 ~171 TFLOPS).
- **H0 (`run-20261209-155907`, `ga10x_replayable_faults=1`):** Fault-Puffer bei GSP-RM (0x54000 B, Status 0), Batch
  bedient (raw=128, mapped=1, replays=1), `uvm_managed_ok` = Stock.
- **Stage 1 Desktop** (`nvidia_rs` + Bridge + Stock-`nvidia-modeset`/`nvidia-drm` 615): X auf drei Monitoren mit
  Composition Pipeline, sddm, Openbox, 10 X-Neustarts sauber; OpenGL ohne root (braucht #1206); Vsync 144 Hz (braucht
  den NV9010-Fix); Vulkan (vkcube, MTG Arena über Proton ~30 min); glmark2 26009; hwmon über RUSD (`sensors`:
  Temperatur, Leistung, 500-W-Limit; temp max/crit und in0 `-ENODATA`).
- **CUDA im Desktop-Betrieb ☑ [HW]** (nvdiag 12, `881639a3`): nach `uvm_sysfs_compat=1` (`a4daa9e6`) `cuInit` 0,
  `cuda_basic` mit Roundtrip, 5× nacheinander und 3× parallel rc 0, Taint unverändert.
- **mpv-Vulkan ☑ [HW]** (nvdiag 11): `vkCreateDevice` gelingt, libplacebo mit async Transfer/Compute, Display-Sync
  143,85 Hz. Hing am selben fehlenden `/sys/module/nvidia_uvm` wie `cuInit`.
- **VDPAU und NVDEC ☑ [HW]** (nvdiag 14/15/17): `vdpauinfo` (NVIDIA VDPAU 615.71.09, alle Decoder), mpv
  `vdpau-copy` und `nvdec-copy` dekodieren auf der GPU; zero-copy fehlt nur dem Void-mpv-Build (Abschnitt 5).
- **Bekannte RM-Antworten ≠ 0 in der Desktop-Sitzung:** `UVM_MM_INITIALIZE` → `0x10006` (erwartet bis H2);
  `0x2080a0a4`/`0x12a` → `0x56`; `0x20800146` → `0x63` `STATE_IN_USE` (Stock-Semantik, mehrere Clients;
  `pr/gmc-compute-mode-host`); `0x90960101` → `0x80` einmal; `0x2080014b` → `0x57`, `0x20801357` → `0x56` (GeForce
  ohne InfoROM; Stock-Antwort unbestätigt); im Trial `0x20808546` und `0x3d0e` → `0x56` 14×.

## 5. Plan bis zum Spielen

Reihenfolge (Nutzer, 2026-12-09): **615.71.09** komplett (Compute, Display, Desktop, Spielen), dann installiert der
Nutzer **620.85.02** und macht es komplett, dann **621.73.03**. Kein Downgrade auf 580. **Leitlinie:** alles je Profil
(Daten im Profil, keine Versionsvergleiche), damit 620/621 vor allem Profildaten brauchen.

Status: ☐ offen · ◐ in Arbeit · ☑ erledigt · ⛔ blockiert. Owner: A = Agent, N = Nutzer.

### Phase 615

| Stufe | Inhalt | Owner | Status |
|---|---|---|---|
| 615-0 | Build, Tests, Gate | A + N | ☑ auf `wip-stuff`; für `wip-stuff2` neu |
| 615-1 | Compute-Trial 615 | N | ☑ [HW] |
| 615-2 | Compute-Lücken | A, dann N | ◐ Heap-Lücke: Reserve-Heap = Stock (`fb-heap…`), Konsolenregion (`console-mem-size`), CPU-RM-Reserve oben (#1567) und Zero-FB-Region (#1568) upstream gemergt; offen: Regionsende (Plan im Logbuch 2026-12-14); `cuInit` 999 im Desktop |
| 615-H | HMM (Pflicht für 6xx) | A, dann N | ◐ H0 ☑ [HW]; H1 ☑ offline; H2 ☑ [HW] (nvdiag 12, 2026-12-13); H3 ☑ [HW] (`nvt24`, 2026-12-14) + Host-Fixture [OFF]; H4 ◐ (`pr/uvm-hmm-h4` `1615fe44`, in `wip-stuff2` gemergt; `reports/hmm-rea` §12: H4a–H4e gebaut, Gate grün, Schalter `uvm_hmm_migration` Standard aus; Kartentest nvdiag 26 offen); H5 offen |
| 615-3 | Display 615: 3a Bridge, 3b GMCAPI-Display | A, dann N | ☑ [HW] |
| 615-4 | Desktop Spur A | A, dann N | ◐ [HW] A1 Bild auf allen Ausgängen ☑ (nvdiag 18, `02504067`); **Befund: DP-2 bleibt nach Monitor-aus/DPMS dunkel; nvdiag 19 (Teil): Abziehen kommt bei NVKMS nicht an** (Hotplug-Zustellung, Trace fehlt); Entladen ☑ (nvdiag 20, 2026-12-14); Suspend: GPU übersteht S3, Client-Objekte (nvidia-modeset, Xorg) nicht, fbdev-WARN (nvdiag 21/22, 2026-12-14); offen: Hotplug (nvdiag 19); A3 verschoben (Stage 2 nur 580, bis Stage 2 je Release) |
| 615-5 | Spielen Spur A2 | N | ◐ [HW] Vulkan/Proton, CUDA, mpv-Vulkan, VDPAU, NVDEC ☑ (2026-12-13; NVDEC zero-copy fehlt nur dem Void-mpv-Build); offen: Spur-A2-Benchmarks |

#### 615-2: offene Compute-Lücken

- **Heap-Lücke** (CUDA `total_mem` +0x5f0000 gegenüber Stock, aufgeschlüsselt mit `reference-fb-stats.json`):
  Big-Page-PTEs 0x180000 ☑ und User-Register-Access-Map 0x80000 ☑ (`pr/fb-heap-gmc-stock-reserve`, Reserve-Heap
  0x5e50000 = Stock); Konsolenregion 0x3c0000 ☑ (`pr/gmc-console-mem-size`, `RmSetConsolePreservationParams`
  osinit.c:1084 [OGKM]; beim Merge mit #1104 gilt Stock: nur das erste BAR-Kind, 615 nv.c:6620ff).
  **Stand 2026-12-14 ([HW] nvdiag 10 auf `b81865c4`): +0xF0000 statt der erwarteten +0x30000.** Die 0xC0000 liegen
  unten (Regionsanfang 0x64e0000 statt 0x65a0000); Ursache vermutlich das fehlende Zero-FB-Flag an GSP-RM
  (`pr/gmc-zero-fb-region`, Logbuch 2026-12-14), Beleg mit `nvd25`.
  **☐ CPU-RM-Reserved 0x30000** (`memmgrPreInitReservedMemory_GM107`: Display-Instmem 0x10000, BAR1/BAR2-Instanzblöcke,
  BAR2-PD/PT, 64-KiB-aligned): offen ist, wie die CPU-RM als GSP-Client `bar2.cpuVisibleLimit`/`cpuInvisibleLimit`
  setzt und welche HAL die PD-Größe liefert. Im nächsten Trial erwartet: Heap nur noch 0x30000 über Stock, `dmesg`
  „user register access map (bytes, refused)“ = 0x80000, 0.
- **FB_STATS_GET** (`0x2080132f`) fehlt (`0xffff`; Stock 0); nach `subdeviceCtrlCmdFbStatsGet_IMPL`
  (`mem_mgr_ctrl.c:833`) [OGKM], erst wenn eine Anwendung es braucht.
- **hwmon-Spiegel:** `mirror_hwmon = copied_back && !g.gmc()` in `gsp_route.rs`, weil die Parser 580-Layouts lesen
  (`0x2080a613` 580: 16916 B, 615: 79936 B). `pr/gmc-hwmon` deckt Temperatur und Leistung; ob NVML 615 mehr abfragt,
  ist offen.
- Nie im 615-Modus geprüft: Display-Instmem, GPU-Nice, MemoryMapper 0xfe. MEMACCT bleibt bewusst NONE.

#### 615-H: HMM

Quelle `reports/hmm-rea/README.md` (auf `pr/uvm-hmm`), [OGKM 615] `kernel-open/nvidia-uvm/`.

- **Stock-Bedingungen:** `uvm_hmm_is_enabled_system_wide()` = kein `uvm_disable_hmm`, kein CC,
  `UVM_CAN_USE_MMU_NOTIFIERS() && uvm_enable_va_space_mm`; Build `CONFIG_HMM_MIRROR && CONFIG_DEVICE_PRIVATE`
  (Void 7.3: beide y, `CONFIG_MMU_NOTIFIER=y`); je VA-Space zusätzlich `va_space_mm` aktiv, `pageable.access_enabled`.
- **Heute (seit H1):** `uvm_node.rs` baut das `Environment` je Anfrage aus Profil, Kernel-Config (`CONFIG_MMU_NOTIFIER`,
  `UVM_IS_CONFIG_HMM()`) und den Stock-Parametern `uvm_enable_va_space_mm`/`uvm_disable_hmm` (`Environment::stock`),
  begrenzt auf `HMM_SUPPORT` (`limited_to`). `HMM_SUPPORT` ist `HmmSupport::NONE`, daher weiter
  `UVM_PAGEABLE_MEM_ACCESS` 0 (Stock 1) und `UVM_MM_INITIALIZE` → `0x10006` (Stock `NV_OK`). H2 setzt
  `va_space_mm: true`, H3 `pageable_faults: true`. Details `reports/hmm-rea/README.md` §9.
- **Stock `va_space_mm`** [OGKM 615]: `uvm_va_space_mm_register` macht `mmgrab` unter dem mmap-Schreiblock bei
  `UVM_INITIALIZE`, Notifier nur mit pageable access. `UVM_MM_INITIALIZE`: `fget` des uvm-fd, `mmget_not_zero`,
  Zustand ALIVE, der MM-fd hält die Referenz auf die uvm-Datei. `uvm_release_mm`: Notifier ab → Shutdown (Kanäle
  stoppen/lösen, Replayable-Puffer leeren, Page-Dirs lösen, Zustand RELEASED, auf Retainer warten) → `mmdrop`,
  `mmput`, `fput`. `register_gpu_va_space` verlangt ALIVE, sonst `PAGE_TABLE_NOT_AVAIL`. Lock-Reihenfolge:
  rmapi → uvm; mmap_lock → uvm.
- **Schritte:** H0 Replayable Faults auf AD10x ☑ [HW] (Replay per VF-Register `PRIV_MMU_INVALIDATE` 0xB830B0,
  dokumentierte Abweichung vom Stock-Host-Push; offen: Teardown/Cancel auf der Karte, Duplikate der 128 Rohpakete);
  **H1** `Environment` aus Profil und Kernel ☑ offline (`pr/uvm-hmm-h1`, inert); **H2** `va_space_mm` ☑ offline
  (`pr/uvm-hmm-h2`: Referenzen in `uvm_node.c` statt eigenem `hmm_adapter.c`, kein Mock, Prüfung über den Gate;
  `reports/hmm-rea` §10); **H3** Fault-Service für pageable Adressen über `hmm_range_fault` (ab hier läuft `malloc()`-Speicher auf der
  GPU); **H4** Migration (Device-Private, `migrate_vma_*`); **H5** Tests bis zum Trial gegen Stock 615.
- **Bausteine in `master`:** #1231 (reine Fault-Buffer-/IRQ-Codecs, mit H0 abgleichen), #1234 (Kernel-CE-Kanal, für
  H2+ und Migration); #1230 (UVM-Push-Encoder AD10x) ist noch offen.
- Ausgangskriterium: `UVM_PAGEABLE_MEM_ACCESS` = 1, `UVM_MM_INITIALIZE` = `NV_OK`, CUDA mit Systemspeicher-Zeiger ohne
  GPU-Fault.
- H0-Trial wiederholen: `SKIP_PERF=1 bash tools/ada_single_gpu_trial.sh prepare`; Testboot mit
  `module_blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm,nouveau panic=30 sysrq_always_enabled=1`;
  `sudo GSP_RM=615 SKIP_PERF=1 EXTRA_INSMOD="ga10x_replayable_faults=1" bash tools/ada_single_gpu_trial.sh run`;
  normaler Boot, `report`.

#### 615-3: Display (☑ [HW]) – Fakten, die weiter gelten

- **3a Bridge** [OGKM]: `nv-modeset-interface.h` ist in 615/620/621 gleich; gegenüber 580 neu `NvBool reset_aware` in
  `open_gpu`/`close_gpu` (bei `reset_aware` kein `rm_set_external_kernel_client_count`, 615 nv.c:5476-5519) und
  `nv_gpu_info_t.is_soc_disp` (Offset 13, nur Tegra). `nvidia_get_rm_ops` verlangt exakt `NV_VERSION_STRING`.
  `nvidia-modeset.ko` 615 importiert von `nvidia.ko` nur `nvidia_get_rm_ops`, `nvidia-drm.ko` nichts. Öffnungen ohne
  `reset_aware` zählen ins IN_USE-Bit (Zähler in der GPU-Tabelle). Bridge bauen:
  `make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09`.
- **Laden der Stock-Module:** heute per `insmod` nach der Bridge (vorher `modprobe video` und die `depends:` des
  Stock-Moduls). Entscheidung Nutzer: später per `depmod`-Override `override nvidia * updates/nvdriver` (nur so löst
  kmod 31 zuverlässig auf; die Bridge muss dann `nvidia.ko` heißen) – erst wenn Stage 1 stabil ist.
- **3b** [OGKM]: Auf GSP-GPUs gehen Display-Allocs und NV0073-Controls an GSP-RM; ein 615-Umbau des lokalen Modells
  ist nicht nötig. Stock beantwortet 15 NV0073-Controls CPU-seitig: 0x730105, 0x730106, 0x730117, 0x730120, 0x73012d,
  0x730143, 0x730154, 0x730160, 0x730161, 0x730284, 0x731160, 0x731163, 0x73136b, 0x731371, 0x73138c (offen, was
  nvidia_rs darauf im GMC-Modus antwortet). Noch an GSP-RM statt CPU-seitig: `GET_HOTPLUG_UNPLUG_STATE`,
  `ALLOCATE_DISPLAY_BANDWIDTH`, `CALCULATE_DP_IMP` (Parität, kein Blocker).
- **Vblank:** Stock-NVKMS meldet Callbacks nur über `NV9010_VBLANK_CALLBACK` an (`nvRmAddVBlankCallback`,
  nvkms-rm.c:5300) und lässt `paramsSize` 0 (Stock-RM nimmt die Größe aus der Klasse, alloc_free.c:138); die CPU-RM
  ruft `pProc` aus ihrer Vblank-Behandlung. nvidia-drm 615 bekommt Vblank über RG_SEM der NvDispApi (`0xc3700901`).
- **Stage 2** (eigenes `nvidia_rs_modeset`) bleibt vorerst 580-only (`nvkms-api.h` ändert sich je Release);
  Richtung des Nutzers: später je Release eingebaut wie die Profile.

#### 615-4/615-5: Desktop und Spielen

- **Stage-1-Skripte** (`pr/desktop-boot-615`): Release-Regel einmal in `tools/desktop_release.sh` (580.x → Form 580,
  615.71.09 → Form 615, sonst Abbruch); 615: `gsp_abi=580 ga10x_gsp_rm=<rel> driver_version=<rel>`; Stage 2 nur 580;
  Signieren Pflicht, `NV_RS_ALLOW_UNSIGNED=1` nur ohne `sig_enforce`/Lockdown/Secure Boot; private Kopien unter
  `/run`; runit-Core-Service `/etc/runit/core-services/99-nvidia-rs-boot.sh`; Sperre `/run/nvidia-rs-desktop.lock`.
- **Void des Nutzers:** runit, sddm per `sv`, Root und `/boot` auf f2fs, Secure Boot aus, `CONFIG_MODULE_SIG=y` ohne
  Zwang, GRUB mit `update-grub`, `GRUB_DEFAULT="0"`, dracut, Stock 615.71.09 als xbps-DKMS (`nvidia-next-dkms`);
  `NV_RS_PCI_TARGET=0000:0d:00.0`; `nvdiag.sh` Fall 1 braucht `NV_RS_ALLOW_UNSIGNED=1` (kein MOK).
- **VDPAU ☑ [HW]** (nvdiag 14, 2026-12-13): `vdpauinfo` findet den NVIDIA-VDPAU-Treiber 615.71.09 mit allen Decodern,
  mpv `--hwdec=vdpau-copy` dekodiert auf der GPU. Der frühere Software-Rückfall war der Testaufbau: mpv nutzt EGL
  (`x11egl`) und lädt `libvdpau_nvidia` dann nicht; GLX (`--gpu-context=x11`) kennt dieses mpv nicht mehr.
- **NVDEC-Dekodierung ☑ [HW]** (nvdiag 15): `mpv --hwdec=nvdec-copy` dekodiert auf der GPU.
- **NVDEC zero-copy: kein Treiberfehler** [HW, nvdiag 17 auf dem laufenden Desktop]: CUDA- und Vulkan-UUID stimmen
  überein (`uuid_check.py`: MATCH). Das mpv 0.42.0 von Void ist ohne CUDA-Interop gebaut: in „List of enabled features“
  fehlen `cuda-hwaccel`/`cuda-interop`, und zwischen „Loading hwdec drivers for format: 'cuda'“ und „Could not create
  device“ lädt mpv keinen einzigen Interop-Treiber. Mit diesem Build geht nur `nvdec-copy` (☑). Im Kernel-Log des Laufs
  kein Oops, nur `0x12a` → `0x56` wie bekannt.
- **mpv-Vulkan ☑ [HW]** nach dem UVM-Fix (nvdiag 11, zweiter Lauf). Vorher [HW, nvdiag 11 am 2026-12-13]: libplacebo (v7.387) findet die RTX 4090 (Vulkan 1.4.351, Treiber
  `VK_DRIVER_ID_NVIDIA_PROPRIETARY`), `vkCreateDevice` mit seiner langen Extension-Liste scheitert mit
  `VK_ERROR_INITIALIZATION_FAILED` (`context.c:1385`), mpv fällt zurück. `vkcube` (wenige Extensions) und Proton
  laufen. Welche Extension oder welcher Kernel-Aufruf scheitert, ist offen; kein RM-Fehler im Trace.
- **Desktop-Trial Spur A** aus `ada-desktop` Plan-PR 11 (`2e0fc926`, `87983fd3`, `a72fc8e5`, `6bcda4f4`, `66c79e22`,
  `f726f91a`) auf die installierte 615-Userspace umstellen; **Spur A2** mit `ada_gaming_bench.py` und
  `gpu_fault_probe.py` (Plan-PR 12, `b3a6072a`, `a5c61f6b`).

### Phase 620 (danach) und 621

| Stufe | Inhalt | Owner | Status |
|---|---|---|---|
| 620-1 | Release-Tabelle, `GSP_RM=auto`, Desktop-Boot über die Tabelle (Plan-PR 8–10: fw `44d244a9`, `db6fe461`, `0dd6e016`, `b3f136aa`, `3bb74724`; Export `nv_rs_profile_driver_version_fit` in die `-u`-Liste) | A | ☐ |
| 620-2 | restliche 620-Profilarbeit: `master` hat mit #1225/#1226 die offenen Punkte abgebaut; neu zählen, sobald #964 (RPC-Profil) wieder drin ist | A | ☐ |
| 620-3 | Compute-Trial 620 | N | ☐ |
| 620-4 | Display: gleiche Bridge-Schnittstelle, nur Versionsstring und Profildaten | A, dann N | ☐ |
| 620-5 | Desktop und Spielen | N | ☐ |

621 wie 620 mit dem Profil 621.73.03.

## 6. Noch nachzureichen

- **PR-Serie** (`series-cleanup`, nicht in `master`): Plan-PR 4 GA10x-Boot-RPCs wie Stock (`1d893604`, `8434054f`,
  `10a0e5a5`, `10ba7c06`); 5 GSP-Transport-Header auf #750/#791 neu (`ff301eb2`); 6 GPU_EXEC_REG_OPS (`ca074b63`,
  `5fe3da9e`, `521e3e87`, `7cc7ef32`). Plan-PR 7 ist durch #1225/#1226 überholt (Rest prüfen).
- **Code-Lücken:** ECC-DBE-Page-Offlining, globale HIGH-Compute-Policy (GPUDB); Ledger MISSING
  `SEMAPHORE_SCHEDULE_CALLBACK`, `TIMED_SEMAPHORE_RELEASE` (615-4/5), `GPUACCT_PERFMON_UTIL_SAMPLES`; PARTIAL RC-Journal,
  NOCAT, Recovery-Refresh. Ältere Dubletten: Closure `le32` in `gsp_gmc.rs`, `put`/`get`/`quad`/`copy_block`/`clear` in
  `rmapi/gpu.rs` (durch `le::idx` ersetzen; mit `pr/pre-guideline-dedupe-v2` abgleichen).
- **Hardware (Nutzer), noch offen:**
  A1 formal, Hotplug, Entladen, Suspend (nvdiag 18–22: 18 A1 auf dem Desktop, 19 Hotplug interaktiv, 20 Entladen
  und Neuladen über `reload_stage1.sh`, 21 Suspend ohne Desktop, 22 Suspend mit Desktop; erwartet [A]: 22 scheitert,
  weil GSP-RM beim Suspend entladen und beim Resume kalt gebootet wird und die Client-Objekte nicht wiederhergestellt
  werden); A3 verschoben; Regops (#32, nach Plan-PR 6); 620/621 auf der Karte (#19). Vorher `HANDOFF.md` und voller
  Gate; der Trial startet per sysrq neu, außer mit `NO_REBOOT=1`.

## 7. Upstream beobachten (offen, nicht in `master`)

| PR | Bedeutung |
|---|---|
| #1205, #1206, #1217 | siehe 2.1; #1206 ist für OpenGL ohne root nötig |
| #1227 | GSP-RM-Kanäle vor dem Abbau der Client-DMA freigeben; Alternative zu #1025, kollidiert mit #964. Wieder ansehen bei IOMMU-/MMU-Faults beim Programmende |
| #1230 | UVM-Push-Encoder AD10x (Baustein Kernel-Kanal, HMM H2+); §4: `method_inc`/`DMA_SEC_OP_*` gibt es in `uvm/pushbuffer.rs` |
| #1232 | UVM `managed` mit LRU-Eviction; für H1+ |
| #1131 | Split-RM-Init über `StartupPlan` (Init-Reihenfolge der 4090) |
| #1202 | Fuzz-Abdeckung 621-Control-Tabelle |
| #1233, #1240, #1241 | Stage 2; für Stage 1 nicht relevant |

## 8. Fakten für die Arbeit am Code

- Neue `#[no_mangle] nv_rs_*`-Exports in die `-u`-Liste in `src/nvidia/Makefile`.
- Kernel-Code: Stack ≤ 1024 B, kein Floating Point, kein `memcpy`/`memset`/`memmove`/`memcmp` (String-`==`/`match`
  erzeugt `memcmp` über die GOT, `copy_within` `memmove`; stattdessen `le::idx::{copy, zero, fill, eq, copy_within}`
  bzw. `gsp_event::name_eq`). Große `Copy`-Structs per Wert erzeugen `memcpy` (Beispiel #1206: `Resource` mit zwei
  16er-Listen).
- Profile `src/nvidia/src/profile/v*.rs` und der Block `// BEGIN profiles` … `// END profiles` sind generiert; neue
  Fakten in `tools/gmc_facts.py`, Review-Entscheidungen in `analysis/driver-profiles/<rel>/reviewed.json`.
  Release-Unterscheidung nur über Profildaten oder Tabellenzeilen.
- Stock-Status: INVALID_ARGUMENT 0x1f, INSUFFICIENT_PERMISSIONS 0x1b, INVALID_PARAM_STRUCT 0x3a, INVALID_STATE 0x40,
  NOT_SUPPORTED 0x56, STATE_IN_USE 0x63.
- Maschine des Nutzers: RTX 4090 (AD102, `0000:0d:00.0`), einzige GPU und Anzeige; Void Linux, Kernel 7.3.1, IBT an,
  `CONFIG_MODVERSIONS` aus, X11; installiert 615.71.09. Kernel 7.x: Firmware-Prüfung über `userspace_init_fs`, nicht
  `init_task.fs` (Fix im #863-Branch).

## 8a. Nebenprojekt: Bring-up-Testsuite (Idee des Nutzers, 2026-12-14)

Ziel: aus `wip/nvdiag.sh` und den Hilfsskripten eine Testsuite machen, die die Prüfungen nach und nach selbst
durchgeht, **möglichst ohne Neustarts**, und am Ende ein maskiertes Sammelarchiv mit einer Übersicht liefert. Gedacht
auch für andere Leute beim Bring-up auf ihrer Karte (nicht nur RTX 4090/Void). Noch nicht begonnen; bis dahin gilt
weiter `nvdiag.sh` mit den Aliasen (§1).

- **Reihenfolge nach Kosten:** (1) im laufenden Desktop ohne Neuladen (heute 13, 17, 18, 19, 23, 24 und 12 unter
  nvdriver; 17, 18, 19, 22, 23, 24 auch unter Stock als Vergleich); (2) Neuladen aus dem Desktop ohne Neustart
  (`reload`, heute 12, 13, 24); (3) Konsole mit **einem** Neustart am Ende für alle Konsolen-Fälle zusammen (heute
  `tty "<Liste>"`, z. B. 10, 11, 14, 15, 21); Suspend und Entladen (20, 21, 22) zuletzt.
- **Fortsetzen nach Neustart/Reload:** Zustandsdatei (welche Stufe, welche Fälle erledigt, Build/srcversion), damit
  ein Aufruf nach dem Neustart dort weitermacht; jeder Fall prüft vorher, dass das geladene Modul der erwartete Build
  ist (`nv_env`-Warnung heute).
- **Werkzeuge erkennen, Ersatz wählen:** je Prüfung die verfügbaren Programme feststellen und SKIP statt FAIL, wenn
  eines fehlt; Ersatzwege wie heute in Fall 17 (ffmpeg, sonst mpv; `nvd17 mpv` zusätzlich). Ebenso `vdpauinfo`,
  `vulkaninfo`, `glxinfo`, `glmark2`, Python-ctypes für CUDA.
- **Ergebnisformat:** jede Prüfung `OK/FAIL/SKIP/INFO` mit Messwert und Sollwert, Ergebnis je Fall `RESULT`; eine
  Gesamtübersicht (Fall, Treiber, Build, Ergebnis). Stock-Lauf derselben Suite als Vergleichsbasis.
- **Prüfungen messen, nicht nur laufen lassen:** bitgleich wo möglich (NVDEC gegen Software, CUDA-Rundlauf),
  sonst mit Schwelle (PSNR nach Bildindex, Vsync-FPS). Messmethode vorher mit einem bekannten Fall prüfen (Lehre aus
  der ersten PSNR-Messung, s. Logbuch 2026-12-14).
- **Sicherheit:** UUID-Maskierung vor jeder Ausgabe und im Archiv (beide Formen, mit und ohne Bindestriche);
  Gesundheitsprüfung (Taint, D-Prozesse) vor und nach jedem Fall, Abbruch statt Weitermachen bei einem D-Prozess;
  Neustart nur über den bestehenden Weg (`nv_reboot`, bei hängendem Treiber sysrq).
- **Entschieden (Nutzer, 2026-12-14; vorerst nur Notizen, nichts bauen):**
  - **Ort:** upstream unter `tools/`.
  - **Keine Konfigurationsdatei:** nichts Maschinenspezifisches fest einbauen (heute `/home/gee`, PCI-Adresse,
    sddm/runit), sondern selbst ermitteln: Benutzer und Sitzung (`DISPLAY`/`XAUTHORITY` aus der laufenden Sitzung),
    GPU über sysfs/`lspci`, Pfade relativ zum Repo. Möglichst allgemeine Werkzeuge ohne feste Anbindung; wo etwas
    unbedingt eine Abhängigkeit braucht, mehrere Fälle abdecken (z. B. Init-System: systemd, runit, OpenRC, sysvinit;
    Display-Manager: sddm, gdm, lightdm, keiner).
  - **Ausgabe:** Englisch.

## 9. Logbuch (neueste oben)

### 2026-12-15
- **`nvt26`-Fix [OFF, Kartentest offen]:** `pr/uvm-hmm-h4` `abf37edf`, hier gemergt (`65710fec`). Stock-CPU-RM wählt
  als GSP-Client jede TSG-ID selbst, je Runlist (eigene Chram ab GA10x, `kernel_fifo.c:122-159`, ab
  `KFIFO_NUM_GSP_RESERVED_TSGS`): Client-TSGs über `internalFlags` `TSG_ID|TSG_ID_VALID`
  (`kernel_channel_group_api.c:125-126`, `:437-455`, GSP-RM fest `:273-286`), die interne TSG eines Device-Kanals über
  `INTERNAL_TSG_ID|VALID` (`kernel_channel.c:2781-2798`), keine frei: `NO_FREE_FIFOS` 0x4f. nvidia_rs reichte
  Client-TSGs ohne ID durch (GSP-RM wählte ab 1) und setzte für eigene Kanäle IDs aus einer globalen Bitmap ab 1:
  Kollision, `STATE_IN_USE`. Jetzt Bitmap je Runlist, alle drei Wege nehmen daraus (nur GMCAPI 615/620/621; 580
  unverändert). Abweichung: Engine ohne gemeldete Runlist lässt die Wahl weiter GSP-RM (Stock scheitert dort); der
  Golden-Kanal wählt weiter GSP-RM (lebt nur innerhalb `golden()`). Dazu merkt `hmm_copy` einen Bau-Fehlschlag
  (`KernelCeChannel::build_error`) bis zum Abbau der GPU statt bei jedem Fault neu zu bauen. Kartentest: `nvt26`,
  Gegenprobe Desktop/CUDA (`nvd18`, `nvd12`, `nvt24`), weil sich die TSG-Vergabe aller Clients ändert.
- **[HW] `nvt27` auf `ed320e22` ausgewertet:** 0,27 s zwischen den Kernel-Log-Marken statt 36 s, Batches mit 256
  Rohpaketen, PASS wie Stock (`WIP_EVIDENCE.md`). Das Batching reicht; Block-Bedienung mit Prefetch zurückgestellt.
- **`nvt26`-Fehler eingegrenzt [OFF]:** Schritt d ist `Step::Channel` (`kchan.rs:502ff`): GSP-RM lehnt die Kanal-
  Allokation des `hmm-ce`-Kanals (`0xcaf00023`, CE2, Runlist 1) mit `0x63` `STATE_IN_USE` ab, die Clients davor
  (`c1e0f003`, Device, Subdevice, VA-Space, Server-PDEs) gehen durch. Einzige `STATE_IN_USE`-Quelle im 615-FIFO-Code
  [OGKM]: `kfifoChidMgrAllocChannelGroupHwID_IMPL` mit festem TSG (`kernel_fifo.c:1443-1447`), also ist die von
  nvidia_rs vorgegebene interne TSG-ID im CHID-Manager dieser Runlist schon belegt [ANN, nächster Schritt: prüfen,
  welche IDs `free_tsg_id`/`kernel_chid` je Runlist liefern und wer sie hält]. Dazu baut der Fault-Pfad den Kanal bei
  jedem Fault neu (47550 Versuche): ein Fehlschlag muss gemerkt werden.
- **Übernahme:** Die HMM-Session ist beendet; ab jetzt führt eine Session alles (PRs, Evidenz, HMM). Stand der HMM-Arbeit
  wie in den Einträgen darunter und `reports/hmm-rea` §13–§15. Offene HMM-Punkte: Auswertung `nvt27` auf `ed320e22`
  (Archiv `nvrs-diag27-nomig.tar.gz` fehlt noch), `nvt26`-Fehler (`hmm-ce`-Kanal, Schritt d, Status 0x63, nur mit
  `uvm_hmm_migration=1`), Schritt 3b Teil 2, 2b-3, REA-Punkt `OS_ERROR_LOG` (§13.4).
- **PR-Evidenz [HW]:** englischer Report `reports/pr-evidence-2026-12-14-rtx4090.md` (`a6e49904`, UUIDs maskiert) aus
  den Läufen auf `83b9dfe2`; die PR-Texte (je PR ein Link auf den passenden Abschnitt) stehen im Chat, der Nutzer postet
  sie. Suspend (nvdiag 21/22) ausgewertet: kein Hänger (Lauf 21 endete durch den Einschaltknopf), GPU übersteht S3,
  Client-Objekte nicht (`WIP_EVIDENCE.md` 2026-12-14).
- **Fault-Batching wie Stock gemergt** (`pr/uvm-hmm-h4` `48ea87fc`; Gate `9c3443b5` rot: der größere Ring machte die
  GV100-Kopien zu `memcpy`-Aufrufen, `a186c5ed` reichte nicht (lokaler Build: `memcpy` noch da); Ursache waren die Kopien
  selbst, behoben in `b1b7e358` (GV100-Ring wird über `IrqCheckedIo` an Ort und Stelle bedient, lokaler
  `check_kernel_module.py --object-only` grün); Gate auf `6fbad991` vollständig grün (Run 49438425252), das auf `44d0c1ef` rot): GA10x-Ring holt bis zu 256 Einträge pro Batch, leert den Puffer vor dem
  Replay (`BATCH_FLUSH`, über `r620_faults::Ring::flush`), der Fault-Worker bedient bis zu 20 Batches am Stück, volle
  Deferred-Queue bricht nicht mehr ab, die zwei Batch-Logzeilen sind gedrosselt (nvdiag 26 zählt sie: nur noch
  Untergrenze). V100-Ring unverändert. `reports/hmm-rea` §15. **Nächster Kartentest:** `nvt27` (TTY), erwartet PASS und
  deutlich kürzer als 36 s.
- **`nvt27` auf `7d457379` gleich Stock** (`WIP_EVIDENCE.md` 2026-12-15): HMM Schritt 3a + 3b Teil 1 auf der Karte
  belegt. Offen: Teil 2 (sofortiges Verschieben mit `uvm_hmm_migration=1`, Test `nvt27m`) und die Fault-Rate (36 s
  gegen 3 s bei Stock, sehr viele kleine Fault-Durchgänge; Stock bedient pro 2-MiB-Block mit Prefetch).
- **HMM Schritt 3a + 3b Teil 1 gemergt** (`pr/uvm-hmm-h4` `ba2b0b8f`; Gate 3a Run 49432088076 grün, Gate 3b
  Run 49433513621 grün, inkl. `validate_all --offline`): `UVM_MIGRATE` auf einem HMM-Bereich prüft
  dessen VMAs unter `mmap_lock` vor den Treiber-Locks (wie Stock, `uvm_migrate.c:879`) und antwortet 0 bzw.
  `NV_ERR_INVALID_ADDRESS`; die Seiten bleiben, wo sie sind (Stock-Standard `uvm_disable_sam_migration=1`). Host-Test
  `test_hmm_migrate_span`. **Nächster Kartentest:** `nvt27` (TTY) -> `nvrs-diag27-nomig.tar.gz`, erwartet wie Stock:
  drei Prefetches mit Status 0, PASS, keine Xid. Teil 2 (sofortiges Verschieben mit `uvm_hmm_migration=1`) danach.
- **HMM Schritt 3a gebaut** (`pr/uvm-hmm-h4` `b2064f79`, Gate auf `review/uvm-hmm-h4` `30672696` gestartet):
  `UVM_MIGRATE` reicht einen von keinem VA-Bereich überdeckten Bereich an `Backend::hmm_migrate` weiter, wenn der
  VA-Space pageable Zugriff hat; Kernel unverändert bis 3b (Standard `INVALID_ADDRESS`). Host-Test
  `migrate_takes_an_uncovered_span_to_hmm`.
- **`nvd27` unter Stock ausgewertet** (`WIP_EVIDENCE.md` 2026-12-15): Stock antwortet auf Prefetch zur GPU mit 0 und
  migriert nicht, weil `uvm_disable_sam_migration` standardmäßig `true` ist. Für 3b heißt das: mit
  `uvm_hmm_migration=0` (unser Standard, entspricht Stock) wird ein GPU-Ziel wie bei Stock zur CPU umgelenkt;
  nur mit `uvm_hmm_migration=1` wird wirklich migriert. `UVM_INIT_FLAGS_DISABLE_PAGEABLE_MIGRATIONS` (0x1) schaltet
  es pro VA-Space ebenfalls ab.

### 2026-12-14
- **HMM Schritt 3 geplant** (`reports/hmm-rea` §14, `pr/uvm-hmm-h4` `b338d97e`): `UVM_MIGRATE` antwortet heute für
  Nicht-Managed-Bereiche `NV_ERR_INVALID_ADDRESS`; Stock geht für HMM über `uvm_hmm_migrate_ranges`. Neuer Fall
  **nvdiag 27** (`wip-tools` `8a0230d9`, hier gemergt): `cuMemPrefetchAsync` auf `malloc()`-Speicher hin und zurück.
  Zuerst `nvd27` unter Stock (migriert Stock bei explizitem Prefetch?), dann 3a/3b.
- **HMM 2b abgeschlossen bis auf einen REA-Punkt:** Schattenpuffer angemeldet und geleert (für CE/PBDMA-Faults, die
  GSP-RM übergibt); der read-only-Fault bleibt GSP-RMs eigener (`MMU_FAULT_QUEUED` mit GET = PUT = 0, dann RC).
  Warum GSP-RM unter nvidia_rs kein `OS_ERROR_LOG` schickt (Stock: eine Xid-31-Zeile), braucht REA der geschlossenen
  GSP-RM-Firmware (`reports/hmm-rea` §13.4, `8b8f35f6`). Funktional gleich Stock (ein RC, CUDA 700). Weiter mit
  HMM Schritt 3 (`UVM_MIGRATE` auf HMM-Bereichen); 2b-3 später.
- **HMM 2b, Diagnose gemergt** (`6b7c5fb1`, Gate grün Run 49428432622): `nvt24` auf `d6ef6701` meldete den
  Schattenpuffer an, reichte aber keinen Fault zurück und zeigte keine Xid. `MMU_FAULT_QUEUED` hinterlässt jetzt
  `gmc: MMU_FAULT_QUEUED (shadow GET, PUT, reported so far)`. Nächster Lauf `nvt24`: keine Zeile = GSP-RM meldet nichts;
  PUT == GET = meldet, reiht aber nichts ein; PUT > GET ohne Meldung = Fehler beim Auslesen bei uns.
- **HMM 2b, Allokator-Fix gemergt** (`833ab7d1`, Gate grün Run 49425170618): `nvt24` auf `da96f1cd` scheiterte an der
  1-MiB-Grenze von `nv_rs_uvm_alloc_fault_buffer` (Schattenpuffer AD102 0x221000 Bytes, `-EINVAL`). Grenze jetzt 3000
  Seiten. Nächster Kartentest: `nvt24` erneut (erwartet `shadow buffer registered`, `non-replayable fault reported`,
  eine Xid 31).
- **HMM Schritt 2b-1/2b-2 gemergt** (`pr/uvm-hmm-h4` `89eb0123`, Gate grün Run 49422345480 auf `fc837b0f`): mit
  `ga10x_replayable_faults=1` meldet nvdriver den Schattenpuffer für nicht wiederholbare Faults bei GSP-RM an
  (`REGISTER_CLIENT_SHADOW_FAULT_BUFFER`), der Fault-Worker leert ihn und meldet jeden Fault mit
  `REPORT_NON_REPLAYABLE_FAULT` zurück (Stock-Kill-Pfad); `MMU_FAULT_QUEUED` nicht mehr als unbehandelt geloggt. Plan
  `reports/hmm-rea` §13. Kartentest `nvt24`: erwartet `shadow buffer registered`, beim read-only-Test
  `non-replayable fault reported`, genau eine Xid 31, `hmm_check` PASS (700). 2b-3 (Fault im HMM-/Managed-Bereich erst
  bedienen) offen.
- **HMM, Stand nach `nvd26` (Stock, zweiter Lauf) und nvdiag 24 (nvdriver `83b9dfe2`, Auswertung im Log der anderen
  Sitzung):** Stock migriert GPU-zuerst-Seiten auf diesem System **nicht** (1 CPU-Fault beim Rücklesen). nvdriver
  nach dem Xid-Fix: `hmm_check` PASS, read-only 700, **0 Xid-Zeilen**; GSP-RM schickt genau ein `RC_TRIGGERED`
  (Typ 0x1f, chid 8) wie Stock, aber kein `OS_ERROR_LOG`, aus dem Stock seine eine Xid-31-Zeile druckt
  (`_kgspRpcOsErrorLog`; `_kgspRpcRCTriggered` druckt keine). Offen: warum GSP-RM unter nvdriver kein `OS_ERROR_LOG`
  schickt, und warum Stock nicht migriert.
- **PR-Evidenz-Build `wip-stuff2` `89dc1ddc`:** alle offenen PR-Köpfe gemergt (#1408 `4e543dee`, #1570 `d4265d9f`, #1571 `232ac044`, #1482 `dd25e196`, #1481 `6606208c`, #1589 `0072fd34`, #1596 `661f313e`, #1597 `9876f889`). Konflikte: `-u`-Liste (Vereinigung, `ga10x_hwmon_session`), `uvm_node.rs`-Importe (master-Stand plus HMM), `deliver_gsp_posts` (Fixups-Struktur plus Hotplug-Traces und `single_shot_done`), `rc_write_notifier`/`rc_target` (RcSink plus Feldzugriffe statt Kopie aus `00f596b6`), beide `rc_target`-Tests behalten. Gate 49411323386 angestoßen, nicht verfolgt (Nutzer). Testplan für die PR-Belege: `nvd18`, `nvd13`, `nvd17`, `nvd12`, `nvd20`, `nvt21`/`nvd22`, `nvt24`, `nvtrest`.
- **nvdiag 26 unter Stock wiederholt (mit Fault-Zähler):** PASS, 1 Xid 31 je Lauf, 1 CPU-Fault beim Rücklesen. Das Skript sagt „not migrated“, zählt aber nur `ru_minflt`; als Beweis reicht das noch nicht (Evidenz-Eintrag). Vorschlag: `hmm_migrate_check` liest vor dem Rücklesen `/proc/self/pagemap` (Device-private = Bit 62, nicht present) und zählt `ru_majflt` mit.
- **Upstream-PR-Nummern:** Fixups = #1596 (Draft), First-Profile = #1597 (gestapelt auf #1589).
- **nvdiag 26 unter Stock ausgewertet:** alle Werte PASS, 1× Xid 31. Ob Stock migriert hat, ist aus den INFO-Werten
  nicht ablesbar (0 MiB über `cuMemGetInfo`, 3 ms Rücklesen; beides auch mit Migration möglich). Laut Policy und
  Konfiguration (HMM an setzt `CONFIG_DEVICE_PRIVATE` voraus) migriert Stock. `hmm_migrate_check` zählt jetzt die
  CPU-Faults beim Rücklesen (`wip-tools` `c1ed14b0`, hier gemergt): `nvd26` unter Stock wiederholen.
- **Xid-31-Fix für GSP-GPUs** (`pr/uvm-hmm-h4` `efca9498`) auf Wunsch des Nutzers **vor** dem grünen Gate in
  `wip-stuff2` gemergt; Gate danach grün (Run 49406406315 auf `review/uvm-hmm-h4` `73eaae59`, 7 Jobs). Erwartung auf der Karte (`nvt24`): `hmm_check`
  PASS, read-only 700, in `xid.txt` genau eine Xid-31-Zeile (die „GSP-RM error log“-Zeile) statt 54; ohne jede Xid
  schickt GSP-RM unter nvdriver kein `OS_ERROR_LOG`.
- **Fixups-PR (`pr/gsp-rpc-events-review-fixups`), CodeRabbit-Runde aus dem Erste-Profil-PR:** `fab168fc` (GMC-Fatal, Legacy-EIO, `Ok((0,true))`, Profil-Parser; Gate 49402230951 grün), `7f44efaf` (RC-Ring: Drains lesen nur bei Platz, Posts nur wenn alle Kernel-Callbacks passen, SINGLE-Reset erst nach Übergabe; Gate 49403496198 grün, PR-Branch vorgespult), `661f313e` (Gate 49406551620 grün, PR-Branch vorgespult; RPC-Wait mit vollem RC-Ring ruft den RC-Pass inline über `rc_service`, Hook nur in `Ga10xGpu::rpc_scratch_staged`; kein RPC unter `nv_rs_rmapi_alloc_lock`, also kein Selbst-Deadlock der Notifier-Writes) [OFF]. Abgelehnt mit Begründung: nicht-blockierender ECC-Ack, Whitespace in Literalen im Digest, Nested Layouts (Follow-up).
- **`pr/gmc-vblank-v2`:** Merge-Konflikt mit upstream `4c0a971c` gelöst (`server_tests.rs`, beide Seiten), dazu upstream `461349c7` (nur Doku); Review-Gate #228 (49405312567) grün, PR-Branch von `eeeedae6` auf `6606208c` vorgespult [OFF].
- **615-Reload belegt (nachgetragen):** Das Kernel-Log von nvdiag 17 (2026-12-13) zeigt Teardown (Booter-Unload,
  WPR2 frei) und neuen Attach mit GSP_INIT im selben Boot, danach Desktop und CUDA. Evidenz-Eintrag 2026-12-14;
  Zeile „615-4 Sauberes Entladen“ jetzt teilweise belegt, nvdiag 20 bleibt der gezielte Lauf. Antwort an
  CodeRabbit (#1571, Reload-Finding) verweist darauf.
- **`pr/uvm-hmm-h4` (`1615fe44`) in `wip-stuff2` gemergt** (Nutzer): HMM H4a–H4e, Modulparameter
  `uvm_hmm_migration` (Standard aus). Konflikt nur in der `-u`-Liste (`src/nvidia/Makefile`), als Vereinigung
  gelöst. Damit läuft nvdiag 26 (`nvt26`/`nvt26n`) auf dem nächsten Build; Gate für `wip-stuff2` angestoßen.
- **#1571 CodeRabbit-Runde 2 (`753a2c34` + Testfix `58f0d613`; Gate 49325433299 grün auf `12ff7de2`, PR-Branch vorgespult, in `wip-stuff2` gemergt):** GRUB-Quoting. `nv_rs_cmdline_enforces_signatures` nimmt
  jetzt den Argumenttext der `linux`-Zeile (Image zuerst) und bildet ihn exakt nach: GRUB-Wortauswertung
  (`script/yylex.l`, `execute.c`), Loader-Kommandozeile (`lib/cmdline.c` `grub_create_loader_cmdline`, BOOT_IMAGE=,
  `\ ' "` escaped, Wort mit Leerzeichen in `"`), Kernel-Split (`next_arg`, `parse_args` bis `--`, isspace inkl.
  0xa0). Quellen gelesen (rhboot/grub2 fedora-40, torvalds/linux master). Nicht statisch auswertbar (Variable,
  offenes Quote, `|&;<>{}`, Zeilenumbruch, Pfad-Wildcard) → Opt-out verweigert. `nv_rs_published_cmdlines` baut die
  Zeile nicht mehr per awk-Feldern um. Finding 4: `nv_rs_entries_withdrawn` — anderer Kernel zieht nur bei 615
  zurück (580-Hook lädt aus dem gebooteten Kernel). Neuer reiner Test `test_desktop_entry_withdrawal.py` und
  `GrubCommandLineTests` (laufen auf dem Runner); Sandbox-Tests um Quoting-Fälle erweitert (dort übersprungen).
  Erster Lauf 49324552405 rot: alter Testfall `*` (jetzt korrekt Pfad-Muster → Status 2) → auf `'*'` geändert.
- **#1570 CodeRabbit-Runde 1 (`9f69cf38`):** Probenalter nach der blockierenden 0xde-Anfrage gemessen
  (`sampled_ns`); `send_rpc(kernel_only)`: verlorene Antwort einer reinen Kernel-Anfrage setzt weder
  `unconfirmed` noch `dirty` (auch Link-Abo), Objekt-Anfragen tragen nur bestätigte Kernel-Bits, bei Ablehnung
  Rückfall auf die Objektmaske; Sample-ABI 64 B mit `VALID_SOURCE_AGE`/`source_age_ms`/`source_ttl_ms`, Adapter
  datiert Live- und Live-Limit-Stempel auf die Messung zurück und begrenzt sie zusätzlich mit der Quell-TTL.
  Gate 49322436890 grün auf `review/gmc-hwmon-v2` (`dd5d95c1`); PR-Branch auf `9f69cf38` vorgespult, in
  `wip-stuff2` gemergt.
- **#1570 CodeRabbit-Runde 2 (`79b652ff`):** Kein GSP-RM-RPC mehr im Lesepfad: das Kernel-Abo der hwmon-Sektionen
  wird nur bei `rusd_link` angefragt (`request_kernel_poll`, `rusd_poll_retry_ns`, `RUSD_POLL_RETRY_NS` entfernt;
  `update(gpu, send, all_kernel)`); Sample-ABI 72 B mit `source_time_ns`/`source_deadline_ns` (CLOCK_MONOTONIC,
  `ktime_get_ns`), Adapter prüft die Quell-Deadline bei jedem Lesen absolut; Ablauf der Live-Limits beim Lesen
  löscht nur die Limit-Bits, `limits_live` bleibt, der Observer läuft weiter. `tests/hwmon-mock/fixture.c` lief
  vorher in keinem Gate (auch der Runde-1-Test nicht) — jetzt in `tools/test_pci_bridge.sh` mit `-Werror`, mit und
  ohne `CONFIG_HWMON`. Neue Fälle: verzögerte Übergabe, Deadline schon bei der Kopie vorbei, abgelaufene Limits
  halten den Provider beobachtet. Gate 49330647602 (`8a0d3d32`) rot nur in `test_pci_bridge`: gcc `-Werror`
  unused `mock_jiffies` im `CONFIG_HWMON=0`-Build (Fixture selbst 204 PASS, ALL PASSED); Fix `75c556a2`
  (`__attribute__((unused))`), Gate 49333238769 (`8584a5d8`) läuft; PR-Branch vorab vorgespult, in `wip-stuff2`.
- **#1571 CodeRabbit-Runde 1 (`7c314013`):** `NV_RS_ALLOW_UNSIGNED=1` prüft jetzt auch die Kommandozeilen der
  Einträge, die die Module laden (`nv_rs_cmdline_enforces_signatures`: `module.sig_enforce` nackt/kstrtobool-wahr,
  bool_enable_only, `lockdown=integrity|confidentiality`; Installer: `GRUB_CMDLINE_LINUX*` + veröffentlichtes Menü +
  `42_nvidia_rs`; Reload: veröffentlichte Einträge) und bricht vor jeder Änderung ab. Einträge ohne Boot-Hook
  (abgebrochenes Uninstall) werden wie fremde zurückgezogen. Bridge-`MODULE_VERSION` aus `NV_RS_MODESET_RELEASE`
  steckt in #1482 (`d3f95f79`): Abhängigkeit, kein Code in #1571. Gate 49317220006 grün auf
  `review/desktop-boot-615-v2` (`5f3a6969`). **Achtung:** die bwrap-Sandbox-Tests (Desktop-Installer/-Reload,
  alt wie neu) werden auf dem GitHub-Runner übersprungen (kein nutzbarer User-Namespace); gelaufen sind nur die
  Parser-Tests. In `wip-stuff2` gemergt (Konflikt nur im Kopfkommentar von `reload_stage1.sh`, `NV_RS_EXTRA_ARGS`
  behalten). Verwaister Remote-Branch `fix-tmp-desktop-boot` (= `7c314013`, versehentlich gepusht) — Löschen über
  den Proxy nicht erlaubt, Nutzer löscht ihn.
- **Zwei neue Upstream-PRs (Nutzer):** #1570 `pr/gmc-hwmon-v2` (`48a8a38e`) und #1571 `pr/desktop-boot-615-v2`
  (`a4daa9e6`). Review-Branches `review/gmc-hwmon-v2`, `review/desktop-boot-615-v2` = PR + master `d801036d` +
  `review/general` (kein `32b066d1`, master hat #1526), Gates 49309746952 / 49309770555 grün. Offene Upstream-PRs
  jetzt: #1408, #1481, #1482, #1567, #1568, #1570, #1571.
- **Branch-Aufräumen (Nutzer, 34 Branches gelöscht):** gemergte (#1409/#1418: `pr/gmc-console-mem-size-v2`
  `352f3e3f`, `pr/fb-heap-gmc-stock-reserve-v2` `28a8cca8` und ihre Review-Branches), durch `-v2` ersetzte
  (`pr/fb-heap-cpu-rm-reserved` `728ce40d`, `pr/gmc-zero-fb-region` `edba4c42` und Review), `fix/*`, die Ahnen ihrer
  PR-Linie sind (`fix/modeset-bridge-bar1-revoke`, `fix/modeset-bridge-merge-master`, `fix/stage1-uvm-sysfs-compat`),
  und alle älteren `review/*` der offenen PRs sowie `review/m-clean-prs`, `review/m-disp-event-actions`,
  `review/m-gsp-rpc-events`, `review/m-rm-share-trace`. Run-IDs in diesem Log bleiben in Actions gültig; die
  genannten Commits sind in `wip-stuff2` bzw. den PR-Branches enthalten. Je offenem PR bleibt der aktuelle
  Review-Branch (`review/modeset-bridge-majors`, `review/gmc-vblank-v2-mm`, `review/ga10x-gmcapi-boot-v2-mm`,
  `review/fb-heap-cpu-rm-reserved-v2`, `review/gmc-zero-fb-region-v2`). Offene Upstream-PRs: #1408, #1481, #1482,
  #1567 (`pr/fb-heap-cpu-rm-reserved-v2`), #1568 (`pr/gmc-zero-fb-region-v2`). HMM-Branches unberührt.
- **`wip-stuff2` auf master `ea6208e6` nachgezogen** (Merge `095e2d66` über `pr/gmc-vblank-v2` `eeeedae6`, danach
  `4e543dee`, `48ecd482`, `875bbccd` als reine Ahnen-Merges). Auflösung:
  - Heap/GMC (`fb_heap_gmc*`, `gsp_gmc*`): Ergebnis = alter `wip-stuff2`-Baum (master hat #1418/#1409 = unser Inhalt).
  - `gpu/ga10x_gsp.rs`: master-Block (FB-Flush #1217 = unser `6af28b5a`, dazu `Bar1Invalidate` #1355).
  - `kernel/ga10x_mem.rs`: `update_bar1_root` entfällt (master: `fw::Bar1Invalidate::replace_bar1_root`). Für HMM H3c
    hat `Bar1RootIo` jetzt `invalidate` (Default: bisherige Sequenz; wortgleich mit der Auflösung in `pr/uvm-hmm-h4` `4892c7b5`), `Ga10xMem` überschreibt sie mit der
    gelockten Variante. Der Lock umfasst nicht den ganzen Root-Tausch (raw Spinlock mit IRQs aus, Bind-Poll bis
    200 ms). Die HMM-Session hat in `pr/uvm-hmm-h4` dieselbe Auflösung gewählt.
  - `kernel/gsp_route.rs`: wie `4e543dee`. `kernel/ga10x_gsp.rs`: CPU-RM-Reserve und Zero-FB-Flag behalten.
  - Dubletten-Prüfung (fn-Zahl je Datei gegen beide Eltern): nur das neue `invalidate`.
  - Danach master `a7f991b7` (#1563, gv100) ohne Konflikt gemergt. Gate `71777ac4` Run 49302482985 grün (Run
    49302183309 auf `e706c41d` abgebrochen). `WIP_EVIDENCE.md`: Bruch geloggt, [HW]-Belege neu zu belegen.
  - Upstream-PR-Texte für `pr/fb-heap-cpu-rm-reserved-v2` und `pr/gmc-zero-fb-region-v2` beim Nutzer.
  - CodeRabbit-Minor auf `pr/fb-heap-cpu-rm-reserved-v2`: `PmaRegions::total` konnte bei nicht seitenausgerichteten
    Regionsenden unterlaufen (gerundeter Carve > `usable`; zusätzlich `usable - reserve`, wenn `last - carve` eine Seite
    über `usable` liegt). Fix `4249c6b3` (beide sättigend, Tests), Gate 49305546382 grün, PR vorgespult, in
    `wip-stuff2` gemergt.
- **Upstream-Sync `ea6208e6`** (108 Commits seit `6a82d2f0`, `origin/master` gleich): #1409 (`8e67f3d0`) und #1418
  (`80df571f`) gemergt. Folgen:
  - `pr/fb-heap-cpu-rm-reserved-v2` `48ecd482`: `728ce40d` auf master gepickt, sauber, Patch identisch. Review-Branch
    `review/fb-heap-cpu-rm-reserved-v2` = PR + `review/general`, **ohne** `32b066d1` (master hat #1526), Gate 49297129179.
  - `pr/gmc-zero-fb-region-v2` `875bbccd`: Konflikte in `ga10x_gsp.rs`/`gsp_gmc.rs`/`gsp_gmc_tests.rs` nur
    Nachbarschaft zu `console_mem_size`/`reserved_console_size` (#1409); beides behalten. Gate 49297839304.
  - #1481 `pr/gmc-vblank-v2`: Merge `eeeedae6` (upstream master). `ga10x_events.rs`: master-Retrigger für Blackwell
    (`masked_storm`, `should_retrigger_disp`, `vblank_intr_en_reg`) und unser `disp_masked` beide; Doku zusammengeführt.
    `rmapi_node.rs`: master-Assertion aus #1526 übernommen (ersetzt `32b066d1`). Review `review/gmc-vblank-v2-mm`,
    Gate 49297374533.
  - #1408 `pr/ga10x-gmcapi-boot-v2`: Merge `4e543dee`. `gsp_route.rs` `post_alloc`: 0xa080 (KEPLER_DEVICE_VGPU, #1441)
    in den Binary-API-Arm mit unserem `find_parent`; der Core legt 0xa080 als `Kind::BinaryApi`-Kind auf der GPU des
    Parents an (`gpu.rs` `child()`), der echte Pfad ändert sich nicht. master-Test
    `post_alloc_routes_kepler_device_vgpu_a080_to_gsp` legt dafür den `node.classes`-Eintrag an. Fehlender Parent
    verweigert weiter nur 0x2081/0x2082. Review `review/ga10x-gmcapi-boot-v2-mm`, Gate 49297658687.
  - PR-Branches werden erst nach grünem Gate auf die Merge-Commits vorgespult. HMM h1–h4 (Konflikte Makefile,
    `ga10x_mem.rs`) bleiben bei der anderen Session.
  - Gates grün: 49297129179 (CPU-RM-v2), 49297839304 (zero-fb-v2), 49297374533 (vblank) -> `pr/gmc-vblank-v2`
    auf `eeeedae6` vorgespult, 49297658687 (gmcapi-boot) -> `pr/ga10x-gmcapi-boot-v2` auf `4e543dee` vorgespult.
- **Modeset #1482, CodeRabbit-Minor (fbdev-Aussage in `docs/PARITY_AND_UNLOCKS.md`):** `nv_rs_gem_vmap_locked()`
  verweigert Videospeicher mit nur dynamischem BAR1-Fenster (`bar1_cookie`) jede Kernel-Abbildung, auch fbdev; Stock
  bildet ihn ab (`__nv_drm_gem_nvkms_map`, 615.71.09 `nvidia-drm-gem-nvkms-memory.c:175`); Verweigerung seit
  `5dc9e3fc`. Fix `dd25e196` (nur Doku), Gate 49299221564 grün, PR auf `dd25e196` vorgespult. Antworttexte beim Nutzer.
- **Modeset-PR, drei Major-Findings (Review, inline + Architektur):** Branch `review/modeset-bridge-majors` (Basis
  `pr/modeset-bridge-615-v2` `58247aa7`, kein `32b066d1`, Basis ohne `0433e69f`), Gate 49207312175.
  `b8a26f39` Ops-Tabelle versioniert: Export `nv_rs_kms_get_ops_v2(ops, size, version)`, `NV_RS_KMS_OPS_VERSION` 2,
  Aufrufer-Makro `nv_rs_kms_get_ops(&ops)`; gemischte Builds laden nicht (Symbolname) bzw. werden vor jedem Schreiben
  abgewiesen. `6059f7fa` Removal entzieht Datei-Referenzen: GPU-Markierung „removing" (Remove-Callback, Probe löscht
  sie), `kms_open_device` (Fast- und Slow-Path) und `kms_dev_get` verweigern, nach dem DRM-Remove wird jedes
  Modeset-Datei-Gerät der GPU wie FREE_DEVICE freigegeben (`nv_rs_modeset_files_mutex`, Reihenfolge files_mutex ->
  owner_lock -> f->lock -> kms_lock); ALLOC_DEVICE prüft die Markierung unter f->lock vor dem Veröffentlichen.
  Abweichung von Stock bewusst (Stock-NVKMS lässt Clients offen, nv-pci wartet). `b9d81efb` BAR1-Kernel-vmaps
  gezählt (pro DRM-Gerät, vmap/vunmap), Removal wartet nach SRCU auf 0, Videospeicher wird nie disowned
  (`kms_disown_memory` gibt ihn frei), `prefer_shadow = 1` wie Stock (drv.c:360), DMA-BUF-Export von Videospeicher
  ohne Importer-vmap (kopierte dma_buf_ops, eigener `gem_prime_import` erkennt sie für Self-Import).
  Nach grünem Gate: `pr/modeset-bridge-615-v2` auf `b9d81efb` vorspulen.
  Erstes Gate 49207312175 rot (close-Hooks 1 vs 2): Basis enthält #1181 (`d5e42949`, free_client-Retry), daher
  `32b066d1` doch nötig (gepickt, neues Gate 49207751295). **Regel präzisiert:** `32b066d1` picken, wenn die Basis
  `d5e42949` (#1181) enthält, nicht nach `0433e69f` fragen.
  Gate 49207751295 grün; `pr/modeset-bridge-615-v2` auf `b9d81efb` vorgespult. Offen: CodeRabbit-Re-Review upstream.
  Architektur-Review (2): `fdc866cf` Checker verlangt bei Target exakt das Bridge-Release (Major-only-Target ließ
  615.80.x-Stock gegen 615.71.09-Bridge durch), Doku „Deliberate Divergences from Stock" (PRIME-vmap von
  Videospeicher verweigert, Datei-Geräte beim Removal entzogen); Testerwartung korrigiert `a25541e1`. Gate
  49294185262 grün, PR-Branch auf `a25541e1`.
- **Kommentar-Fixes Konsole 0x300000:** `review/fb-heap-gmc-stock-reserve-v2-console` (Fix `28a8cca8`) und
  `review/gmc-console-mem-size-v2` (Fix `352f3e3f`). Erste Gates rot durch den fälschlich gepickten `32b066d1`
  (Basis `6a82d2f0`), revertiert; neue Gates 49200147152/49200153124. Gate `wip-stuff2` `97c9a3ba` (master #1513
  über modeset-bridge) grün (49195270420); `pr/modeset-bridge-615-v2` auf `58247aa7` vorgespult.
- **CPU-RM-Reserve abgeleitet (OGKM 615):** `memmgrPreInitReservedMemory_GM107`: Display-Instmem 0x10000 (GSP-Client
  mit KernelDisplay), BAR1/BAR2-Instanzblock je 0x1000, BAR2-PDs (FWCLIENT: nur CPU-sichtbar, 32 MiB,
  `BUS_BAR2_APERTURE_MB`; GMMU v2: 4 Verzeichnisebenen je 4 KiB, v3: 5) 0x4000, BAR2-PTs 16 x 4 KiB = 0x10000;
  Summe 0x26000, `memmgrInitReservedMemory_GM107` rundet auf 64 KiB = **0x30000** = Stock [O]. Platz: oben im letzten
  nicht reservierten, nicht geschützten Bereich, dann `fbUsableMemSize -= 0x30000`; der reservierte Heap wird danach
  aus `fbUsableMemSize` berechnet (gleiches Ergebnis 0x5e50000) und oben aus dem schnellsten passenden Bereich
  geschnitten (`memmgrRegionSetupCommon`). `FB_GET_FB_REGION_INFO` beantwortet die Stock-CPU-RM selbst und lässt
  reservierte und interne Heap-Bereiche weg (`mem_mgr_ctrl.c:642`); nvdriver reicht die Abfrage an GSP-RM weiter.
  Umgesetzt: `pr/fb-heap-cpu-rm-reserved` `728ce40d` (von `28a8cca8`; Review-Gate 49200484875 grün), in
  `wip-stuff2` gemergt (`e26420d6`, Gate 49201455879 grün). Kommentar-Fixes grün und vorgespult
  (`pr/fb-heap-gmc-stock-reserve-v2` → `28a8cca8`, `pr/gmc-console-mem-size-v2` → `352f3e3f`). Erwartung `nvd25`:
  Heap 0x5e6010000 = Stock (PASS); offen: Regionsende (`FB_GET_FB_REGION_INFO` CPU-seitig beantworten).
- **Nächster Agent-Schritt: Regionsende (`FB_GET_FB_REGION_INFO`, 0x20801320) wie die Stock-CPU-RM.** Plan:
  1. Stock (`subdeviceCtrlCmdFbGetFBRegionInfo_IMPL`, `mem_mgr_ctrl.c:642`) antwortet selbst aus `Ram.fbRegion` und
     lässt `bRsvdRegion` und `bInternalHeap` weg; `regionTag` schreibt er nicht; Rest bis 16 Einträge: Nullen,
     `blackList` alles TRUE; kein Eintrag → `NOT_SUPPORTED`. Bereiche ohne ISO: `blackList[PRIMARY, CURSOR, VIDEO]`.
     Layout 904 B: `numFBRegions` u32 @0, Einträge ab 8 je 56 B (base, limit, reserved u64; performance u32 @24;
     supportCompressed, supportISO, bProtected @28..30; blackList[18] @31; regionTag u32 @52).
  2. Inhalt = GSP-RM-Tabelle (`fbRegionInfoParams`, Bereiche mit `reserved != 0` sind ganz reserviert) minus
     `PmaRegions::cpu_rm_carve` oben am letzten nicht geschützten Bereich, minus reservierter Heap oben am schnellsten
     passenden Bereich (`memmgrCalcReservedFbSpace` Auswahl `idxFastRegion`, mem_mgr.c:2146; Split in
     `memmgrRegionSetupCommon`). RTX 4090 erwartet: ein Eintrag 0x65a0000..0x5ec5affff, reserved 0.
  3. nvdriver behält die Regionstabelle zur Laufzeit nicht (`fw::StaticInfo` hat nur `pma`): kompakte Kopie der
     nicht reservierten Bereiche anlegen (Heap-Speicher, Stack ≤ 1 KiB beachten) und in `gsp_route.rs` neben
     `0x2080_1303` lokal antworten, nur wenn die Tabelle bekannt ist (615/GMC).
- **`nvd25` unter nvdriver:** Regionsanfang = Stock (Zero-FB-Fix wirkt), Heap +0x30000 (CPU-RM-Reserve offen),
  Regionsende +0x5e80000 (Stock nimmt reservierten Heap und Reserve heraus). `pr/modeset-bridge-615-v2` gegen master
  #1513 gemergt (`58247aa7`, Review-Gate 49194392827). `pr/uvm-hmm-h1`..`h4` haben denselben Makefile-Konflikt mit
  #1513 (nicht angefasst).
- **Stock-Vergleich nvdiag 25/17/24 ausgewertet** (`WIP_EVIDENCE.md` Log): Heap-Referenz stabil, Stock-CPU-RM-Reserve
  0x30000 bestätigt; NVENC/NVDEC byte-gleich mit nvdriver; HMM-Abbruch: Stock 1 Xid-31-Zeile (von GSP-RM über
  `OS_ERROR_LOG`), nvdriver 54–106 eigene. Gate `wip-stuff2` `d208efda` (Run 49192841288) grün.

- **615-2 Heap-Lücke eingegrenzt ([A] OGKM 615, Zahlen aus `nvrs-tty11-14-10` Fall 10 und der Stock-Referenz):**
  Oben ist alles erklärt: Stocks Regionsende 0x5ec5affff liegt genau Reserve-Heap 0x5e50000 + CPU-RM-Reserved 0x30000
  unter GSP-RMs Ende 0x5f242ffff. **Die übrigen 0xC0000 liegen unten:** Stocks Region beginnt bei 0x65a0000, unsere bei
  0x64e0000. Die Konsole ist es nicht: efifb 1024x768, 0x300000 auf beiden Seiten (die frühere Annahme „Konsole
  0x3c0000“ war falsch; 0x3c0000 war nur der Abstand zu unserer Region ohne Konsole). Die CPU-RM schneidet unter GSP-RM
  unten nichts ab (`memmgrReserveZeroFbAddressAsRegion` nur ohne GSP-RM, mem_mgr.c:699; `memmgrReserveConsoleRegion`
  auf AD102 leer; `bReservedMemAtBottom` nie gesetzt), also legt GSP-RM die Region. Einziger gefundener abweichender
  Eingang: `NVGMC_SI_PLATFORM_FLAGS_RESERVE_ZERO_FB_ADDR_AS_REGION` (kernel_gsp.c:5165), auf AD10x per HAL 1
  (g_mem_mgr_nvoc.c:248-257), nvdriver schickte 0. **Fix `edba4c42` auf `pr/gmc-zero-fb-region`** (von master);
  Review-Gate Run 49191885106 grün; in `wip-stuff2` gemergt (`d208efda`, Konflikt mit `console-mem-size` an derselben
  Stelle, beide Seiten behalten). Die falschen Kommentare „Konsole 0x3c0000“ (`fb_heap_gmc.rs`, Test von
  `reserved_console_size`) erst nach dem `nvd25`-Ergebnis in ihren PRs korrigieren. Ob GSP-RM damit genau 0xC0000 mehr reserviert, ist nicht herleitbar
  (GSP-RM geschlossen): Probe `nvd25` (neu, `wip-tools` `35c1f58d`) zeigt Regionsanfang und Heap gegen Stock. Die
  CPU-RM-Reserved 0x30000 oben bleiben danach als Rest (geplant). Nebenbefund für später: Stock schickt auch
  `FEATURE_FLAGS_UNIX_HDMI_FRL_COMPLIANCE` 1 (g_gpu_nvoc.c:451) und die zwei KernelDisplay-Flags, nvdriver nicht.

- **CodeRabbit-Fund `pr/modeset-bridge-615-v2` (statisches BAR1 beim Entfernen der GPU):** Fix `5287ae56` auf
  `fix/modeset-bridge-bar1-revoke`. (1) Jedes BAR1-mmap bleibt am GEM-`vma_node` verankert und wird aus dem
  Fault (`nv_rs_gem_bar1_vm_fault`, in einer SRCU-Sektion) befüllt, wie Stock 615
  (`nvidia-drm-gem-nvkms-memory.c:113-147`); vorher schrieb statisches BAR1 `vm_pgoff` relativ um und füllte die PTEs
  sofort, sodass der Zap beim Entfernen die VMA verfehlte. (2) Ein Kernel-vmap von statischem BAR1 (`ioremap_wc`)
  wird beim Entfernen nicht mehr ausgehängt: der Speicher wird wie Systemseiten „disowned“, die Video-Allokation geht
  sofort, die Kernel-Abbildung erst bei der letzten Freigabe des GEM-Objekts (Stock: `:39-47`). Review-Gate auf
  `review/modeset-bridge-bar1-revoke` (`e54e8f21`) Run 49186196605 grün (7 Jobs); `pr/modeset-bridge-615-v2` auf
  `5287ae56` vorgespult und in `wip-stuff2` gemergt. Antworttext an CodeRabbit an den Nutzer gegeben.

- **Agent (HMM, `pr/uvm-hmm-h4`, nicht in `wip-stuff2` gemergt):** Host-Fixture `tests/offline/test_uvm_hmm_blocks.py`
  (`a071929c`): Blocktabelle (Zuschnitt auf VMA/Nachbarn, je GPU, kein Block ohne Notifier/bei Insert-Fehler),
  Invalidierung (PTEs, ein TLB-Invalidate, dann DMA), Baum-Abbau, Sequenzprüfung im Durchlauf. Dabei gefundene
  Altlasten von H0/H3 behoben: Kernel-Unit-Stubs (`tests/kernel-unit/ffi.c`), `DEFINE_RAW_SPINLOCK` in `pci_mock.h`
  (`test_pci_bridge`). master `cb9e2f66` gemergt (`30f5e2ec`, nur `-u`-Liste). H4-Plan §12 (`5325e4c5`), H4a
  Device-Private-Pagemap ohne Aufrufer (`6b612dd7`, Gate grün). H4b-Plan §12.5 (`6ba19751`). Nächster Schritt: H4b
  Teil 1, CE-Kopier-Kodierung für `AMPERE_DMA_COPY_B` aus der Stock-UVM-HAL (`uvm_turing_ce.c:248-309`,
  `uvm_ampere_ce.c:60-116`), danach Absetzen/Warten auf dem Kernel-CE-Kanal (erster Nutzer von `ga10x_kchan::build`).
  H4b Teil 1 (`ff5fa381`): `gpu/ce_copy.rs`, physikalische Kopie und Semaphore-Release für C5B5/C6B5/C7B5 nach
  `uvm_turing_ce.c:40-81,146-152,248-309` und `uvm_ampere_ce.c:60-116` (Teilung bei 0xFFFFFFFF, Flush nur auf der
  letzten Kopie, `DISABLE_PLC` auf C7B5), Konstanten und Methodenköpfe aus `gv100_ce_scrub`; Gate grün. Absprache mit
  dem Nutzer (2026-12-14): kein Selbsttest-Parameter im Treiber; der Kernel-CE-Kanal wird erst über die Migration
  (H4c) auf der Karte geprüft, mit einem nvdiag-Fall in `wip-tools` (`wip/`, nicht vom Agenten geändert).
  Korrektur: `ff5fa381` fehlte `pub mod ce_copy;` in `gpu.rs`, der grüne Gate hat `ce_copy` nicht kompiliert;
  nachgetragen in `cba663b5`. H4b Teil 2 (`161ffb2c`): `ga10x_kchan::copy_wait`, eine Kopie auf einem Kanal mit
  CeUtils-Layout wie Stock CPU-RM (`_ceutilsSubmitPushBuffer`, `channelFillCePb`, `channelFillGpFifo`,
  `channelWaitForFinishPayload`): 0x64-Byte-Block je GPFIFO-Eintrag, GP_PUT in USERD, Work-Submit-Token an
  `NOTIFY_CHANNEL_PENDING` (BAR0 0xB80090, Turing bis Ada; Hopper+ abgelehnt), Warten auf die Finish-Payload (4 s).
  Noch ohne Aufrufer und ohne gebundene `KchanConfig`, der Kanal wird also weiter nie gebaut. Gate grün
  (Run 49189716466, `451181c4`, mit den `ce_copy`-Tests). H4b Teil 3a (`679620ff`, Gate grün Run 49191301376):
  `kchan::CEUTILS_GEOMETRY` (Stock `channel_utils.c:216-248`), `kchan::HMM_CE_SPEC` unter `kernel_client::UVM`,
  Platz `Ga10xGpu::hmm_ce`, `ga10x_kchan::HMM_CE`, Freigabe im `teardown` vor `release_all`; noch nie gebaut.
  Offen: H4b Teil 3b, Grafikspeicher-Blöcke für HMM aus dem RM-Video-Allokator (wie Stock UVM-PMM aus der PMA;
  in nvdriver `video_alloc_for_arch_with_engine`, wie `modeset_vram_alloc`). Wartet, bis die Heap-Arbeit der anderen
  Session in `rmapi_node.rs` steht (Absprache mit dem Nutzer 2026-12-14).
  **Stand 2026-12-14 (Heap-Session):** Heap-Arbeit für den Allokator fertig, Gates grün: `pr/gmc-zero-fb-region`
  (`edba4c42`), `pr/fb-heap-gmc-stock-reserve-v2` (`28a8cca8`), `pr/fb-heap-cpu-rm-reserved` (`728ce40d`, gestapelt).
  Keiner davon ändert `rmapi_node.rs` oder `video_alloc_for_arch_with_engine`; sie ändern nur die gemeldete PMA-Größe
  (`fb_heap_gmc.rs`, `ga10x_mem.rs`, `ga10x.rs`, `gsp_route.rs`, `gsp_gmc.rs`). Offen ist nur das Regionsende von
  `FB_GET_FB_REGION_INFO` (Control-Antwort, kein Allokator). 3b ist damit frei; Merge-Reibung höchstens in
  `ga10x_mem.rs`/`ga10x.rs`.
  H4c-Plan (`055437e2`, `reports/hmm-rea` §12.6, nur Doku): Residenz wie Stock `block_select_processor_residency`
  (ohne Policy: Migration auf die faultende GPU, außer `uvm_hmm_must_use_sysmem`), Ablauf
  `uvm_hmm_va_block_service_locked` (Vorab-Chunks, `migrate_vma_setup` mit Owner-Filter im Notifier, Kopie,
  `migrate_vma_pages`, Abbildung, `migrate_vma_finalize`). Offener Punkt: `copy_wait` braucht den RM-Node-Lock, der vor
  `mmap_lock` kommt (`rmapi_node.c:283-286`); Plan: Trylock wie H3b, bei Konflikt Migration abbrechen und Batch halten.
  H4c vorgebaut, soweit ohne Allokator möglich: Owner-Filter im Invalidierungs-Callback (`2782f6e5`, Stock
  `uvm_hmm.c:447-449`), Gate grün (Run 49206054105, `553f3fdf`).
  H4b Teil 3b (`87765cd4`, Gate grün Run 49296631162, `180661ea`), nach Freigabe durch den Nutzer (Heap-Branches
  der anderen Session berühren den Allokator nicht): 2-MiB-Wurzelblöcke aus `ControlNode.classes.memory` unter
  `HMM_VRAM_CLIENT` über `kernel_vram_alloc`/`kernel_vram_free` (aus `modeset_vram_alloc`/`_free` ausgelagert, Modeset
  nutzt sie mit), Exporte `nv_rs_uvm_hmm_vram_root_alloc`/`_free` (RM-Node-Lock beim Aufrufer); `hmm_adapter.c`
  verwaltet Blöcke und 4-KiB-Seiten je Gerät unter einem Spinlock (`page_free` ohne RM-Lock), Probe `page_pgmap`
  (6.14). H4b damit komplett, ohne Aufrufer.
  Upstream master `a7f991b7` (86 Commits) in `pr/uvm-hmm-h4` gemergt (`4892c7b5`, Gate grün Run 49300570218 auf
  `review/uvm-hmm-h4` `9a4fc90d`): `-u`-Liste vereinigt; BAR1-Wurzel-Update von upstream in den Core verlagert
  (#1355), dabei bekam `Bar1RootIo` die Methode `invalidate`, damit auch dieser Pfad `nv_rs_mmu_invalidate_lock` hält
  (sonst hätte er das VF-Invalidate-Register an der H3c-Sperre vorbei geschrieben). Auf `review/uvm-hmm-h4` ersetzt
  upstreams eigener Testfix den gepickten `32b066d1`.
  H4c Teil 1 (`c0118ea0`, Fixes `676b451a` Probe-Syntax, `b67b040f` `linux/rmap.h`; Gate grün Run 49305801885 auf
  `4d0bdd66`): `hmm_adapter.c` `nv_rs_hmm_must_use_sysmem` (Stock `uvm_hmm_must_use_sysmem`), `nv_rs_hmm_migrate_setup`/
  `_src_dma`/`_dst`/`_commit`/`_finalize` (eine Seite, `migrate_vma_*`), Probe `zone_device_page_init` (6.19); der
  Geräteteil braucht jetzt `migrate_device_range` (6.1) wie Stock `UVM_IS_CONFIG_HMM`. Ohne Aufrufer.
  Befund für Teil 3: eine schon per H3 abgebildete Seite muss auf der GPU umgebogen sein, bevor `migrate_vma_finalize`
  die alte Seite freigibt (Stock bildet vor `finalize` ab); Kopie und Video-PTE laufen deshalb noch unter den
  Seitensperren.
  H4c Teil 2 (`b670826a`, Gate grün Run 49309570831): `ga10x_kchan::hmm_copy` (baut `HMM_CE` beim ersten Gebrauch,
  dann `copy_wait`), Export `nv_rs_uvm_hmm_copy` (beide Richtungen, RM-Node-Lock beim Aufrufer).
  H4c Teil 3 (`c68fc1d5`, Gate grün Run 49311770312 auf `2372b7c1`): Migration im Fault-Durchlauf (`uvm_node.c`
  `nv_rs_uvm_deferred_prealloc`/`_migrate`, `nv_rs_uvm_devmem_get`; Rust `nv_rs_uvm_fault_deferred_map_video`,
  `nv_rs_uvm_hmm_vram_bytes`): Vorab-Seite vor `mmap_lock`, unter `mmap_lock` setup → Kopie → `migrate_vma_pages` →
  Video-PTE (+ TLB-Invalidate, wenn H3 die Systemseite abgebildet hatte) → `finalize`; RM-/UVM-Lock nur per Trylock.
  **Schalter `nv_rs_uvm_hmm_migration` ist aus** (sonst würde `nvt24` schon migrieren und CPU-Zugriffe bis H4d mit
  SIGBUS enden).
  H4d (`2c153a4e`, Gate grün Run 49317707896 auf `2c4b5982`): `migrate_to_ram` wie Stock `hmm_block_cpu_fault_locked`
  (setup mit `fault_page` → `alloc_page` → Kopie Video→System → `migrate_vma_pages` → GPU-PTE weg + TLB über den Block
  in `zone_device_data` → `finalize`; RM-Lock per Trylock, belegt → `VM_FAULT_NOPAGE` wie Stock `NV_ERR_BUSY_RETRY`).
  Mit behoben: H4c-Abbruch nach gesetztem Ziel gibt es jetzt vor `finalize` zurück (`nv_rs_hmm_migrate_drop_dst`),
  sonst hätte `finalize` die unkopierte Gerätseite eingetragen. Schalter weiter aus. Nächster Schritt: H4e (Abbau,
  Host-Test Migration/Rückmigration, Einschalten), danach ein Kartentest, der noch nicht in `WIP_EVIDENCE.md` steht.
  H4e Teil 1 (`ce2e0e7c`): Gerätseiten beim Ende eines VA-Space zurückholen (`nv_rs_uvm_hmm_evict` vor `blocks_free`,
  `nv_rs_hmm_devmem_evict` wie Stock `uvm_hmm_unregister_gpu`/`uvm_hmm_pmm_gpu_evict_pfn`, `migrate_device_range`,
  Kopie, sonst Nullseite; wiederholt bis leer), leere Wurzelblöcke zurück, Gerätespeicher beim Entladen zurück;
  Schalter jetzt **Modulparameter `uvm_hmm_migration`, Standard aus**. H4e Teil 2 (`1615fe44`): Host-Test
  `test_hmm_migration` (11 Migrations-, 6 Vorab-Fälle, Reihenfolge und Sperren). Gate grün Run 49321743535 auf
  `b37ba1cd`. Nächster Schritt: Kartentest mit `uvm_hmm_migration=1` (Beschreibung für `wip-tools` an den Nutzer).
  Kartentest angelegt (Nutzer bat darum): **nvdiag 26** (`wip-tools` `c80633db`, hier gemergt). `nvt26` lädt mit
  `ga10x_replayable_faults=1 uvm_hmm_migration=1` (tty-Modus `hmmmig`), `nvt26n` ohne Migration (Gegenprobe,
  Archiv `nvrs-diag26-nomig`), `nvr26` aus dem Desktop, `nvd26` auf dem geladenen Modul oder unter Stock
  (`-stock`). `wip/hmm_migrate_check.py`: GPU schreibt zuerst, CPU liest; 8 CPU/GPU-Runden auf denselben Seiten;
  CPU zuerst, dann GPU; `munmap` mit Seiten auf der GPU; ein Kindprozess endet mit 64 MiB auf der GPU (Rückholung
  beim Abbau). INFO: belegter Grafikspeicher (`cuMemGetInfo`), Rücklesezeit. Danach `hmm_check.py` im selben
  Laden; Zusammenfassung `summary.txt` (hmm-ce-Zeilen, deferred faults, Xid, WARN, Taint, `nvidia-smi`).
  **Voraussetzung:** `pr/uvm-hmm-h4` in `wip-stuff2` gemergt und gebaut (Parameter `uvm_hmm_migration`), sonst bricht
  Fall 26 mit „Build ohne HMM H4“ ab. Beim ersten Lauf wird der Kernel-CE-Kanal (`HMM_CE`) zum ersten Mal gebaut:
  eine GPU, Health-Check vorher/nachher (macht der Fall).

- **HMM H4 an die andere Session übergeben** (Nutzer): Arbeit auf `pr/uvm-hmm-h4`, Gate über `review/uvm-hmm-h4`.
  Absprachen: zuerst Offline-Tests (HMM-Blocktabelle, Sequenzprüfung), dann H4 (Migration) aus OGKM 615; Abbruchpfad
  bei fatalen Faults (Xid 31) unverändert bis zum Stock-Vergleich `nvd24`; `-u`-Exportliste als Vereinigung auflösen.
  Diese Session lässt beide Branches in Ruhe.

- **`pr/modeset-bridge-615-v2` Merge-Konflikt mit master `cb9e2f66` (#1503):** nur Exportlisten
  (`src/nvidia/Makefile`, `tools/vm/build_guest_test.sh`); beide Seiten behalten, `rmapi_hbm_slot_reclaim` an
  master-Position. Merge-Commit `b666d709`; Review-Gate Run 49182825108 auf `review/modeset-bridge-merge-master`
  grün, `pr/modeset-bridge-615-v2` auf `b666d709` vorgespult und in `wip-stuff2` gemergt (bringt master `cb9e2f66`
  mit; Exportliste vereinigt). Gate `wip-stuff2` `7f553869` grün (Run 49183958068).

- **`nvtrest` ausgewertet:** mpv-Vulkan, VDPAU (`vdpau-copy`), Stress (Parity = Stock, glmark2, vkcube, 10
  X-Neustarts) belegt. Befunde: `total_mem` +0xF0000 über Stock (erwartet +0x30000, Rest unerklärt, §5 Heap-Lücke);
  glmark2 mit Vsync unbegrenzt (offen); CUDA+GL parallel lief wegen Skriptfehler nicht (behoben). `nv_mask` übersah
  JSON/strace (GPU-UUID in den Parity-JSONs): behoben. Nutzer ist jetzt unter Stock: `nvd24`, `nvd17` als Vergleich.

- **MTG Arena** (Proton/Vulkan) auf `b81865c4`: ~15 + ~30 min ohne Fehler (Angabe des Nutzers). Nutzer startet neu
  und führt `nvtrest` aus.

- **`nvtrest`** (wip-tools): Konsolen-Fälle 11, 14, 10 in einem Lauf mit einem Neustart, Archiv
  `nvrs-tty11-14-10.tar.gz`. Fall 15 entfällt dafür (nvdec ist über ffmpeg in Fall 17 belegt).

- **NVENC belegt** (nvdiag 17, zweiter Lauf: h264 51,6 / hevc 50,2 / av1 54,6 dB, byte-gleich mit Lauf 1). Noch neu zu
  belegen an der Konsole: 14 (VDPAU), 11, 10; dazu Stock-Vergleich `nvd24`/`nvd17` und MTG Arena.

- §8a: Entscheidungen des Nutzers eingetragen (Ort `tools/`, keine Konfigurationsdatei, sondern Erkennen und
  mehrere Fälle abdecken, Ausgabe Englisch). Bleibt Notiz.

- **Nebenprojekt Bring-up-Testsuite** als §8a aufgenommen (Wunsch des Nutzers). Fall 17: ffmpeg ist der Standard,
  mpv nur noch Ersatz ohne ffmpeg oder mit `nvd17 mpv` (`wip-tools` `ba2888f4`).

- **nvdiag 17 + ffmpeg:** NVDEC belegt (bitgleich mit Software, zwei Wege, Transcode). NVENC liefert alle Bilder,
  aber die PSNR-Messung war falsch (Zeitpaarung, ~31 dB auch verlustfrei); behoben (Index-Paarung, 40 dB). Nächster
  Lauf `nvd17` misst die NVENC-Qualität. Fall 16/17 maskieren jetzt vor der Konsolenausgabe.

- **Fall 17 + ffmpeg** (`wip/ffmpeg_check.sh`): NVDEC über `-hwaccel cuda` (Bilder bleiben im CUDA-Speicher, kein
  stiller Rückfall) und über `*_cuvid`, je Bild-MD5 bitgleich mit Software; NVENC h264/hevc/av1 auf testsrc2 1080p60
  (300 Bilder, PSNR >= 25 dB); Transcode NVDEC → hevc_nvenc. Ersetzt den mpv-zero-copy-Weg, den Void-mpv nicht kann.
  Logik mit Software-Codecs hier geprüft, GPU-Pfade nur auf der Karte. Läuft unter nvdriver und Stock (Vergleich).

- **nvdiag 17 grün** (UUID MATCH auf `b81865c4`; mpv nvdec nur Software, mpv-Build ohne CUDA, wie zuvor).
  `nv_mask` übersah UUIDs ohne Bindestriche (`uuid_check.txt`): behoben in `wip-tools`. Ältere Archive mit
  `uuid_check.txt` (Fälle 16/17) auf der Maschine des Nutzers nicht weitergeben.

- **hwmon belegt** (nvdiag 13 im Desktop, alte Fassung ohne srcversion, über die Sitzung `b81865c4` zugeordnet).
  Erster Lesezugriff weiter leer (`-ENODATA`), danach gültig, wie zuvor.

- **CUDA im Desktop belegt** (`nvd12` auf `b81865c4` grün). Fälle 12 und 13 schreiben jetzt die srcversion über
  `nv_env`. Offen bleibt aus dieser Runde nur der Stock-Vergleich `nvd24` (Xid-Zahl).

- **`nvd24` (wip-tools):** Fall 24 läuft auch unter Stock (Vergleichslauf, Archiv `nvrs-diag24-stock.tar.gz`) und
  schreibt `xid.txt` (Zahl der Xid-Zeilen, verschiedene FaultVAs, Zeilen nach Testende). Für den offenen Vergleich der
  106 Xid-31-Zeilen: im Stock-Desktop `nvd24`. Nutzer führt es bei Gelegenheit aus; derzeit auf nvdriver.

- **H3e belegt:** `nvt24` mit dem korrigierten `hmm_check.py` PASS, auch die Invalidierung nach `MADV_DONTNEED`.
  Offen: Xid-31-Zahl beim read-only-Abbruch gegen Stock (106 Zeilen, z. T. nach Prozessende); CUDA im Desktop
  (`nvd12`).

- **nvdiag 18 auf dem neuen Build grün** (Desktop, 3 Monitore, Vsync 144, OpenGL/Vulkan als gee): die Desktop-Zeilen
  in `WIP_EVIDENCE.md` §1 wieder „belegt“. Lief in derselben Sitzung wie `nvtall`; dessen Neustart hat der Nutzer
  mit Strg-C abgebrochen (gewollt). Offen bleibt: `nvt24` mit dem korrigierten `hmm_check.py` (dafür `git pull`,
  HEAD war noch `45208e15`), CUDA im Desktop (`nvd12`), Stock-Vergleich der Xid-31-Zahl.

- **`nvtall` auf dem neuen Build** (`b81865c4`, srcversion `9056297F…`): Fall 12 grün (H2 belegt, CUDA an der
  Konsole). Fall 24: HMM-Zugriffe, 10 Runden und read-only (700 wie Stock) richtig; 3 FAILs kamen vom Test
  (`MAP_SHARED`), korrigiert in `wip-tools` `afe0bb31`. Nächster Schritt: `nvt24` mit dem korrigierten Test (prüft dann
  die Invalidierung bei `MADV_DONTNEED` wirklich), danach `stage1` + `nvd18` im Desktop. Offen: Stock-Vergleich der
  Xid-31-Zahl beim read-only-Abbruch (54 Zeilen).

### 2026-12-13

- **nvdiag 18 lief auf dem alten Modul** (`02504067`, srcversion `2E71E326…`), nicht auf dem Build von `b81865c4`:
  zählt nicht als Neubeleg. `nv_env` warnt seitdem bei abweichender srcversion. Für 18 auf dem neuen Build: nach dem
  Neustart von `nvtall` auf der TTY `stage1`, dann im Desktop `nvd18`. Ein Monitor ist seit dem Hotplug-Test (19) aus.

- **`nvtall` (wip-tools):** `tty`/`reload` nehmen eine Fall-Liste; `nvtall` = 12 und 24 mit Replayable Faults,
  ein Laden, ein Neustart, Sammelarchiv `/home/gee/nvrs-tty12-24.tar.gz`. Danach in X `nvd18`. Gewünscht, weil der
  Nutzer direkt in die TTY startet und alles in einer Kette laufen lassen will.

- **`pr/modeset-bridge-615-v2` auf `03728262` vorgespult** (CodeRabbit zu `4ef7ac6d`): das Userspace-Mapping von
  NVKMS-Systemseiten bleibt cacheable wie der Kernel-vmap (`PAGE_KERNEL`); write-combined nur noch für BAR1/Vidmem.
  Abweichung vom Stock-Wortlaut (`drm_gem_mmap_obj`: WC), auf x86 wirkungsgleich (PAT hält RAM write-back), auf arm64
  kohärent. Review-Gate Run 49171454721 auf `review/modeset-bridge-cache` grün. Hier gemergt.

- **`wip-tools` angelegt** (Regel oben): `nvdiag.sh` mit `tty`-Ablauf (Laden, Prüfen, Fall, Archiv, Neustart),
  `help`, Stock-Fällen (`-stock`), `nv_helper`, Fall 10 jetzt `nvrs-diag10`; Fälle 12, 13, 17 packen selbst. Aliase
  neu: `nvt10/11/12/14/15/16/21/24`, `nvd12/13/17-20/22/23`, `nvhelp`; entfallen: `nvd11`, `nvd14`–`16`, `nvd24`,
  `nvdcheck`, `nvdall`, `nvstress`, `nv3`–`nv6`, `nvsddm`, `nvdbg`, `nvgreet`, `nvstrace`, `nvdisp` (Fälle 3–9 bleiben
  im Skript).

- **`wip/nvdiag.sh` und `wip/aliases` angelegt** (Stand des Nutzers). Korrigiert: Fall 24 (HMM H3e) schrieb nach
  `nvrs-diag18` und überschrieb damit Fall 18, jetzt `nvrs-diag24` mit `nv_pack` (UUIDs maskiert); `nvd24` rief Fall 18
  statt 24; `gputest` hatte den Pfad `/home/gee/nvdriver/bash tools/...`. Aliase rufen `$NVDIAG` im Repo.

- **Branch-Abgleich (alle `pr/*`, `review/*`, `fix/*` gegen `wip-stuff2`, per Patch-ID):** nichts fehlt hier.
  `review/modeset-bridge-615-v2-kms` (`749e77eb` = `68ff943e`, dazu die verworfene zweite Fassung von Makefile/Reload)
  und `review/m-ga10x-gmcapi-boot` (Stand vor dem Rebase) bleiben ungenutzt. `ca3ac437` (`NV_RS_EXTRA_ARGS`) liegt nur
  auf `fix/stage1-extra-args` und hier, **nicht** auf `pr/desktop-boot-615-v2` (Entscheidung des Nutzers: nicht vorspulen).

- **Integration in `wip-stuff2`** (Stände der anderen Sitzung): master `1f37320d` (#1505; Konflikt nur `rmapi/system.rs`,
  `kernel_clients` und `translating_iommu` beide behalten, wie im PR `dd1f7229`), dann `gsp-rpc-events-v2`
  `c0466c07` und `disp-event-actions-v2` (Inhalt schon hier über `e2203cb9`, leere Merges), `ga10x-gmcapi-boot-v2`
  (die neu aufgesetzten Commits `83a8eb46..ae1a016b` per `-s ours` eingetragen, inhaltlich = `5e6c8044..46d4a061`;
  danach nur `81847695` und `64a6fc57` neu), `rm-share-trace-v2`, HMM H1–H3 (nur master-Merges; `-u`-Liste vereinigt),
  `modeset-bridge-615-v2` bis `4ef7ac6d`. **Integrations-Fix `5c6680da`:** die 580-Bridge-Prüfung aus `0aba6d48` in
  `tools/reload_stage1.sh` gilt hier nur für die 580-Form; sonst hätte jeder 615-Reload (nvdiag 20) abgebrochen.
- **`pr/modeset-bridge-615-v2` auf `4ef7ac6d` vorgespult** (CodeRabbit-Runde zu `2a8bd408`): NVKMS-Systemseiten per PFN
  wie Stock (`vmf_insert_pfn(page_to_pfn(...))` auf `VM_IO | VM_PFNMAP`, write-combined; 615
  `nvidia-drm-gem-nvkms-memory.c:141-147`, `drm_gem_mmap_obj`), weil `vm_insert_page` anonyme Seiten eines
  UserPages-Imports ablehnt (SIGBUS); `tracked`/`kms_disowned` beim letzten GEM-Release unter `gem_lock` gelesen.
  Review-Gate Run 49167983635 auf `review/modeset-bridge-pfn` (`61a40943`) grün.

- **`pr/modeset-bridge-615-v2` auf `2a8bd408` vorgespult** (CodeRabbit-Runde zu `68ff943e`): PRIME/vmap-genutzter
  Systemspeicher überlebt das GPU-Entfernen (`disown_memory` im KMS-Modul, Freigabe ohne Gerät beim letzten GEM-Release);
  CPU-Fault fügt die Seite im SRCU-Abschnitt ein (`vm_insert_page`, `VM_MIXEDMAP`). Review-Gate Run 49162961574 auf
  `review/modeset-bridge-prime` (`d615b81e`) grün. Offen: Unbind-Test bei laufendem Desktop, voller 36/36-Gate vor
  Hardware-Lauf, REA/Parität (Maintainer).

- **`pr/modeset-bridge-615-v2` auf `dd1f7229`** (master `1f37320d`/#1505 gemergt; Konflikt nur in
  `src/nvidia/src/rmapi/system.rs`: `kernel_clients` (PR) und `translating_iommu` (master), beide behalten). Auf
  Wunsch vor dem Gate gepusht; Gate danach grün: Run 49160686758 auf `review/m-modeset-bridge-615-v2-b` (`c20ee063`:
  Merge + `review/general` + Testfix `32b066d1`). CodeRabbit-Antwort zu RMAPI-Mappings: Stock widerruft beim Entfernen
  auch nicht (`rm_notify_gpu_removal` postet nur `GPU_BIND_UNBIND`; Revoke nur bei Suspend/Dynamic Power), eGPU-Ausnahme
  nicht modelliert.

- **`pr/ga10x-gmcapi-boot-v2` auf `64a6fc57` vorgespult** (CodeRabbit: `post_alloc`-Parent-Lookup über den 0x28-Weg):
  `find_parent` verlangt Parent-Mirror des Aufrufers auf der GPU des neuen Objekts, sonst Binary-API-Objekt
  `INVALID_STATE`. Review-Gate Run 49159419132 auf `b1003016` grün (`review/ga10x-gmcapi-boot-v2-parent`: Fix,
  `review/general`, master-Testfix `32b066d1` gepickt). Rote Gates davor nur durch den master-Test
  `rmapi_close_invalidates_fast_nonstall_snapshot_before_gsp_route_teardown` (Fix nur im vblank-PR).
- **Modeset-Bridge (Major 1)**: DRM-Fix (KMS-Gerät beim GPU-Entfernen schließen, `nvidia_rs_drm.c`) als `68ff943e` auf
  `review/modeset-bridge-fix` über `0aba6d48` der anderen Sitzung (Makefile/Reload-Helfer); Review-Gate Run 49159417268
  auf `a555f0d7` grün, `pr/modeset-bridge-615-v2` auf `68ff943e` vorgespult.
  `review/modeset-bridge-615-v2-kms` verworfen (doppelte Makefile/Reload-Commits). Hardware-Test: Unbind bei
  laufendem Desktop.

- **master `d5e42949` gemergt** (#1181 nvkms TU106, #1422 Doku, #1445 gv100 perf). #1181 führt die nonstall-Tabelle
  je GPU (`NonstallAction::gpu`) und lässt `free_client` die Root-Mirror bei verweigertem Free für den Retry stehen.
  Auflösung in `gsp_route.rs`: die Tabellenfunktionen aus `gsp-rpc-events`/`disp-event-actions`
  (`subdevice_action`, `single_shot_done`, `clear_nonstall_actions_object`, `subdevice_action_fits`) filtern
  ebenfalls nach GPU; `gsp_forget_client_posts` nur nach bestätigtem Free. `-u`-Exportliste vereinigt.
  Dieselben Auflösungen je PR als Merge von master auf `review/m-*` (Gates: HMM H1–H3, modeset-bridge,
  rm-share-trace, gmcapi-boot, gsp-rpc-events, disp-event-actions und alle konfliktfreien PRs zusammen grün) und
  auf die PR-Branches vorgespult (Nutzer-OK).
- **vblank `32b066d1` vorgespult** (Review-Gate Run 49152209285 auf `18b88072` grün, gleicher PR-Baum plus
  `review/general`): master `0433e69f` im PR, damit das Gate den Merge-Baum prüft. `32b066d1` repariert den
  master-Test `rmapi_close_invalidates_fast_nonstall_snapshot_before_gsp_route_teardown`: seit #1181 meldet
  `free_client` ohne GSP-RM-Sitzung `INVALID_STATE` und `close` versucht es ein zweites Mal (Hook-Zähler 2).
  Nur das erweiterte Gate (`test_kernel_unit.sh`) fängt das; master-, `wip-stuff2`- und `review/m-*`-Gates laufen
  ohne Kernel-Unit-Tests. Nach `wip-stuff2` gemergt.
- **vblank `caddbd50`** (CodeRabbit: Flankentabelle erschöpft sich nach 32 GPU-IDs): nur eine Registrierung
  beansprucht einen Eintrag, die GPU gibt ihn beim Schließen ihres Interrupts (`ga10x_events::stop`) zurück;
  32 Einträge ≥ `ga10x::MAX_GPUS`. Test `a_removed_gpu_gives_its_entry_back`. Review-Gate läuft.
- **vblank `81b18c65`** (CodeRabbit: Kanal scheitert nach dem Legacy-Übergang, z. B. an subDeviceId): Stock legt die
  SYNC/ASYNC-Shares per `pRmApi->Alloc` als eigene RM-Objekte an; `Server::alloc` trägt nach gescheitertem Konstruktor
  jedes bewilligte interne Kind ein, dessen Parent existiert und das die Objektschicht noch hält
  (`Objects::keeps_internal_child`, Kanäle: lebender Share). Test
  `a_channel_refused_after_the_legacy_transition_leaves_the_shares_recorded` über den echten Konstruktor.
- **memset-Fix `e2203cb9`**: `NonstallAction` ist mit #1181s `gpu` 136 Bytes, `*e = EMPTY_NONSTALL_ACTION` wurde ein
  `memset`-Aufruf; Freigabe nur noch über `used`. Gleicher Fix `c0466c07` auf `review/m-gsp-rpc-events`.

- **vblank `3a2bee79` gemergt** (CodeRabbit-Runde zu `fa826ce7`; Review-Gate Run 49148221702): ein
  Kanal-Konstruktor, der eine bestehende Gruppe auf legacy umstellt, holt beide Share-Grants vor dem physischen Kanal.
  Reichte der Slab für zwei, nicht für drei, behielt die Gruppe Share-IDs, die der Server nie eingetragen hat.
  `reserve_internal_children` gibt jetzt das volle `INTERNAL_PER_REQUEST`-Budget oder keins; Test
  `internal_children_are_granted_all_or_nothing`.

- **Agent: HMM H3 (a-d) und `fix/stage1-extra-args` in `wip-stuff2` gemergt** (Gates grün: Run 49147047384 auf
  `2ca6f7c5`, Run 49147186018 auf `ca3ac437`). Konflikt nur in der `-u`-Exportliste (`src/nvidia/Makefile`), vereinigt;
  jeder Name ist im Objekt definiert. Gate für `wip-stuff2` (`ec857d06`) grün. Nutzer: H3e auf der Karte mit `nv1hmm` + Fall 18.

- **Agent: HMM H3d** auf `pr/uvm-hmm-h3` (`2ca6f7c5`, Gate angestoßen; H3c `f7da4112`+`191b7cd0` grün): pageable
  access an, solange eine GSP-RM-GPU ihren Replayable-Fault-Puffer registriert hat (`ga10x_replayable_faults=1`);
  sonst bleibt alles wie bisher. Dazu `fix/stage1-extra-args` (`ca3ac437`, auf `pr/desktop-boot-615-v2`, Gate
  angestoßen): `reload_stage1.sh` nimmt `NV_RS_EXTRA_ARGS`. H3e vorbereitet: Fall 18 + `hmm_check.py` (CUDA-Kernel auf
  `malloc()`/`mmap()`-Speicher, Invalidierung per `MADV_DONTNEED`, Schreibzugriff auf read-only). Merge nach
  `wip-stuff2` erst nach beiden grünen Gates.

- **Agent: HMM H3c** auf `pr/uvm-hmm-h3` (`f7da4112`, Gate angestoßen): Invalidierung wie Stock synchron — GPU-PTEs
  löschen, TLB-Invalidate übers VF-Register abwarten, dann DMA freigeben; keine Seitenreferenz. Alle Schreiber der
  VF-Invalidate-Sequenz (TLB-Flush, VF-Replay) unter einer Host-Spinlock, damit der Notifier ohne RM-API-Sperre
  flushen kann. Pageable Faults nur auf GSP-RM-GPUs. Weiter inert bis H3d (`reports/hmm-rea` §11.9).

- **vblank `fa826ce7` gemergt** (CodeRabbit-Runde zu `d1be14b7`; Review-Gate Run 49144997377 grün, inkl.
  `test_kernel_unit`, `audit`, `native_codegen`; PR vorgespult). `a76d6cac`: `Server::reserve_internal_children` hält
  vor dem Konstruktor leere Slots und Listenplatz für seine internen Kinder; ohne Platz bekommt er keine weiteren, ein
  bewilligtes Kind ohne Slot wird nicht mehr übersprungen, sondern das neue Objekt wieder freigegeben
  (`INSUFFICIENT_RESOURCES`). Vblank: `seen_edge` je Registrierung, jede Benachrichtigung verbraucht die gelesenen
  Flanken. `fa826ce7`: `VblankEdgeTable` mit Kernel-Unit-Tests; die Registrierung beansprucht den Eintrag ihrer GPU
  selbst (`vblank_edges_arm`, sonst abgelehnt), ohne Eintrag wird niemand benachrichtigt. Merge-Konflikt in
  `server.rs` mit `Resource::new` aus `wip-stuff2` aufgelöst.

- **Agent: HMM H3b Teil 2** auf `pr/uvm-hmm-h3` (`85092a1c`+`e70c8cbc`, Gate grün; Teil 1 `f38ac093`+`ac1f46f8` grün):
  Fault-Worker stellt Faults auf pageable Adressen zurück, `hmm_range_fault` ohne unsere Sperren unter `mmap_lock`,
  Abbilden mit Sequenzprüfung, Batch-Abschluss. Inert bis H3d (pageable access aus). Invalidierung hebt noch nicht
  auf (H3c, Sperrreihenfolge UVM-Lock vs. `nv_rs_hmm_lock` offen, `reports/hmm-rea` §11.8).

- **vblank `d1be14b7` gemergt** (CodeRabbit, zwei Architektur-Funde zu `2f881c70`; Review-Gate Run 49141785314 grün,
  PR vorgespult). (1) Jede Ressource reserviert beim Einfügen den Platz in der Pending-Free-Liste für so viele Einträge,
  wie die Ressourcentabelle Slots hat (`Server::alloc_resource_slot`, sonst `INSUFFICIENT_RESOURCES`); damit braucht kein
  Free (Teilbaum oder Client) mehr Speicher und lässt nichts aus, ein Device-/Subdevice-Free beendet eine
  NV9010-Reservierung darunter immer. Die eigene 1-Eintrag-Reservierung für NV9010 entfällt. Test
  `frees_need_no_allocation_and_leave_nothing_behind` ersetzt den Capped-Test. (2) Vblank-Flanken werden im harten IRQ
  je GPU und Head gezählt (`ga10x_events::VBLANK_EDGES`); eine Registrierung merkt sich den Stand beim Anlegen und bekommt
  nur spätere Flanken (`display::vblank_edge_reaches`). Merge-Konflikt in `server_tests.rs`: Capped-Block durch den der
  PR ersetzt, die wip-eigenen Share-Tests behalten.

- **Agent: HMM H3b Teil 1** auf `pr/uvm-hmm-h3` (`f38ac093`, Gate angestoßen, Ergebnis offen): Fault → VA-Space über
  den Instanzblock des registrierten Kanals (wie `uvm_parent_gpu_fault_entry_to_va_space`), `FaultMapResult::Defer`
  hält Replay/Cancel des Batches bis `complete_deferred`. Noch kein Mapper stellt zurück, Verhalten unverändert.
  Nächster Schritt: H3b Teil 2 (Kernel: zurückstellen, `hmm_range_fault` ohne unsere Sperren, abbilden, Replay).

- **Hotplug-Trace (615-4, DP-2)**, nur mit `gsp_route_trace=1`, ändert kein Verhalten: Zeilen für jedes
  `EVENT_POST_EVENT` von GSP-RM (Client, Event, Index, Daten; Liste, Status, Plug-/Unplug-Maske), für sein Ziel
  („for no event of nvdriver's“ oder „delivered“ mit Zahl der Kernel-Callbacks und OS-Event-Dateien), für die
  Übergabe der Masken an nvidia-modeset („hotplug -> modeset IRQ callbacks“), für die Parameter jedes
  Event-Allocs (Quelle, Notify-Index) und für jedes `NV2080_CTRL_CMD_EVENT_SET_NOTIFICATION` (Objekt, Event,
  Aktion; „not routed“ = von nvdrivers eigenem Server beantwortet, GSP-RM erfährt es nicht). Anlass: In nvdiag 19
  kam nach den sechs `0x7e`-Allocs von NVKMS kein `SET_NOTIFICATION` als Control an GSP-RM vor, obwohl NVKMS 615
  ihn direkt danach schickt (`nvkms-rm.c:2061-2077`, `NV2080_NOTIFIERS_HOTPLUG`, `ACTION_REPEAT`). Vermutung [ANN]:
  GSP-RM wird für Hotplug nie scharfgeschaltet. Nächster Lauf: nvdiag 19 oder 23 mit diesem Build.

- **nvdiag 18 [HW]** (`02504067`, Beleg in `WIP_EVIDENCE.md`): 3 Monitore 1920×1080 bei 144 Hz, OpenGL/Vulkan als gee,
  glxgears 144 FPS mit Vsync, vkcube, keine neuen RM-Fehler, Taint unverändert. Damit auf `wip-stuff2` neu belegt:
  Stage-1-Desktop, Vsync, OpenGL ohne root, A1-Bild. Weiter: nvdiag 19 (Hotplug).

- **`WIP_EVIDENCE.md` angelegt, Evidenz-Pflicht in §0** (Regel des Nutzers): Belege aus diesem Handoff und dem alten
  `wip-stuff`-Logbuch übernommen. Nach dem Neuaufbau vom 2026-12-12 sind auf `wip-stuff2` neu zu belegen: Compute-Trial
  615-1, H0, Stage-1-Desktop, Vsync, OpenGL ohne root, Stress, Proton. Belegt sind H2, hwmon, CUDA im Desktop,
  mpv-Vulkan, VDPAU/NVDEC. Desktop, Vsync und OpenGL ohne root deckt nvdiag 18.

- **HMM H3 geplant** (`pr/uvm-hmm-h3` `62e668ac`, gestapelt auf H2; `reports/hmm-rea` §11) [OGKM 615]: Stock bedient einen
  GPU-Fault auf eine `malloc()`-Adresse über einen HMM-VA-Block (2 MiB, `mmu_interval_notifier`) und `hmm_range_fault`,
  mit `mmap_lock` **vor** der VA-Space-Sperre. Unser H0-Worker hält beim Auslesen schon `nv_rs_uvm_lock` und die
  RM-Sperre; daher Fault-Service in zwei Phasen (unter unseren Sperren finden, ohne sie `hmm_range_fault`, danach mit
  Sequenzprüfung abbilden). Schritte H3a (Adapter, mm-Retainer), H3b (Defer + Dienst), H3c (Invalidierung, Abbau),
  H3d (einschalten, nur mit registriertem Fault-Puffer), H3e (Tests, Trial). Abweichung bis H4: Systemseiten werden
  entfernt abgebildet statt nach Vidmem migriert.

- **nvdiag 17 [HW, laufender Desktop]:** UUID CUDA = Vulkan (MATCH); NVDEC zero-copy scheitert, weil das Void-mpv ohne
  CUDA-Interop gebaut ist (kein `cuda-hwaccel`/`cuda-interop` in den Features). Damit laufen auf der Karte CUDA,
  OpenGL, Vulkan (vkcube, Proton, mpv), VDPAU und NVDEC-Dekodierung.

- **nvdiag 15 [HW]:** `nvdec-copy` dekodiert auf der GPU; zero-copy scheitert mit OpenGL und Vulkan gleich („Could not
  create device“), Semaphoren damit ausgeschlossen. Kernel-Trace durch Ringpuffer-Überlauf verloren; nvdiag 16 mit
  `dmesg -w` und UUID-Vergleich an den Nutzer.

- **nvdiag 14 [HW]:** VDPAU ☑ (`vdpauinfo`, `vdpau-copy` auf der GPU); NVDEC mit Vulkan „Could not create device“,
  libplacebo `sync import caps: 0x0`; nvdiag 15 an den Nutzer.

- **Dritter Lauf (nvdiag 11/12/13 auf `881639a3`) [HW]:** CUDA ☑ (`cuInit` 0, 9 Läufe rc 0), mpv-Vulkan ☑, H2 und
  hwmon wie zuvor ☑; beide Fehler hingen am fehlenden `/sys/module/nvidia_uvm` (`uvm_sysfs_compat=1`). VDPAU weiter
  Software: mpv nutzt EGL und lädt `libvdpau_nvidia` nicht [ANN: Interop braucht GLX]; nvdiag 14 an den Nutzer.

- **Karte (nvdiag 11/12/13 auf `1073d3dc`) [HW]:**
  - **H2 bestätigt:** `uvm_mm_check.py` alle 9 Prüfungen OK (`UVM_MM_INITIALIZE` 0 statt `0x10006`, zweites mm-File
    `0x40`, auf dem VA-Space-fd `0x17`, nach dem Schließen `0x5d`, Kindprozess endet mit offenem mm-File, 200
    Bind/Close-Zyklen); Taint 12288 vorher und nachher, kein D-Prozess. `pageableMemAccess` 0 (bis H3).
  - **hwmon (#1244-Runden) bestätigt:** erster Lesezugriff leer (Baseline), danach Temperatur/Leistung/Takt/P-State
    alle 5 s gültig, auch mit `hwmon_poll_ms=5000` (Beobachter); `temp1_max/crit`, `in0` `-ENODATA` wie erwartet.
  - **`cuInit` 999 gefunden:** libcuda prüft `access("/sys/module/nvidia_uvm/initstate")`, bekommt ENOENT, ruft
    `nvidia-modprobe -u` (endet mit 1, Stock-UVM ist maskiert) und öffnet `/dev/nvidia-uvm` nie. nvidia_rs hat dafür
    `uvm_sysfs_compat`, Stage 1 setzte es nicht. Fix `a4daa9e6` (Basis `5c2eb8f8`):
    (`reload_stage1.sh` und Boot-Hook laden mit `uvm_sysfs_compat=1`, der Hook prüft es bei geladenem Modul); Gate
    grün. Der Commit steht auf `pr/desktop-boot-615-v2` (dort ist kein PR offen; der Nutzer hatte ihn mit einem
    anderen Branch verwechselt) und zusätzlich auf `fix/stage1-uvm-sysfs-compat` (gleicher Commit); hier gemergt
    (`a59c5578`).
  - VDPAU (Software-Dekodierung) und mpv `vkCreateDevice` → `VK_ERROR_INITIALIZATION_FAILED` weiter offen; im Trace
    nur Display-Controls des X-Servers (`0x730291` → `0x31` 42×, `0x73136a` unbekannt 9×). Fall 11 mit strace für
    beide mpv-Läufe an den Nutzer; erst nach dem UVM-Fix erneut laufen lassen (beide könnten an UVM hängen [ANN]).
  - Nebenbefund: die erste Runde lief ohne geladenes Modul (Bridge in 580-Form gebaut); Fälle 11–13 brechen jetzt
    ohne `nvidia_rs` ab.

- **CodeRabbit-Fixes in `wip-stuff2` gemergt:** `pr/modeset-bridge-615-v2` `0c967d6b` (Konflikt nur in der `-u`-Liste:
  `modeset_retire_gpu` zu den H2-Exporten ergänzt) und `pr/gmc-vblank-v2` `46d136c0` (Runde 1 `b5cf25d3`: Callbacks
  als NV9010-Reservierung im RM-Namespace, Retire/Drain beim Teardown von Parent und Root, `NOT_SUPPORTED` ohne
  GA10x-Provider; Runde 2 `ed90b0a1`/`cd337277`: NV9010 nicht kopierbar wie Stock `resCanCopy_IMPL`, NVOS61-Remove
  gibt nur registrierte Callbacks frei; Runde 3 `46d136c0`: Drain wartet auf die Generation der Registrierung, nicht
  auf den Slot). Review-Gates [OFF] grün: modeset-bridge Run 49111502053, vblank Run 49115226977, GitHubs Merge-Commit
  für #1481 (`49f586c4`) Run 49116430696. Runde 4 `2a45a987` (NV9010-Handle gegen gsp_bringup-Objekte in beide
  Richtungen: `refuse_modeset_reserved_handle` vor `forward_escape`, `reserve_modeset_object` prüft `classes`) nach
  grünem Review-Gate (Run 49117649716) ebenfalls hier gemergt. Danach `f3c2302b`: beide Prüfungen in den Core
  (`ControlNode::reserve_cpu_object`, `refuse_forward_onto_reservation`) mit Test
  `cpu_reservation_handle_is_unique_across_the_forwarded_path` (beide Reihenfolgen, RM_ALLOC und RM_DUP_OBJECT), weil
  CodeRabbit einen HW-Test verlangte, den eine einzelne GPU nicht herstellen kann (braucht GA10x-Route + gsp_bringup in
  einem Client); Review-Gate Run 49119484226 grün. Danach `62e138fa`: Reservierung nimmt vorab Platz in der
  Pending-Free-Liste (`Server::reserve_free_order`), `free_placeholder` meldet `NO_MEMORY` statt OK, wenn das Objekt
  blieb, Rollback-Status wird getract statt verworfen; Review-Gate Run 49122010681 grün. Danach `0e9a022d`: ein Free
  wartet nur auf Callbacks des freigegebenen Objekts bzw. Teilbaums (Vorfahren je Registrierung bei der Allokation
  gemerkt), nicht mehr auf alle des Clients; Review-Gate Run 49123938707 grün. Danach `270e84ee` (NVOS61-Remove ohne
  Callback und Callback-Free wählen exakt, Handle 0 nie) und `fed16382` (Selektor als
  `nv_rs_core::gpu::display::vblank_drain_selects` mit Regressionstest); Review-Gate Run 49126367214 grün, GitHubs
  Merge-Commit `aab856fb` Run 49127800144 grün. Danach `6b3365bc`/`b8e22fc4`: Reservierung wird mit `KernelOs` und den
  Live-Engines freigegeben (`free_placeholder_with`), damit ein `0x78`-Event darunter wie in Stock (Event-Parent
  beliebig, `event_api.c:45ff`) seine Aufrufe gecancelt bekommt; Test `cpu_reservation_free_cancels_kernel_events_beneath_it`;
  Review-Gate Run 49130229170 grün (der erste Lauf war rot: Test-OS unvollständig). Danach `a29038aa`: ersetzt das
  wieder — die NV9010-Reservierung nimmt keine Kinder (`server::is_childless_class`: Alloc, Dup, GSP-Mirror und ein an
  GSP-RM weitergeleitetes RM_ALLOC/RM_DUP_OBJECT mit ihr als Parent → `INVALID_OBJECT_PARENT`), die Freigabe ist wieder
  ein Blatt-Free ohne OS-/Engine-Seite, also kein Cancel-Wait unter den RM-Locks und keine unvollständige Free-Order.
  Bewusste Abweichung: Stock erlaubt Events unter VblankCallback, kein Stock-Aufrufer nutzt das. Test
  `cpu_reservation_takes_no_children`; Review-Gate Run 49133393218 grün. Danach `2f881c70`: auch `import_resource`
  (FD-Import) und `alloc_internal_resource` lehnen einen NV9010-Parent ab; ein Client-Free ohne Platz in der
  Pending-Free-Liste gibt alle Ressourcen des Clients Blatt zuerst frei (`destroy_unlisted`, auch als Netz nach jedem
  Client-Free), sonst sah ein späterer Client mit demselben Handle sie wieder; Test
  `client_free_without_list_room_leaves_nothing_for_a_reused_handle`; Review-Gate Run 49136340607 grün. **HW:** `nvstartx` + glxgears mit
  vsync; mit `gsp_route_trace=1` erscheinen `vblank cb alloc refused`/`vblank cb add refused` nur bei Ablehnung.

- **Gate `wip-stuff2` grün** auf `0abcb7e8` (mit H2), Abschnitt 3 nachgetragen. Nächster Schritt für H2: Lauf auf der
  Karte (`cuda_basic` / Compute-Trial, `UVM_MM_INITIALIZE` = 0 im Trace).

- **H2 in `wip-stuff2` gemergt** (`07723036`): Gate auf `pr/uvm-hmm-h2` grün nach `ff59c562` (der erste Lauf war rot:
  der Shutdown-Test griff auf private Teile von `VaSpace` zu, und vier `KernelFile::ioctl`-Testaufrufe hatten
  `mm_live` nicht). Konflikt nur in der `-u`-Liste (Bridge-Exporte hier, drei `uvm_file_mm*`-Exporte von H2;
  Vereinigung). Gate für `wip-stuff2` angestoßen, Ergebnis vom Nutzer (ein erster Dispatch lief versehentlich noch
  auf dem alten Kopf `06678711`, sein Ergebnis zählt nicht). **HW:** nach dem Merge `cuda_basic` bzw. ein
  Compute-Trial: libcuda 615 muss `UVM_MM_INITIALIZE` vor `REGISTER_GPU_VASPACE` aufrufen (Stock verlangt das
  auch); im Trace `UVM_MM_INITIALIZE` mit Status 0 statt `0x10006`.

- **HMM H2 auf `pr/uvm-hmm-h2` (`e45541df`, gestapelt auf `pr/uvm-hmm-h1`), Gate angestoßen** [OGKM 615 `uvm.c`,
  `uvm_va_space_mm.c`]: `HMM_SUPPORT.va_space_mm = true`. `UVM_INITIALIZE` hält das erzeugende mm (`mmgrab`),
  `UVM_MM_INITIALIZE` bindet es nur mit `mmget_not_zero` (sonst `PAGE_TABLE_NOT_AVAIL`) und hält das VA-Space-File
  (`fget`); Schließen des mm-Files → `VaSpace::mm_shutdown` (keine Registrierungen mehr, alle Kanäle gestoppt und
  gelöst, mm RELEASED), dann `mmdrop`/`mmput`/`fput` ohne Sperre. Danach `REGISTER_GPU` → `PAGE_TABLE_NOT_AVAIL`,
  `REGISTER_CHANNEL` → `INVALID_STATE`. `bind_mm` ersetzt die zwei Kopien der `MM_INITIALIZE`-Entscheidung
  (`File`/`KernelFile`), `status::IN_USE` neu. Erwartet auf der Karte: `UVM_MM_INITIALIZE` = `NV_OK` wie Stock;
  `UVM_PAGEABLE_MEM_ACCESS` bleibt 0 bis H3. Offen bis H3: Fault-Puffer-Flush, Warten auf Retainer,
  `UnsetPageDirectory` beim Shutdown. Abweichung vom Plan: kein eigenes `hmm_adapter.c`/Mock, die Referenzen hängen
  am UVM-File-Handle in `uvm_node.c`.
- Der alte #964-Konflikt (v1-Branch) wird nicht mehr gelöst: der Branch ist auf dem Fork gelöscht, #964 zeigt noch auf
  `42d3dfc3`; Ersatz ist `pr/gsp-rpc-events-per-release-v2`.

### 2026-12-12

- **`wip-stuff2`: noch drei `memcpy` in `ga10x_objects.rs`**, nur in der Kombination: der Kanal-Eintrag `Chan` ist mit
  den Feldern mehrerer Branches 144 Bytes groß, einzeln bleibt jeder darunter. `chan_release`, `rc_target` und
  `rc_write_notifier` lesen jetzt nur die Felder, die sie brauchen (`write_notification` nimmt `ErrNotifier`).
  Lokal geprüft mit `make -C src/nvidia` + `objdump` (0 `memcpy`, 0 GOT). Sonst: ganze Einträge nicht per Wert kopieren.
- **#1206 / `pr/rm-share-trace-v2` (`1a81692a`):** Die Share-Arrays (2 × 16 `u32`) machten `Resource` 168 Bytes groß;
  jede Kopie wurde ein `memcpy`-Aufruf (12 Stellen), den `check_kernel_module.py` ablehnt, deshalb war `wip-stuff2`
  rot. Die PID-/Client-Ziele liegen jetzt in einer eigenen Tabelle `Server::share_targets`; Verhalten unverändert
  (16 je Art, Plain-Share setzt zurück, Compose-Grant auf voller Liste nimmt tote Clients oder gibt
  INSUFFICIENT_RESOURCES vor jeder Änderung). Neu: NO_MEMORY, wenn die Tabelle nicht wachsen kann. #1206 bleibt
  nötig: ohne ihn scheitert der sddm-Greeter (`X_GLXMakeCurrent`/`BadAlloc`, FIELD-REPORT 615 Punkt 4).
- Regel „Tests immer über den Build gate“ in §1 aufgenommen.
- **CI für Branches:** Der Build-Gate (`build.yml`) läuft per Push nur auf `master`. Für alle anderen Branches wird er per
  `workflow_dispatch` angestoßen (`gh api -X POST repos/Lolzen/nvdriver/actions/workflows/build.yml/dispatches -f
  ref=<branch>`), ohne Änderung an den Workflow-Dateien. Ergebnis der ersten Runde: grün waren
  uvm-map-confirmed, gmc-vblank, ga10x-gmcapi-boot, fb-heap, desktop-boot-615, uvm-hmm, uvm-hmm-h1, guideline,
  console-mem-size und modeset-bridge (nach dem Merge von Upstream-`master` wegen eines Konflikts in
  `build_guest_test.sh`, `2bd4de8c`). Rot waren #964-v2, disp-event-actions und hwmon, behoben in `a5574852`,
  `d5aee4e8` und `48a8a38e`:
  - #964-v2: `fw::nv2080_to_rm_engine_type`.
  - Upstream-Tests verlangen jetzt `open_items == 0`. Die 8 Punkte des 620-Reports (3 Referenzfunktionen, 4
    RPC-Handler, Crash-Buffer-Request) sind gegen OGKM 615/620 geprüft und in `620.85.02/reviewed.json`
    eingetragen; keiner braucht Code.
- `pr/rm-share-trace-v2` sitzt auf #1206, und #1206 kollidiert inzwischen selbst mit Upstream-`master`: wartet auf den
  Upstream-Autor. Diese Basis hat außerdem kein `workflow_dispatch`.
- `wip-stuff2`: Upstream-`master` `c1121e07` und die korrigierten Branches gemergt.
- **HMM H1** auf `pr/uvm-hmm-h1` (gestapelt auf `pr/uvm-hmm-v2`) und in `wip-stuff2` gemergt. Konflikt nur in der
  `-u`-Exportliste (`src/nvidia/Makefile`, `uvm_set_module_config`). Korrektur in `reports/hmm-rea` §2:
  `UVM_CAN_USE_MMU_NOTIFIERS()` ist in 615 nur `CONFIG_MMU_NOTIFIER`.
- `master` steht jetzt auf `c1121e07` (18 Upstream-Commits nach `6a82d2f0`, ohne Berührung von UVM/HMM). Die v2-Branches
  basieren weiter auf `6a82d2f0`; außer modeset-bridge (Konflikt) mergen alle konfliktfrei.
- v1-Branches vom Nutzer gelöscht. `pr/gmc-compute-mode-host` (`828e7b63`) ist durch #1308 überholt und kann auch weg.
- **Alle v2-Branches in `wip-stuff2` gemergt** (je ein Merge-Commit, Reihenfolge wie Tabelle 2.1; `pr/rm-share-trace-v2`
  bringt #1206 mit). Konflikte: Profildaten hwmon/#964 (`references.json` als Vereinigung, Digest in `facts.json`
  neu, Reports und Profile neu erzeugt, 620/621 `open_items: 8`); GSP-only-Klassenliste (`0x2082` aus
  #863-v2 + Prädikate aus #1006-v2); #1206 auf `master`s `validate_dup`/`commit_dup` gesetzt (Zielclient an
  `may_share_from`, Nicht-kopierbare Klassen bleiben abgelehnt, `Resource`-Literale mit `shared_pids`/`shared_clients`).
  Danach: #1217 als Merge (`04d5d48c`, konfliktfrei); Referenz `serverFreeResourceRpcUnderLock` in die drei
  `references.json` (aus `wip-stuff` `aed63ede`, Digest und Profile neu, `open_items` bleibt 8); #1205 schlank auf
  #964 portiert (`cb3bde23`, siehe 2.1). Sonst fehlt aus `wip-stuff` nichts Sinnvolles: die Desktop-Override-Commits
  `9e0a88a8`/`1f60a613` wurden später wieder entfernt.
- Die alten v1-Branches löschen kann diese Sitzung nicht (Proxy verweigert Löschen, HTTP 403); Köpfe vor dem Versuch:
  `pr/desktop-boot-615` `a4818504`, `pr/disp-event-actions` `1f775cdf`, `pr/fb-heap-gmc-stock-reserve` `a5d711a3`,
  `pr/ga10x-gmcapi-boot-review-fixes` `c7c0345a`, `pr/gmc-console-mem-size` `d9fb1c99`, `pr/gmc-hwmon` `748e9a00`,
  `pr/gmc-vblank-trace` `5e7aebc6`, `pr/gsp-rpc-events-per-release` `42d3dfc3`, `pr/modeset-bridge-615` `88e8d626`,
  `pr/uvm-hmm` `2871a630`, `pr/uvm-map-confirmed` `12ab5610`, `pre-guideline-cleanliness-cleanup` `2bfafb10`.
- **Alle PR-Branches neu geschnitten** (Tabelle 2.1, je ein Commit auf `master` `6a82d2f0`, zwei gestapelt);
  `pr/gmc-compute-mode-host` entfällt (#1308). Keine Offline-Checks mehr lokal (GitHub-Action); auf die alten
  PR-Branches wird nicht gepusht.
- **`wip-stuff2` angelegt** von `master` `6a82d2f0`. Bestandsaufnahme gegen `wip-stuff`: in `master` gemergt sind die
  PRs aus 2.1 „Schon in `master`“; neu zu schneiden sind die Branches der Tabelle 2.1. Die überflüssigen Branches
  (`pr/fb-probe-hold-device`, `pr/interleave-gsp-not-supported`, `pr/trial-health-driver-tasks`,
  `pr/field-report-rtx4090-615`, `pr/rm-share-type-client`, `claude/wizardly-clarke-rpxi5l`) hat der Nutzer gelöscht.
- Diese Datei neu geschrieben: nur noch gültige Befunde aus `wip-stuff`; das alte Logbuch bleibt dort.
