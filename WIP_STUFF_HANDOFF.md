# `wip-stuff`: Stand, Befunde und Plan bis zum Spielen

Gilt **nur für den Branch `wip-stuff`** im Fork `Lolzen/nvdriver`. Diese Datei ist der Einstieg für jeden Agenten, der
hier weiterarbeitet.

| | |
|---|---|
| Zuletzt aktualisiert | 2026-12-09 |
| Kopf von `wip-stuff` beim Schreiben | `84ecb421` (danach folgt nur der Commit dieser Datei) |
| Basis `upstream/master` | `980e5454` (#1079) |
| Nächster Schritt | Abschnitt 5, Stufe **G0**: der Nutzer baut und testet; danach Stufe G1 |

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

`wip-stuff` = `upstream/master` (`980e5454`) plus die unten stehenden offenen PRs, je als Merge-Commit, plus ein
rustfmt-Fixup (`84ecb421`: Zeilen aus #980 in `rmapi_engine.rs` und `uvm_interface_ffi.rs`). Der Branch ist 70 Commits
vor und 0 hinter Upstream.

### 2.1 Integrierte PRs

| Upstream-PR | Inhalt | Kopf (in `wip-stuff`) | Fork-Branch / Autor | Merge-Commit |
|---|---|---|---|---|
| #863 | Review-Fixes GMCAPI-Bootpfad (NV2082-Allokation, Core-Resume-Deadline, Binary-API-Objekte, EOPNOTSUPP-Fixture) | `db968391` | `pr/ga10x-gmcapi-boot-review-fixes` (wir; im Fork 168 hinter master, hier per Merge aufgelöst) | `20d4f82e` |
| #964 | GSP-RPC-Schnittstelle und Events je Release (POST_EVENT nach `bNotifyList`, Hotplug 1 statt 0x70, RC-Events, GOT-Gate, `tools/gsp_rpc_profile.py`, `profile/v*/rpc.rs`) | `42d3dfc3` | `pr/gsp-rpc-events-per-release` (wir) | `d2a0060e` |
| #980 | UVM-Mappings erst nach bestätigtem Erfolg, Rollback, VA-Cursor, Maxwell-v1-Tabellen | `84f21441` | `pr/uvm-map-confirmed` (wir) | `b2644b14` |
| #1006 | Dubletten aus der Zeit vor §4 | `2bfafb10` | `pre-guideline-cleanliness-cleanup` (wir) | `e71b56ba` |
| – (noch kein Upstream-PR) | hwmon aus dem RUSD-Puffer im GMCAPI-Modus | `bcfbecb5` (`f0730c4e`) | `pr/gmc-hwmon` (wir) | `afdea3ef` |
| #1122 | UVM: `UVM_INIT_FLAGS_DISABLE_PAGEABLE_ACCESS` für R610+-Clients | `7b9986ae` | ChrisMythos | `f5dafd3d` |
| #1025 | gsp_route: Channel-Groups vor dem Gerätespeicher in GSP-RM freigeben | `d79456d2` | Brian Kelley | `db5679b2` |
| #1104 | PCI/ReBAR: BAR1/BAR3 nach 64-bit-BAR0, Rollback, `PCI_COMMAND`; VFIO-VM-PCI-Loch | `9bc83788` | GrowDev1 | `77468172` |
| #390 | UVM: 2-MiB-PTE vor einem 4-KiB-Schreibzugriff aufteilen | `ed299c06` | ChrisMythos | `b1daab54` |
| #1081 | gsp_rpc: RM-Header-Encode/Decode teilen | `f335fb55` | packysauce | `17d98adb` |
| #1096 | gpu/nvkv: GMCAPI-Header mit gsp_rpc teilen | `80378667` | packysauce | `db7aea2e` |

Stand der Köpfe am 2026-12-09: Alle elf Köpfe entsprechen dem aktuellen PR-Kopf in Upstream.

PR-Köpfe holen und prüfen:

```bash
for n in 863 964 980 1006 1025 1081 1096 1104 1122 390; do
  git fetch -q https://github.com/nvdriver/nvdriver pull/$n/head:refs/remotes/upr/$n
  git merge-base --is-ancestor upr/$n wip-stuff && echo "#$n aktuell" || echo "#$n NEUER KOPF"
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

## 3. Prüfstand von `wip-stuff`

| Prüfung | Wer | Ergebnis (Kopf) |
|---|---|---|
| `cargo fmt --check` | Agent | ☑ grün (`84ecb421`) |
| `cargo clippy -D warnings` | Agent | ☑ grün (`84ecb421`) |
| `cargo test --workspace --no-run` | Agent | ☑ baut (`84ecb421`) |
| `make -C src/nvidia NV_RS_KERNEL_IBT=1` + `check_kernel_module.py --object-only` (GOT, memcpy, Stack) | Agent | ☑ grün (`84ecb421`): 0 GOT, 0 memcpy/memset/memmove, IBT-Gate aktiv; **größter Stack 1016 von 1024 Byte**, kaum Luft |
| `driver_profile.py generate --check` | Agent | ☑ 3 Profile aktuell (`84ecb421`) |
| `cargo test --workspace` | Nutzer | offen |
| `make modules` (inkl. `check_kernel_module.py` am `.ko`) | Nutzer | offen |
| `sh tools/validate_all.sh` (voller Gate) | Nutzer | offen |

## 4. Was funktioniert (Befunde vom 2026-12-09)

### In Upstream und damit auch hier

**[HW] auf der RTX 4090 des Nutzers:**
- Der 615.71.09-Pfad (GMCAPI über GSP-RM) bootet die GPU.
- Die installierte 615-Userspace läuft gegen `nvidia_rs` (nvidia-smi, libcuda, `cuda_basic.py` im Trial
  `GSP_RM=615`): Boot, RM-API-Tabellen, Allokationslayouts (Kanal 376, TSG 28), UVM-ioctls von 615,
  GPU-ID-Info, Klassenliste, CE-Fähigkeiten.

**[OFF] nur offline:**
- Treiberprofile 615.71.09, 620.85.02 und 621.73.03 (`src/nvidia/src/profile/v*`), alle mit 0 offenen Punkten. 620 und
  621 liefen noch nie auf der Karte.
- Trial-Harness und Doku (#715); Dedup-Runden (#955, #984, #989, #990); GOT-Fix für `memmove` (#1079).
- R620/R595-Userspace über die GSP-RM-Firmware von 580 (#992, #1013, #1014) und der Ada-Modeset-Fix mit der
  580-Schnittstelle (#1027).

### Zusätzlich nur in `wip-stuff` (alles [OFF], nichts davon lief auf der Karte)

- **#964:** Events je Release, RC-Error-Benachrichtigung, Hotplug-Notifier 1, RPC-Profile je Release.
- **#863:** NV2082-Fix und Core-Resume-Deadline. Der NV2082-Fix fehlt in Upstream noch.
- **`pr/gmc-hwmon`:** hwmon-Werte (Temperatur, Leistung) aus dem RUSD-Puffer im GMCAPI-Modus.
- **UVM-Korrekturen:** #980, #390, #1122. #1122 ist für die 615/620-libcuda relevant.
- **#1104:** ReBAR- und BAR-Korrekturen; betrifft die 4090 mit großem BAR1.
- **#1025:** Freigabereihenfolge in GSP-RM.

## 5. Plan bis zum Spielen

Statuswerte: ☐ offen · ◐ in Arbeit · ☑ erledigt · ⛔ blockiert. **Owner:** A = Agent, N = Nutzer.

| Stufe | Inhalt | Owner | Status | Ausgangskriterium |
|---|---|---|---|---|
| **G0** | `wip-stuff` baut und besteht Tests und Gate | A + N | ◐ (Agent-Checks ☑; Nutzerteil offen) | Abschnitt 3 komplett grün |
| **G1** | Compute-Trial 615 auf der 4090 mit `wip-stuff` | N | ☐ | wie in der 615-Trial-Doku; zusätzlich hwmon-Werte in `nvidia-smi -q -d TEMPERATURE,POWER` plausibel und keine RC-/Event-Fehler im `dmesg` |
| **G2** | Entscheidung über das Zielrelease: 615 (installiert) oder 620 (stable, Update steht an) | N | ☐ **offen** | Empfehlung **620**, damit die Display-Arbeit nur einmal anfällt |
| **G3** | Zielrelease vollständig für Compute | A, dann N | ☐ | Compute-Trial mit dem Zielrelease grün |
| **G4** | Kernel-Schnittstelle zu `nvidia-modeset.ko` des Zielrelease | A | ☐ | Offline-Tests und Symbolkonformität grün |
| **G5** | Display über den GMCAPI-Pfad | A, dann N in VFIO-VM | ☐ | NVKMS bringt den Core-Channel hoch, ein Mode-Set gelingt |
| **G6** | Desktop-Trial Spur A mit installierter Userspace | N | ☐ | Spur A wie unten |
| **G7** | Spielen, Spur A2 | N | ☐ | Steam/Proton läuft ohne GPU-Fault |

### Einzelheiten zu G3, G5, G6 und G7

**G3 (nur wenn das Zielrelease 620 ist):**
1. Aus `series-cleanup` Plan-PR 7 (`f77e6f11`, `4c393387`, `e8a1b6a9`, `4ff5370e`) in einen PR-Branch und dann hier
   mergen. `reviewed.json` `function:_issueRpcLarge` ist seit #750 veraltet und muss neu begründet werden.
2. Aus `future-wip` Plan-PR 8 bis 10 (`44d244a9`, `db6fe461`, `0dd6e016`, `b3f136aa`, `3bb74724`) übernehmen. Der neue
   Export `nv_rs_profile_driver_version_fit` gehört in die `-u`-Liste.
3. Die hwmon-Layouts für 620 prüfen; `pr/gmc-hwmon` deckt bisher den 615-Fall ab.

Bei 615 als Ziel bleibt nur der hwmon-Punkt.

**G4 [OGKM; Befund aus dem Code]:**
- **Die Lücke:** `modeset_bridge.c` exportiert `nvidia_get_rm_ops` mit dem exakten 580.178.04-Prototyp, und
  `nv_rs_modeset_get_rm_ops` (`src/nvidia/kernel/modeset_ffi.rs`) lehnt jede andere `NV_MODESET_VERSION_STRING` ab. Der
  Grund: ab 610/620 haben `open_gpu`/`close_gpu` ein zusätzliches Argument `reset_aware`.
- **Weg A, empfohlen und zuerst prüfen:** Die Stock-`nvidia-modeset.ko` und `nvidia-drm.ko` des Zielrelease laufen über
  die Bridge. Dann bringt das Stock-Modul die NVKMS-Userspace-Schnittstelle selbst mit, und wir liefern nur:
  - `nvidia_modeset_rm_ops_t` des Zielrelease als Tabelle je Profil, mit Versionsstring und Signaturen aus dem
    OGKM-Header `nv-modeset-interface.h` des Release;
  - die übrigen `nvidia.ko`-Exports, die diese Module importieren. Liste per `modinfo`/`nm -u` der Stock-Module des
    Release. Auf dem Kernel des Nutzers ist `CONFIG_MODVERSIONS` aus, also zählen nur Namen und Prototypen.
- **Weg B, nur falls A nicht trägt:** das eigene `nvidia_rs_modeset` auf die NVKMS-ioctl-Schnittstelle des Zielrelease
  heben (Diff `nvkms-api.h` 580 ↔ Ziel). Das ist deutlich mehr Arbeit.
- **Umsetzung:** wie RM-API und UVM als Daten je Profil; Unterscheidung nur über Profildaten, nicht über
  Versionsnummern.

**G5:**
- NVKMS des Zielrelease spricht über RM-Allokationen und -Controls mit den Display-Klassen, auf Ada `NVC77x`/`NVC67D`.
  Display-Objekt, Core-, Window- und Cursor-Channels sowie die `0x0073xxxx`-Controls werden auf dem GMCAPI-Pfad an
  GSP-RM weitergereicht.
- Prüfen, was `gsp_route.rs` dafür heute durchreicht (Klassenliste 0x800292 und die Control-Tabellen des Profils).
- Der Push-Buffer-Fortschritt (GET auf Channel-Seite `+0x04`) ist in `docs/display-engine-progress.md` beschrieben. Das
  stammt aus 580 und ist für das Zielrelease nachzuprüfen.
- Vblank-/Flip-Events laufen über die Event-Infrastruktur aus #964.
- Zuerst offline (Oracle-Tests in `tests/offline/test_display_*`), dann in der VFIO-VM. Der Nutzer hat nur eine GPU,
  die zugleich seine Anzeige ist; Display-Experimente laufen deshalb erst nach grünen Offline-Tests und mit seinem OK.

**G6, Desktop-Trial Spur A** aus `ada-desktop`, Plan-PR 11: `2e0fc926`, `87983fd3`, `a72fc8e5`, `6bcda4f4`, `66c79e22`,
`f726f91a`.
- Spur A: Stage 1/2, X11-Sitzung, Hotplug, Suspend/FBDEV, Referenz.
- Bisher nutzt der Trial eine privat abgelegte 580-Userspace. Er muss auf die installierte Userspace des Zielrelease
  umgestellt werden; einen Dauerbetrieb mit 580 will der Nutzer nicht.
- Konflikte mit Plan-PR 9 im Trial-Skript sind zu erwarten.
- Die Hardware-Tests A1/A3 liefen noch nie.

**G7, Spur A2:** Steam/Proton/Vulkan mit `ada_gaming_bench.py` und `gpu_fault_probe.py` aus Plan-PR 12 (`b3a6072a`,
`a5c61f6b`, Branch `ada-desktop`). Vorher die Ledger-Lücken aus Abschnitt 6 schließen, die 3D und Vulkan treffen
können: `SEMAPHORE_SCHEDULE_CALLBACK`, `TIMED_SEMAPHORE_RELEASE`, `MMU_FAULT_QUEUED`.

## 6. Noch nachzureichen oder zu implementieren

### PR-Serie (Quelle und Details: Übergabe auf `series-cleanup`, Abschnitt 5)

| Plan-PR | Inhalt | Quelle | In `wip-stuff`? |
|---|---|---|---|
| 4 | GA10x-Boot-RPCs wie Stock (IDLE_CHANNELS, SWITCH_TO_VGA, SET_GUEST_SYSTEM_INFO, RATS) | sc `1d893604`, `8434054f`, `10a0e5a5`, `10ba7c06` | nein |
| 5 | GSP-Transport: Header zählt weniger als er trägt; auf #750/#791 neu aufsetzen | sc `ff301eb2` | nein |
| 6 | GPU_EXEC_REG_OPS wie Stock | sc `ca074b63`, `5fe3da9e`, `521e3e87`, `7cc7ef32` | nein |
| 7 | Profile 620/621: GMCAPI-Send, Interleave, Review | sc `f77e6f11`, `4c393387`, `e8a1b6a9`, `4ff5370e` | nein (G3) |
| 8–10 | Release-Tabelle, `GSP_RM=auto`, Desktop-Boot über die Tabelle | fw `44d244a9`, `db6fe461`, `0dd6e016`, `b3f136aa`, `3bb74724` | nein (G3) |
| 11 | Ada-Desktop-Trial | ad (s. G6) | nein (G6) |
| 12 | GPU-Fault-Probe, Gaming-Benchmark | ad `b3a6072a`, `a5c61f6b` | nein (G7) |

### Lücken im Code (offline zu schließen)

- **SET_INTERLEAVE_LEVEL unter 615:** Stock macht aus GSP-Fehlern NOT_SUPPORTED; nvidia_rs reicht den Status durch.
- **Nicht portiert:** ECC-DBE-Page-Offlining; die globale HIGH-Compute-Policy (GPUDB).
- **Ledger MISSING:** `SEMAPHORE_SCHEDULE_CALLBACK`, `TIMED_SEMAPHORE_RELEASE`, `GPUACCT_PERFMON_UTIL_SAMPLES`,
  `MMU_FAULT_QUEUED`.
- **Ledger PARTIAL:** RC-Journal, NOCAT, Recovery-Refresh.
- **615-Lücken** aus `reports/future-wip-log.md` (fw): MEMACCT, Klasse 0x73, Heap-Lücke.
- **Ältere Dubletten:** #1006 deckt sie **nicht** ab (Prüfung am 2026-12-09):
  - die lokale Closure `le32` in `gsp_gmc.rs` (~Z. 1690);
  - `put`/`get`/`quad`/`copy_block`/`clear` in `rmapi/gpu.rs` (~Z. 3260).

  Beide sind durch `le::idx` bzw. die Byte-Helfer zu ersetzen, als eigener PR auf `upstream/master`.

### Hardware (Nutzer), noch nie gelaufen

- Desktop A1/A3;
- #32 Regops (nach Plan-PR 6);
- #19 alle Profile auf der Karte (620 und 621);
- G1 mit dem Inhalt von `wip-stuff`.

Davor jeweils `HANDOFF.md` aktualisieren und den vollen Gate laufen lassen. Der Trial startet per sysrq neu, außer mit
`sudo NO_REBOOT=1 …`; eine Kernel-Panic startet über `panic=30` trotzdem neu.

## 7. Upstream beobachten (offene PRs, nicht in `wip-stuff`)

| PR | Kopf | Bedeutung |
|---|---|---|
| #1084 | `5f5279ed` | Klassen-DB der Profile auch für andere Chips; ändert `driver_profile.py`. Nach dem Merge: `upstream/master` hier einmergen, die drei `add`-Läufe (615/620/621) wiederholen, `generate --check` prüfen. Für die 4090 selbst nicht nötig |
| #1037 | `24c07836` | Der Live-Gate akzeptiert 580.196.07-Firmware. Hilft dem Nutzer, der keine 580.178.04-Firmware hat |
| #1082 | `79bc43d5` | Integrationspläne je Generation; ändert die Zahl der Gate-Schritte (AGENTS.md nennt 36/36) |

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
  - **kein Downgrade auf 580.**

## 9. Logbuch (neueste oben)

### 2026-12-09

- **`wip-stuff` erfasst:** Kopf `84ecb421` mit 11 integrierten PRs (Abschnitt 2.1); alle Köpfe gegen die Upstream-PR-Köpfe
  geprüft und aktuell.
- **Upstream unverändert** seit `980e5454`. Probe: `post_event_target`, `rpc_declared`, `gz_inflate`, `context_send`,
  `releases.json` und der NV2082-Fix sind nicht in Upstream.
- **Offline-Checks des Agenten auf `84ecb421`:** alle grün.
  - fmt, clippy und `cargo test --no-run` grün;
  - Kernel-Objekt mit IBT: 0 GOT-Relokationen, keine `mem*`-Aufrufe, größter Stack 1016 Byte (Grenze 1024; bei neuem
    Code im Auge behalten);
  - `generate --check`: 3 Profile aktuell.

  Die Testsuite, `make modules` und `validate_all.sh` stehen beim Nutzer aus (G0).
- **Ältere Dubletten:** #1006 deckt `le32`/`get`/`quad`/`copy_block`/`clear` nicht ab (Abschnitt 6).
- **Diese Datei angelegt.**
