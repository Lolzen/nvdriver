# Kontext und Plan (Stand 2026-12-07)

Diese Datei ist der Einstieg für die nächste Sitzung. Die ausführliche Historie steht in `HANDOFF.md` (Abschnitte 0-E, 0-F). Die Regeln stehen in `AGENTS.md` und `CLAUDE.md`.

## Arbeitsregeln (vom Nutzer, gelten weiter)

- Antworten auf Deutsch.
- **Keine Testsuiten ausführen**, das macht der Nutzer selbst. Erlaubt sind:
  - Builds (`make -C src/nvidia`);
  - `cargo fmt --all -- --check`;
  - `cargo clippy --workspace --all-targets -- -D warnings`;
  - `cargo test --workspace --no-run`;
  - `python3 tools/check_kernel_module.py`, danach `git checkout -- reports/kernel-module-codegen-validation.json`;
  - Generatoren mit `--check`.
- **Kein Neustart:** nie `reboot`, `shutdown` oder `poweroff`.
- **Kein GPU-Reset**, weder über sysfs noch mit `setpci`.
- **Kein mmiotrace** des Originaltreibers.
- Vor allem, was `/dev/nvidia*` öffnet: die Health-Checks aus AGENTS.md §2 laufen lassen und dem Befehl einen eigenen `timeout` geben.
- **Pushen:** auf `series-cleanup` ohne Rückfrage; auf andere Branches nur nach ausdrücklichem „push“; Force-Push nur mit ausdrücklichem OK.
- Kein PR ohne Auftrag. Nie mergen ohne CodeRabbit-Approval.
- **CodeRabbit-Findings:** jedes prüfen, kurz auf Englisch kommentieren (mit dem Claude-Code-Footer) und die gültigen lokal fixen.
- **Commit-Trailer:**
  - `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
  - `Claude-Session: https://claude.ai/code/session_01CNU9FbpqNwTHfYcYeCib3H`
- Keine Modell-IDs in Commits. Die E-Mail-Adresse des Nutzers bleibt privat.
- **Quelle der Treiberlogik:** Ohne REA MCP kommt sie aus dem Stock-OGKM-Quellcode; das offen so sagen. Die OGKM-Bäume liegen in `/tmp/claude-0/s/724929551185/scratchpad/ogkm/ogkm-{580.178.04,615.71.09,620.85.02,621.73.03}`. Der Scratchpad kann verschwinden; dann neu holen.
- arm64 ist dem Nutzer egal.
- Der Nutzer will Teil-Commits mit Push als Checkpoints und den Stand jeweils in `HANDOFF.md`.

## Branch und letzte Commits (`series-cleanup`, gepusht)

| Commit | Inhalt |
|--------|--------|
| `ec8a2bac` | `name_eq` statt `==`/String-`match`: keine GOT-Relokationen (memcmp) im `.ko`; Gate prüft das Rust-Objekt (HANDOFF 0-J) |
| `4ff5370e` | Nutzer: Profile 615/620/621 neu extrahiert (`references.json`) |
| `e8a1b6a9` | #28: `reviewed.json` 620 (33 Punkte), Vektor-Tests unter jedem Profil, Doku, HANDOFF 0-I |
| `4c393387` | #28: SET_INTERLEAVE_LEVEL-Zugriff je Release (Tabellenzeile), Device-Info-Indizes aus dem Profil |
| `f77e6f11` | #28: GMCAPI-Send in 620-Form (`layout.gmc.context_send`), Request-Replay für jedes Profil |
| `6c02381e` | Hotplug-Warteschlange nur für `NV2080_NOTIFIERS_HOTPLUG` (1) statt 0x70 (`ECC_DBE`) |
| `4c3a15ee` | Drei Test-Fixtures korrigiert (kein Treibercode) |
| `d07f9fe0` | POST_EVENT nach `bNotifyList` verteilt, wie CPU-RM 580 bzw. 615+ (HANDOFF 0-H) |
| `10ba7c06` | #27: Ledger-Begründung `UPDATE_BAR_PDE`, `DUMP_PROTOBUF_COMPONENT` |
| `7cc7ef32` | 32c: Ledger `rpc:50` PORTED, `docs/GSP_EVENTS.md`, HANDOFF 0-F |
| `521e3e87` | 32c: Access-Map beim Boot, Kernel-Handler für Control 0x20800122 |
| `ff301eb2` | 32b: GSP-RPCs mit deklarierter Länge (580: `frame_element_declared`; GMC: `rpc_gmc`; `rpc_declared`) |
| `5fe3da9e` | 32a: `gsp_request::exec_reg_ops*`, Chunks zu 100 nach Release-Layout |
| `ca074b63` | 32a: `gpu::gz_inflate` (Stock `inflate.c`, Oracle-Vektoren), `gpu::regops` |
| `10a0e5a5` | #31 `INIT_GSP_TRACE_CRASH_BUFFER` |
| `8434054f` | #29 `SET_GUEST_SYSTEM_INFO` |
| `1d893604` | #30 `IDLE_CHANNELS` / `SWITCH_TO_VGA` |

