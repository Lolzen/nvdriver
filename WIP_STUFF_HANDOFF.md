# `wip-stuff`: Stand, Befunde und Plan bis zum Spielen

Gilt **nur für den Branch `wip-stuff`** im Fork `Lolzen/nvdriver`. Diese Datei ist der Einstieg für jeden Agenten, der
hier weiterarbeitet.

| | |
|---|---|
| Zuletzt aktualisiert | 2026-12-10 |
| Kopf von `wip-stuff` (Code) | `c97cb8d5` (Cherry-Pick `pr/modeset-bridge-615` `88e8d626`: später Close ohne Open dieser Registrierung gibt nichts frei); davor `6184ce80` (Cherry-Pick `pr/gmc-compute-mode-host` `828e7b63`: Compute-Mode-Reservierung auf der CPU-RM-Seite); davor `a0da141e` (Cherry-Pick `pr/gmc-hwmon` `a4acc659`, #1244: Neustart des Beobachters dokumentiert); davor `3f228aee` (Cherry-Pick `0071e419`, #1244: Beobachter-Takt, Leermasken-Fallback); davor `6dcb7c52` (Cherry-Pick `9d1ac934`, #1244 Runde: RUSD-Frische, Live-Limits, Objekt-Fallback); davor `f577731d` (Cherry-Pick `pr/trial-health-driver-tasks` `270c3023`, #1247). Ältere Köpfe stehen im Logbuch (Abschnitt 9); welcher PR-Kopf wie in `wip-stuff` steckt, in Abschnitt 2.1 |
| Basis `upstream/master` | zuletzt gemergt `7f9cbe7d` (#1221); aktuelles `upstream/master` `f2ccce07` ist 3 Commits weiter (#1176, #1194, #1220), noch nicht gemergt (Stand 2026-12-10) |
| Nächster Schritt | **Stand 2026-12-10 abends:** Stage 1 unter 615 auf der RTX 4090 läuft als Desktop [HW]: X und sddm mit Composition Pipeline, drei Monitore, Vsync 144 Hz (NV9010-Fix), OpenGL ohne root, Vulkan (vkcube, MTG Arena über Proton ~30 min), hwmon über RUSD (sensors: Temperatur, Leistung, Limit). **Nutzer:** nach `git pull` und `make modules` + `make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09` einmal `nv1` prüfen (Neuladen arbeitet mit privaten Kopien und verlangt eine Signatur; ohne MOK-Schlüssel `NV_RS_ALLOW_UNSIGNED=1` in nvdiag Fall 1); `sensors` einmal und mit `watch -n5` prüfen (#1244-Runde); dann Diagnose-Fall 11 (CUDA `cuInit` 999, VDPAU, mpv/libplacebo-Vulkan). **Agent:** nach Fall 11 die CUDA-Ursache; `upstream/master` (3 Commits) und die neuen Köpfe von #1096 und #1218 nachziehen. **PRs:** offene eigene Upstream-PRs und noch nicht eingereichte Branches stehen in Abschnitt 2.1 (Spalte „Upstream-PR“) |

## 0. Pflege dieser Datei (Pflicht)

- **Nach jedem Arbeitsschritt auf `wip-stuff`:**
  - im selben Commit den Kopfblock oben, die Statusspalte in Abschnitt 5 und das Logbuch (Abschnitt 9) nachziehen;
  - was erledigt ist, abhaken; was sich als falsch herausstellt, korrigieren statt danebenschreiben.
- **Wenn ein integrierter PR einen neuen Kopf hat oder upstream gemergt wurde:** Tabelle in Abschnitt 2 aktualisieren.
- **Evidenz getrennt halten** (AGENTS.md §1.3):
  - **[HW]** auf der Karte des Nutzers gelaufen;
  - **[OFF]** offline geprüft (Tests, Build, Gate);
  - **[OGKM]** aus dem Quellcode der Open-GPU-Kernel-Module abgeleitet;
  - **[ANN]** Annahme, noch nicht belegt.
- **Diese Datei geht nie in einen Upstream-PR:** `wip-stuff` ist ein Integrationsbranch zum Testen.

## 1. Schnellstart für einen neuen Agenten

```bash
cd /home/user/nvdriver
git fetch -q origin wip-stuff
git fetch -q https://github.com/nvdriver/nvdriver master:refs/remotes/upstream/master
git switch wip-stuff || git switch -c wip-stuff origin/wip-stuff
git log --oneline -1                      # mit dem Kopf oben vergleichen
git rev-list --count wip-stuff..upstream/master   # >0: Upstream ist weiter, Abschnitt 2.2
```

Lesen, in dieser Reihenfolge:
1. `AGENTS.md`, `CLAUDE.md` (Hardware- und Merge-Regeln, Dublettenregel §4);
2. diese Datei;
3. `reports/pr-plan-handover-2026-12-09.md` auf `series-cleanup`: PR-Serie und Arbeitsregeln im Detail
   (`git show origin/series-cleanup:reports/pr-plan-handover-2026-12-09.md`);
4. `HANDOFF.md`, `docs/PARITY_AND_UNLOCKS.md`, `docs/DRIVER_PROFILES.md`, `docs/GSP_EVENTS.md`.

### Arbeitsregeln (Kurzfassung; vollständig in der Übergabe von `series-cleanup`, Abschnitt 3)

- **Sprache:** Antworten an den Nutzer auf Deutsch.
- **Tests:** Keine Testsuiten ausführen; das macht der Nutzer. Erlaubt sind:
  - `cargo fmt --all -- --check` und `cargo clippy --workspace --all-targets -- -D warnings`;
  - `cargo test --workspace --no-run`;
  - `make -C src/nvidia NV_RS_KERNEL_IBT=1`;
  - `python3 tools/check_kernel_module.py kernel-open/nvidia/nv-rust.o_binary --object-only`, danach
    `git checkout -- reports/kernel-module-codegen-validation.json`;
  - `python3 tools/driver_profile.py generate --check`.
- **Hardware:** Keine Hardware-Aktionen durch den Agenten: kein Neustart, kein GPU-Reset, kein mmiotrace. Alle Läufe
  auf der Karte macht der Nutzer.
- **Treiberlogik nie raten:** Ohne REA MCP dient der Stock-OGKM-Quellcode als Beleg, und das wird offen gesagt.
- **Pushen:**
  - auf `wip-stuff` nur auf Auftrag des Nutzers;
  - nie Force-Push ohne ausdrückliches OK;
  - nie auf PR-Branches, die der Nutzer für „clean für CodeRabbit“ erklärt hat.
- **PRs:** Kein PR ohne Auftrag.
- **Commit-Trailer:** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` und
  `Claude-Session: <eigene Session-URL>`. Keine Modell-IDs; die E-Mail des Nutzers bleibt privat.
- **Captures enthalten die GPU-UUID:** nie in PRs anhängen.

## 2. Aufbau des Branches

`wip-stuff` = `upstream/master` bis `7f9cbe7d` (#1221) plus die unten stehenden PRs, je als Merge-Commit oder (seit
der Divergenz-Entscheidung vom 2026-12-10, Abschnitt 2.2) als Cherry-Pick, plus Integrations-Fixups (z. B. `84ecb421`,
rustfmt in `rmapi_engine.rs` und `uvm_interface_ffi.rs`). Stand 2026-12-10: Kopf `615c33ba` (Code `6dcb7c52`).

### 2.1 Integrierte PRs

| Upstream-PR | Inhalt | Kopf (in `wip-stuff`) | Fork-Branch / Autor | Merge-Commit |
|---|---|---|---|---|
| #863 | Review-Fixes GMCAPI-Bootpfad (NV2082-Allokation, Core-Resume-Deadline, Binary-API-Objekte, EOPNOTSUPP-Fixture, Firmware-Prüfung über `userspace_init_fs`) | `56cef886` | `pr/ga10x-gmcapi-boot-review-fixes` (wir; im Fork 168 hinter master, hier per Merge aufgelöst) | `20d4f82e`, `8e32c8f8` |
| #964 | GSP-RPC-Schnittstelle und Events je Release (POST_EVENT nach `bNotifyList`, Hotplug 1 statt 0x70, RC-Events, GOT-Gate, `tools/gsp_rpc_profile.py`, `profile/v*/rpc.rs`) | `42d3dfc3` | `pr/gsp-rpc-events-per-release` (wir) | `d2a0060e` |
| #980 | UVM-Mappings erst nach bestätigtem Erfolg, Rollback, VA-Cursor, Maxwell-v1-Tabellen | `84f21441` | `pr/uvm-map-confirmed` (wir) | `b2644b14` |
| #1006 | Dubletten aus der Zeit vor §4 | `2bfafb10` | `pre-guideline-cleanliness-cleanup` (wir) | `e71b56ba` |
| #1197 | `/sys/module/nvidia`-Symlink: wie Stock auch bei `--unbind` nicht anlegen (`compat_chardev_major=1`) | `d2e2139d` | `pr/compat-sysfs-nvidia-link` (wir) | Cherry-Picks `149ecbd5` (aus `3c185b8d`), `eaaf694d` (aus `d2e2139d`) |
| #1198 | `subDeviceId` innerhalb von `DRF_MASK` annehmen wie 615 `kchannelConstruct` | `f034243e` | `pr/gmc-subdevice-id-mask` (wir) | Cherry-Pick `da7573d2` |
| #1199 | Modeset-Bridge für die Stock-`nvidia-modeset.ko` eines Treiberprofils (615-Form: `reset_aware`, `is_soc_disp`, Version je Profil; 615-3a) | `66053ef9` | `pr/modeset-bridge-615` (wir) | Merge `809be5f9`, danach Cherry-Picks bis `8e690f20` |
| #1200 | Stage-1-Desktop (`install_desktop_boot.sh`, `reload_stage1.sh`) je installiertem Release 580.x/615.71.09, gemeinsame Regel `tools/desktop_release.sh`; Signaturpflicht mit `NV_RS_ALLOW_UNSIGNED`, private Kopien (615-4) | `a4818504` | `pr/desktop-boot-615` (wir) | Merges `90fd8436` u. a., danach Cherry-Picks bis `5ecdd551` |
| #1244 | hwmon aus dem RUSD-Puffer im GMCAPI-Modus (Kernel-Maske beim Link, Frische je Sektion, Live-Limits, periodischer Beobachter im Adapter, Objekt-Fallback) | `a4acc659` | `pr/gmc-hwmon` (wir) | Merge `afdea3ef`, danach Cherry-Picks `d7ff9e5d`, `6dcb7c52`, `3f228aee`, `a0da141e` |
| #1245 | SET_INTERLEAVE_LEVEL: GSP-Fehler → NOT_SUPPORTED wie Stock (615-2) | `b27f61a7` | `pr/interleave-gsp-not-supported` (wir) | `4051a09b` |
| #1246 | Trace, warum GSP-RM eine GA10x-Kanal-Allokation ablehnt | `601aa9d7` | `pr/gmc-channel-refusal-trace` (wir) | Cherry-Pick `344c1234` |
| #1247 | Trial-Skript: Gesundheitsprüfung zählt nur Treiber-Tasks (f2fs-Fehlalarm), Stacks hängender Tasks, maskierte Namen | `270c3023` | `pr/trial-health-driver-tasks` (wir) | Merge `c9071814`, danach Cherry-Pick `f577731d` |
| #1248 | FB-Sonde öffnet `/dev/nvidiaN` vor ATTACH_IDS/ID_INFO_V2 (615-2) | `c6306e05` | `pr/fb-probe-hold-device` (wir) | `a50166e1` |
| – (PR noch nicht geöffnet) | NV9010_VBLANK_CALLBACK als Vblank-Callback, Parametergröße aus der Klasse (Vsync 144 Hz [HW]) | `d1c866c3` | `pr/gmc-vblank-trace` (wir) | Cherry-Picks `11eeff6d`, `29f9f7c5` |
| – (PR noch nicht geöffnet) | Compute-Mode-Reservierung (`0x20800145`/`0x146`) und Regel-Abfrage (`0x131`) auf der CPU-RM-Seite wie Stock; Regeln (`0x130`) an GSP-RM und nach dessen OK lokal | `828e7b63` | `pr/gmc-compute-mode-host` (wir) | Cherry-Pick `6184ce80` |
| – (PR noch nicht geöffnet) | HMM: Architektur-Abbildung (`reports/hmm-rea/`), H0 (Replayable Faults auf AD10x, Code `342ceb62`, Trial-Notizen `19af9e6c`); später H1–H4 | `19af9e6c` | `pr/uvm-hmm` (wir) | `7bec34f4` (Code), `f40a2ca2` (Doku) |
| – (PR noch nicht geöffnet; Konflikt mit `master` in `rmapi_node.c`, #1104) | Konsolengröße an GSP-RM wie Stock (`NVGMC_SI_CONSOLE_MEM_SIZE`, 615-2, Heap-Lücke) | `d9fb1c99` | `pr/gmc-console-mem-size` (wir) | Merge (Logbuch 2026-12-09) |
| – (PR noch nicht geöffnet; Konflikt mit `master` in `ga10x.rs`) | Reserve-Heap der CPU-RM wie Stock: 64-KiB-Big-Pages, User-Register-Access-Map (615-2, Heap-Lücke) | `a5d711a3` | `pr/fb-heap-gmc-stock-reserve` (wir) | Merge (Logbuch 2026-12-09) |
| – (PR wartet auf #964, gestapelt auf `42d3dfc3`) | NvDispApi `0xc3700901` EVENT_SET_NOTIFICATION CPU-seitig wie Stock, Aktionen für RG_SEM/WIN_SEM bei der Auslieferung (615-3b) | `1f775cdf` | `pr/disp-event-actions` (wir) | Merge (Logbuch 2026-12-09) |
| #1122 | UVM: `UVM_INIT_FLAGS_DISABLE_PAGEABLE_ACCESS` für R610+-Clients | `7b9986ae` | ChrisMythos | `f5dafd3d` |
| #1025 | gsp_route: Channel-Groups vor dem Gerätespeicher in GSP-RM freigeben | `d79456d2` | Brian Kelley | `db5679b2` |
| #1104 (in `master` gemergt als `33d6f785`) | PCI/ReBAR: BAR1/BAR3 nach 64-bit-BAR0, Rollback, `PCI_COMMAND`; VFIO-VM-PCI-Loch | `9bc83788` | GrowDev1 | `77468172`; über `master` `7f9cbe7d` ebenfalls enthalten |
| #390 | UVM: 2-MiB-PTE vor einem 4-KiB-Schreibzugriff aufteilen | `ed299c06` | ChrisMythos | `b1daab54` |
| #1081 | gsp_rpc: RM-Header-Encode/Decode teilen | `f335fb55` | packysauce | `17d98adb` |
| #1096 (**neuer Kopf `fbbcb17f`, nicht nachgezogen**) | gpu/nvkv: GMCAPI-Header mit gsp_rpc teilen | `80378667` | packysauce | `db7aea2e` |
| #1011 | hwmon/rmapi: Gültigkeit von `0x2080_a097` (Auslastung) über `samplingPeriodUs`; `in0_input` (Kernspannung) über `0x2080_b201`/`b202` | `63b3ca14` | Anis Abdellatif | `ecc297f2` |
| #1217 | ga10x: Warten auf den FB-Flush zeitlich begrenzt (100 ms) statt 1000 Lesezugriffe | `0061dff8` | upstream | `d696d5ae` |
| #1215 | rmapi: Wurzeln der hochprioren Freigabe erst sammeln, dann freigeben (Panic in `free_channel_groups_first` beim Ende eines CUDA-Prozesses) | `0302432d` | upstream | `30632fb4` |
| #1218 (**neuer Kopf `f64dec0f`, nicht nachgezogen**) | rmapi: Event-Registrierungen fallen weg, wenn ihre Quelle freigegeben wird (neu: in einem Durchgang) | `28d53ecd` | upstream | `eb7043ea` |
| #1205 | gsp_route: NVA06F `GET_CONTEXT_ID` / `SET_ERROR_NOTIFIER` host-seitig (615-Tabelle: Flags 0x109 / 0x8, ohne ROUTE_TO_PHYSICAL) | `f16d970a` | upstream | `634d47d9` |
| #1226 (per Cherry-Pick, kein Merge) | 620-Profil: `gmcapiDispatch`, 620-Anfragegrenze (nur ab 620, `DriverProfile::major`), vier neue GMCAPI-Kommandos, SET_INTERLEAVE_LEVEL ab 620 ohne RS_ACCESS_NICE (`interleave_level_permitted`), `GPU_CXL_DEVICE` 0x48 nur bei 588-Byte-Puffer, `IS_MIRRORED` nur vor 620. Unter 615 ändert sich nichts | `a9fbc08e` | ChrisMythos | `2635932a`, `4332c2d8`, `b4025899`, `07ffe2be` |
| #1206 | `NV_ESC_RM_SHARE`: `RS_SHARE_TYPE_CLIENT` und COMPOSE, geerbte Freigabeliste mit Zugriffsmaske, PID-/Client-Ziellisten. Ersetzt unseren `pr/rm-share-type-client`; in `wip-stuff` zusätzlich unsere Trace-Zeilen, unser Knoten-Test und der Gate-Fix (siehe 2.3) | `0298c251` | Will Sparks | `9248126a` |
| – (überholt, wird nicht eingereicht) | `RS_SHARE_TYPE_CLIENT` (ersetzt durch #1206; Zusätze siehe 2.3) | `e2a5113f` | `pr/rm-share-type-client` (wir) | Cherry-Pick `382e5617` |

Stand der Köpfe am 2026-12-10: Alle Köpfe der Tabelle stecken in `wip-stuff` (als Vorfahre oder per Cherry-Pick),
außer den neuen Köpfen von #1096 und #1218. #1104 ist in `master` gemergt. „Cherry-Pick“ heißt: Der PR-Kopf ist kein
Vorfahre von `wip-stuff`; `git log wip-stuff --grep "cherry picked from commit <kopf>"` findet die Übernahme.

PR-Köpfe holen und prüfen (vollständige Ref-Namen, weil es lokale `upr/*`-Branches gleichen Namens geben kann):

```bash
for n in 390 863 964 980 1006 1011 1025 1081 1096 1122 1197 1198 1199 1200 1205 1206 1215 1217 1218 1226 1244 1245 1246 1247 1248; do
  git fetch -q https://github.com/nvdriver/nvdriver pull/$n/head:refs/remotes/upr/$n
  h=$(git rev-parse refs/remotes/upr/$n)
  if git merge-base --is-ancestor "$h" wip-stuff || git log -1 --format=%h --grep "cherry picked from commit $h" wip-stuff | grep -q .; then
    echo "#$n aktuell"
  else
    echo "#$n NEUER KOPF"
  fi
done
```

### 2.2 Nachziehen

- **Ein PR hat einen neuen Kopf:** `git merge --no-edit upr/<n>` auf `wip-stuff` und die Tabelle aktualisieren. Kein
  Rebase, keine Geschichte umschreiben.
- **Upstream ist weiter (auch weil ein PR gemergt wurde):** `git merge --no-edit upstream/master`. Ein gemergter PR
  wandert dann aus 2.1 in das Logbuch.
- **Danach:** die Offline-Checks aus Abschnitt 1 und den §4-Diff-Scan laufen lassen; das Ergebnis kommt in Abschnitt 3.
- **Eigene Fixes:** Sie gehören in den jeweiligen PR-Branch und nicht nur in `wip-stuff`. Danach in `wip-stuff`
  mergen. Ausnahme sind reine Integrations-Fixups (wie `84ecb421`); die im Logbuch notieren.
- **Divergenz während des Bring-ups (Entscheidung des Nutzers, 2026-12-10):** `wip-stuff` darf von `master` und von
  den PR-Köpfen abweichen, solange jede Abweichung hier dokumentiert ist. Übernahmen aus fremden PRs dürfen auch ohne
  Merge passieren (Cherry-Pick oder angepasst nachgebaut). Wenn nötig, wird `wip-stuff` neu auf das dann aktuelle
  `master` aufgebaut (Abschnitt 2.3); noch nicht eingereichte eigene PRs werden dabei angepasst. Wurde ein ähnlicher
  Upstream-PR gemergt, reichen wir unsere Zusätze als eigenen Nachzügler-PR („PR-Fixup“) ein, statt zwischen zwei
  offenen PRs hin und her zu tauschen (wie bei #1206).

### 2.3 Für den Neuaufbau: Abweichungen und Nachzügler-PRs

Beim Neuaufbau von `wip-stuff` auf ein neueres `master` diese Punkte wieder anwenden bzw. als PR einreichen:

| Punkt | Stand in `wip-stuff` | Beim Neuaufbau |
|---|---|---|
| #1206 plus unsere Zusätze | `9248126a`: #1206 gemergt; unser `pr/rm-share-type-client` (`5eea9c95`, `e2a5113f`) ist überholt und wird nicht als PR geöffnet | #1206 (oder `master`, falls gemergt) übernehmen, dann als Nachzügler-PR: (1) Trace-Zeilen `share (…)` / `dup refused (…)` in `gsp_route.rs`; (2) Knoten-Test `a_client_share_lets_only_the_named_client_dup` in `server_tests.rs` (spielt das COMPOSE-Muster des X-Treibers durch `gsp_forward_allowed`); (3) **Gate-Fix** `MAX_SHARED_PIDS = 4`: `Resource` wird per Wert kopiert, mit zwei 16er-Listen (168 B) erzeugt LLVM `memcpy` in `insert_resource_at`, `remove_resource_at`, `dup_object`, `gsp_forward_allowed`, `uvm_may_use_rm_object`, und das Modul-Gate schlägt fehl. Ob #1206 allein das Gate verfehlt, ist nicht gebaut, nur im Merge-Stand beobachtet |
| §4 zwischen #1205 und #964 | beide gemergt | `set_error_notifier` (#1205, NvNotification-Layout über einen Context-DMA) und `rc_write_notifier` (#964, ContextDma-Layout) setzen beide `krcErrorSetNotifier` Slot 0 um. Zusammenführen, sobald beide auf `master` sind; das Layout nach Stock 615 klären |
| #1226 | per Cherry-Pick; Konflikte nur in den generierten Profilen (neu erzeugt) | Wird #1226 gemergt: über `master` übernehmen, die Cherry-Picks entfallen. Im Fork zählt 620 danach 0 offene Punkte, in `wip-stuff` 8: sie stammen aus unserem RPC-Profil (#964) und der Referenz-Auffrischung (`_issueRpcLarge`, `_gpushareddataGetPollDataUnion`, `vgpuGspSetupBuffers`, die vier RPC-Handler `NVLINK_ABM_…`, `OS_ERROR_LOG`, `POST_EVENT`, `RC_TRIGGERED`, `rpc_init_gsp_trace_crash_buffer`); sie bleiben für die 620-Arbeit. Überschneidet sich mit #1202 (gleiche 620-Punkte, dort ohne Release-Bindung) |
| Cherry-Picks eigener PRs (#1197, #1198, #1199, #1200, #1244, #1246, #1247, `pr/gmc-vblank-trace`) | per Cherry-Pick, Köpfe siehe 2.1 | Branch-Köpfe neu auf `master` mergen; die Cherry-Picks entfallen |

## 3. Prüfstand von `wip-stuff`

| Prüfung | Wer | Ergebnis (Kopf) |
|---|---|---|
| `cargo fmt --check` | Agent | ☑ grün (`3f228aee`, 2026-12-10) |
| `cargo clippy -D warnings` | Agent | ☑ grün (`3f228aee`) |
| `cargo test --workspace --no-run` | Agent | ☑ baut (`3f228aee`) |
| `make -C src/nvidia NV_RS_KERNEL_IBT=1` + `check_kernel_module.py --object-only` (GOT, memcpy, Stack) | Agent | ☑ grün (`3f228aee`): 0 GOT, 0 memcpy/memset/memmove, IBT-Gate aktiv; **größter Stack 1016 von 1024 Byte**, kaum Luft |
| `driver_profile.py generate --check` | Agent | ☑ 3 Profile aktuell (`3f228aee`) |
| hwmon-Fixture (`tests/hwmon-mock`) | Agent | ☑ kompiliert (`3f228aee`), nicht ausgeführt |
| `cargo test --workspace` | Nutzer | ☑ 0 Fehler, als Teil von `validate_all.sh` (unten) |
| `make modules` (inkl. `check_kernel_module.py` am `.ko`) | Nutzer | ☑ `passed: true`, Stack 1016, IBT aktiv, auf `342ceb62` (2026-12-09); der Trial baute auf `cbb8644a` `nvidia_rs.ko` sha256 `8760f706…`, Gate dort bestanden |
| `sh tools/validate_all.sh` (voller Gate) | Nutzer | ☑ im `prepare` des H0-Trials auf `cbb8644a` (Code `7bec34f4`, Arbeitsbaum als `-dirty` markiert): 2216 Tests bestanden, 0 Fehler; `live` dort per `--offline` übersprungen, auf `342ceb62` von Hand per `sudo python3 tools/run_live_control.py` **passed**. SKIP: `parity_ledger_strict` (keine Stock-580-Module), `gsp_620_headers`, `gp106_oracles` |
| Trial-Skript `pr/trial-health-driver-tasks` (#1247) | Agent | ☑ `bash -n`, shellcheck ohne neue Befunde (Stand `270c3023`); nicht auf der Maschine gelaufen |
| Desktop-Skripte `pr/desktop-boot-615` (#1200) | Agent | ☑ `bash -n`, shellcheck nur bekannte SC1090/SC1091, `py_compile` der Offline-Tests (Stand `a4818504`); Tests nicht ausgeführt |

Die Nutzer-Zeilen (`cargo test`, `make modules`, `validate_all.sh`) stammen vom 2026-12-09 und gelten für den damaligen
Kopf. Seitdem baut der Nutzer `make modules` für jeden Desktop-Lauf selbst; ein voller Gate auf dem aktuellen Kopf steht aus.

## 4. Was funktioniert (Befunde vom 2026-12-09 und 2026-12-10)

### In Upstream und damit auch hier

**[HW] auf der RTX 4090 des Nutzers:**
- Der 615.71.09-Pfad (GMCAPI über GSP-RM) bootet die GPU.
- Die installierte 615-Userspace läuft gegen `nvidia_rs` (nvidia-smi, libcuda, `cuda_basic.py` im Trial
  `GSP_RM=615`): Boot, RM-API-Tabellen, Allokationslayouts (Kanal 376, TSG 28), UVM-ioctls von 615,
  GPU-ID-Info, Klassenliste, CE-Fähigkeiten.

**[OFF] nur offline:**
- Treiberprofile 615.71.09, 620.85.02 und 621.73.03 (`src/nvidia/src/profile/v*`), generiert und aktuell. 620 und 621
  liefen noch nie auf der Karte. **Offene Punkte (`open_items` im generierten Profil, geprüft 2026-12-09):**
  - 615.71.09: 0 (erstes Profil, nur Invarianten).
  - 620.85.02: **32**. `reports/driver-profiles/620.85.02.md` nennt 38: der Bericht zählt alle aufgeworfenen
    blockierenden Punkte, `open_items` zieht die 6 Einträge in `analysis/driver-profiles/620.85.02/reviewed.json` ab
    (5 NVKV-Schlüssel `key:si:*`, `vectors:sysinfo.rs`; `tools/driver_profile.py` `open_items`/`render_report`).
  - 621.73.03: **32**, alle von 620 geerbt; der eigene Bericht nennt 0 Punkte.
  - Diese 32 Punkte sind Stufe 620-2 (Plan-PR 7); bis dahin ist das 620/621-Profil nicht auf der Karte zu trauen.
- Trial-Harness und Doku (#715); Dedup-Runden (#955, #984, #989, #990); GOT-Fix für `memmove` (#1079).
- R620/R595-Userspace über die GSP-RM-Firmware von 580 (#992, #1013, #1014) und der Ada-Modeset-Fix mit der
  580-Schnittstelle (#1027).

### Zusätzlich nur in `wip-stuff`

**[HW] auf der RTX 4090 (2026-12-10, Stage 1: `nvidia_rs` + Modeset-Bridge + Stock-`nvidia-modeset`/`nvidia-drm` 615):**
- X mit drei Monitoren, sddm, Openbox-Desktop; 10 X-Neustarts hintereinander ohne Fehler.
- OpenGL ohne root (glmark2 26009), Vsync 144 Hz nach dem NV9010-Fix (`pr/gmc-vblank-trace`).
- Vulkan: vkcube, MTG Arena über Proton ~30 min.
- hwmon über RUSD (`pr/gmc-hwmon`, #1244): `sensors` zeigt Temperatur, Leistung und das 500-W-Limit; temp max/crit und
  in0 liefern `-ENODATA`. Die #1244-Runde vom Abend (Frische, Beobachter) lief noch nicht auf der Karte.
- **Offen [HW]:** CUDA `cuInit` 999 (in 615-1 lief `cuda_basic.py` noch), VDPAU fällt auf Software zurück,
  mpv/libplacebo `VK_ERROR_INITIALIZATION_FAILED`; Diagnose-Fall 11 steht aus. `0x20800146` → `STATE_IN_USE`
  (6× in der Steam/Chromium-Sitzung) ist Stock-Semantik (siehe Logbuch 2026-12-10); der Zustand liegt jetzt wie bei Stock
  auf der CPU-RM-Seite (`pr/gmc-compute-mode-host`).

**[OFF] nur offline:**
- **#964:** Events je Release, RC-Error-Benachrichtigung, Hotplug-Notifier 1, RPC-Profile je Release.
- **#863:** NV2082-Fix und Core-Resume-Deadline. Der NV2082-Fix fehlt in Upstream noch.
- **UVM-Korrekturen:** #980, #390, #1122. #1122 ist für die 615/620-libcuda relevant.
- **#1025:** Freigabereihenfolge in GSP-RM.
- **HMM** jenseits von H0 (H1–H5).

## 5. Plan bis zum Spielen

### Reihenfolge der Releases (Entscheidung des Nutzers, 2026-12-09)

1. **615.71.09** (installiert) wird **komplett** gemacht: Compute, Display, Desktop, Spielen.
2. Danach installiert der Nutzer **620.85.02** stable, und 620 wird komplett gemacht.
3. Danach **621.73.03**.

Ein Release gilt als komplett, wenn alle Stufen seiner Phase ☑ sind. Erst dann installiert der Nutzer das nächste.

**Leitlinie für den Code:** Alles, was in der 615-Phase für Display und Desktop entsteht, wird von Anfang an **je Profil**
gebaut: Daten im Profil, keine Versionsvergleiche. 620 und 621 sollen dann vor allem neue Profildaten bringen.

Statuswerte: ☐ offen · ◐ in Arbeit · ☑ erledigt · ⛔ blockiert. **Owner:** A = Agent, N = Nutzer.

### Phase 615 (aktuell)

| Stufe | Inhalt | Owner | Status | Ausgangskriterium |
|---|---|---|---|---|
| **615-0** | `wip-stuff` baut und besteht Tests und Gate | A + N | ☑ (2026-12-09, Modul sha256 `46791da3…6ef0`) | Abschnitt 3 komplett grün |
| **615-1** | Compute-Trial 615 auf der 4090 mit `wip-stuff` | N | ☑ inhaltlich (`run-20261209-135225`; `result=fail` nur wegen der FB-Sonde, s. 615-2) | wie in der 615-Trial-Doku; zusätzlich hwmon-Werte in `nvidia-smi -q -d TEMPERATURE,POWER` plausibel und keine RC-/Event-Fehler im `dmesg` |
| **615-2** | Compute-Lücken von 615 schließen | A, dann N | ◐ (Heap-Lücke: 0x200000 von 0x5f0000 behoben, Reserve-Heap = Stock; neu offen seit 2026-12-10: CUDA `cuInit` 999 im Desktop-Betrieb) | jede Lücke unten erledigt oder begründet offen |
| **615-H** | **HMM** (Pflicht, Nutzer 2026-12-09: „HMM sollte definitiv für 6xx Treiber und Modelle, die es unterstützen, implementiert sein“) | A, dann N | ◐ H0 auf der Karte ☑ [HW], H1–H5 offen | `UVM_PAGEABLE_MEM_ACCESS` = 1 und `UVM_MM_INITIALIZE` = `NV_OK` wie Stock 615; `malloc()`-Speicher auf der GPU nutzbar (CUDA-Sample mit Systemspeicher-Zeiger) ohne GPU-Fault; Abschnitt „615-H“ unten |
| **615-3** | **Display 615**, zwei Teil-PRs: **3a** Bridge zur Stock-`nvidia-modeset.ko` (#1199), **3b** Display über den GMCAPI-Pfad (Klassen, Channels, NV0073-Controls; NV9010-Fix `pr/gmc-vblank-trace`, `pr/disp-event-actions`) | A, dann N | ☑ [HW] 2026-12-10: Stock-`nvidia-modeset`/`nvidia-drm` 615 laden über die Bridge, Core-Channel und Mode-Set auf drei Monitoren, Vsync 144 Hz | Stock-`nvidia-modeset`/`nvidia-drm` 615 laden, der Core-Channel kommt hoch, ein Mode-Set gelingt |
| **615-4** | Desktop-Trial Spur A mit der installierten 615-Userspace | A, dann N | ◐ [HW] Desktop läuft (sddm, Openbox, X-Neustarts) mit den Stage-1-Skripten (#1200); offen: Hotplug, Suspend, A1/A3 formal | Bild, Hotplug, Suspend; A1/A3 grün |
| **615-5** | Spielen, Spur A2 | N | ◐ [HW] Vulkan/Proton läuft (MTG Arena ~30 min); offen: CUDA `cuInit` 999, VDPAU, mpv-Vulkan (Diagnose-Fall 11) | Steam/Proton/Vulkan läuft ohne GPU-Fault |

#### 615-2: Compute-Lücken

Quelle der Analysen: `reports/future-wip-log.md` auf `future-wip`, Abschnitt B1.

**Neu aus dem 615-Trial `run-20261209-135225` [HW]:**
- **FB-Sonde `tools/probe_fb_stats.py` scheitert unter nvidia_rs** mit `id info 0xd00: 0x1f`. Das ist kein Treiberfehler.
  **☑ erledigt:** `pr/fb-probe-hold-device` (`c6306e05`, von `upstream/master`, im Fork), gemergt als `a50166e1`.
  - Die Sonde fragt 0x215 (ATTACH_IDS) und 0x205 (ID_INFO_V2) ab, **ohne `/dev/nvidia0` offen zu halten**.
    nvidia-smi öffnet den Knoten vorher (Capture: Seq. 8 vor 0x215).
  - [OGKM 615] `cliresCtrlCmdGpuAttachIds_IMPL` prüft nur gegen die Probe-Liste. Der Aufruf
    `gpumgrGetGpuIdInfoV2` → `gpumgrGetGpuFromId` gibt für eine nicht initialisierte GPU `NV_ERR_INVALID_ARGUMENT`
    zurück. nvidia_rs (`client.rs` `id_words`) verhält sich also wie Stock.
  - Im `prepare` lief die Referenz nur durch, weil X die GPU offen hielt.
  - **Fix im Werkzeug:** 0x21b → BDF → Minor → `/dev/nvidiaN` öffnen und offen halten → erst dann 0x215/0x205. Danach
    liefert der nächste Trial die FB-Zahlen für die Heap-Lücke.
- **Heap-Lücke aufgeschlüsselt (Agent, 2026-12-09) [O]+[OGKM 615]:** Quelle ist `reference-fb-stats.json` (Stock, vom Nutzer
  hochgeladen). Die 0x5f0000 setzen sich aus vier Teilen zusammen; zusammen ergeben sie den Stock-Wert
  0x5e6010000 exakt:
  - **☑ Big-Page-PTEs (0x180000 nach Rundung):** `fb_heap_gmc` rechnete mit 128 KiB. Stock nutzt 64 KiB
    (`defaultBigPageSize` AD10x, per-VA-space Big Pages aus). Stock-Eintrag PAGE_PTE 52 781 056 passt exakt.
    Behoben in `7e578723` (`pr/fb-heap-gmc-stock-reserve`); Reserve-Heap 0x5c50000 → 0x5dd0000.
  - **☑ User-Register-Access-Map (0x80000):** Stock-Eintrag ACCESS_MAP 524 288. Der GMCAPI-Boot fragt die Größe nach
    dem Heap-Split bei GSP-RM ab (`0x20800a41`, wie `gpuConstructUserRegisterAccessMap_IMPL`; der GR-Ucode
    unterstützt die Map auf jedem GSP-Chip). `a5d711a3`. Reserve-Heap damit 0x5e50000 = Stock. Im Trial-`dmesg`
    prüfen: Zeile „user register access map (bytes, refused)“ muss 0x80000, 0 zeigen.
  - **☐ CPU-RM-Reserved (0x30000):** Stock `cpu.reserved` 196 608: eigene Region oben in der letzten nutzbaren Region
    (`memmgrPreInitReservedMemory_GM107`: Display-Instanzspeicher 0x10000, BAR1/BAR2-Instanzblöcke, BAR2-PD/PT,
    64-KiB-aligned). Herleitung offen: 0x10000 (Display) + 2 × 0x1000 (Instanzblöcke) + BAR2-PD + BAR2-PT
    (`memmgrReserveBar2BackingStore_IMPL`, `kbusGetSizeOfBar2PageTables_GM107`), aufgerundet auf 64 KiB = 0x30000
    [O], also PD + PT zwischen 0xE000 und 0x1E000. Fehlt: wie die CPU-RM als GSP-Client
    `bar2.cpuVisibleLimit`/`cpuInvisibleLimit` setzt und welche HAL-Variante die PD-Größe liefert.
  - **☑ Konsolenregion von GSP-RM (0x3c0000):** Stock übergibt die UEFI-Konsolengröße (`rm_get_uefi_console_size`
    → `NVGMC_SI_CONSOLE_MEM_SIZE`, `kernel_gsp.c:5061`); nvidia_rs sendete 0. GSP-RMs nutzbare Region beginnt unter
    Stock deshalb bei 0x65a0000 statt 0x61e0000 (`misc_reserved` 0x65a0000). Nutzer hat entschieden: wie Stock
    übergeben. `d9fb1c99` (`pr/gmc-console-mem-size`): `gsp_gmc::reserved_console_size` nach
    `RmSetConsolePreservationParams` (osinit.c:1084: Konsolengröße, sonst 256 KiB für das Boot-VGA-Gerät, auf 64 KiB
    aufgerundet) [OGKM]; der C-Shim liefert Größe und `primary_vga` wie `nv_get_screen_info` (615 nv.c:6484, ohne die
    fbdev-Liste) [OGKM]. Im Trial prüfen [ANN bis dahin]: GSP-RMs Region beginnt bei 0x65a0000, HEAP_SIZE/CUDA-Total
    nur noch 0x30000 über Stock (Rest = CPU-RM-Reserved); Konsole (efifb) bleibt bis zur Modeset-Übernahme lesbar.
    Merge-Hinweis: #1104 durchsucht alle Kinder der FB/IMEM-BAR, Stock nur das erste (615 nv.c:6620ff); bei der
    Auflösung in `wip-stuff` gilt Stock, die BAR-Index-Korrektur aus #1104 bleibt (`nv_rs_rmapi_console_mapped`).
    Upstream muss das beim zweiten Merge (#1104 oder dieser PR) genauso aufgelöst werden.
  - Oben stimmt GSP-RMs Region überein: Stock-Limit 0x5ec5affff + Reserve-Heap 0x5e50000 + CPU-Reserved 0x30000 =
    0x5f242ffff wie unter nvidia_rs.
  - FB_STATS_GET (`0x2080132f`) selbst ist damit für den Vergleich nicht mehr nötig; umsetzen erst, wenn eine
    Anwendung es braucht.
- **Heap-Lücke bestätigt:** CUDA `total_mem` ist unter nvidia_rs 25 339 887 616, unter Stock 25 333 661 696. Das sind
  genau **0x5f0000 mehr** als Stock.
  - **FB-Sonde im H0-Trial [HW] (2026-12-09):** die Sonde läuft jetzt unter nvidia_rs, aber
    `NV2080_CTRL_CMD_FB_STATS_GET` (`0x2080132f`) liefert `0xffff` (bei uns nicht umgesetzt; Stock: 0) → `fb_stats rc=2`.
  - `FB_GET_INFO_V2`: TOTAL_RAM_SIZE gleich (25 153 536 KiB); HEAP_SIZE nvidia_rs 24 745 984 KiB, Stock 24 739 904
    KiB, also **+0x5f0000** wie bei CUDA. HEAP_FREE nicht vergleichbar (Belegung).
  - `FB_GET_FB_REGION_INFO`: nvidia_rs `0x61e0000`–`0x5f242ffff`, Stock `0x65a0000`–`0x5ec5affff`. Basis 0x3c0000
    tiefer, Limit 0x5e80000 höher. [ANN] Die Limit-Differenz liegt nahe am CPU-RM-`reserved_heap` des Stock
    (98 893 824 = 0x5e50000); prüfen, wie Stock die Region kürzt, bevor etwas geändert wird.
  - Stock-Aufschlüsselung (`reference-fb-stats.json`): `gsp_carveout` 166 723 584, `misc_reserved` 106 561 536,
    CPU `reserved_heap` 98 893 824. Nächster Schritt: FB_STATS_GET wie Stock umsetzen, dann beide Seiten vergleichen.
- **`pageable_memory_access`: ☑ geklärt, fehlendes Feature → Stufe 615-H.** nvidia_rs meldet 0, Stock 615 meldet 1.
  - Ursache: `uvm_node.rs` (~Z. 2404 und 2494) nutzt `Environment::PROPRIETARY_BUILD` (`va_space_mm: false`,
    `pageable_memory: false`), also das Verhalten des geschlossenen 580-`nvidia-uvm.ko` ohne MMU-Notifier und HMM.
  - Folge: `UVM_PAGEABLE_MEM_ACCESS` = 0 und `UVM_MM_INITIALIZE` = `NV_WARN_NOTHING_TO_DO` (0x10006). Stock 615 ist
    das offene Modul mit HMM auf Kernel 7.3: 1 und `NV_OK`. Weder #1122 noch P1-c haben das verändert.
- **Irreführende Warnung beim Laden:**
  - Die Meldung lautet „driver profile 615.71.09: its firmware (…) is not installed; the first open … fails“.
  - Der erste Open hat danach trotzdem mit genau dieser Firmware gebootet, und `check_fw615` fand sie in
    `/lib/firmware/nvidia/615.71.09/`.
  - **☑ Ursache und Fix:** Kernel 7.x trennt den Root von Userspace-Init (`userspace_init_fs`, GPL-exportiert) von
    `init_task.fs`, das auf dem internen rootfs bleibt (dort gibt es kein `/lib/firmware`). `request_firmware`
    öffnet über `scoped_with_init_fs()` aus `userspace_init_fs` (`fs/kernel_read_file.c`, 7.3.1). Die Prüfung nahm
    `init_task.fs` (eingeführt mit #863, `8d9ef62e`; `upstream/master` nutzt noch `kern_path` und hat den Fehler
    nicht).
  - Fix `56cef886` auf `pr/ga10x-gmcapi-boot-review-fixes` (#863): `userspace_init_fs`, wenn der Kernel es deklariert
    und exportiert (`NV_RS_HAVE_USERSPACE_INIT_FS` aus `compat_probes.mk`), sonst `init_task.fs`. Beide Varianten
    gegen 7.3.1 kompiliert [OFF]. Doku: `DRIVER_PROFILES.md` (kein `/usr/lib/firmware`), `KERNEL_COMPAT.md`.
  - Gemergt in `wip-stuff` (`8e32c8f8`). Auf den #863-Branch gepusht (Freigabe des Nutzers, 2026-12-09): Kopf jetzt
    `56cef886`; CodeRabbit muss #863 neu prüfen, bevor gemergt wird.
    Prüfung im nächsten Trial: die Warnung fehlt im `dmesg`.
- Rest ohne Befund: alle Parity-Digests (inkl. Kernel-Digests) sind **gleich Stock 615**; Leistung gleich oder besser;
  hwmon Temperatur und Leistung vorhanden; keine Fehler im `dmesg`.
- **hwmon:** `gsp_route.rs` `mirror_hwmon = copied_back && !g.gmc()` (~Z. 2155) schaltet den Spiegel im GMC-Modus ab,
  weil die Parser 580-Layouts lesen (`0x2080a613` ist in 580 16916 Byte groß, in 615 79936).
  - `pr/gmc-hwmon` (hier enthalten) liefert Temperatur und Leistung aus dem RUSD-Puffer.
  - Prüfen, ob damit alles abgedeckt ist, was nvidia-smi/NVML von 615 abfragt. Sonst die 615-Layouts aus den
    OGKM-Headern portieren.
- **CUDA-Heap 0x5f0000 zu klein:** Der letzte Kandidat ist `userRegisterAccessMapSize`, ein Laufzeitwert.
  - `ada_single_gpu_trial.sh prepare` zeichnet mit dem Stock-615-Treiber `reference-fb-stats.json` auf (Z. 513), und
    `run` macht dasselbe mit nvidia_rs (Schritt `fb_stats`, Z. 1064).
  - 615-1 liefert also beide Seiten für den Vergleich; eine eigene Messung ist nicht nötig.
- **SET_INTERLEAVE_LEVEL: ☑ erledigt [OGKM 580/615/620], offline geprüft.**
  - Stock als GSP-Client: erst RPC an GSP-RM, jeder Fehler → `NV_ERR_NOT_SUPPORTED`
    (`kchangrpapiCtrlCmdSetInterleaveLevel_IMPL`, `kchannelCtrlCmdSetInterleaveLevel_IMPL`). Die Stufe prüft erst
    GSP-RM, also wird auch Stufe > 2 zu NOT_SUPPORTED. Flags 0x10028, Zugriffsrecht 0x2 (NICE) wie in unserer Tabelle.
  - Fix `b27f61a7` auf `pr/interleave-gsp-not-supported` (von `upstream/master`, im Fork gepusht, **kein PR
    angelegt**), gemergt `4051a09b`. Beide GSP-Pfade (`gsp_route` GA10x/AD10x, `gsp_bringup` Turing); die
    gpu_nice-Buchhaltung ist unverändert, der native Pfad (Volta) behält INVALID_ARGUMENT.
  - Geprüft: Kernelobjekt mit IBT, `check_kernel_module --object-only` grün (Stack 1016), auch auf `wip-stuff`.
    Nicht gelaufen: die Host-Fixtures (`validate_all.sh`), das macht der Nutzer.
- **Ledger: ☑ eingeordnet** (Quelle `docs/GSP_EVENTS.md`, `docs/PARITY_LEDGER.md`; keiner davon blockiert Compute):
  - `SEMAPHORE_SCHEDULE_CALLBACK` (DISP_SW 0x9072, Vblank-Semaphore) und `TIMED_SEMAPHORE_RELEASE` → **615-4/615-5**
    (Desktop/Spielen). Ersteres braucht den Offset der DMA-Mappings in ihr Speicherobjekt (steht in GSP_EVENTS.md).
  - `MMU_FAULT_QUEUED` → **615-H/H0** (Fault-Behandlung auf AD10x; laut Ledger dispatcht 615+ das Event nicht).
  - `GPUACCT_PERFMON_UTIL_SAMPLES` (nvidia-smi Accounting, standardmäßig aus), RC-Journal, NOCAT,
    `gpuRefreshRecoveryAction`: nur Diagnose/Anzeige, **nachrangig** (nach 615-5).
- **Plan-PRs 4 bis 6:** Boot-RPCs, Transport auf #750/#791 und Regops. Hardwaretest #32.
- **Nie auf der Karte im 615-Modus geprüft:** Display-Instmem, GPU-Nice und MemoryMapper 0xfe.
- **Changelist:** GMCAPI sendet die letzte offizielle Changelist, die RM-API meldet 0. Was Stock an GSP-RM schickt,
  zeigt nur ein Stock-Capture.
- **Bewusst so gelassen:** MEMACCT bleibt NONE (B1).

#### 615-H: HMM (Pflicht für 6xx und unterstützte GPUs)

Ziel: das Verhalten des offenen Stock-`nvidia-uvm` 615 (und später 620/621) für pageable Speicher, nicht das des
geschlossenen 580-Moduls. Quelle bisher [OGKM 615], `kernel-open/nvidia-uvm/` (Scratchpad `ogkm615/src`); vor dem Code
die 7-Schritte-Schleife (REA gegen das 615-`nvidia-uvm.ko`, soweit vorhanden).

- **Bedingungen in Stock** [OGKM 615]:
  - `uvm_hmm_is_enabled_system_wide()`: nicht `uvm_disable_hmm`, kein Confidential Computing, und
    `uvm_va_space_mm_enabled_system()` = `UVM_CAN_USE_MMU_NOTIFIERS() && uvm_enable_va_space_mm`.
  - Build-Bedingung `UVM_IS_CONFIG_HMM()`: `CONFIG_HMM_MIRROR && CONFIG_DEVICE_PRIVATE && migrate_device_range`.
    Void 7.3 hat `CONFIG_MMU_NOTIFIER=y`, `CONFIG_HMM_MIRROR=y`, `CONFIG_DEVICE_PRIVATE=y`.
  - `uvm_hmm_is_enabled(va_space)` zusätzlich: `va_space_mm` aktiv (kein Multi-Process-Sharing-Modus),
    `pageable.access_enabled`, `pageable.cdmm_enabled`.
  - Device-Private-Speicher (`uvm_devmem.c`) nur mit `gpu->parent->devmem`.
  - Welche GPUs: laut NVIDIA-Doku Turing und neuer mit offenem Modul [ANN]; im Code prüfen, nicht übernehmen.
- **Umfang in Stock 615:** `uvm_hmm.c` 4045 Zeilen, `uvm_migrate_pageable.c` 1572, `uvm_va_space_mm.c` 516,
  `uvm_ats*.c` ~1400. Vorhanden bei uns: nur `src/nvidia/src/uvm/hmm.rs` (192 Zeilen, Zustands-Skelett ohne
  Kernel-Anbindung).
- **Architektur-Abbildung (Schritt 1) ☑:** `reports/hmm-rea/README.md` auf `pr/uvm-hmm` (`af3673b5`, im Fork,
  kein PR), gemergt `3790249a`. Kernaussagen:
  - Stock-HMM sitzt auf derselben `uvm_va_block`-Maschinerie wie Managed Memory und **füllt Seiten beim GPU-Fault**
    (`hmm_range_fault`). Es gibt kein Ioctl, das `malloc()`-Bereiche vorher ankündigt.
  - Vor H0 hatte nvidia_rs auf dem GA10x/AD10x-Pfad **keine UVM-Fault-Behandlung** (GV100-Ring nur ohne GSP;
    `MMU_FAULT_QUEUED` wird nur geloggt), Managed Memory wurde vorab komplett gemappt. **Seit H0** (mit
    `ga10x_replayable_faults=1`) gibt es den Fault-Ring auf AD10x, und Managed Memory wird beim Fault gemappt.
  - Stock als GSP-Client: `MMU_FAULT_BUFFER`-Klasse → `kgmmuFaultBufferReplayableAllocate` →
    `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER` an GSP-RM; UVM liest GET/PUT/INFO selbst über das
    BAR0-VF-Fenster (`kgmmuGetFaultRegisterMappings_TU102`).
- **Schritte (je ein PR von `upstream/master`, Details im Dokument, Abschnitt 6):**
  - **H0 Replayable GPU-Faults auf AD10x** (Voraussetzung für alles Weitere; macht auch Managed Memory auf Abruf möglich).
  - H1 `Environment` aus Profil und Kernel (nur zusammen mit H2/H3 einschalten).
  - H2 `va_space_mm` (`UVM_MM_INITIALIZE`, `mmgrab`, Notifier; `hmm_adapter.c` + Mock).
  - H3 Fault-Service für pageable Adressen über `hmm_range_fault` (**ab hier läuft `malloc()`-Speicher auf der GPU**).
  - H4 Migration (Device-Private, `migrate_vma_*`). H5 Tests bis zum Trial gegen Stock 615.
- **H0-Grundlagen ☑ [OGKM]** (Dokument Abschnitt 8): `0x20800a9b` (2064 Byte, in 580 und 615 gleich), VF-Register
  `0xB80000 + 0x3000 + 1*32`, Ada-Pakete = Volta/Turing-Format (`fault_packet.rs` wiederverwendbar), Replay in Stock per
  Host-Push auf einem UVM-Kanal, alternativ per VF-Register `0x30B0` Feld REPLAY (weicht vom Stock-Weg ab).
- **H0-Kern ☑ [OGKM]** (`ca8d7202` auf `pr/uvm-hmm`, in `wip-stuff` per `08860fae`): `ReplayableFaultRing` mit
  `RingRegs { Gv100, Vf(base) }`, `attach_gsp_owned` (nur GET/PUT im VF-Fenster `0xB83028`/`0xB8302C`, GSP-RM
  programmiert LO/HI/SIZE), Replay/Cancel über VF `PRIV_MMU_INVALIDATE` `0xB830B0` (ALL_VA|ALL_PDB|REPLAY|SYS_MEMBAR|
  ACK_GLOBALLY, fertig wenn TRIGGER 0). **Entschieden:** Replay per Register, dokumentierte Abweichung vom Stock-Host-Push
  (kein Kernel-Kanal auf GSP-RM-GPUs). 4 neue Unit-Tests; fmt/clippy/`--no-run`, IBT-Build und Modul-Gate grün
  (Stack 1016). Unit-Tests beim Nutzer auf `ca8d7202`: `replayable_faults` 15/15 ok (2026-12-09).
- **H0-Kernel ☑ offline [OGKM]** (`342ceb62` auf `pr/uvm-hmm`, in `wip-stuff` per `7bec34f4`):
  `src/nvidia/kernel/ga10x_faults.rs` hinter `ga10x_replayable_faults=1` (Standard 0), nur Ampere/Ada (`!mem.v3`).
  `link` nach `rusd_link` (`0x20800a59` → Größe, kohärenter Sysmem-Puffer, `0x20800a9b` mit internen Handles,
  VF-Ring, Poll-Worker an); `unlink` vor `gsp.fini` (`0x20800a9c`), `release` danach (Freigabe nur bei bestätigt
  gestopptem GSP-DMA, sonst bleibt der Puffer bei GSP-RM). Poll-Worker bedient GA10x-Puffer mit dem bestehenden
  `ManagedFaultMapper`. IBT-Build und Modul-Gate grün (Stack 1016) auf PR-Branch und `wip-stuff`; C-Teil nicht
  hier kompiliert (kein vorbereiteter Kernelbaum) → `make modules` beim Nutzer. Stand/Abweichungen/offene Punkte:
  `reports/hmm-rea/README.md` 8.1.
- **Gate beim Nutzer auf `342ceb62` (2026-12-09):** `make modules` mit voller `.ko`-Prüfung grün (Stack 1016, keine
  unaufgelösten Symbole); `validate_all.sh`: 2163 Tests ok, alle Schritte PASS/SKIP außer `live`, der nur an
  `sudo -n` (Passwort verlangt) scheitert, nicht am Modul. `live` von Hand per `sudo python3 tools/run_live_control.py`:
  **passed** (Modul `164ecc0d…`, insmod/rmmod sauber, alle Checks ok, keine Handles übrig, GPU `0d:00.0` blieb bei
  Stock-`nvidia`). Gate damit vollständig grün.
- **`prepare` für den H0-Trial abgebrochen (2026-12-09, Stock-615-Treiber, `nvidia_rs` nicht geladen):** „kernel
  unhealthy after the reference perf run 3 (tainted 12288, new bits 0, stuck tasks [1096 1099 21344])“. Befund des
  Nutzers: 1096 = `f2fs_ckpt-259:7` (`issue_checkpoint_thread`), 21344 = `kworker/u64:1`, 1099 schon beendet; danach
  keine Tasks in D, kein Treiber-Frame in den Stacks. **Fehlalarm:** der Benchmark schreibt viel, der f2fs-Checkpoint
  dauert länger als die 10-s-Stichprobe von `stuck_pids`. Taint 12288 = nur O+E. Kein Neustart nötig.
  - **☑ Fix (Nutzer-OK 2026-12-09):** `pr/trial-health-driver-tasks` (`33111df8`, von `upstream/master`, im Fork,
    gemergt in `wip-stuff`). `driver_task()` zählt einen Task in D nur, wenn sein Name ein Treiber-Thread ist
    (`nv_open_q`, `nvidia*`, wie AGENTS.md §2), sein Stack einen Treiber-Frame hat (`[nvidia*]`, `nvidia_`, `nv_rs_`,
    `uvm_`) oder der Stack unlesbar ist (ohne root) und es kein Kernel-Thread ist (`PF_KTHREAD`). Kernel-Threads ohne
    Treiber-Bezug (f2fs-Checkpoint, kworker) erscheinen nur als Hinweis auf stderr. Der Abbruch der Referenz nennt
    `PID:comm` und schreibt die Stacks nach `$PREP/stuck.txt`. Geprüft [OFF]: `bash -n`, shellcheck ohne neue
    Befunde, `driver_task` gegen ein nachgebautes `/proc` (f2fs/kworker ignoriert; CUDA-Prozess ohne Stack,
    kworker mit `[nvidia]`-Frame, `nv_open_q` gezählt). Nicht auf der Maschine gelaufen. PR upstream öffnet der Nutzer.
- **H0-Trial ☑ [HW] (2026-12-09, `run-20261209-155907`, `wip-stuff` ab `bb3f223d`, `ga10x_replayable_faults=Y`):**
  - `fault buffer registered (DMA address, bytes, status) … 54000 0 0`: GSP-RM nennt 0x54000 Byte (84 Seiten,
    10 752 Pakete), `0x20800a9b` → `NV_OK`.
  - Während der Parity-Suite: `UVM replayable fault batch serviced: raw=128 mapped=1 replays=1`. Damit ist die offene
    Frage beantwortet: CUDAs VA-Spaces faulten auf AD10x replayable, die Pakete kommen im VF-Ring an, Replay per
    `PRIV_MMU_INVALIDATE` lässt die Arbeit weiterlaufen.
  - `uvm_managed_ok` true, `uvm_managed_digest` `0x5050221f` = Stock 615, `concurrent_managed_access` 1 = Stock; alle
    übrigen Parity-Digests = Stock. Kein Timeout, kein `service pass failed`, kein Xid, Taint 12288 unverändert,
    keine hängenden Tasks. `result=fail` nur wegen der FB-Sonde (615-2, `fb_stats rc=2`, siehe dort).
  - Nicht abgedeckt: Teardown (`0x20800a9c`, `release`; der Trial lässt `nvidia_rs` geladen) und der Cancel-Pfad.
    Offen: ob die 128 Rohpakete Duplikate eines Faults sind; REA-Pass gegen die 615-Binaries. Details:
    `reports/hmm-rea/README.md` 8.2 (`19af9e6c` auf `pr/uvm-hmm`).
  - Weitere RM-Meldungen im Lauf (vorher nicht geprüft, ob neu): `0x20808546` und `0x3d0e` je mit `0x56`
    (NOT_SUPPORTED), 14-mal; UVM `0x4b` (`UVM_MM_INITIALIZE`) → `0x10006`, erwartet bis H2.
- **H0-Trial-Anleitung (erledigt, für Wiederholungen), Trial mit `ga10x_replayable_faults=1`:**
  1. Normaler Boot, `wip-stuff` ab `cbb8644a`, sauberer Baum:
     `SKIP_PERF=1 bash tools/ada_single_gpu_trial.sh prepare` (Gate wird wiederverwendet; `SKIP_PERF=1` lässt den
     Benchmark weg, der den Fehlalarm auslöste).
  2. Testboot mit `module_blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm,nouveau panic=30
     sysrq_always_enabled=1 nvtest`, Textkonsole.
  3. `sudo GSP_RM=615 SKIP_PERF=1 EXTRA_INSMOD="ga10x_replayable_faults=1" bash tools/ada_single_gpu_trial.sh run`
  4. Normaler Boot: `report`; dann aus dem neuesten `~/nvdriver-baseline/nvrs-ada/run-*` die `kmsg-live.txt`-Zeilen
     zu `replayable fault|fault buffer|REGISTER_FAULT_BUFFER|service pass failed|TLB invalidate timed out|Xid`,
     `summary.txt` (`rc=`, `finished`) und `uvm_managed_ok` der Parity-Suite (`cuMemAllocManaged`-Test; mit dem
     Parameter wird Managed Memory erst beim Fault gemappt, der Test prüft H0 also direkt). Tarball nicht teilen (UUID).
  - Erwartet: „fault buffer registered (…, status 0)“, „UVM replayable fault batch serviced“, `uvm_managed_ok` true.
  - Offen: ob CUDAs VA-Spaces auf AD10x replayable faulten (keine „batch serviced“-Zeile trotz Lauf → dort ansetzen);
    REA-Pass gegen die 615-Binaries, sobald die Tools da sind. Danach H1.

#### 615-3: Display 615 (eine Stufe, zwei PRs)

Die Stufe ist eine, weil sich keiner der beiden Teile allein auf der Karte prüfen lässt:
- Die Bridge lässt NVKMS laden, das aber am ersten Mode-Set scheitert.
- Ohne die Bridge ruft niemand den Display-Pfad auf.

Es gibt zwei PRs, damit sie schlank bleiben und sich nicht gegenseitig aufhalten:
- **3a** ist klein, offline vollständig prüfbar und berührt den 580-Pfad.
- **3b** ist groß und erst auf der Karte endgültig belegt.

Beide werden **je Profil** gebaut, damit 620 und 621 nur Daten brauchen. Die Schnittstelle ist in 615, 620 und 621
identisch.

##### 3a: Modeset-Schnittstelle (Bridge) [OGKM] — ☑ offline (`809be5f9`), Karte steht aus

**Befunde** (B2 auf `future-wip`, bei der Umsetzung nachgeprüft und ergänzt):
- `nv-modeset-interface.h` ist in 615, 620 und 621 **identisch**. Gegenüber 580 ändern sich **zwei** Stellen
  (B2 nannte nur die erste):
  - `open_gpu`/`close_gpu` bekommen `NvBool reset_aware` (615 `nv-modeset-interface.h:117-118`). Stock
    `nvidia_dev_get/put` überspringt bei `reset_aware` den Aufruf `rm_set_external_kernel_client_count`
    (615 `nv.c:5476-5519`; 580 zählt immer, `nv.c:5191-5229`). NVKMS 615 öffnet mit `NV_TRUE` (`nvkms-rm.c:4178`,
    `:4253`, `nvkms-kapi.c:938`) und mit `NV_FALSE` (`nvkms.c:1277`).
  - `nv_gpu_info_t` bekommt `NvBool is_soc_disp` nach `needs_numa_setup` (615 `nv-gpu-info.h:36`), im 580er
    Füllbyte (Offset 13; Größe 24 und übrige Offsets gleich). Stock setzt es aus `NV_FLAG_SOC_DISPLAY`
    (`nv-modeset-interface.c:101`), das nur das Tegra-Plattformgerät hat (`nv-platform.c:860`); NVKMS liest es nur
    für den Override-Schlüssel `rm-soc-disp` (`nvkms-conf.c:195`).
- Stock `nvidia_get_rm_ops` lehnt eine Modeset-Version ab, die nicht `NV_VERSION_STRING` gleicht
  (580 `nv-modeset-interface.c:160`, 615/620/621 `:162`).
- `nvidia_stack_t` ist in 580 und 615/620/621 gleich (`nv.h`).
- `nvkms-api.h` unterscheidet sich in jedem GMCAPI-Release (492 Diff-Zeilen 580→615, 628 →620/621). Das eigene
  `nvidia_rs_modeset` (Stage 2) bleibt deshalb 580-only. **Weg A** ist die Stock-`nvidia-modeset.ko` und
  `nvidia-drm.ko` des Release über die Bridge.
- **Importe der Stock-Module 615** [O], aus `nm -u` der installierten Module des Nutzers, 2026-12-09:
  `nvidia-modeset.ko` 615.71.09 braucht von `nvidia.ko` **nur `nvidia_get_rm_ops`** (sonst Kernel-Kern, u. a.
  `acpi_video_register_backlight`); `depends: video,nvidia`. `nvidia-drm.ko` 615.71.09 braucht von `nvidia.ko`
  nichts.

**Umsetzung** (`pr/modeset-bridge-615` `809be5f9`, Merge in `wip-stuff` siehe Logbuch) [OFF]:
- `nv_rs_core::gpu::display::ModesetInterface` (`R580`/`R615`) folgt der RM-API-Schnittstelle: 580-Pfad → 580,
  aktives Treiberprofil → 615. `expected_version` ist die Versionsregel: mit Profil dessen Release, ohne Profil die
  bisherige 580.x-Regel (konfiguriertes `driver_version`, wenn `580.`, sonst `580.178.04`).
- `nv_rs_modeset_get_rm_ops` prüft die Version nach dieser Regel und trägt `open_gpu`/`close_gpu` der passenden Form
  ein. Neue Exporte `nv_rs_modeset_open_gpu_reset_aware`, `nv_rs_modeset_close_gpu_reset_aware`,
  `nv_rs_modeset_interface` (in der `-u`-Liste und als `EXPORT_SYMBOL`); `nv_rs_modeset_open_gpu`/`close_gpu`
  (580-Form, auch von `nvidia_rs_modeset.c` benutzt) sind dünne Adapter mit `reset_aware = 0`.
- `ModesetRegistry` zählt die externen Kernel-Clients von `nvidia-modeset` (Öffnungen ohne `reset_aware`,
  `kernel_clients`), mit dem Stock-Unterlauf-Schutz (`gpu_rmapi.c:52`). `NvGpuInfo` schreibt `is_soc_disp = 0`.
- Bridge: eine Kbuild-Variable `NV_RS_MODESET_RELEASE` (Vorgabe `REFERENCE_DRIVER_VERSION`, d. h. 580.178.04)
  - `580.x` → Form 580; Release mit Profil (`src/nvidia/src/profile/v<release>.rs`) → Form 615; sonst Abbruch;
  - **ein** Header `nv_modeset_abi.h` mit `#if NV_RS_MODESET_INTERFACE == 615` an den zwei Stellen statt zweier
    Header-Kopien (Entwurf `nv_modeset_abi_<abi>.h` verworfen, AGENTS.md §4);
  - `MODULE_VERSION` = Release; `module_init` lehnt ab (`-EINVAL`), wenn `nv_rs_modeset_interface()` nicht die
    gebaute Form meldet (nvidia_rs legt die Form beim Laden fest und ist bei geladener Bridge nicht entladbar).
- `make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09` baut die 615-Form; `check_modeset_symbol_conformance.py
  --release` nimmt das Release als Referenz für den exakten Stock-Gate (sonst wie bisher `version.mk`); erwartete
  Rust-FFI-Importe der Bridge jetzt 9 (beide Formen). Tests: `display.rs` (3 neue),
  `test_bridge_conformance_version_gate.py` (neuer Fall `--release 615.71.09`), Zähler 8→9 in beiden Gate-Tests.
- **580-Pfad:** gleiche Versionsregel, gleiche Funktionstabelle, gleiche Prototypen der Bridge. Seit `df26777a`
  zählt jede `nvidia-modeset`-Öffnung (580 immer, 615 ohne `reset_aware`) wie Stock als externer Kernel-Client ins
  IN_USE-Bit (siehe unten). Einzige sichtbare Änderung im 580-Build: die Bridge importiert die
  `_reset_aware`-Funktionen (mit 0) und `nv_rs_modeset_interface`, `debug_trace` zeigt `reset_aware`.

**Offen** (nicht geraten, bewusst weggelassen):
- ☑ **IN_USE (Nutzer: ja):** `df26777a`. Der Zähler (`externalKernelClientCount`) liegt jetzt in der GPU-Tabelle
  des RM-API-Knotens (`GpuTable::set_external_kernel_client`), nicht mehr in `ModesetRegistry`, und wird von
  `nv_rs_rmapi_kernel_open_gpu`/`close_gpu` im selben Lock wie Öffnen und Freigeben bewegt (nach dem Öffnen,
  nach dem Schließen, wie `nvidia_dev_get/put`, 615 `nv.c:5488-5491`, `5513-5516`) [OGKM]. `gpuIsInUse`
  (`gpu_rmapi.c:101-108`) liest ihn [OGKM]. Unter 0 lehnt er ab wie Stock (`WARN_ON`). Nicht abgebildet:
  `nvidia_dev_get_uuid` (UVM/P2P-Pfad von Stock) zählt ebenfalls; nvidia_rs hat dafür keinen Aufrufer.
  Unverändert und nicht aus Stock hergeleitet: Dateien mit angehängter GPU (`attached_owners`) setzen IN_USE weiter.
- Die Form 615 ist im Code an „Profil aktiv“ gebunden, nicht an ein Profilfeld: alle drei Profile haben sie
  [OGKM 615/620/621]. Ein künftiges Release mit anderer Schnittstelle braucht ein Profil-Faktum
  (`tools/gmc_facts.py`/`driver_profile.py add` aus `nv-modeset-interface.h`); ohne `.run`-Pakete hier nicht machbar.
- Eigenes `nvidia_rs_modeset.ko` (Stage 2, 580) meldet mit aktivem Profil jetzt einen Versionsfehler beim Handshake
  (nur `pr_warn`, lädt weiter); vorher fiel die Regel dort auf 580.178.04 zurück.
- `reports/modeset-symbol-conformance.json` (Ausgabe von `make modeset-bridge`) ist nicht neu erzeugt
  (`rust_ffi_backing_count` steht noch auf 8).
- `make modeset-bridge` lief hier nicht (kein Kernel-Baum in der Sitzung); geprüft sind die Bridge-C-Datei in
  beiden Formen per `gcc -fsyntax-only` gegen Stub-Header und die Kbuild-Auswahl.

**Auf der Karte / beim Nutzer zu prüfen** (vorher `HANDOFF.md`, Gesundheitsprüfung; Display-Experimente nur mit OK):
1. `make modules && make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09` (baut, Konformität gegen die installierten
   615-Module; `CONFIG_MODVERSIONS` ist aus, die CRC-Prüfung ist daher leer, `stock_nvidia_version` muss
   `615.71.09` sein, `skipped_exact_gate: false`). Mit `--stock-symvers <Module.symvers des 615-Builds>` zusätzlich
   das nvKmsKapi-Paar.
2. `nvidia_rs` mit `ga10x_gsp_rm=615` laden, dann die Bridge: `dmesg` zeigt „615.71.09 RM<->Modeset bridge,
   interface 615“. Gegenprobe: die 580-Bridge muss dann mit `-EINVAL` abgelehnt werden.
3. **Laden der Stock-`nvidia-modeset.ko` 615 ohne die Stock-`nvidia.ko`:** nicht `modprobe` (wegen
   `depends: video,nvidia` würde es `nvidia.ko` laden), sondern `insmod <Pfad der 615-nvidia-modeset.ko>` nach
   der Bridge, wie es `tools/reload_stage1.sh` (Z. 319-320) und `tools/install_desktop_boot.sh` (Z. 165-166) für
   580 tun. `insmod` löst keine Abhängigkeiten auf: `video` muss vorher geladen sein (`modprobe video`), sonst
   fehlt `acpi_video_register_backlight`. Beide Skripte wählen seit `b3602ace` das Release selbst (615-4,
   „Stage-1-Skripte“). **Nutzer: `insmod` wie bei 580** bis zur depmod-Lösung.
   **Entscheidung Nutzer (2026-12-09): definitiv die Stock-`nvidia-modeset.ko`, geladen über die Bridge per
   `depmod`; nvdriver soll den Stock-Treiber ersetzen.** Befund dazu (kmod 31, nachgebauter Modulbaum mit
   Dummy-`.ko`, [OFF]): Exportieren zwei Module dasselbe Symbol, entscheidet `depmod` nicht nach `search`-Reihenfolge,
   sondern nach `modules.order` bzw. sonst ungeordnet; die Stock-`nvidia.ko` gewann in fast allen Anordnungen.
   Zuverlässig ist nur `override nvidia * updates/nvdriver` (`/etc/depmod.d/`): dann gilt nur noch unser Modul
   namens `nvidia`, die Stock-`nvidia.ko` fällt aus `modules.dep`, und auch die UVM-Bridge löst eindeutig auf.
   Folge: die Modeset-Bridge muss als `nvidia.ko` gebaut werden. Offen (Plan, noch nicht umgesetzt): Umbenennen,
   `install.sh` (kein `blacklist`/`install nvidia /bin/false` mehr, `depmod.d`-Override, `modprobe nvidia-modeset`),
   alle Prüfungen auf `/sys/module/nvidia` als „Stock geladen“ (`install.sh`, `bind_dev_nodes.sh` u. a.) umstellen.
   **Reihenfolge (Nutzer, 2026-12-09):** zuerst `tools/install_desktop_boot.sh` auf 615 umstellen (615-4: einmaliger
   GRUB-Eintrag, `insmod`, Stock bleibt GRUB-Standard); den `depmod`-Override mit Umbenennen erst bauen, wenn Stage 1
   unter 615 stabil läuft und nvdriver Standard werden soll. Die Änderung schreibt nichts auf die GPU (nur Host-Dateien);
   das Risiko ist ein hängender Boot, daher erst danach.
4. Erwartung: NVKMS 615 lädt (`nvidia_get_rm_ops` liefert `NV_OK`), scheitert aber spätestens am ersten Mode-Set,
   weil der Display-Pfad (3b) fehlt. `debug_trace=1` der Bridge zeigt `open_gpu(…, reset_aware=1)`.

##### 3b: Display auf dem GMCAPI-Pfad

- **Befund 2026-12-09 [ANN]/[OGKM]:** Auf GSP-GPUs gehen Display-Allocs und NV0073-Controls aus NVKMS nicht ins lokale
  Modell (`display_channels.rs`, 580-Layouts, nur für GPUs ohne GSP), sondern über `has_live_gsp_display()`
  (`modeset_ffi.rs:897`) an GSP-RM. Im GMC-Modus prüft `validate` gegen die 615-Tabelle des Profils, die Layouts
  liefert GSP-RM selbst. Ein Umbau des lokalen Modells auf 615 ist **nicht** nötig.
- Stock 615 reicht 144 von 159 NV0073-Controls an GSP-RM weiter (`ROUTE_TO_PHYSICAL`). Die 15 übrigen beantwortet der
  CPU-Teil selbst: 0x730105, 0x730106, 0x730117, 0x730120, 0x73012d, 0x730143, 0x730154, 0x730160, 0x730161,
  0x730284, 0x731160, 0x731163, 0x73136b, 0x731371, 0x73138c. Im NVKMS-/DP-Quelltext 615 kommen 0x73012d, 0x730143,
  0x730161, 0x730284, 0x731160, 0x731163, 0x73138c vor. Offen: was nvidia_rs im GMC-Modus darauf antwortet.
- Für Modeset heißt das: Weg A (Stock-`nvidia-modeset.ko` über die Bridge) braucht je Release keine eigenen
  Display-Layouts, nur Versionsstring, Profiltabelle, die CPU-seitigen Controls und den Vblank-Callback (NVOS61).
  Stage 2 bleibt 580-only, weil `nvkms-api.h` sich je Release ändert.
- **Richtung des Nutzers, 2026-12-09:** Stage 2 soll nicht dauerhaft auf 580 beschränkt bleiben. Jedes Release wird
  analysiert und seine Änderungen werden release-gebunden eingebaut, wie bei den Profilen: ein gemeinsamer Kern plus
  Teile nur für 580.xx, nur für 615.xx usw. Weg A bleibt der Arbeitsweg für den 615-Bring-up und wird je Release die
  Referenz für Stage 2. Grundlagen [OGKM]: Stock-NVKMS lehnt bei `ALLOC_DEVICE` jede fremde Version ab
  (615 `nvkms.c:1388`), die Bindung ans Release ist also natürlich. 580→615: 16 Zeilen der 71 ioctl-Befehle in
  `nvkms-api.h` geändert, `nvkms-kapi.h` (Schnittstelle für `nvidia-drm`) 215 Diff-Zeilen. Umfang Stock-NVKMS 615
  ~112k Zeilen plus DP-Bibliothek ~46k, Stage 2 ~7,9k.
- **NvDispApi-Event-Aktionen ☑ [OFF]/[OGKM] (`pr/disp-event-actions` `1f775cdf`):** nvidia-drm 615 bekommt Vblank auf
  AD10x über das RG-Semaphor-Event der NvDispApi-Klasse (`NVC370_NOTIFIERS_RG_SEM_NOTIFICATION` = 1, WIN_SEM = 2,
  MAXCOUNT = 3). Stock beantwortet `NVC370_CTRL_CMD_EVENT_SET_NOTIFICATION` (`0xc3700901`) CPU-seitig
  (`dispapiCtrlCmdEventSetNotification_IMPL`): ohne Event-Liste INVALID_STATE, `event >= numNotifiers` oder
  `subDeviceInstance >= 1` INVALID_ARGUMENT, SINGLE/REPEAT nur aus DISABLE und nur mit gebundenem `hEvent`
  (sonst INVALID_STATE), DISABLE speichert, sonst INVALID_ARGUMENT. nvidia_rs reichte den Control bisher an GSP-RM
  weiter und lieferte RG_SEM/WIN_SEM ohne Aktion aus. Jetzt: gleiche Prüfreihenfolge in `disp_set_notification`
  (`gsp_route.rs`), Aktion in der Tabelle der Notification-Aktionen, Auslieferung nur bei gesetzter Aktion, SINGLE
  fällt nach der ersten Auslieferung auf DISABLE. Gilt für 580 und 615 (Stock-Verhalten ist in beiden gleich).
  Checks: fmt, clippy, `test --no-run`, Kernel-Objekt mit Gate (Stack 1016 B), Profil-Checks, §4-Scan ohne Treffer.
  **Auf der Karte zu zeigen:** nvidia-drm-Vblank läuft (z. B. `drmWaitVBlank`/Flip ohne Timeout), DISABLE beim
  Abbau liefert OK.
- **Noch CPU-seitig offen:** `GET_HOTPLUG_UNPLUG_STATE` (Stock ruft intern 0x730401 und hält Masken je DispCommon),
  `ALLOCATE_DISPLAY_BANDWIDTH`, `CALCULATE_DP_IMP` u. a. gehen weiter an GSP-RM, wie unter 580, wo Stage 1 lief.
  Ein Port wäre Parität für beide Releases, kein 615-Blocker. DispCommon `0x00730301` unverändert.
- Laut B1 lehnt nvidia_rs im GMC-Modus die Klasse 0x73 (NV04_DISPLAY_COMMON) ab, und NVML weicht auf die
  0x2081-BINAPI-Aufrufe aus. **[ANN]** Im aktuellen Code steht die Ablehnung nicht mehr wörtlich da; `gsp_route.rs`
  reicht Display-Klassen über `is_gsp_display_class` (~Z. 170, ~Z. 5120) an GSP-RM weiter. Ob das im GMC-Modus greift,
  ist zuerst zu prüfen.
- AD102-Display-Klassen laut `g_gpu_class_list.c`: 0x73, 0xc372, 0xc67a, 0xc67b, 0xc67e, 0xc770, 0xc771, 0xc773,
  0xc77d, 0xc77f. `gpu/display.rs` und `display_channels.rs` passen dazu.
- Gebraucht werden die 615-Layouts der NV0073- und NV5070-Controls, die NVKMS 615 sendet. Die Control-Tabelle des
  Profils ist dafür der Ort.
- Der Push-Buffer-Fortschritt (GET auf der Channel-Seite `+0x04`, `docs/display-engine-progress.md`) ist aus 580
  belegt und für 615 nachzuprüfen.
- Vblank-/Flip-Events laufen über die Event-Infrastruktur aus #964.
- DCB, Link-Training, EDID und HPD wurden bisher nicht geprüft.
- Reihenfolge: zuerst offline (`tests/offline/test_display_*`, Oracles), dann der Nutzer. Die 4090 ist seine einzige
  GPU und seine Anzeige; jedes Display-Experiment braucht vorher sein OK.

#### 615-4 und 615-5: Desktop und Spielen

- **Desktop-Trial Spur A**, aus `ada-desktop` Plan-PR 11: `2e0fc926`, `87983fd3`, `a72fc8e5`, `6bcda4f4`, `66c79e22`,
  `f726f91a`.
  - Spur A umfasst Stage 1/2, die X11-Sitzung, Hotplug, Suspend/FBDEV und die Referenz.
  - Der Trial muss von der privaten 580-Userspace auf die installierte 615-Userspace mit den Stock-Modulen
    `nvidia-modeset`/`nvidia-drm` 615 umgestellt werden.
- **Spur A2:** Steam/Proton/Vulkan mit `ada_gaming_bench.py` und `gpu_fault_probe.py` aus Plan-PR 12 (`b3a6072a`,
  `a5c61f6b`).

##### Stage-1-Skripte (`pr/desktop-boot-615` `b3602ace`, Merge `90fd8436`) [OFF]

- **Release-Regel einmal** in `tools/desktop_release.sh` (von `install_desktop_boot.sh`, `reload_stage1.sh` und
  `ada_single_gpu_trial.sh` eingebunden; der Boot-Hook bekommt die Funktionen per `declare -f`):
  - Release = `NV_RS_DRIVER_VERSION`, sonst `modinfo -F version` der installierten Stock-`nvidia-modeset.ko`
    (gefunden wie in `check_modeset_symbol_conformance.py`: `NV_RS_STOCK_MODESET_KO`/`NV_RS_STOCK_DRM_KO`, sonst
    `modinfo -n`), sonst wie bisher 580.178.04 (kein Stock-Modul; Stage 2 braucht keins);
  - `580.*` → Form 580, `615.71.09` → Form 615, alles andere wird abgelehnt;
  - `nv_rs_release_args`: 580 `gsp_abi=580 driver_version=<rel>`, 615 `gsp_abi=580 ga10x_gsp_rm=<rel>
    driver_version=<rel>` (wie der 615-Trial [HW]); der Trial baut seine Release-Parameter jetzt damit (gleiche
    Argumente wie vorher).
- **580 unverändert:** gleiches Stock-Verzeichnis `kernel/nvidia-580-open`, gleiche Parameter und Prüfungen, gleiche
  GRUB-Einträge (`42_nvidia_rs` byteweise gleich, offline gerendert und verglichen), Boot-Hook gleiches Verhalten.
- **615.71.09:** `nvidia_rs` mit `ga10x_gsp_rm=615.71.09`, dann Bridge, `modprobe video` (wie bisher, mit
  `drm_ttm_helper`), Stock-`nvidia-modeset.ko` und -`nvidia-drm.ko modeset=1` per `insmod <Pfad>` (Pfad aus
  `modinfo -n`, bei der Installation in den Hook geschrieben). Geladen wird nichts, solange nicht beide Stock-Module
  und die Bridge (`MODULE_VERSION` = `NV_RS_MODESET_RELEASE`) die Version des Release tragen [OGKM 615:
  `nvidia-modeset-linux.c:2299`, `nvidia-drm-linux.c:78`; Handshake `nv-modeset-interface.c:162`,
  `nvkms-kapi.c:4139`]; geprüft bei der Installation, vor dem Abbau in `reload_stage1.sh` und im Boot-Hook.
  Firmware `nvidia/615.71.09/{gsp,ucodes}_ga10x.bin` wird wie die Ada-Boot-Ucodes geprüft (Install: Warnung,
  Reload: Abbruch, `NV_RS_ALLOW_MISSING_FW=1`).
- **Stage 2 nur 580:** unter 615 kein Stage-2-GRUB-Eintrag, keine Stage-2-Module (alte werden aus
  `updates/nvidia-rs` entfernt), der Hook lehnt `nv_rs_desktop=stage2` ab. `uninstall_desktop_boot.sh` brauchte
  keine Änderung; `verify_desktop_acceptance.sh` enthält kein 580 (aber RTX-3080-Ti-/GNOME-Annahmen).
- **Geprüft [OFF]:** `bash -n`, shellcheck (keine neuen Befunde gegenüber vorher), Hook und GRUB-Datei für 580/615
  offline gerendert (nur Text). Nichts ausgeführt, nichts geladen.
- **Offen / nicht hergeleitet:**
  - **Void-Rechner des Nutzers:** ☑ erledigt mit `cc68e1b1`, siehe „runit/Void“ unten. Ursprünglicher Befund: Die Desktop-Skripte waren Ubuntu-spezifisch:
    systemd-Dienst (`systemctl`; Void hat runit), MOK-Signatur Pflicht (`sign_modules.sh`, `reload_stage1.sh`
    prüft die Signatur), GRUB-Eintrag mit `recordfail` und `/boot/initrd.img-<kver>` (Void: `initramfs-<kver>.img`),
    `GRUB_DEFAULT=saved` über `/etc/default/grub.d/` (Debian-Patch von `grub-mkconfig`), `gdm3`. Auf Void bricht
    `install_desktop_boot.sh` ohne MOK sofort ab (vor jeder Änderung), mit MOK erst bei `systemctl` (halb
    installiert). Portierung (runit-Hook, Initramfs-Name, GRUB-Standard) braucht eine Entscheidung des Nutzers.
  - ☑ `depends:` von Stock-`nvidia-drm.ko`: [HW] auf Void scheiterte `insmod nvidia-drm.ko.zst` mit „Unknown symbol
    in module“ (nur `drm_ttm_helper` und `video` geladen). Fix `c3c107f5`: `nv_rs_load_stock_deps` lädt das
    `modinfo -F depends` des Stock-Moduls ohne die NVIDIA-Module, im Hook und in `reload_stage1.sh`.
  - `enable_resizable_bar=0` setzt der Trial auf dem Anzeige-AD102, Stage 1 (wie bei 580) nicht; laut
    Parameterbeschreibung wird ReBAR bei primärer Boot-Anzeige ohnehin übersprungen.
  - 620/621 (Profile vorhanden) lehnt die Regel bewusst ab, bis sie auf der Karte laufen.
##### runit/Void (`pr/desktop-boot-615` `cc68e1b1`) [OFF]

- **Rechner des Nutzers** (Angaben des Nutzers, 2026-12-09): Void Linux, `/sbin/init` → `runit-init`, sddm als
  runit-Dienst (Xorg), Root und `/boot` auf f2fs, `/boot/efi` vfat, Secure Boot aus, `CONFIG_MODULE_SIG=y` ohne
  Zwang, GRUB mit `/etc/grub.d` (grub-customizer installiert), `GRUB_DEFAULT="0"`, kein `/etc/default/grub.d`,
  dracut (`/boot/initramfs-<kver>.img`, enthält die Stock-`nvidia*.ko` und `gpu_unlock.ko`), Stock 615.71.09 als
  xbps-DKMS (`nvidia-next-dkms`) unter `kernel/drivers/video/*.ko.zst`, GPU `0000:0d:00.0`. `/etc/runit/2` führt
  ein ausführbares `/etc/rc.local` vor `runsvdir` aus.
- **Umsetzung, Ubuntu-Pfad unverändert:**
  - `desktop_release.sh`: `nv_rs_init_system` (systemd/runit), `nv_rs_dm_service`/`nv_rs_dm` (gdm3 per `systemctl`,
    unter runit der aktivierte Display-Manager per `sv`), `nv_rs_signature_required`/`nv_rs_sign_modules`.
  - `sign_modules.sh`: `NV_RS_SIGN_OPTIONAL=1` lässt die Module ohne Schlüssel unsigniert; gesetzt nur, wenn weder
    Secure Boot noch `module.sig_enforce` an ist (dann lädt der Kernel unsignierte Module mit Taint E).
  - `install_desktop_boot.sh`: unter runit startet eine markierte Zeile in `/etc/rc.local` den Hook (vor sddm).
    Außerhalb von Debian/Ubuntu folgt der GRUB-Eintrag der Form von `grub-mkconfig` (load_video, gfxpayload=keep,
    partmap/fs aus `grub-probe`, `initramfs-<kver>.img`); offline gerendert, gleiche Struktur wie Voids eigener
    Eintrag. Der Debian-Eintrag ist byteweise unverändert.
  - **Einmal-Boot:** Auf Void wird der Eintrag im GRUB-Menü gewählt; `GRUB_DEFAULT` bleibt, nichts schreibt
    `grubenv`. **[ANN]** Ob GRUBs `save_env` auf f2fs `next_entry` löschen kann, ist nicht belegt; mit
    `grub-reboot` könnte sonst jeder Boot in Stage 1 landen.
  - `reload_stage1.sh`: Display-Manager über `nv_rs_dm`; Signaturprüfung nur mit MOK-Zertifikat oder Pflicht.
  - `uninstall_desktop_boot.sh`: entfernt die `rc.local`-Zeile, `systemctl` nur unter systemd.
- **gpu_unlock (Nutzer: nicht sperren):** Der Stage-1-Eintrag übernimmt nur `GRUB_CMDLINE_LINUX(_DEFAULT)`, darin
  steht kein `gpu_unlock.targets=`; `gpu_unlock` lädt also ohne Ziele und wirkt laut Trial-Skript nur auf seine
  Ziele (wie in den Trials).
- **Geprüft [OFF]:** `bash -n`, shellcheck (nur eine Info der bestehenden Art), GRUB-Einträge gerendert,
  `rc.local`-Zeile auf einer Kopie einmal eingefügt und wieder entfernt. Nichts ausgeführt.
- **Für den Nutzer:** `NV_RS_PCI_TARGET=0000:0d:00.0` setzen (Standard ist `0000:01:00.0`). Bridge vorher mit
  `make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09` bauen.

- **Auf der Karte (Nutzer):** zuerst 615-3a (Bridge) wie oben; dann Stage 1 unter 615 auf einem Ubuntu-artigen
  System mit `install_desktop_boot.sh` + `grub-reboot`, auf Void von Hand (die Schritte des Hooks, einmalige Boot
  per GRUB-`e` mit `module_blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm` wie im Trial).

### Phase 620 (danach; der Nutzer installiert 620.85.02)

| Stufe | Inhalt | Owner | Status |
|---|---|---|---|
| **620-1** | Release-Tabelle, `GSP_RM=auto`, Desktop-Boot über die Tabelle (Plan-PR 8–10: fw `44d244a9`, `db6fe461`, `0dd6e016`, `b3f136aa`, `3bb74724`; Export `nv_rs_profile_driver_version_fit` in die `-u`-Liste). Am besten noch vor dem Wechsel, damit Trial und Boot 620 sofort erkennen | A | ☐ |
| **620-2** | Restliche 620-Profilarbeit (Plan-PR 7: sc `f77e6f11`, `4c393387`, `e8a1b6a9`, `4ff5370e`); `reviewed.json` `function:_issueRpcLarge` seit #750 neu begründen | A | ☐ |
| **620-3** | Compute-Trial 620 auf der Karte (Hardwarepunkt #19) | N | ☐ |
| **620-4** | Modeset und Display: `nv-modeset-interface.h` ist gleich wie 615, also nur Versionsstring und Profildaten; NV0073-/NVKMS-Controls von 620 als Profildaten | A, dann N | ☐ |
| **620-5** | Desktop und Spielen wie 615-4/615-5 | N | ☐ |

### Phase 621 (danach)

Wie Phase 620 mit dem Profil 621.73.03. Es ist schon in Upstream und erbt die Punkte von 620. Nur die Hardware-Läufe
und eventuelle Display-Unterschiede kommen dazu.

## 6. Noch nachzureichen oder zu implementieren

### PR-Serie (Quelle und Details: Übergabe auf `series-cleanup`, Abschnitt 5)

| Plan-PR | Inhalt | Quelle | In `wip-stuff`? |
|---|---|---|---|
| 4 | GA10x-Boot-RPCs wie Stock (IDLE_CHANNELS, SWITCH_TO_VGA, SET_GUEST_SYSTEM_INFO, RATS) | sc `1d893604`, `8434054f`, `10a0e5a5`, `10ba7c06` | nein |
| 5 | GSP-Transport: Header zählt weniger als er trägt; auf #750/#791 neu aufsetzen | sc `ff301eb2` | nein |
| 6 | GPU_EXEC_REG_OPS wie Stock | sc `ca074b63`, `5fe3da9e`, `521e3e87`, `7cc7ef32` | nein |
| 7 | Profile 620/621: GMCAPI-Send, Interleave, Review | sc `f77e6f11`, `4c393387`, `e8a1b6a9`, `4ff5370e` | nein (620-2) |
| 8–10 | Release-Tabelle, `GSP_RM=auto`, Desktop-Boot über die Tabelle | fw `44d244a9`, `db6fe461`, `0dd6e016`, `b3f136aa`, `3bb74724` | nein (620-1) |
| 11 | Ada-Desktop-Trial | ad (s. 615-4) | nein (615-4) |
| 12 | GPU-Fault-Probe, Gaming-Benchmark | ad `b3a6072a`, `a5c61f6b` | nein (615-5) |

### Lücken im Code (offline zu schließen)

- **Nicht portiert:** ECC-DBE-Page-Offlining; die globale HIGH-Compute-Policy (GPUDB).
- **Ledger MISSING:** `SEMAPHORE_SCHEDULE_CALLBACK`, `TIMED_SEMAPHORE_RELEASE`, `GPUACCT_PERFMON_UTIL_SAMPLES`
  (`MMU_FAULT_QUEUED`: siehe „Erledigt“ unten).
- **Ledger PARTIAL:** RC-Journal, NOCAT, Recovery-Refresh.
- **615-Lücken** aus `reports/future-wip-log.md` (fw): MEMACCT, Klasse 0x73, Heap-Lücke (+0x5f0000; dazu fehlt
  `FB_STATS_GET` `0x2080132f`, Abschnitt 5, 615-2).
- **Erledigt, nicht mehr offen:** SET_INTERLEAVE_LEVEL unter 615 (`4051a09b`); `MMU_FAULT_QUEUED` ist durch H0 auf
  AD10x bedient (Fault-Puffer bei GSP-RM, Poll-Worker), das Event selbst wird weiter nur geloggt.
- **Ältere Dubletten:** #1006 deckt sie **nicht** ab (Prüfung am 2026-12-09):
  - die lokale Closure `le32` in `gsp_gmc.rs` (~Z. 1690);
  - `put`/`get`/`quad`/`copy_block`/`clear` in `rmapi/gpu.rs` (~Z. 3260).

  Beide sind durch `le::idx` bzw. die Byte-Helfer zu ersetzen, als eigener PR auf `upstream/master`.

### Hardware (Nutzer), noch nie gelaufen

- Diagnose-Fall 11 (CUDA, VDPAU, mpv-Vulkan);
- hwmon nach der #1244-Runde (`sensors` einmal und mit `watch -n5`);
- Desktop Hotplug, Suspend, A1/A3 formal;
- #32 Regops (nach Plan-PR 6);
- #19 alle Profile auf der Karte (620 und 621; erst nach den offenen Profilpunkten, Abschnitt 4).

Gelaufen und damit hier gestrichen: 615-1 mit `wip-stuff` (`run-20261209-135225`), der H0-Trial
(`run-20261209-155907`) und der Stage-1-Desktop (2026-12-10), alle Abschnitt 5.

Davor jeweils `HANDOFF.md` aktualisieren und den vollen Gate laufen lassen. Der Trial startet per sysrq neu, außer mit
`sudo NO_REBOOT=1 …`; eine Kernel-Panic startet über `panic=30` trotzdem neu.

## 7. Upstream beobachten (offene PRs, nicht in `wip-stuff`)

| PR | Kopf | Bedeutung |
|---|---|---|
| #1084 | `5f5279ed` | Klassen-DB der Profile auch für andere Chips; ändert `driver_profile.py`. Nach dem Merge: `upstream/master` hier einmergen, die drei `add`-Läufe (615/620/621) wiederholen, `generate --check` prüfen. Für die 4090 selbst nicht nötig |
| #1037 | `24c07836` | Der Live-Gate akzeptiert 580.196.07-Firmware. Hilft dem Nutzer, der keine 580.178.04-Firmware hat |
| #1082 | `79bc43d5` | Integrationspläne je Generation; ändert die Zahl der Gate-Schritte (AGENTS.md nennt 36/36) |
| #1128 | `d110e443` | #1034-Serie: Auswahl von Display-, Media- und Link-Schnittstellen in `display.rs`/`nvlink.rs`/`multi_gpu.rs` umgebaut. Reiner Umbau, für die 4090 nicht nötig. Mergt sauber |
| #1130 | `3e3bdab2` | #1034-Serie: Engine-Freigabe aus begrenzten Masken (`ExposedEngines`, `filter_ce_caps`). Berührt die CE-Caps-Antwort `0x2080_2a0a` der 4090 (dort laut [O] stock `e2` für die Async-CEs); Gleichwertigkeit nicht geprüft. Mergt sauber, kollidiert mit #1131 |
| #1131 | `a5740277` | #1034-Serie: Split-RM-Init über `StartupPlan`. Umbau der Init-Reihenfolge der 4090; Konflikt mit `wip-stuff` in `ga10x.rs` und mit #1130 |
| #1227 | `30eb948c` | GSP-RM-Kanäle und -Geräte vor dem Abbau der Client-DMA freigeben (abruptes Prozessende: IO_PAGE_FAULT, MMU_FAULT_QUEUED, RC), nicht bestätigte Clients bleiben gepinnt, `drop_subtree` von unten nach oben. **Nicht übernommen:** Es ist eine Alternative zu #1025, das `wip-stuff` schon hat (Channel-Groups zuerst), und baut den Abbau in `gsp_route.rs` um; vier Konflikte mit #964 (Zustellung vor dem Free, Nonstall-Aktionen, `gsp_forget_posts`, `retire_channels_host`). Wieder ansehen, sobald beim Beenden eines Programms auf der 4090 IOMMU- oder MMU-Faults auftreten, oder wenn #1227 auf `master` landet |
| #1224 | `0346ac22` | CONTINUATION_RECORD auf dem GMC-Pfad. Unter 615 bisher nicht gebraucht; vor allem für 620 |
| #1230 | `7a3a7efd` | Reine UVM-Push-Encoder für AD10x (CE-Copy/Memset/Semaphore, Host-WFI/Membar/TLB-Invalidate/Replay/Cancel, GPFIFO-Arithmetik) mit Oracle-Vektoren aus den Stock-Quellen (620.73.04), ohne Aufrufer. Baustein für einen UVM-Kernel-Kanal auf GSP-RM-GPUs (den nvidia_rs dort nicht hat), also für HMM H2+ und Migration; für Display/Vsync nicht nötig. Die Encoder sind unter 615 gleich (615→620 nur toter Code `turing_membar_after_transfer` und das Lesen des Work-Submit-Tokens, beides nicht im PR). §4: `method_inc`/`method_noninc` und `DMA_SEC_OP_*` gibt es schon in `uvm/pushbuffer.rs`. Übernehmen, wenn der Kernel-Kanal drankommt |
| #1234 | `ee93a71a` | Gemeinsamer Kernel-CE-Kanal-Konstruktor (`kchan`, `ga10x_kchan`, nach `ceutilsConstruct_IMPL`, R580 und GMCAPI), per Default unbenutzt, plus „retained“-VA-Einträge in `ga10x_objects` für dessen Rollback (ändert auch `drop_mirror_slot` bei unbestätigtem Free). Zusammen mit #1230 der Baustein für den UVM-Kernel-Kanal (HMM ab H2). Konflikte mit `wip-stuff` in `ga10x.rs`, `ga10x_objects.rs`, `gsp_route.rs`. Übernehmen, wenn der Kernel-Kanal drankommt |
| #1231, #1232 | `9a8a3535`, `54a156ad` | Neue reine UVM-Module (`r620_irq`/`r620_faults`, `managed` mit LRU-Eviction), bei uns nicht vorhanden und nicht verdrahtet; für H1+ beobachten |
| #1233, #1236, #1240, #1241 | – | Stage 2 (eigenes `nvidia_rs_modeset`/`nvidia_rs_drm`): R620-Explicit-Sync/VRR/LUT, DP-1.4a-DSC, PRIME-Staging, Ada-D0b/620-NVKMS-ABI. Für Stage 1 (Stock-`nvidia-modeset`) nicht relevant |
| #1237 | `4b2c6c00` | Fork-Merge (GA102/GA106-Arbeit), nicht für uns |
| #1239 | `615c33ba` | Ist `wip-stuff` selbst, als Upstream-PR geöffnet; der Kopf folgt `wip-stuff` |
| #1188 | `533242df` | GR-Puffer mit Copyback, Budget für 40 GR-Kontexte. Erst bei vielen gleichzeitigen GL/CUDA-Kontexten |
| #1202 | `0ec28c53` | Fuzz-Abdeckung der 621.73.03-Control-Tabelle auf modelliertem AD102; überschneidet sich mit #1226 bei den 620-Punkten |
| #1250 | `f2890b36` | `ga10x_gsp`: Radix3-Firmware-Image seitenweise allokieren, PCI-Leases mit dem DMA-Kontext aufgeben. Berührt den GSP-Start der 4090; noch nicht durchgesehen |
| #1242, #1243, #1249 | – | Doku (GB203-Feldbericht, Übernahme-Anleitung, GB203-Smoke). Nicht für uns |
| #1214, #1225 | `93de7894`, `85e695df` | 620/621: Interrupt-Tabelle, `DISP_LOW`, NV0073-Größen, GMCAPI-Dispatch. 615 hat laut #1214 die 580-Größen |

## 8. Fakten für die Arbeit am Code

- **Exports:** Neue `#[no_mangle] nv_rs_*`-Exports gehören in die `-u`-Liste in `src/nvidia/Makefile`.
- **Kernel-Code:**
  - Stack höchstens 1024 Byte; kein Floating Point;
  - kein `memcpy`/`memset`/`memmove`/`memcmp`. String-`==`/`match` erzeugt `memcmp` über die GOT, `copy_within`
    erzeugt `memmove`; stattdessen `le::idx::{copy, zero, fill, eq, copy_within}` bzw. `gsp_event::name_eq`.
- **Profile:** `src/nvidia/src/profile/v*.rs` und der Block `// BEGIN profiles` … `// END profiles` sind generiert.
  Neue Fakten kommen in `tools/gmc_facts.py`, Review-Entscheidungen in `analysis/driver-profiles/<rel>/reviewed.json`.
- **Release-Unterscheidung** nur über Profildaten oder Tabellenzeilen.
- **Stock-Status-Codes:** INVALID_ARGUMENT 0x1f, INVALID_PARAM_STRUCT 0x3a, INVALID_STATE 0x40, NOT_SUPPORTED 0x56,
  INSUFFICIENT_PERMISSIONS 0x1b.
- **Maschine des Nutzers:**
  - RTX 4090 (AD102, `0000:0d:00.0`) als einzige GPU und zugleich Anzeige;
  - Void Linux, Kernel 7.3.1, IBT an, `CONFIG_MODVERSIONS` aus, X11;
  - installiert ist 615.71.09 (Beta); 620 stable steht als Update an, 621 ist verfügbar;
  - Reihenfolge laut Nutzer: erst 615 komplett, dann 620 installieren und komplettieren, dann 621;
  - **kein Downgrade auf 580.**

## 9. Logbuch (neueste oben)

### 2026-12-10

- **#1199 Runde (`88e8d626`, hier `c97cb8d5`), ohne Prüfung auf Wunsch des Nutzers sofort gepusht:** `ModesetRegistry::close_gpu`
  verweigert einen Close, für den die aktuelle Registrierung kein Open hält (`-EINVAL`), damit ein später Close einer
  Sitzung von vor Entfernen + Reprobe am selben PCI-Platz nicht das Open und den IN_USE-Beitrag des Nachfolgers abzieht.
  Vorher: Branch-Merge von `master` `b7fa05ac` (`28fd408c`), ebenso #980 (`12ab5610`) und #1254 (`cb283c3f`).
  Offen: Wiederverwendung der Sitzung im Standalone-DRM ohne frisches Open (älter als der PR); Finding 1 (Stage-1-Loader)
  betrifft die Skripte von #1200.

- **`0x20800146` → `STATE_IN_USE` geklärt, `pr/gmc-compute-mode-host` (`828e7b63`, von `upstream/master`; hier `6184ce80`):**
  `0x20800146` ist `RELEASE_COMPUTE_MODE_RESERVATION`. Stock 615 (`subdeviceReleaseComputeModeReservation_IMPL`,
  `subdevice.c:449`) antwortet `STATE_IN_USE`, wenn der Client die Reservierung nicht hält; im Default-Modus übernimmt
  jedes ACQUIRE sie (`subdevice_ctrl_gpu_kernel.c:2178ff`). Mehrere Clients (Steam, Chromium) erklären die 6 Antworten,
  unsere Logik in `gpu.rs` ist gleich. Abweichung gefunden: ACQUIRE/RELEASE (Flags 0x118) und QUERY_RULES (0x109) sind
  bei Stock CPU-RM-eigen (kein ROUTE_TO_PHYSICAL, kein GSP-Aufruf), nvidia_rs schickte sie an GSP-RM. Jetzt
  `gsp_host_side_control`; SET_RULES (0x130) geht weiter an GSP-RM und setzt nach dessen OK die lokale Kopie
  (`set_compute_mode_rules`, GMCAPI- und 580-Pfad). Konflikt beim Cherry-Pick nur in der Liste (`0x2080_0122`), beide
  behalten. Geprüft: fmt, clippy, `--no-run`, IBT-Build, Gate (Branch 1008 B, hier 1016 B), Profile; §4-Scan leer.
  **HW:** beim nächsten Desktop-Lauf darauf achten, dass `0x20800145/146` nicht mehr als `control -> GSP-RM` im Trace
  stehen.

- **#1244 Runde 3 (`a4acc659`, hier `a0da141e`, nur Kommentar):** Nach einem Ausfall des Providers (z. B. GSP-RM-Neustart) stoppt
  der Beobachter; er startet mit dem nächsten Sysfs-Lesezugriff neu (neue Baseline), nicht beim Relink. So dokumentiert
  im Adapter und in `hwmon_poll_ms`.

- **#1244 Runde 2 (`pr/gmc-hwmon` `0071e419`, hier `3f228aee`):** Der RUSD-Beobachter pollt höchstens alle 500 ms
  (`NV_RS_HWMON_OBSERVE_MAX_MS`), unabhängig von `hwmon_poll_ms` (unter der kleinsten Altersgrenze von 1,2 s); Sysfs-Leser
  bleiben bei `hwmon_poll_ms`. Der Objekt-Fallback greift auch ohne verbleibendes Objekt (nach dem letzten Free: leere
  Maske wie Stock). `hwmon_poll_ms` sagt jetzt, dass es nur das Lesen steuert; die Firmware-Sammlung wird beim Link
  angefordert. Geprüft: fmt, clippy, `--no-run`, IBT-Build, Gate True, Fixture kompiliert.

- **Handoff-Listen nachgezogen:** Kopfblock (Basis: `master` 3 Commits weiter), Abschnitt 2 (Aufbau; 2.1 mit den
  Upstream-Nummern der eigenen PRs #1197–#1200, #1244–#1248, den noch nicht geöffneten Branches, #1104 in `master`
  gemergt, neue Köpfe von #1096 und #1218 noch nicht nachgezogen; Prüfschleife zählt Cherry-Picks), Abschnitt 3
  (Agent-Prüfungen auf `6dcb7c52`), Abschnitt 4 (Desktop-Befunde [HW] vom 2026-12-10), Abschnitt 5 (615-3 ☑ [HW],
  615-4/615-5 ◐ [HW]), Abschnitt 6 (Hardware-Liste), Abschnitt 7 (#1129 in `master` gemergt, neue Köpfe, #1202, #1250).

- **#1244 Runde (`pr/gmc-hwmon` `9d1ac934`, hier `6dcb7c52`):** (1) Eine RUSD-Sektionsänderung wird auf den Lesezugriff davor datiert; nach einer Lesepause über der Altersgrenze (bei 500 ms Intervall 2 s) wird sie nicht ausgeliefert. Damit langsame Leser (`watch -n5 sensors`, einmaliges `sensors`) trotzdem Werte sehen, pollt der hwmon-Adapter einen Live-Limits-Provider (RUSD) selbst alle `hwmon_poll_ms` (Delayed Work, stoppt ohne Provider, wird beim Unregister abgebrochen). Das erste `sensors` direkt nach dem Link bleibt leer (Baseline). (2) Live-Limits (temp1_max/crit, power1_cap) verfallen mit der Live-Altersgrenze und fallen bei Fehlschlag und `-ENODEV` weg; statische Limits (580-Pfad) bleiben. (3) Lehnt GSP-RM die Union wegen der hwmon-Bits ab, schickt ein Objekt-Update die Objekt-Union allein und verwirft die Kernel-Maske (hwmon fragt nach 10 s erneut). Geprüft: fmt, clippy, `--no-run`, IBT-Build, Gate True 1016, hwmon-Fixture kompiliert. **HW offen:** `sensors` einmal und mit `watch -n5` prüfen.

- **#1200, Runden bis `a4818504` (alle per Cherry-Pick hier):** Neuladen kopiert vor jeder Prüfung `nvidia_rs.ko`, die Bridge und beide Stock-Module in ein privates Verzeichnis unter `/run` und prüft, signiert, installiert und lädt nur diese Kopien (`2e6ed1a1`); Lockdown wird auch über ein privates securityfs gelesen, ein nicht lesbarer Stand gilt als „erzwingt Signaturen“ (`2e6ed1a1`); die Installation kopiert die gebauten Module ebenso vorab und signiert/installiert die Kopien (`a4818504`). Ein letzter „trivial“-Fund (abgebrochene Deinstallation + Neuinstallation unter anderem Kernel, Stage-1-Eintrag ohne Hook) wird auf Wunsch des Nutzers nicht mehr umgesetzt, nur beantwortet.
- **#1244 = `pr/gmc-hwmon`, vom Nutzer geöffnet; auf der Karte bestätigt [HW]:** `sensors` zeigt `nvdriver-pci-0d00` mit +52,5 °C, 19,58 W, Limit 500 W (passt zu `nvidia-smi`); Temperaturgrenzen und Spannung haben keinen RUSD-Abschnitt (`-ENODATA`). CodeRabbit-Runde (`dc86df15`): Abo der hwmon-Abschnitte schon beim Verknüpfen (kein `SET_DATA_POLL` im sysfs-Lesepfad), Wiederholung nur bei unbestätigtem Abo höchstens alle 10 s (`Table::kernel_subscribed`), `request_kernel_poll` ohne frühen Rücksprung, Abschnitte nur solange ihr Zeitstempel sich binnen 2 × Intervall + 1 s geändert hat (`RusdFreshness`, Reset beim Verknüpfen), `VALID_LIMITS_LIVE` lässt den Adapter ein fehlendes Limit löschen. Danach `upstream/master` `f2ccce07` gemergt (`65065f7c`, Konflikt in `Ga10xGpu`-Feldern, beide behalten). Gate 1008 B.
- **#1247 = `pr/trial-health-driver-tasks`, vom Nutzer geöffnet** (`270c3023`): `stuck_pids all` (alte, vorsichtige Regel) für den Trial selbst, `stuck_pids driver` nur für den Referenzlauf von `prepare`; Stacks per `sudo -n` mit 5-s-Timeout, nicht lesbare werden mit root-Befehl markiert; Task-Namen mit `%q`.
- **PR-Übersicht für den Nutzer** (ohne Doku-Wunsch): anwendbar auf `master` und einzureichen `pr/gmc-vblank-trace`, `pr/gmc-console-mem-size` (Konflikt `rmapi_node.c` mit #1104), `pr/fb-heap-gmc-stock-reserve` (Konflikt `ga10x.rs`), `pr/uvm-hmm`; Texte geliefert für `gmc-hwmon`, `interleave-gsp-not-supported`, `gmc-channel-refusal-trace`, `trial-health-driver-tasks`, `fb-probe-hold-device`. `pr/disp-event-actions` wartet auf #964, `pr/rm-share-type-client` auf #1206.
- **Durchsicht der neuen Upstream-PRs #1231–#1243 (+ #1224/#1225/#1227):** Kein PR enthält Fixes für unseren Stage-1-/615-Pfad, die uns fehlen; deshalb keine Fixup-Runde. Einzige Kandidaten mit aktivem Code auf der 4090 ist #1234 (Kernel-CE-Kanal + VA-„retained“-Logik), ein Baustein für HMM, kein Fix; Einträge in Abschnitt 7.
- **PR #1200: Signaturpflicht neu geregelt, Hook an den Kernel gebunden, Snapshot hart** (Commit auf `pr/desktop-boot-615`, per Cherry-Pick hier): Signieren ist wieder Pflicht (wie in den 580-Skripten), `NV_RS_ALLOW_UNSIGNED=1` ist die ausdrückliche Ausnahme und gilt nur auf einem Kernel ohne `sig_enforce`, Lockdown und Secure Boot; das Parsen der GRUB-Kommandozeilen ist entfernt. `reload_stage1.sh` prüft die Signaturen vor dem Installieren. Der Hook trägt `INSTALL_KVER` und verweigert in einem anderen Kernel; die Installation zieht Einträge eines Hooks für einen anderen Kernel vorab zurück. Der Snapshot bricht vor jedem Abbau ab, wenn eine Kopie fehlt. **Für den Nutzer:** `nvdiag.sh` Fall 1 braucht jetzt `NV_RS_ALLOW_UNSIGNED=1` (kein MOK-Schlüssel auf Void).
- **Kernel-Log nach der Spielsitzung (`nv2`, 14:39):** Taint 12288 wie vorher, kein Oops, kein Xid, kein Prozess im Zustand D. `nvidia-smi`: 54 °C, P8, 1661 MiB, Xorg/Steam/Chromium als Grafikprozesse. RM-/UVM-Antworten ungleich 0: `UVM_MM_INITIALIZE` → `0x10006` (`WARN_NOTHING_TO_DO`, erwartet bis H2), `0x2080a0a4`/`0x12a` → `0x56` (bekannt), `0x20800146` → `0x63` (`STATE_IN_USE`, 6-mal, noch nicht gegen Stock geprüft), `0x90960101` `SET_ZBC_COLOR_CLEAR` → `0x80` (`INSUFFICIENT_ZBC_ENTRY`, einmal), `0x2080014b` `GET_INFOROM_OBJECT_VERSION` → `0x57` und `0x20801357` `FB_DRAM_ENCRYPTION_INFOROM_SUPPORT` → `0x56` (GeForce ohne InfoROM; Stock-Antwort noch zu bestätigen).
- **PR #1200: veröffentlichtes Menü auch ohne Quelldatei prüfen** (Commit auf `pr/desktop-boot-615`, per Cherry-Pick hier): nach einer abgebrochenen Deinstallation (Quelle und Hook weg, Menü noch mit Stage 2) wird das Menü vor jedem Ersetzen neu erzeugt; Testfall in `test_desktop_install_retry.py`.
- **Erstes Spiel unter Stage 1 ☑ [HW, Nutzerbericht]:** Magic: The Gathering Arena über Steam/Proton etwa 30 Minuten gespielt, ohne Absturz oder Hänger (Stand `wip-stuff` mit NV9010-Fix, Desktop mit Composition Pipeline). Proton übersetzt Direct3D nach Vulkan, damit läuft Vulkan unter Last (vorher nur `vkcube`). Kernel-Log der Sitzung noch nicht gesichtet. Betrifft 615-5 (Spielen); CUDA (`cuInit` 999), VDPAU und mpv/libplacebo-Vulkan bleiben offen (Diagnose-Fall 11 ausstehend).
- **PR #1200, Runden bis 9b925622 und Tests** (alle per Cherry-Pick hier): Signierschritt vor jedem Zurückziehen von Menüeinträgen; bei Release-Wechsel des installierten Hooks werden alle seine Einträge vorab zurückgezogen (`nv_rs_hook_differs`, mit `reload_stage1.sh` geteilt); Signaturpflicht liest auch die erzeugte `grub.cfg` und den aktiven Lockdown (`/sys/kernel/security/lockdown`, sonst `lockdown=` des laufenden Kernels); Wiederholung nach abgebrochenem Stage-2-Rückzug erzeugt das Menü vor jedem Ersetzen neu. Neue Tests `test_desktop_install_retry.py` (Wiederholung, späterer und früher Publisher-Fehler) und Lockdown-Fälle in `test_desktop_signature_policy.py`; nur kompiliert, nicht ausgeführt.
- **Stresstest, Teillauf [HW]** (`nvdiag.sh 10` auf `42cbc998`): glmark2 Score 26009 (voller Lauf; der Lauf ohne Vsync vom Nutzer abgebrochen), **Vulkan erstmals auf nvidia_rs**: `vulkaninfo` (RTX 4090, 615.71.9.0, Vulkan 1.4.351), `vkcube` 20 s durchgelaufen; 10 X-Neustarts sauber (glxinfo identisch); max. 58 °C, 157 W; Taint vorher/nachher 12288, keine Kernel-Fehler. **Offen:** CUDA `cuInit` = 999 (`cuda_basic`, Parity-Suite; `/dev/nvidia-uvm` vorhanden, Ladeparameter wie im Trial bis auf `enable_resizable_bar=0` und `ga10x_replayable_faults`), VDPAU fällt auf Software zurück, mpv/libplacebo `vkCreateDevice` = `VK_ERROR_INITIALIZATION_FAILED` (vkcube geht). Diagnose-Fall 11 (strace + Trace) an den Nutzer gegeben.
- **PR #1200: veröffentlichte Einträge zählen für die Signaturpflicht** (Commit auf `pr/desktop-boot-615`, per Cherry-Pick hier): Die Installation liest auch die `linux`-Zeilen der Einträge in `/etc/grub.d/42_nvidia_rs`; verlangt einer davon Signaturen, ist der Schlüssel Pflicht, weil die Module vor dem neuen Menü ersetzt werden.
- **PR #1200: Stage-2-Eintrag zuerst zurückziehen, Fixture-Stub** (Commit auf `pr/desktop-boot-615`, per Cherry-Pick hier): Bei einer 615-Installation über eine 580-Installation entfernt das Installationsskript einen vorhandenen Stage-2-Eintrag aus `/etc/grub.d/42_nvidia_rs` und erzeugt das Menü neu (Schritt 0), bevor Module, Hook oder Regeln geändert werden. `test_desktop_install_modules.py` hat jetzt den `update-grub`-Stub wie die anderen Desktop-Fixtures.
- **Desktop-Sitzung unter Stage 1 ☑ [HW]** (`nvsddm`, normale `xorg.conf` mit `ForceFullCompositionPipeline` und `ForceCompositionPipeline=On`, `wip-stuff` mit dem NV9010-Fix): rote Monitore (xsetroot), dann der sddm-Greeter auf allen drei Monitoren; Anmeldung als gee, Openbox-Sitzung, Chromium und Slimjet gestartet. sddm: „Greeter session started successfully“, „Authentication … successful“, „Session started true“; Xorg ohne `(EE)`, Mode-Set aller drei Monitore mit Composition Pipeline; `ps` zeigt Xorg und `sddm-helper … openbox-session`. Kernel-Log (letzte 800 Zeilen, bis 30 s nach dem sddm-Start): kein Oops, keine Ablehnung, kein RM-Fehler. Der Neustart danach kam vom Alias `nvsddm` (nach `nv6` folgt `sync` und `reboot`), kein Absturz. Nächster Schritt: längere Sitzung ohne automatischen Neustart (`nv1`, dann `nvstart`), danach Kernel-Log prüfen.
- **PR #1200: `sig_enforce` bleibt an, GRUB-Weg vorab gewählt** (Commit auf `pr/desktop-boot-615`, per Cherry-Pick hier): `module.sig_enforce` ist im Kernel `bool_enable_only` (`kernel/module/signing.c`), ein späteres Falsch wird mit `-EROFS` abgelehnt; jetzt verlangt jeder wahre Wert Signaturen (Test angepasst). `nv_rs_grub_select` wählt im Preflight von Installation und Deinstallation `update-grub` oder `grub-mkconfig`/`grub2-mkconfig` mit vorhandener `/boot/grub/grub.cfg`/`/boot/grub2/grub.cfg` und bricht vor jeder Änderung ab, wenn es nichts davon gibt; `nv_rs_grub_update` führt das Gewählte aus. Void hat `update-grub` (Info-Datei des Nutzers), für ihn ändert sich nichts.
- **Vsync auf der Karte ☑ [HW]** (`nvdisp`, `wip-stuff` mit `29f9f7c5`, ohne Composition Pipeline): glxgears mit vsync 144,3 / 143,9 FPS (vorher 3 Frames in 13,8 s). Im Trace meldet NVKMS je X-Start drei Callbacks über 0x9010 an (Heads 1–3, `vblank cb add`), der Vblank-Interrupt geht an (EN `3f0060` → `3f0062`), „DISP seen“ steigt, `unhandled DISP` und `DISP masked` bleiben 0. Dispatches: 0x400 alle ~2,37 s, also ~432/s = 3 Heads × 144 Hz. Beim Beenden von X werden alle drei wieder abgemeldet und der Interrupt aus (`3f0060`). Keine Ablehnung, kein Fehler, kein Oops. Nächster Schritt: wieder mit Composition Pipeline und sddm (`nvsddm`).
- **Grund für den ausgebliebenen Vblank-Callback gefunden** (`pr/gmc-vblank-trace` `d1c866c3`, hier `29f9f7c5`): Der Nutzer hat bestätigt, dass das installierte `nvidia_rs.ko` den 0x9010-Fix enthielt (`strings`, HEAD `788c13b2`). `nvRmApiAlloc` im Stock-NVKMS lässt `paramsSize` in NVOS64 auf 0 (`nvkms-rmapi-dgpu.c:37-45`); Stock-RM nimmt die Größe aus der Klasse (`rmapiParamsCopyInit`, 615 `alloc_free.c:138`). `alloc_vblank_callback` hat `size < 32` mit `0x1f` abgelehnt, ohne Trace-Zeile. Jetzt wird `paramsSize` nicht gelesen, und jede Ablehnung im Pfad schreibt eine Trace-Zeile. Gate: Branch 1008 B, `wip-stuff` 1016 B. Prüfung auf der Karte offen.
- **`nvdisp`-Lauf nach dem 0x9010-Fix:** unverändert (glxgears mit vsync 3 Frames in 13,8 s, ohne 45.000 FPS). Im Kernel-Log keine einzige `vblank cb …`/`vblank dispatch`-Zeile, auch keine Allokation 0x9010; andere Trace-Zeilen sind da. Offen, ob das neue Modul geladen war (Push 10:29 UTC, Lauf 11:36 Ortszeit); Prüfung beim Nutzer mit `strings` auf „vblank cb add“ im installierten `nvidia_rs.ko`. Die vier 0x79-Events von glxgears hängen an seinen eigenen Kanälen (nach `906f0101`), nicht an der Anzeige.
- **PR #1200: `module.sig_enforce` wie der Kernel** (`f36c5b97`, hier `5e377aaf`): CodeRabbit hat `module.sig_enforce=true` als nicht erkannt gemeldet. Neu `nv_rs_cmdline_requires_signatures`: der letzte `module.sig_enforce`/`module.sig-enforce` entscheidet, gelesen wie `kstrtobool` (y/Y/t/T/1/on wahr, n/N/f/F/0/off falsch, sonst abgelehnt und ohne Wirkung, ohne Wert wahr); `lockdown=integrity|confidentiality` zählt auch. Test `tests/offline/test_desktop_signature_policy.py` (nur kompiliert, die Funktion per Hand mit den Fällen geprüft).
- **Vblank-Ursache gefunden und behoben** (`pr/gmc-vblank-trace`, `f742895f`, hier `11eeff6d`; Branch von `upstream/master` `7f9cbe7d`, noch ohne PR). Befund aus dem `nvdisp`-Lauf: ohne Composition Pipeline zeichnet glxgears 45.000 FPS sichtbar, mit vsync aber „3 frames in 13.9 seconds“; der Trace zeigt keine Allokation der Klasse 0x9010. Stock-NVKMS (580 und 615) meldet jeden Vblank-Callback über eine Allokation `NV9010_VBLANK_CALLBACK` unter seinem Subdevice an (`nvRmAddVBlankCallback`, `nvkms-rm.c:5300`), nie über NVOS61 (`nvkms-modeset.c:1981/4437`, `nvkms-vblank-sem-control.c:140`, `nvkms.c:4691`, `nvkms-headsurface.c:2290` laufen alle dorthin). Stock-CPU-RM baut das Objekt selbst und ruft `pProc(pParm1, pParm2)` aus seiner Vblank-Behandlung (`vblcbConstruct_IMPL`/`_vblankCallback`, 615 `vblank_callback.c`). nvidia_rs hatte keinen Handler; im GMCAPI-Modus ging die Allokation an GSP-RM, das nie einen Kernel-Funktionszeiger aufruft. Fix: `modeset_ffi` behandelt Allokation und Freigabe von 0x9010 selbst (GSP- und Nicht-GSP-GPUs), trägt den Callback in die NVOS61-Tabelle ein, schaltet den Vblank-Interrupt des Heads ein; Freigabe des Objekts oder des Clients entfernt ihn. NVOS61 add/remove nutzt dieselbe Registrierung (`vblank_cb_add`/`vblank_cb_remove`). Dazu Trace-Zeilen: `vblank cb add/remove`, `vblank dispatch` (erste 8, dann jede 1024.), `vblank intr` (EN vorher/nachher) und `vblank intr state` (DISP seen/unhandled/masked; neuer Zähler `disp_masked`). Checks: fmt, clippy, `--no-run`, Kernel-Objekt mit Gate (Branch 1008 B, `wip-stuff` 1016 B), §4-Scan ohne Treffer. Offen: Prüfung auf der Karte; Kopfbereich `head >= 8` wie bisher bei NVOS61 (stock prüft gegen die Zahl der Heads, `KDISP_GET_HEAD`); bei Freigabe des ganzen Clients wird nicht auf laufende Dispatches gewartet (der Slot bleibt bis dahin gesperrt).
- **PR #1200: Signaturpflicht aus dem neuen Eintrag** (`aa16339d`, hier `82611697`): Die Installation liest die GRUB-Kommandozeile der neuen Einträge vor dem Signieren; `module.sig_enforce=1`/`y` oder `lockdown=integrity|confidentiality` darin verlangen einen Signierschlüssel, auch wenn der laufende Kernel nicht prüft. `nv_rs_signature_required [CMDLINE]`, `nv_rs_sign_modules REPO_ROOT CMDLINE KO...`; `reload_stage1.sh` gibt keine Kommandozeile (lädt in den laufenden Kernel).
- **PR #1200: Overrides entfernt** (`39f6b6eb`, hier `cc657dcb`), auf Wunsch des Nutzers: `NV_RS_STOCK_MODESET_KO`/`NV_RS_STOCK_DRM_KO`, die Pfadprüfung und die Snapshots (Boot-Hook und Neuladen) sind raus. Stage 1 unter 615 lädt die Stock-Module, die `modinfo -n` im Modul-Index findet. Seit Runde 4 betraf fast jeder CodeRabbit-Fund die Overrides; der letzte (Symlink-Verzeichnisse wie `/lib` → `usr/lib` in der Pfadprüfung) entfällt damit.
- **sddm-Lauf (`nvsddm`, Stand vor #1206/#1226):** Greeter startet (sddm: „Greeter session started successfully“, „Connect“; Prozess läuft), Xorg setzt den Modus auf allen drei Monitoren, kein `(EE)`, kein Oops, keine RM-Fehler, alle `share`-Zeilen Status 0. Die Monitore bleiben trotzdem schwarz, auch `xsetroot -solid red` färbt nichts. Auffällig: Der Greeter-Client `c1d00014` gibt alle ~13 s einen GPFIFO-Kanal (`c56f`) frei und legt eine neue TSG mit drei Kanälen an (69,7 s / 82,9 s / 95,7 s), dazwischen keine Ioctls. Das sieht nach einem Timeout im Userspace-GL aus (Arbeit oder Present/Flip wird nie fertig). Nächster Test (`nvdiag.sh 9`): X ohne Composition Pipeline + `xsetroot` + `glxgears` mit und ohne VSync, um Scanout, GPU-Ausführung und Flip/Vblank zu trennen.
- **PR #1200, Runde 9** (`b6e5884e`, hier `0345652a`): Overrides der Stock-Module nur noch aus Pfaden, die allein root ändern kann (Datei und alle Verzeichnisse darüber root-eigen und für niemanden sonst beschreibbar; `nv_rs_root_only_writable`). 580 liest die Abhängigkeiten aus den kanonischen Dateien statt aus dem Modul-Index; die Regel für den kanonischen Pfad steht jetzt einmal in `nv_rs_stock_580_ko` (Hook, Installer, Neuladen).
- **#1226 per Cherry-Pick übernommen** (`2635932a`, `4332c2d8`, `b4025899`, `07ffe2be`): 620-Profilarbeit, alle Änderungen an das Release gebunden (ab 620 oder 588-Byte-Layout), unter 615 keine Verhaltensänderung. Konflikte nur in `v620_85_02.rs`/`v621_73_03.rs`, beide mit `driver_profile.py generate` neu erzeugt; 620 und 621 zählen in `wip-stuff` noch 8 offene Punkte (s. 2.3). Checks: fmt, clippy, `test --no-run`, Kernel-Objekt mit Gate (True, 1016 B), beide Profil-Checks, §4-Scan ohne Treffer. **#1227 nicht übernommen** (s. Abschnitt 7): Alternative zu #1025 mit Umbau des Abbaus, kollidiert mit #964.
- **PR #1200, Runde 8** (`68dfa17f`, hier `70af3648`): `reload_stage1.sh` liest das Release des installierten Boot-Hooks (`nv_rs_hook_release`: `FORM=` und bei 615 `DRIVER_VER=`, ohne den Hook auszuführen) und verweigert, bevor es etwas ersetzt, wenn der Hook für ein anderes Release ist. Das Skript nimmt dieselbe Sperre wie Installation und Deinstallation und lädt die Abhängigkeiten der Stock-Module, bevor es Module signiert oder installiert. Hinweis für Stage 2 auf Hosts ohne 580: `NV_RS_DRIVER_VERSION=580.178.04`.
- **#1206 in `wip-stuff` gemergt** (`9248126a`), ersetzt unseren COMPOSE-Fix aus `pr/rm-share-type-client`. Konflikte in `server.rs`: #1206s `share_resource`, `may_share_from`, `may_dup_from`, `share_check`, `Resource::new` und das Aufräumen in `free_client` übernommen; `Client::owned_by` aus `wip-stuff` bleibt; unser `forget_share_client`, seine Schleife und `SHARE_CLIENTS` entfernt (doppelt zu #1206). Unsere Trace-Zeilen und unser Knoten-Test bleiben. Gate-Fix: `MAX_SHARED_PIDS = 4` (s. 2.3). Checks: fmt, clippy, `test --no-run`, Kernel-Objekt mit Gate (True, 1016 B, kein `memcpy`), §4-Scan ohne Treffer. Neue Arbeitsregel: `wip-stuff` darf während des Bring-ups abweichen (2.2), Neuaufbau-Liste in 2.3. Lauf 11 lief noch mit unserem Fix; der nächste Lauf prüft #1206 auf der Karte.
- **PR #1200, Runde 7** (`d44c1987`, hier `e622b47f`): Indexierte Stock-Module verlangt die Installation nur noch unter 615; unter 580 läuft sie mit Hinweis weiter (Stage 2 braucht keine). Der Boot-Hook lädt die Stage-1-Abhängigkeiten, bevor er die Modul-Sperre schreibt oder nvidia_rs lädt. Installation und Deinstallation laufen unter einer exklusiven Sperre (`/run/nvidia-rs-desktop.lock`). Die Fixtures für Installation und Modul-Aufräumen kopieren jetzt `desktop_release.sh` (seit dem ersten 615-Commit fehlte es dort).
- **Nicht-root-OpenGL, Lauf 11 (`nvstrace`, Stand `9b12c03e` mit COMPOSE-Fix und #1205/#1215/#1217/#1218): behoben.** `glxinfo -B` als gee liefert OpenGL 4.6.0 / ES 3.2, RTX 4090, 615.71.09, direct rendering, wie root. Im Trace stehen 82 `share`-Zeilen, alle mit Status 0, und keine `dup refused`. Kein Oops, keine RM-Fehler; X beendet sich sauber. Nächster Schritt: `nvsddm` (Greeter und Anmeldung).
- **PR #1200, Runde 6** (`056316fc`, hier `4277d6c4`): `nv_rs_stock_deps` trennt eine leere Abhängigkeitsliste von einer gescheiterten Index-Suche; Installation verlangt beide Stock-Module im Modul-Index, `reload_stage1.sh` bricht vor dem Abbau ab, wenn die Abhängigkeiten nicht laden. Das Aufräumen der Snapshots behält unter 615 die vom Hook genannten Pfade und unter 580 keine (vorher brach eine 580-Installation nach einer 615-Override-Installation an `STOCK_MODESET` ab).
- **Upstream-PRs übernommen** (Durchsicht aller offenen PRs ab #1132): zuerst `upstream/master` `7f9cbe7d` gemergt (`8ee61e8b`; Konflikte in `rmapi_node.c` [unsere Konsolenerkennung mit erstem Kind wie stock `nv_get_screen_info`, BAR-Indizes aus #1104], `ga10x.rs` [`ga100` + Access-Map], `system.rs` [beide Funktionen]), dann #1217 (`d696d5ae`), #1215 (`30632fb4`; doppelt eingefügtes `last_open_gpu` entfernt), #1218 (`eb7043ea`; ContextDma als Event-Quelle nur mit GSP-RM wie in #964), #1205 (`634d47d9`). Checks je Schritt: fmt, clippy, `test --no-run`, Kernel-Objekt mit Gate (True, 1016 B), §4-Scan ohne Treffer. **§4 zwischen zwei PRs:** #1205 `set_error_notifier` und #964 `rc_write_notifier` setzen beide `krcErrorSetNotifier` Slot 0 um; #1205 schreibt über einen Context-DMA das NvNotification-Layout, #964 das ContextDma-Layout. Zusammenführen, sobald beide auf `master` sind. Nicht relevant für die 4090: #1187 (nur einfaches MSI), #1189/#1190, #1207–#1211 (Stage 2).
- **PR #1200, Runde 5** (`e4ccff0b`, hier `f89f0cd8`): Abhängigkeiten der Stock-Module kommen aus dem Modul-Index (Name), nie aus einer Override-Datei; `reload_stage1.sh` verweigert bei laufendem Stage 2, wenn es kein 580-Reload ist oder die Stage-2-Module fehlen; Snapshots, die der neue Hook nicht nennt, werden erst nach `update-grub` entfernt.

### 2026-12-09

- **Nicht-root-OpenGL, Lauf 10:** Der neue Trace zeigt, dass der X-Server seine Objekte mit `RS_SHARE_TYPE_CLIENT` + COMPOSE (Typ 3, Aktion 4, Ziel = GLX-Client) freigibt, und nvidia_rs antwortete 0x56. COMPOSE ist jetzt nach `clientShareResource_IMPL` umgesetzt, mit bis zu 16 Client-Zielen pro Objekt; beim Freigeben eines Clients verschwinden seine Ziele (`clientFreeAccessBackRefs_IMPL`). Commit `e2a5113f` auf `pr/rm-share-type-client`. Nächster Lauf: `nvstrace`, erwartet wird OpenGL 4.6 auch als gee.
- **PR #1200, Runde 4** (`65a34da2`): Override-Snapshots liegen jetzt in `/var/lib/nvidia-rs/stock`, außerhalb des depmod-Index, und werden erst nach der Prüfung ersetzt. `reload_stage1.sh` nutzt für den ganzen Lauf einen Snapshot in `/run`.

- **Nicht-root-OpenGL (sddm-Greeter), Lauf 9 (`nvstrace`):** Gerätedateien passen (0666, `card0` 0660 video+ACL, gee/sddm in `video`). Root und gee laufen im strace gleich bis zu einem `NV_ESC_RM_DUP_OBJECT` (0x34) auf ein Objekt des X-Server-Clients. Danach folgt bei root die nächste NV-GLX-Anfrage samt `MAP_MEMORY_DMA`, gee dagegen sendet gleich `X_GLXMakeCurrent` → `BadAlloc`. Root kommt über die Admin-Regel in `may_share_from` durch. nvidia_rs lehnte `NV_ESC_RM_SHARE` mit `RS_SHARE_TYPE_CLIENT` (3) bisher mit NOT_SUPPORTED ab. Stock erlaubt den Dup damit in genau den genannten Client (`resShareCallback_IMPL`, `_serverShareResourceAccessClient`). Fix auf `pr/rm-share-type-client` (`5eea9c95`): Typ 3 unterstützt, und Trace-Zeilen `dup refused` und `share` zeigen, welchen Typ und welche Aktion der X-Treiber schickt. Unbestätigt bleibt, ob der X-Treiber Typ 3 nutzt; nutzt er COMPOSE (Aktion 4), ist das weiter abgelehnt, und der Trace zeigt es.
- **PR #1200, Runde 3** (`2347adcc`): Stock-Modul-Overrides werden als root-eigene Kopie in `updates/nvidia-rs/stock/` abgelegt, und der Boot-Hook lädt die Kopie.

- **PR #1200 (`pr/desktop-boot-615`), CodeRabbit-Runde 1** (`059fcd65`): Boot-Hook unter runit jetzt als eigener Core-Service `/etc/runit/core-services/99-nvidia-rs-boot.sh` statt Zeile in `/etc/rc.local` (ein `exit` in rc.local kann ihn nicht mehr überspringen, rc.local bleibt unverändert). `reload_stage1.sh` prüft die Bridge-Version vor dem Ersetzen und lädt die Stock-Abhängigkeiten vor dem Abbau. Stage-2-Module werden erst nach GRUB-Update entfernt. Secure-Boot-Erkennung fällt bei mokutil-Fehler auf die EFI-Variable zurück. Tests angepasst (nur `py_compile`, nicht ausgeführt).
- **PR #1200, Runde 2** (`7a349710`): `reload_stage1.sh` verweigert, wenn das laufende `nvidia-modeset` ein anderes Release ist als das zu ladende; Rollback meldet fehlgeschlagene Wiederherstellungen und startet den Display-Manager dann nicht neu. Stock-Modul-Overrides müssen absolute Pfade sein.

- **Siebter Stage-1-Versuch (`nvsddm`, Rot-Test mit `-noreset`, sddm mit Trace)** [HW, RTX 4090, 615.71.09]:
  - `glxinfo -B` auf dem nackten X (als root): direktes Rendering, OpenGL 4.6.0 / ES 3.2 NVIDIA 615.71.09, 24564 MB. Kernel-Seite sauber: TSG `a06c`, Kanaele `c56f`, `c997`, `9072`, `902d`, `c7b5` alle Status 0, keine Ablehnung.
  - Der vorige Rot-Test war fehlerhaft: X ohne `-noreset` setzt sich nach dem Ende von `xsetroot` zurueck und malt schwarz (zweites "Setting mode" in `xorg-red.log`).
  - sddm: Der Login-Bildschirm (`sddm-greeter-qt6`) beendet sich unter nvidia_rs reproduzierbar nach ~0,3 s ("sddm-helper exited with 6"); unter Stock startet er normal. Im Trace legt er Client, Device, Subdevice, `0x73`, RUSD, `9096`, VA-Space und `2081` an (gleiche Folge wie `glxinfo`), danach keinen Kanal und kein TSG; dann Client-Free. Kein `rt RM_`-Fehler. Der Abbruch liegt also vor dem ersten Kanal und ausserhalb der RM-Aufrufe, die der Trace zeigt; Geraeteknoten sind 0666.
  - Unterschied zu `glxinfo`: Der Login-Bildschirm laeuft als Benutzer `sddm`, nicht root. Naechster Test: `glxinfo` und `sddm-greeter-qt6 --test-mode` als `sddm` und als `gee` gegen ein nacktes X, mit stderr.

- **Sechster Stage-1-Lauf mit `pr/gmc-subdevice-id-mask` [HW] (Nutzer, `nvdbg`): X läuft unter nvidia_rs 615.**
  Xorg 615 mit Stock-DDX: „Setting mode DP-0/DP-4/DP-2 1920x1080_144“ (5760×1080, ForceCompositionPipeline),
  DRI2 (VDPAU nvidia), DRI3, GLX und NV-GLX initialisiert, kein `(EE)`. Lief 20 s bis zum `timeout`, dann sauber
  beendet („Server terminated successfully (0)“), alle Kanäle (`c56f`, NVKMS-Client c1d00000 und X-Client)
  ohne Fehler freigegeben. Im Trace-Fenster (letzte 600 Zeilen) kein `rt RM_`-Fehler und keine Ablehnung.
  Nächster Schritt beim Nutzer: sddm über `nv1` + `sv start sddm`, Desktop-Sitzung.

- **Fünfter Stage-1-Lauf mit Ablehnungs-Trace [HW] (Nutzer):** `channel refused: subDeviceId 1`. Der X-Treiber
  übergibt `subDeviceId` 1; 615 `kchannelConstruct_IMPL` (`kernel_channel.c:180`) prüft
  `~DRF_MASK(NVA06F_DMA_SUBDEVICE_MASK)`, und `DRF_MASK(15:4)` ist ungeschoben 0xfff (`nvmisc.h:223`). Unsere Prüfung
  nahm 0xfff0 (`DRF_SHIFTMASK`) und lehnte 1..8 ab. Fix `pr/gmc-subdevice-id-mask` (von `upstream/master`), hier per
  Cherry-Pick; Unit-Test angepasst (kompiliert, nicht ausgeführt). Der USERD-Verdacht von oben war falsch. Ob auch
  der NVKMS-Kanal beim Laden daran scheiterte, zeigt erst der nächste Lauf (dort lief der Trace noch nicht).

- **Vierter Stage-1-Lauf mit `gsp_route_trace=1` [HW] (Nutzer, `nv1` + `nv4`):** X scheitert gleich
  („Push buffer object allocation failed: 0x1f“). Trace: `channel alloc params (bytes 0x178, R620 0, major 0x267,
  +0x20 0)`, `(+0x24 0x1000012, +0x40 0, +0x44 0, +0x48 0)`, dann `alloc c56f 1f`; keine Zeile „channel memory“, also
  lehnt `gsp_route::channel` vor GSP-RM ab. Layout 615 passt (Profil: `h_userd_memory` 0x24, `userd_offset` 0x48,
  `sub_device_id` 0x90, `user_end` 0x98). Welche der drei Prüfungen greift, sagte nichts: `601aa9d7` auf
  `pr/gmc-channel-refusal-trace` (von `upstream/master`), hier per Cherry-Pick, nennt den Grund unter dem Trace
  (USERD: Handle, aufgelöst, Backing-Art, Größe, Scatter-Id, Offset). [ANN] Verdacht USERD-Backing (Speicherobjekt
  0x1000012 nicht als zusammenhängender Videospeicher ≥ 0x200 bekannt). [OFF] Kernel-Objekt gebaut, Gate bestanden
  (größter Stack 1008 B).

- **Dritter Stage-1-Versuch auf der Karte [HW] (Nutzer, mit `3c185b8d`):** `/sys/module/nvidia` wirkt: `nvidia-smi`
  615.71.09 läuft (RTX 4090, 427 MiB belegt, rc 0). Der X-Treiber 615 initialisiert jetzt, erkennt die drei
  DisplayPort-Monitore (DFP-1, DFP-4, DFP-6) samt EDID und validiert die MetaModes (5760×1080), scheitert dann an
  „Push buffer object allocation failed: 0x1f (NV_ERR_INVALID_ARGUMENT)“ → „AddScreen/ScreenInit failed“. Schon beim
  Laden: `rt RM_ALLOC class=0xc56f status=0x1f` (NVKMS-Kanal, Parent Device, USERD in Videospeicher 0x200, hVASpace
  gesetzt; 615 `nvidia-push-init.c:370ff`, `:487ff`), dazu `0x2080a0a4`/`0x12a` NOT_SUPPORTED. Welcher Pfad in
  `gsp_route::channel`/`ga10x_objects::channel_alloc` 0x1f liefert, ist offen: nächster Lauf mit
  `gsp_route_trace=1` (0644, zur Laufzeit setzbar). Außerdem dauert die Monitorerkennung im DDX ~9 s.

- **Zweiter Stage-1-Versuch auf der Karte [HW] (Nutzer, „GPU DESKTOP“, `reload_stage1.sh` mit `c3c107f5`):**
  Ganzer Stapel geladen (GSP-RM 615 bootet, „GeForce RTX 4090“, Taint 12288 = O+E, kein Oops, kein `D`-Prozess).
  `nvidia-drm` initialisiert, fbcon läuft auf `nvidia-drmdrmfb`: Display-/Modeset-Pfad funktioniert für die
  Konsole. Knoten 195:255/195:0/195:254 und `/proc/driver/nvidia` vorhanden. Gescheitert: `nvidia-smi` „GPU access
  blocked by the operating system“ (rc 17) und Xorg-DDX 615 4× „Failed to initialize the NVIDIA kernel module“,
  „no screens found“; im Kernel-Log kein einziges Öffnen bei nvidia_rs. Ursache (belegt für NVML, HANDOFF.md
  NVML-Blocker; für den DDX [ANN]): `nvidia-modprobe` 10.1.1.200 prüft `access("/sys/module/nvidia/initstate")`,
  und nvidia_rs legte den Link nur bei der Standard-Registrierung an, nicht mit `compat_chardev_major=1`, das die
  Stage-1-Skripte setzen. Fix `3c185b8d` auf `pr/compat-sysfs-nvidia-link` (von `upstream/master`), hier per
  Cherry-Pick: Link immer, wenn `nv_rs_rmapi_owns_standard_nodes()`. [OFF] nur Durchsicht; der C-Shim ist hier nicht
  baubar (kein Kernel-Baum), `make modules` beim Nutzer.

- **Erster Stage-1-Versuch auf der Karte [HW] (Nutzer, Void, Eintrag „GPU DESKTOP“, `reload_stage1.sh`):**
  Signieren (DKMS-Schlüssel, nicht eingeschrieben; Secure Boot aus), sddm per `sv` gestoppt, `nvidia_rs`, Bridge und
  Stock-`nvidia-modeset.ko` geladen; `insmod nvidia-drm.ko.zst` scheiterte mit „Unknown symbol in module“, das Skript
  brach ab (sddm gestoppt). Ursache: Abhängigkeiten nicht geladen. Fix `c3c107f5` (`nv_rs_load_stock_deps`).

- **Build auf dem Rechner des Nutzers (Nutzer, Kernel 7.3.1_1):** `make modules` mit Modul-Gate bestanden
  (IBT erzwungen, größter Stack 1016 B, keine `memcpy`/GOT); `make modeset-bridge NV_RS_MODESET_RELEASE=615.71.09`
  mit Symbolprüfung gegen Stock 615.71.09 bestanden (`nvidia_get_rm_ops` exportiert, 9 Rust-FFI-Handler gelinkt,
  MODVERSIONS aus). Stage 1 wird von Hand gestartet: eigener GRUB-Eintrag (Stock-`nvidia`, `nvidia_uvm`, nouveau per
  `module_blacklist=`, `nvidia_drm`/`nvidia_modeset` nur per `modprobe.blacklist=`, weil `module_blacklist=` auch
  `insmod` sperrt), danach `reload_stage1.sh` mit `NV_RS_PCI_TARGET=0000:0d:00.0`.

- **615-4 runit/Void (Agent, Nutzer: runit zusätzlich unterstützen, gpu_unlock nicht sperren):** `cc68e1b1` auf
  `pr/desktop-boot-615`, hier gemergt. Hook über `/etc/rc.local`, sddm über `sv`, GRUB-Eintrag nach Void-Form
  (Auswahl im Menü statt `grub-reboot`, `/boot` liegt auf f2fs), Signatur nur wenn nötig (Abschnitt 5, 615-4,
  „runit/Void“). Ubuntu-Pfad unverändert (Debian-GRUB-Eintrag byteweise gleich).

- **615-3b NvDispApi-Event-Aktionen (Agent):** `1f775cdf` auf `pr/disp-event-actions` (gestapelt auf #964
  `42d3dfc3`), hier gemergt. `0xc3700901` CPU-seitig wie Stock, RG_SEM/WIN_SEM nur mit gesetzter Aktion, SINGLE
  einmalig; Einträge fallen mit dem Objekt (Abschnitt 5, 3b). Merge ohne Konflikt; alle erlaubten Checks grün.
  Befund dazu: Für Weg A ist kein 615-Umbau des lokalen Display-Modells nötig.

- **615-4 Stage-1-Skripte (Agent):** `b3602ace` auf `pr/desktop-boot-615` (von `upstream-master`; die 615-Bridge
  kommt aus `pr/modeset-bridge-615`), gemergt `90fd8436`. `install_desktop_boot.sh` und `reload_stage1.sh` wählen
  580.x oder 615.71.09 nach der installierten Stock-`nvidia-modeset.ko`, 580 unverändert, Stage 2 nur 580
  (Abschnitt 5, 615-4, „Stage-1-Skripte“). Checks: `bash -n`, shellcheck ohne neue Befunde, Hook/GRUB offline
  gerendert. Offen: Skripte sind Ubuntu-spezifisch, auf Void (runit, ohne MOK) so nicht nutzbar.

- **615-3a Laden der Stock-`nvidia-modeset.ko` (Nutzer):** definitiv Stock-`nvidia-modeset.ko`, Bridge per
  `depmod`. Test mit kmod 31: nur `override nvidia …` mit einer Bridge namens `nvidia` löst die Symbole
  zuverlässig auf (Abschnitt 5, 615-3a). Reihenfolge mit dem Nutzer abgestimmt: erst Stage 1 unter 615 per
  einmaligem GRUB-Eintrag und `insmod` (615-4), den Override erst danach.

- **615-3a IN_USE (Agent, Nutzer: ja; Laden per `insmod` wie bei 580):** `df26777a` auf `pr/modeset-bridge-615`,
  gemergt. `nvidia-modeset`-Öffnungen ohne `reset_aware` zählen als externe Kernel-Clients ins IN_USE-Bit; der
  Zähler sitzt in der GPU-Tabelle, die doppelte Kopie in `ModesetRegistry` ist weg. Stock-`nvidia-modeset.ko`
  vs. eigenes Rust-Modeset: Entscheidung später (Tendenz Rust). Checks: fmt, clippy, `--no-run`, IBT-Build,
  Objekt-Gate (Stack 1016, Export vorhanden), Profile aktuell, rustfmt-Hunks unverändert; C-Shim nicht gebaut.

- **615-2 Konsolenregion (Agent, Entscheidung Nutzer: wie Stock):** `d9fb1c99` auf `pr/gmc-console-mem-size`,
  gemergt. nvidia_rs übergibt GSP-RM die Konsolengröße (`NVGMC_SI_CONSOLE_MEM_SIZE`) wie Stock. Erwartung im
  nächsten Trial: GSP-RMs Region ab 0x65a0000, HEAP_SIZE/CUDA-Total 0x30000 über Stock. Konflikt mit #1104 in
  `rmapi_node.c` stock-genau aufgelöst (nur erstes BAR-Kind, BAR-Index aus #1104 bleibt). Checks: fmt, clippy,
  `--no-run`, IBT-Build, Objekt-Gate (Stack 1016), Profile aktuell; C-Shim nicht gebaut (kein `make modules`).

- **615-3a (Agent):** ☑ offline. `809be5f9` auf `pr/modeset-bridge-615` (von `upstream-master`), mit `--no-ff`
  gemergt. Bridge in 580- und 615-Form nach OGKM (Abschnitt 5, „##### 3a“); B2-Befund ergänzt: auch
  `nv_gpu_info_t.is_soc_disp` ist neu. Konflikt in `src/nvidia/Makefile` (`-u`-Liste) aufgelöst: Stand
  `wip-stuff` plus die drei neuen Exporte. Checks auf Branch und gemergtem Stand: fmt, clippy, `--no-run`,
  IBT-Build, Objekt-Gate (Stack 1016, 0 memcpy/memset/memmove, IBT aktiv), Profile aktuell, `gsp_rpc_profile
  --base --check` (nur `wip-stuff`), rustfmt-Hunks `modeset_ffi.rs` 4 = Upstream; Bridge-C per `gcc -fsyntax-only`
  in beiden Formen. Nicht ausgeführt: Testsuiten, `make modeset-bridge`/`make modules` (kein Kernel-Baum),
  `validate_all.sh`. Offen: IN_USE-Einspeisung des Zählers (Entscheidung Nutzer), Profil-Faktum für die Form,
  Ladeweg der Stock-615-Module.

- **615-2 Heap-Lücke, Access-Map (Agent):** `a5d711a3` auf `pr/fb-heap-gmc-stock-reserve`, gemergt. Reserve-Heap
  jetzt = Stock (0x5e50000); Erwartung im nächsten Trial: HEAP_SIZE/CUDA-Total 0x3f0000 über Stock. Offen:
  CPU-RM-Reserved 0x30000 (BAR2-Herleitung), Konsolenregion 0x3c0000 (Entscheidung Nutzer). Checks: fmt, clippy,
  `--no-run`, IBT-Build, Objekt-Gate (Stack 1016), Profile aktuell, rustfmt-Hunks der Kernel-Dateien unverändert.

- **615-2 Heap-Lücke (Agent):** Mit `reference-fb-stats.json` (Stock) vollständig aufgeschlüsselt: Big-Page-PTEs
  0x180000, Access-Map 0x80000, CPU-RM-Reserved 0x30000, Konsolenregion 0x3c0000 (Abschnitt 5, 615-2). Teil 1 behoben
  (`pr/fb-heap-gmc-stock-reserve` `7e578723`, gemergt). Checks: fmt, clippy, `--no-run`, IBT-Build, Objekt-Gate
  (Stack 1016), Profile aktuell; Testsuite nicht ausgeführt. Erwartung im nächsten Trial: HEAP_SIZE/CUDA-Total
  0x470000 über Stock (vorher 0x5f0000).

- **615-2 (Agent):** FB_STATS_GET (`0x2080132f`) übernommen, Umsetzung nach OGKM 615
  `subdeviceCtrlCmdFbStatsGet_IMPL` (`mem_mgr_ctrl.c:833`). Status ◐, damit H1 und FB_STATS_GET nicht doppelt laufen.

- **Übergabe bereinigt (Agent, Hinweis des Nutzers):** Abschnitt 3 auf `bd01c153` neu geprüft (fmt, clippy,
  `--no-run`, IBT-Build, Objekt-Gate Stack 1016, Profile aktuell) und mit dem Gate aus dem H0-Trial ergänzt;
  Abschnitt 4: offene Profilpunkte 0/32/32 statt „0“ (Bericht 620 zählt vor den Review-Einträgen); Abschnitt 6:
  SET_INTERLEAVE_LEVEL und 615-1 als erledigt; Abschnitt 2: Code-Stand und Branches nachgezogen.

- **Trial-Skript (Agent):** Gesundheitsprüfung zählt nur Treiber-Tasks (`pr/trial-health-driver-tasks`, `33111df8`,
  gemergt in `wip-stuff`); behebt den f2fs-Fehlalarm aus `prepare`.

- **615-H/H0 Trial [HW] (Nutzer, Auswertung Agent):** `run-20261209-155907` mit `ga10x_replayable_faults=1`:
  Fault-Puffer bei GSP-RM registriert (Status 0, 0x54000 Byte), ein Fault-Batch bedient (raw=128, mapped=1,
  replays=1), `uvm_managed_ok` und alle Parity-Digests = Stock 615. FB-Sonde: FB_STATS_GET fehlt bei uns (`0xffff`),
  Heap +0x5f0000 auch in `FB_GET_INFO_V2`. HMM-Bericht 8.2 (`19af9e6c`, Merge `f40a2ca2`). Nächster Schritt H1.

- **615-H/H0 (Agent + Nutzer):**
  - H0-Kern `ca8d7202` (VF-Ring, Replay per Register) und H0-Kernel `342ceb62` (`ga10x_faults.rs`, Parameter
    `ga10x_replayable_faults`), gemergt `08860fae`/`7bec34f4` [OFF].
  - Nutzer: Unit-Tests `replayable_faults` 15/15; `make modules` mit voller `.ko`-Prüfung grün; `validate_all.sh`
    2163 Tests ok, `live` per Hand mit sudo bestanden (Modul `164ecc0d…`) [OFF].
  - H0-Trial-`prepare` brach im Stock-Referenzlauf an einem f2fs-Fehlalarm der Gesundheitsprüfung ab (Abschnitt 5,
    615-H); Neustart von `prepare` mit `SKIP_PERF=1` steht aus.

- **615-2 (Agent):**
  - FB-Sonde repariert (`c6306e05`, Merge `a50166e1`).
  - `pageable_memory_access` geklärt: fehlendes HMM (`PROPRIETARY_BUILD`). Nutzer: HMM ist Pflicht → neue Stufe
    **615-H** mit Plan H1–H5.
  - Falsche Firmware-Warnung: Ursache `init_task.fs` vs. `userspace_init_fs` auf Kernel 7.x; Fix `56cef886` auf dem
    #863-Branch (gepusht), gemergt `8e32c8f8`.
  - SET_INTERLEAVE_LEVEL: GSP-Fehler → NOT_SUPPORTED wie Stock (`b27f61a7`, Merge `4051a09b`).
  - Ledger-Lücken den Stufen zugeordnet; HMM-Architektur abgebildet (`reports/hmm-rea/README.md`, Merge `3790249a`):
    **H0 (UVM-Faults auf AD10x) ist Voraussetzung für HMM**, fehlt heute ganz.

- **615-1 auf der Karte [HW], `run-20261209-135225`, `GSP_RM=615`:**
  - **Ablauf:** Code `af04a89a` (= `wip-stuff`-Code), Modul `46791da3…`. GSP-RM 615.71.09 bootet (GSP_INIT
    `NV_STATUS 0`, `NVIDIA GeForce RTX 4090`). Die installierte 615-Userspace läuft: nvidia-smi `-L/-q`, `cuda_basic`
    (Roundtrip ok), Parity-Suite `passed` mit **allen Digests identisch zu Stock 615**.
  - **Leistung:** perf1–3 bei HBM D2D 918 GB/s (Stock 806–828), FP16 169.7–172.4 TFLOPS (Stock 170–173), FP32
    60.3–60.9 (Stock 55–56), PCIe 24.4–25.0 / 25.8–27.0 GB/s (Stock 23–24).
  - **Gesundheit:** `tainted` unverändert 12288, keine hängenden Tasks.
  - **hwmon:** Temperatur 48 °C, Leistung 13.2 W (Stock im Leerlauf mit X: 52 °C, 16.1 W).
  - **`result=fail` nur wegen `fb_stats rc=1`:** Die FB-Sonde öffnet den Geräteknoten nicht (615-2). Weitere Befunde
    stehen in 615-2.

- **Neue PRs #1128–#1131 geprüft** (Nick, #1034-Serie, alle auf `980e5454`): Umbauten für mehrere Generationen ohne
  neue Fähigkeit für die 4090. #1129 bis #1131 ändern den Startpfad bzw. die CE-Caps-Antwort der 4090, die auf
  Hardware gelaufen sind; ohne Bedarf nicht übernommen (wie zuvor #1030). #1131 kollidiert mit `wip-stuff`
  (`ga10x.rs`) und mit #1130. Nicht gemergt; in Abschnitt 7 eingetragen.
- **Integrations-Fixup Profil-Referenzen:** `driver_profile.py add --ogkm` für 615, 620 und 621 erneut laufen lassen
  (OGKM-Bäume der Releases). Neu in `references.json` aller drei Profile: `nvGpuOpsMemoryFree` (zitiert seit #980) und
  `serverFreeResourceRpcUnderLock` (zitiert seit #1025), dazu der neue Digest in `facts.json`. Sonst unverändert:
  `rpc.json`, Klassen-DB, Keys, Facts-Werte, Vektoren und Berichte (620: 38 zu portieren, 621: 0). [OFF]
  `generate --check` grün. Upstream bringen #980 und #1025 die Einträge nicht mit; dort beim nächsten `add`.
- **Trial `run-20261209-134213` [HW], aber im 580-Modus** (ohne `GSP_RM=615` gestartet: `gsp_abi=580`,
  `driver_version=580.178.04`, extrahierte 580-Userspace).
  - Stand: Code `wip-stuff` bei `af04a89a`, Baum `-dirty`, Modul sha256 `46791da3…`.
  - **Alle Schritte rc=0, `result=pass`, `tainted` blieb bei 12288:** insmod, Knoten, First-Open, `smi -L/-q`,
    `cuda_basic` (Roundtrip ok), Parity-Suite (`passed: true`, alle `*_ok` true) sowie perf1–3.
  - **Leistung im Rahmen der 615-Referenz:** HBM D2D 918 GB/s (Referenz 806–828), FP16-GEMM 169.6 TFLOPS (170–173),
    FP32 59.3 (55–56), PCIe H2D/D2H 23.9/25.2 GB/s (23–24).
  - `dmesg` ohne Fehler; der RUSD-Puffer ist verlinkt.
  - **Bedeutung:** Regressionsbeleg für den 580-Pfad von `wip-stuff` auf der 4090. **615-1 ist damit nicht
    erledigt**; dafür ist `sudo GSP_RM=615 … run` nötig.
  - `prepare` hängt nicht vom Modus ab und kann für denselben Commit wiederverwendet werden.
- **615-1 `prepare`, erster Versuch:** Abbruch, weil der Offline-Gate bei `test_dma_bridge` scheiterte.
  - Ursache war ein **ICE von rustc 1.100.0** beim Bauen eines rlib der Fixture
    (`rustc_resolve/src/ident.rs:1174`, `!module.has_unexpanded_invocations`), kein Codefehler. Die
    DMA-C-Fixture selbst lief grün (4411 Prüfungen).
  - Gleicher Quellstand und gleiches Modul wie beim vorherigen grünen Gate.
  - Danach liefen 5 Einzelläufe von `tools/test_dma_bridge.sh` alle mit rc=0: ein seltener, nichtdeterministischer
    Compilerabsturz.
  - Wenn er wiederkehrt, das Fixture-Bauen robuster machen, z. B. mit einem Wiederholungsversuch nur bei ICE.
- **615-0 abgeschlossen:** Der Schritt `live` ist nach `sudo -v` PASS. `tainted` war danach 12288, also nur O+E
  (out-of-tree und unsignierte Module, gesetzt auch durch den Stock-Treiber). Es gibt kein Oops- oder Warn-Bit.
- **Nutzer-Tests auf `wip-stuff`** (nach dem Fetch von `c17247e5`): `cargo test` und `make modules` sind grün,
  `validate_all.sh` hat 0 Testfehler. Nur der Schritt `live` ist FAIL: Laut `live.log` lag es an `sudo: a password is required` (`sudo -n` ohne zwischengespeichertes Passwort). Das ist kein Codefehler, und `nvidia_rs` war danach nicht geladen. Den Schritt wiederholt der Nutzer nach `sudo -v`.
  Abschnitt 3 ist nachgetragen.
- **Importe der Stock-Module 615** ausgewertet (615-3a): `nvidia-modeset` braucht von `nvidia.ko` nur
  `nvidia_get_rm_ops`, `nvidia-drm` nichts.

- **#1011 nachgezogen** (`ecc297f2`, auf Wunsch des Nutzers): Auslastung gilt als gültig, wenn `samplingPeriodUs`
  gesetzt ist, auch bei `bValid = 0`; neu `in0_input` (Kernspannung) im GSP-Pfad. Die Herleitung im PR ist [D] aus
  `libnvidia-ml.so.580.178.04`, Hardware-Nachweis laut PR auf AD106M; auf der 4090 [ANN]. Konflikt nur im Testmodul
  von `hwmon_telemetry.rs` (RUSD-Layout-Test aus `pr/gmc-hwmon` und Spannungstest aus #1011 an derselben Stelle):
  beide behalten. §4-Scan über den PR: keine Treffer. Offline-Checks auf `ecc297f2` grün (fmt, clippy, `--no-run`,
  Kernel-Objekt mit IBT: 0 GOT, keine `mem*`-Aufrufe, größter Stack 1016 Byte; `generate --check`,
  `gsp_rpc_profile.py --base --check`; rustfmt-Hunks in `ga10x.rs` und `gsp_route.rs` wie master).
  Im GMCAPI-Modus (615) liefert RUSD keine Spannung (`sample_from_rusd`); ob der Spannungs-Poll aus #1011 dort
  greift, ist offen [ANN].
- **Entscheidung des Nutzers:** 615 bleibt vorerst installiert. Er will 615 komplett, dann 620, dann 621. Abschnitt 5
  ist danach in die Phasen 615, 620 und 621 umgebaut.
- **Befunde aus `future-wip` B1/B2 übernommen** (615-Lücken, Modeset-Schnittstelle).
- **[ANN]:** Ob die Klasse 0x73 im GMC-Modus noch abgelehnt wird, ist offen (615-3b).
- **Plan:** 615-3 und 615-4 zur Stufe 615-3 „Display 615“ zusammengelegt, mit den Teil-PRs 3a/3b. Desktop und
  Spielen heißen jetzt 615-4 und 615-5.
- **`wip-stuff` erfasst:** Kopf `84ecb421` mit 11 integrierten PRs (Abschnitt 2.1); alle Köpfe gegen die Upstream-PR-Köpfe
  geprüft und aktuell.
- **Upstream unverändert** seit `980e5454`. Probe: `post_event_target`, `rpc_declared`, `gz_inflate`, `context_send`,
  `releases.json` und der NV2082-Fix sind nicht in Upstream.
- **Offline-Checks des Agenten auf `84ecb421`:** alle grün.
  - fmt, clippy und `cargo test --no-run` grün;
  - Kernel-Objekt mit IBT: 0 GOT-Relokationen, keine `mem*`-Aufrufe, größter Stack 1016 Byte (Grenze 1024; bei neuem
    Code im Auge behalten);
  - `generate --check`: 3 Profile aktuell.

  Die Testsuite, `make modules` und `validate_all.sh` stehen beim Nutzer aus (615-0).
- **Ältere Dubletten:** #1006 deckt `le32`/`get`/`quad`/`copy_block`/`clear` nicht ab (Abschnitt 6).
- **Diese Datei angelegt.**