Prüfstand des letzten Codes:
- fmt und clippy sind sauber, `cargo test --no-run` baut.
- `check_kernel_module` ist grün außer `module_present`: das war schon vorher so, weil hier kein Kernel-Build läuft. Größter Stack 1016 Byte, kein `memcpy`.
- **Nichts davon lief auf einer Karte.**

## Erledigt: #32 GPU_EXEC_REG_OPS (vollständig, nur offline geprüft)

- **Boot:** `Ga10xGpu::user_register_access_map` (in `src/nvidia/kernel/ga10x.rs`) läuft in `boot_rm` nach `mem.init`.
  - Es schickt INTERNAL 0x20800a41, entpackt die Map mit `gz_inflate` und sperrt die Profiling-Ranges, wenn `unpriv_profiling=0` ist.
  - Ein Fehler lässt den Boot scheitern; die Map wird in `teardown` freigegeben.
- **Control:** `gsp_route::exec_reg_ops` prüft in Stock-Reihenfolge:
  1. Parameter genau 48 Byte (`CHECK_PARAMS_OR_RETURN`);
  2. `regops::param_copy` (`rmapiParamsAcquire`);
  3. `validate` (Control-Flags);
  4. `regops::exec_checks` (BAR0-Länge; für Nicht-Admins zusätzlich die Map).

  Danach ruft er `Ga10xGpu::exec_reg_ops` auf, also `exec_reg_ops_run` über `rpc_declared`.
- **Nested Copy:** `rmapi::node::nested_plan` kopiert die `regOps`-Liste herein und immer wieder hinaus.
- **Host-Seite:** 0x2080_0122 ist aus `gsp_host_side_control` entfernt (`server_tests` angepasst).
- **Bewusste Abweichung:** Stock schickt spätere Chunks aus dem echoten Antwortpuffer; wir bauen jeden Chunk neu aus dem Request.

## Offen / Plan

1. **Test von #32 auf der Karte (zuerst VFIO-VM, nie Bare-Metal-Rebind).**
   - Boot prüfen. Neu sind ein zusätzlicher interner Control beim Boot und das Lesen jeder GSP-Antwort als ganze Seiten (Transport-Änderung aus 32b).
   - Danach `GPU_EXEC_REG_OPS` testen:
     - als Nicht-Admin und als Admin;
     - Offsets innerhalb und außerhalb der Map, sowie jenseits von BAR0;
     - transaktional und nicht-transaktional;
     - mit mehr als 100 Operationen;
     - mit `count`/Zeiger-Fehlern (INVALID_ARGUMENT, INVALID_PARAM_STRUCT).
   - Befehl: `sudo python3 tools/vm/run_vfio_guest.py --bdf <bdf> --driver rust`. Vorher `tools/validate_all.sh` (durch den Nutzer) und HANDOFF aktualisieren.
2. **#27 erledigt** (`10ba7c06`). Beide fehlenden RPCs sind im Ledger jetzt begründet als MISSING vermerkt:
   - `UPDATE_BAR_PDE`: nvdriver baut keine CPU-RM-BAR2-Seitentabelle, die es GSP-RM übergeben könnte.
   - `DUMP_PROTOBUF_COMPONENT`: wird nur für NvDebug-Dumps gesendet, die nvdriver nicht hat.

   `LOG` war schon notiert. Ledger neu erzeugen mit `python3 /tmp/claude-0/s/724929551185/scratchpad/ledger/apply.py <ogkm-620.85.02>`.
3. **#28 erledigt** (HANDOFF 0-I): alle drei Profile haben `open_items` 0. Portiert wurden die 620-Form von
   `gpuSendGmcRpc_KERNEL` und der Zugriff auf SET_INTERLEAVE_LEVEL; die übrigen 31 Punkte sind in
   `analysis/driver-profiles/620.85.02/reviewed.json` begründet. Die gemeinsamen Oracle-Vektoren laufen unter jedem
   Profil. Die Testsuite muss der Nutzer noch laufen lassen.
   - Offen daraus: der Fehlerstatus von SET_INTERLEAVE_LEVEL unter 615 (Stock macht aus jedem GSP-Fehler
     NOT_SUPPORTED, nvdriver gibt den GSP-Status weiter); ECC-DBE-Page-Offlining; die globale
     Compute-Policy (GPUDB) für HIGH.
4. **Nur Notizen, nicht jetzt:**
   - #18: arm64 `memcpy`/`memset`/`memmove`;
   - #19: alle Treiberprofile auf der Karte in einer VFIO-VM testen, 615 zuerst.

## PR-Plan für den sauberen Branch (Stand 2026-12-07, gegen `origin/master` #714 geprüft)

Quellen: `series-cleanup` (sc, ab `e9744d33`), `future-wip` (fw), `ada-desktop` (ad), `ada-profiles` (ap).
Reihenfolge = Priorität. Kein Commit dieser Liste steckt schon in `master` (Inhaltsproben); der Fork-`master` muss vor
dem Start mit upstream synchronisiert und neu geprüft werden.

| Prio | PR | Commits (Branch) | Abhängig von / Hinweis |
|---|---|---|---|
| 1 | ga10x: zurückgestellte Review-Fixes des GMCAPI-Bootpfads | `20643c1e` (sc) | Fixes an schon gemergtem Code |
| 2 | Tote GSP-Module entfernen, doppelte Helfer zusammenlegen | `a15f496b`, `6fda426a`, `3ee462ac`, `2e7bdb9a` (sc) | vor allem Weiteren (berührt viele Dateien); Ledger-Neueinstufung aus `a15f496b` evtl. eigener Commit |
| 3 | GSP-RM-RPC-Schnittstelle und Events je Release | `09ad9cdd`, `983e236a`, `04d70cae`, `d07f9fe0`, `6c02381e`, Event-Teil von `4c3a15ee`, `ec8a2bac` (sc) | nach 2; `ec8a2bac` (name_eq, GOT) gehört zum Code, den es korrigiert |
| 4 | Boot-RPCs wie Stock-CPU-RM (IDLE_CHANNELS, SWITCH_TO_VGA, SET_GUEST_SYSTEM_INFO, RATS-Crash-Buffer) | `1d893604`, `8434054f`, `10a0e5a5`, `10ba7c06` (sc) | nach 3; ändert die Bootsequenz: zuerst VFIO-VM |
| 5 | GSP-Transport: RPCs mit deklarierter Länge | `ff301eb2` (sc) | nach 3; Transportänderung: VFIO-VM |
| 6 | GPU_EXEC_REG_OPS wie Stock | `ca074b63`, `5fe3da9e`, `521e3e87`, `7cc7ef32`, Regops-Teil von `4c3a15ee` (sc) | nach 5; Hardwaretest #32 offen |
| 7 | Treiberprofile 620/621: GMCAPI-Send, Interleave-Zugriff, Review | `f77e6f11`, `4c393387`, `e8a1b6a9`, `4ff5370e` (sc) | nach 3; ersetzt `3aeff931` und `9eec0ab9` (fw, Dubletten) |
| 8 | Release-Tabelle 580–621, AD102-Boot-Ucode je Profil, strikter Versions-Check | `44d244a9`, `db6fe461`, `0dd6e016`, Teile von `bd6ac607` (fw) | nach 7 (DriverProfile) und `trial-docs` |
| 9 | Trial wählt das Release aus der Tabelle (GSP_RM=auto) | `b3f136aa` (fw) | nach 8 und `trial-docs` |
| 10 | Desktop-Boot über die Release-Tabelle | `3bb74724` (fw) | nach 8 |
| 11 | Ada-Desktop-Trial (Spur A: Stage 1/2, Session, Suspend/FBDEV, Referenz) | `2e0fc926`, `87983fd3`, `a72fc8e5`, `6bcda4f4`, `66c79e22`, `f726f91a` (ad) | nach `trial-docs` (run_setup/__lib); Konflikte mit 9 im Trial-Skript |
| 12 | Tools: GPU-Fault-Probe und Gaming-Benchmark | `b3a6072a`, `a5c61f6b` (ad) | unabhängig, oder mit 11 |

Nicht als eigene PRs:
- erledigt: `e9744d33` (sc, 6/8–8/8 zusammengefasst; #711, #714, `trial-docs`); die gemeinsamen Commits von fw/ad
  `78e93dfd`, `0ea112e7`, `82cf494d`, `136ce6ea`, `1cec2424`, `d5222b0b`, `e0f27ced` (Vorversionen von 5/8–8/8);
  `e61bb4f8` (fw, Report-Auffrischung, später neu erzeugt); `ada-profiles` komplett (90 Commits, PR-619-Historie,
  Inhalt in master).
- Dubletten: `3aeff931` (fw) = `f77e6f11`; `9eec0ab9` (fw) ⊂ `e8a1b6a9`.
- Doku/Übergabe, in die PRs einarbeiten: `bd6ac607`, `9296f062` (fw: `reports/future-wip-log.md` mit offenen
  615-Lücken: MEMACCT, Klasse 0x73, Heap-Lücke, hwmon, Modeset-Bridge für 615+), `783db6aa`, `fc987d02`,
  `41e4d0d5`, `86e1525e` (sc).

## Wichtige Fakten für die Fortsetzung

- **Ledger-Erkennung:** Der Ledger erkennt gesendete RPCs an `.function("NAME")` und `rpc_request("NAME", …)` in den Kernel-Dateien. Ein neuer Sender muss den Namen deshalb in dieser Form nutzen.
- **Keine String-Vergleiche im Kernel-Code:** `==` auf `&str`/Byte-Slices und `match` auf String-Literale werden zu `memcmp` über die GOT; das Modul lädt dann nicht. `gsp_event::name_eq` nutzen.
- **Exports:** Ein neuer `#[no_mangle] nv_rs_*`-Export muss in die `-u`-Liste in `src/nvidia/Makefile`.
- **Kernel-Code:**
  - keine großen Strukturen auf dem Stack (Grenze 1024 Byte);
  - kein Floating Point;
  - großer Zustand über `Heap::<T>::zeroed()` oder `ga10x_gsp::alloc_zeroed`.
- **Stock-Status-Codes:**

  | Status | Wert |
  |--------|------|
  | INVALID_ARGUMENT | 0x1f |
  | INVALID_PARAM_STRUCT | 0x3a |
  | INVALID_STATE | 0x40 |
  | NOT_SUPPORTED | 0x56 |
  | INSUFFICIENT_PERMISSIONS | 0x1b |
  | INFLATE_COMPRESSED_DATA_FAILED | 0x18 |
