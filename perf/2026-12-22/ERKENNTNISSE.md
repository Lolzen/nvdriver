# nvdriver vs. Stock 615.71.09: Leistungsvergleich RTX 4090 (AD102), 2026-12-22

Desktop-Maschine, Void Linux, Kernel 7.3.1, X11. nvdriver = Stage 1 (nvidia_rs + Modeset-Bridge, Profil 615.71.09),
Stock = NVIDIA 615.71.09. Beide Runden unter denselben Bedingungen: Boot, Chromium offen, Befehle ausführen.
Werkzeug: `wip/nvrs-perf.py` (master `tools/perf_bench.py` + `tools/cuda_transfer_bench.py`).

## Dateien

| Ordner | Inhalt |
|---|---|
| `runde1/` | 6 Stock-Läufe (`perf-stock.jsonl`), 1 nvdriver-Lauf, Report |
| `runde2/` | Report aus je 3 Läufen (Median), Taktaufzeichnung (`clocks-*.csv`, 1 s), `nvidia-smi -q -d POWER,CLOCK,PERFORMANCE`, CUDA-Geräteattribute, gefilterter Kernel-Log unter nvdriver |
| `referenz/` | ältere Messung `reference-perf-bar256.jsonl`: andere Bedingungen, keine saubere Referenz |

Rohdaten der Runde 2: `runde2/perf-stock.jsonl` und `runde2/perf-nvdriver.jsonl`, je 3 Läufe in Reihenfolge. Aus den Attribut-Dateien ist die GPU-UUID entfernt; der Kernel-Log enthält nur die
Zeilen zu nvidia/drm, mit geschwärzten UUIDs.

## Ergebnis

Leistung relativ zu Stock (Stock = 100 %; Werte unter 100 % sind schlechter):

| Messwert | Runde 1 | Runde 2 | Stock-Streuung R2 | Befund |
|---|---|---|---|---|
| Transformer fwd+bwd | 86,1 % | 83,2 % | 98,7–100,2 % | **reproduzierbar ~16 % langsamer** |
| FP16 GEMM | 90,8 % | 88,9 % | 98,2–100,1 % | **reproduzierbar ~10 % langsamer** |
| D2D copy | 90,2 % | 91,9 % | 99,0–101,6 % | **reproduzierbar ~9 % langsamer** |
| STREAM Triad | 100,9 % | 95,4 % | 98,2–100,9 % | schwankt |
| LayerNorm+GELU | 104,0 % | 95,7 % | 99,9–100,1 % | dreht zwischen den Runden |
| CUDA Graph | 94,1 % | 105,9 % | 99,6–103,9 % | dreht zwischen den Runden |
| PCIe H2D / D2H | 110 / 110 % | 102 / 100 % | 93–101 % | gleich; R1-Vorsprung nicht bestätigt |
| FP32 GEMM, Kernel-Launch | 99 / 101 % | 99 / 101 % | im Band | gleich |

## Ausgeschlossen

- **Takt und Power-Limit.** Unter Last bei beiden Treibern 2520–2775 MHz Grafik, 10251–10501 MHz Speicher,
  Spitze 437 W (Stock) bzw. 453 W (nvdriver), Limit 500 W, 73–78 °C, dieselben Drosselgründe (0x4, 0x400).
  `smi -q` ebenfalls gleich.
- **Geräteattribute als Grund für andere cuBLAS-Kernels.** SM-Anzahl, L2 (72 MiB), Shared Memory, Takte sind
  identisch. Abweichungen gibt es nur bei drei Attributen, siehe unten.
- **Fehler im Kernel-Log.** Unter nvdriver keine Xid-, Oops- oder Warnmeldungen von nvidia_rs während der Läufe.

## Spuren

### D2D: PCE-LCE-Zuordnung (aus OGKM 615.71.09 belegt, Wirkung noch nicht gemessen)

- Stock schickt beim Laden der Copy-Engines auf jeder Nicht-Tegra-GPU, auch AD10x,
  `NV2080_CTRL_CMD_CE_UPDATE_PCE_LCE_MAPPINGS_V2` an GSP-RM: `kceStateLoad_GP100` →
  `kceTopLevelPceLceMappingsUpdate_IMPL` (`kernel_ce.c:722`), HAL-Auswahl `g_kernel_ce_nvoc.c:342-350`.
- nvidia_rs schickt ihn nur auf GA100 (`src/nvidia/kernel/ga10x.rs`, `ce_pce_lce_update`, `if ga100`).
  Unter nvdriver meldet der Log `runlists COPY0, COPY1, COPY4; copy engines not exposed (mask) … 10`.
- Offen ist, welchen Inhalt Stock auf AD102 schickt. Es gibt zwei Fälle, je nachdem, ob das KernelNvlink-Objekt
  existiert. `kern_gpu_ad102.c` sieht es vor; `PDB_PROP_GPU_SKIP_CE_MAPPINGS_NO_NVLINK` ist auf AD102 gesetzt.
  - Ohne Objekt: `NOT_SUPPORTED`, also eine leere Zuordnung mit `bUpdateNvlinkPceLce = 0`; GSP-RM legt die
    PCIe-Zuordnung selbst fest.
  - Mit Objekt: der Standardeintrag von `nvLinkCeAutoConfigTable_GA100` (PCE 16→LCE 2, PCE 17→LCE 3,
    Maske 0xF).
- **Einschränkung aus den Einzelläufen der Runde 2:** Unter nvdriver liegt D2D im ersten Lauf bei 844,7 GB/s, also
  auf Stock-Niveau (Stock 825,7–848,0). Erst im zweiten und dritten Lauf fällt es auf 765,6 bzw. 766,6 GB/s. Eine
  feste PCE-LCE-Zuordnung müsste in allen Läufen gleich wirken. Entweder ist die Zuordnung also nicht oder nicht
  allein die Ursache, oder sich ändernder Zustand (Kanal-/CE-Auswahl je Kontext, Takt der Copy-Engines) spielt
  mit. Die Probe klärt die Zuordnung; danach D2D gezielt mehrfach hintereinander messen.
- Nächster Schritt: `wip/nvrs-ce-probe.py` unter beiden Treibern laufen lassen. Das Skript liest nur
  (`CE_GET_CE_PCE_MASK`, `CE_GET_CAPS_V2`, `CE_GET_ALL_CAPS`) und liefert Soll und Ist der Zuordnung. Wichtig:
  `rmapi/ctrl_ext3.rs:911` beantwortet `0x20802a02` mit einer festen GV100-Tabelle. Zeigt die Probe diese Werte
  unter nvdriver, ist das ein eigener Fehler.

### FP16 GEMM / Transformer: offen

Takt, Power und Attribute sind ausgeschlossen. Die naheliegende These ist das Scheduling neben dem Desktop:
Timeslice, Interleave-Level, Preemption. Sie ist nicht belegt. Test dafür: Läufe auf der Textkonsole ohne
Display-Manager, unter beiden Treibern.

### Attribut-Abweichungen (eigene kleine Paritätspunkte)

| `CUdevice_attribute` | Stock | nvdriver | Einordnung |
|---|---|---|---|
| 17 `KERNEL_EXEC_TIMEOUT` | 1 | 0 | nvidia_rs meldet kein Watchdog-Limit, obwohl ein Display hängt |
| 88 `PAGEABLE_MEMORY_ACCESS` | 1 | 0 | erwartet: HMM, kommt mit H2/H3 |
| 113 `READ_ONLY_HOST_REGISTER_SUPPORTED` | 0 | 1 | nvidia_rs meldet eine Fähigkeit, die Stock nicht meldet |

## Desktop-Absturz unter nvdriver

Vor Runde 2 ist der Desktop unter nvdriver abgestürzt, mit anschließendem Neustart. Es gab kein persistentes
Kernel-Log (kein socklog), daher ist die Ursache nicht erfasst. Seither läuft `dmesg -w` in eine Datei mit.

## Runde 3 (`runde3/`): Einzelläufe und CE-Probe

- Stock, 1 Lauf (`perf-stock.jsonl`): D2D 865,7 GB/s, FP16 173,0 TFLOPS, Transformer 5,545 ms.
- nvdriver, 2 Läufe nach frischem Laden (`perf-nvdriver.jsonl`): D2D 829,8 / 843,6 GB/s, FP16 153,0 / 154,0 TFLOPS,
  Transformer 6,541 / 6,526 ms.
- **FP16 und Transformer** sind damit in allen 6 nvdriver-Läufen gleich schlecht, ab dem ersten Lauf: ein fester
  Effekt.
- **D2D** bricht diesmal auch im zweiten Lauf nicht ein. Der Abfall auf ~766 GB/s (R2, Läufe 2 und 3) tritt also
  nur zeitweise auf. Mit einer festen Zuordnung ist das kaum vereinbar.
- **CE-Probe unter nvdriver** (`ce-nvdriver-nach-lauf2.json`):

  | LCE | PCE-Maske | Caps |
  |---|---|---|
  | COPY0 | 0x20 | e303 |
  | COPY1 | 0x10 | e303 |
  | COPY2 | 0x10 | e203 |
  | COPY3 | 0x20 | e203 |
  | COPY4–7 | 0x0c, 0x30, 0x40, 0x80 | NOT_SUPPORTED |
  | COPY8–9 | NOT_SUPPORTED | NOT_SUPPORTED |
  | COPY10–19 | INVALID_ARGUMENT | NOT_SUPPORTED |

  `GET_ALL_CAPS` meldet `present` = 0xf.
  - Die Masken von COPY4–7 sind genau die Einträge 4–7 der festen GV100-Tabelle in
    `src/nvidia/src/rmapi/ctrl_ext3.rs:911`.
  - `0x2080_2a02` wird in nvidia_rs lokal beantwortet (`rmapi/gpu.rs:13651`, `CeState::Loaded`, sonst der
    Fallback in `ctrl_ext3.rs`). Diese Werte stammen also nicht von GSP-RM.
  - Unter nvdriver sieht CUDA für COPY4–7 Volta-Werte, obwohl diese LCEs laut `present` gar nicht existieren.
  - Die Stock-Probe mit der korrigierten Version fehlt noch; erst dann ist klar, was Stock hier liefert.

### CE-Probe unter Stock (`runde3/ce-stock.json`): Vergleich

- COPY0–3: PCE-Masken (0x20, 0x10, 0x10, 0x20), Caps (e303, e303, e203, e203) und `GET_ALL_CAPS` (`present`
  0xf) sind **gleich wie unter nvdriver**. Die PCE-LCE-Zuordnung, die CUDA sieht, stimmt also überein. Die These
  „D2D wegen anderer PCE-LCE-Zuordnung“ ist damit **widerlegt**. Ob GSP-RM intern dieselbe Zuordnung fährt, zeigt
  die Probe nicht, denn nvidia_rs beantwortet die Abfrage selbst. Das zeitweise Auftreten spricht ohnehin dagegen.
- **Abweichung COPY4–7:** Stock meldet `NOT_SUPPORTED` (0x56). nvidia_rs liefert 0x0c, 0x30, 0x40, 0x80, die
  Einträge 4–7 der GV100-Tabelle in `ctrl_ext3.rs`. Das ist ein Paritätsfehler. Wahrscheinlich ein Fallback:
  `gpu.rs` meldet für eine LCE ohne PCE `NOT_SUPPORTED`, danach greift die Tabelle. Der genaue Weg ist vor einem
  Fix noch zu verfolgen. Auf die Messwerte hat er vermutlich keinen Einfluss, weil `present` diese LCEs ausschließt.
- COPY8–19: bei beiden Treibern gleich (0x56 bzw. 0x1f).

## nvdiag 30 (`nvdiag30/`): Desktop gegen Konsole, je 3 Läufe pro Treiber

| Messwert (Median) | Stock desk | nvdriver desk | Stock tty | nvdriver tty |
|---|---|---|---|---|
| FP16 GEMM (TFLOPS) | 167,5 | 153,1 (91,4 %) | 183,7 | 169,6 (92,3 %) |
| Transformer (ms) | 5,537 | 6,535 (84,7 %) | 5,002 | 5,956 (84,0 %) |
| D2D (GB/s) | 839 | 836,9 | 917,2 | 915,5 |
| FP32 GEMM (TFLOPS) | 52,0 | 54,8 | 60,2 | 59,9 |

- **Die These „Scheduling neben dem Desktop“ ist widerlegt.** Ohne X (sddm beendet, kein Xorg) bleibt die Lücke
  bei FP16 und Transformer gleich groß (92 % bzw. 84 %). Der Desktop kostet beide Treiber gleich viel, etwa 9 %
  bei FP16 und 10 % bei Transformer.
- D2D und FP32 sind ohne Desktop bei beiden Treibern gleich. Der sporadische D2D-Einbruch trat in keinem
  nvdiag-30-Lauf auf.
- Takte unter Last sind gleich: 2460–2775 MHz, Speicher 10251–10501 MHz, Drosselgründe 0x4/0x400.
  `smi -q` nach den tty-Läufen zeigt unter nvdriver 112 ms „SW Thermal Slowdown“, unter Stock 0. Gemessen an rund
  10 s Last ist das zu wenig für 8–16 %, aber ein Unterschied.
- Damit bleibt die Ursache im Compute-Pfad selbst. Nächster Schritt: prüfen, ob cuBLAS und PyTorch unter beiden
  Treibern dieselben Kernels wählen (`torch.profiler`, Kernel-Namen und -Zeiten). Sind es dieselben Kernels und sie
  laufen langsamer, liegt es an der Kontext- und Hardware-Konfiguration; sind es andere, an der Heuristik.

## nvdiag 31 (`nvdiag31/`): Kernel-Profil, Desktop

`vergleich.md` im nvdriver-Ordner. Die Chrome-Traces sind nicht eingecheckt, `kprof.json` enthält ihre Auswertung.

- **Dieselben Kernels mit denselben Startparametern** (Grid, Block, Register, Shared Memory, Occupancy) unter
  beiden Treibern, in jeder Messung. cuBLAS und PyTorch wählen also nicht anders; die Heuristik ist ausgeschlossen.
- **Tensor-Core-Kernels laufen unter nvdriver langsamer, sonst nichts:**
  - FP16 GEMM `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn`: 6209 → 6850 µs (×1,10).
  - Transformer: alle HMMA-GEMMs (`s1688`/`s16816`) ×1,14–1,36, FlashAttention fwd/bwd ×1,29–1,35.
    Einzelne kleine Kernels sind stärker betroffen: `flash_bwd_dot_do_o` ×1,70, `GammaBetaBackward` ×1,69.
  - SIMT-FP32-GEMM (`cutlass_80_simt_sgemm`) ×0,96, elementweise Kernels ×0,77–1,04: gleich oder schneller.
- Damit liegt die Ursache bei gleicher Kernel-Auswahl in der Ausführung auf der GPU, und sie trifft
  Tensor-Core-Arbeit. Der 1-s-Takt sieht gleich aus. Auch die Drosselzähler erklären es nicht: Nach den
  tty-Läufen stehen bei Stock mehr Mikrosekunden „SW Power Capping“ (1,99 s) als bei nvdriver (1,45 s).
- Nächster Schritt: anhaltende FP16-Last über mehrere Sekunden mit 100-ms-Abtastung von Takt, Leistung und
  Drosselgründen, unter beiden Treibern. Dabei wird geklärt, ob nvdriver unter Tensor-Last bei gleichem gemeldetem
  Takt weniger leistet (Durchsatz pro Takt) oder der Takt kurzzeitig einbricht.

## nvdiag 32 (`nvdiag32/`): anhaltende Last, 15 s je Phase, Abtastung alle 100 ms, Desktop

| FP16-GEMM (Tensor-Cores) | Stock | nvdriver |
|---|---|---|
| TFLOPS Median | 167,6 | 149,8 (89 %) |
| SM-Takt Median | 2565 MHz | **2670 MHz** |
| Leistung Median | 498,9 W | 495,3 W |
| TFLOPS pro GHz | 65,3 | **56,1 (86 %)** |
| Speichertakt | 10251 MHz (P2) | 10251 MHz (P2) |

FP32-GEMM zur Kontrolle: 51,5 gegen 50,0 TFLOPS, 21,9 gegen 21,4 TFLOPS pro GHz, also annähernd gleich.

- **Es wird nicht gedrosselt.** Beide Treiber laufen unter FP16 am Power-Limit von 500 W (Grund 0x4 SW Power Cap).
  nvdriver hat dabei sogar den *höheren* Takt.
- **nvdriver leistet pro Takt rund 14 % weniger Tensor-Core-Arbeit.** Bei gleicher Leistung und höherem Takt
  verbrauchen die Tensor-Cores weniger Energie pro Takt; sie sind also schlechter ausgelastet (sie warten). Der
  Boost nutzt den Spielraum für mehr Takt.
- Sie warten offenbar auf Daten: Der Speichertakt ist gleich, Streaming-Kernels (Triad, elementweise) sind gleich
  schnell.
- These: **Seitengröße bzw. TLB.** GEMM-Tiles greifen mit großem Zeilenabstand zu (8192 × FP16 = 16 KiB je Zeile,
  128 MiB je Matrix). Sind die Grafikspeicher-Abbildungen unter nvdriver in kleineren Seiten (64 KiB statt 2 MiB)
  angelegt, reicht die TLB-Abdeckung nicht. Streaming-Zugriffe leiden darunter kaum, SIMT-FP32 versteckt die
  Latenz hinter seiner langsameren Rechnung. Unbelegt.
- Test dafür: FP16-GEMM über mehrere Größen (kleine Matrizen passen in die TLB-Abdeckung, dann müsste die Lücke
  verschwinden) und ein Zugriffsmuster mit festen Sprüngen von 64 KiB und 2 MiB über einen großen Puffer.

## nvdiag 33 (`nvdiag33/`): Seitengröße/TLB, Desktop

| FP16-GEMM n | 1024 | 2048 | 4096 | 6144 | 8192 | 12288 | 16384 |
|---|---|---|---|---|---|---|---|
| Stock TFLOPS | 119,4 | 184,2 | **235,1** | 228,4 | 164,4 | 175,9 | 181,1 |
| nvdriver TFLOPS | 100,6 | 144,3 | **158,2** | 161,8 | 156,8 | 160,4 | 156,5 |
| nvdriver/Stock | 0,84 | 0,78 | **0,67** | 0,71 | 0,95 | 0,91 | 0,86 |

Zufällige 4-Byte-Zugriffe über 128 MiB bis 8 GiB: nvdriver/Stock 0,89–1,01, also gleich oder nvdriver schneller.
Bis 64 MiB (L2) streuen die Werte (1,05–1,32), sind aber zu klein für eine Aussage (0,01–0,06 ns).

- **Die TLB-These ist widerlegt.** Zugriffe weit über die TLB-Abdeckung hinaus sind gleich schnell, und die Lücke ist
  nicht bei großen, sondern bei mittleren Matrizen am größten.
- **nvdriver hat eine feste Obergrenze von etwa 160 TFLOPS** für jedes n ab 4096. Stock erreicht bei kurzen Läufen
  bis 235 TFLOPS (4096 und 6144: die Matrizen passen weitgehend in den L2, der Lauf ist kurz genug für vollen Boost)
  und fällt erst bei anhaltender Last ans Power-Limit (8192: 164).
- Damit sieht es nach einer **Begrenzung des Tensor-Core-Durchsatzes pro Takt** aus, unabhängig von Speicher und
  Leistung. Unter nvdiag 32 lag nvdriver bei 56 TFLOPS/GHz, und 2,775 GHz × 57 ergibt ≈ 158, genau die
  Obergrenze. Stock schafft bei kurzen Läufen ≈ 85 TFLOPS/GHz.
- In nvdiag 32 war unter nvdriver während der FP16-Phase zeitweise zusätzlich der Drosselgrund 0x400 aktiv (51 von
  146 Proben), unter Stock nie. Laut `smi -q` ist das wahrscheinlich „Reliability“. Ob es mit der Grenze
  zusammenhängt, ist offen.
- Nächster Schritt: den tatsächlichen SM-Takt während der Tensor-Last *im Kernel* messen (`clock64` gegen
  `%globaltimer`), statt den gemeldeten Takt zu nehmen. Ist der effektive Takt niedriger als gemeldet, wird
  unsichtbar gedrosselt. Ist er gleich, ist die Tensor-Ausführung selbst begrenzt.

## nvdiag 36 (`nvdiag36/`): alle Thesentests in einem Durchgang, Desktop (nvdriver zuerst, dann Stock)

`zusammenfassung.md` im Stock-Ordner enthält alle Vergleiche. Das `rc=1` für Fall 34 und 35 im nvdriver-Durchgang
war kein Fehler: Die letzte Zeile dieser Fälle meldete „falsch“, solange kein Vergleich vorlag (seither behoben).

### Fall 34: SM-Takt im Kernel gemessen

| Phase | effektiv Stock | effektiv nvdriver | effektiv/gemeldet | TFLOPS je effektivem GHz S / N |
|---|---|---|---|---|
| Leerlauf | 2609 MHz | 2610 MHz | 1,000 / 1,000 | – |
| FP16-Last | 2564 MHz | 2639 MHz | 0,999 / 0,999 | 62,6 / **56,7** |
| FP32-Last | 2353 MHz | 2339 MHz | 0,999 / 0,999 | 22,3 / 21,4 |

**Es wird nicht unsichtbar gedrosselt.** Der effektive Takt entspricht in jeder Phase und bei beiden Treibern dem
gemeldeten. Damit ist die Tensor-Arbeit selbst begrenzt.
Nebenbefund: Unter FP16-Last lief die Probe mit hoher Priorität unter Stock auf 6 verschiedenen SMs, unter
nvdriver auf 63. Die Kernels landen also anders auf den SMs (Priorität/Preemption?).

### Fall 35: Durchsatz je Präzision

| Präzision | n=4096 S / N | Verhältnis | n=8192 S / N | Verhältnis |
|---|---|---|---|---|
| FP16, FP16-Reduktion | 253,3 / 144,3 | **0,57** | 173,7 / 151,9 | 0,87 |
| FP16, FP32-Reduktion | 134,8 / 136,0 | 1,01 | 174,1 / 149,6 | 0,86 |
| BF16 | 146,7 / 140,4 | 0,96 | 183,7 / 153,7 | 0,84 |
| TF32 | 151,0 / 78,0 | **0,52** | 145,4 / 77,7 | **0,53** |
| FP8 e4m3 | 458,9 / 283,5 | **0,62** | 513,5 / 294,3 | **0,57** |
| INT8 | 519,9 / 492,1 | 0,95 | 540,8 / 571,4 | 1,06 |
| FP32 (ohne Tensor-Cores) | 55,9 / 54,2 | 0,97 | 57,1 / 56,5 | 0,99 |

- **TF32 und FP8 laufen unter nvdriver mit genau der halben Rate**, bei jeder Größe. FP16 mit FP16-Reduktion bei
  kurzem Lauf ebenso (0,57). INT8 und FP32 sind gleich.
- Die Werte unter nvdriver liegen auf den veröffentlichten GeForce-Ada-Raten (TF32 ≈ 82,6, FP8 mit
  FP32-Akkumulation ≈ 330, FP16 mit FP32-Akkumulation ≈ 165 TFLOPS dicht). Stock liegt bei TF32 und FP8 etwa beim
  Doppelten.
- Ein Faktor von genau 2 ist keine Abnutzung oder Drosselung, sondern ein **Betriebsmodus**: Die Tensor-Cores
  laufen für bestimmte Datentypen unter nvdriver in einer Halbraten-Einstellung. Diese Einstellung wird demnach
  vom Treiber gesetzt (Kontext, Konfiguration an GSP-RM, oder eine Abfrage von CUDA, die nvdriver anders
  beantwortet), nicht von der Hardware erzwungen.
- Nächster Schritt: Fall 37 zeichnet auf, welche RM-Controls CUDA dabei schickt und mit welchem Status sie
  zurückkommen. Das ist ein reiner Userspace-Mitschnitt (`tools/ioctl_capture`, LD_PRELOAD), unter beiden
  Treibern. Gesucht ist eine Abfrage oder Einstellung, die unter nvdriver anders beantwortet wird.

### Fälle 33, 31, 32: bestätigen die bisherigen Ergebnisse

FP16-Obergrenze unter nvdriver ≈ 155 TFLOPS. Dieselben Kernels sind unter nvdriver um ×1,18 bis ×1,51 langsamer.
Bei anhaltender Last sind es 56,9 gegen 65,3 TFLOPS pro GHz.

## nvdiag 37 (Nutzdaten) und 38: Antworten an CUDA

- nvd37v: Bei 57 von 258 Schritten mit Nutzdaten unterscheidet sich die Antwort (99,64 % der Bytes gleich).
  Fast alle sind lauf-abhängig: Work-Submit-Tokens, Kanallisten, Engine-IDs, Speicherstände, Build-Version.
  Offen ist `NV2080_CTRL_CMD_GR_GET_CTX_BUFFER_SIZE` (0x20801218, 7×). `GR_GET_INFO` (0x20801201) liefert seine
  Werte über einen Zeiger, dem der Mitschnitt nicht folgt; deshalb gibt es nvdiag 38.
- nvdiag 38: `GR_GET_INFO_V2` (alle 63 Indizes, darunter `TENSOR_CORE_COUNT` = 512, `SM_VERSION` = 0x809,
  `GPU_CORE_COUNT` = 16384) und `GR_GET_CAPS_V2` sind **unter beiden Treibern identisch**. Abweichend ist nur
  COPY4–7 (behoben mit nvdriver/nvdriver#2300). Die These „nvidia_rs meldet CUDA eine andere
  GR-Konfiguration“ ist damit widerlegt.

## Neustart unter nvdriver während nvdiag 38

Beim ersten Lauf von nvdiag 38 unter nvdriver startete die Maschine von selbst neu. Ein zweiter Lauf nach dem
Neustart lief durch. Es ist der zweite selbsttätige Neustart unter nvdriver an diesem Tag (der erste: der
Desktop-Absturz vor Runde 2). Ein persistentes Kernel-Log gab es nicht; die Ursache ist nicht erfasst.

## GR_GET_CTX_BUFFER_SIZE (nvd37v, `nvdiag37/nvrs-diag37-vergleich/decode.md`)

Bei allen 8 Aufrufen meldet Stock 44.146.688 Bytes (42,10 MiB), nvdriver 39.890.944 (38,04 MiB): 0x40F000 weniger.

- Stock (`subdeviceCtrlCmdKGrGetCtxBufferSize_IMPL`, `kernel_graphics.c`) sortiert die Kontextpuffer des Kanals
  (MAIN, PATCH, PM falls vorhanden, dazu jeder angelegte globale Puffer) nach Ausrichtung. Dann richtet es jeden
  Puffer auf seine Ausrichtung auf und zählt bei jedem Wechsel der Ausrichtung die Ausrichtung selbst noch einmal
  dazu, als Spielraum für die VA-Abbildung.
- nvidia_rs (`kernel/gsp_route.rs:3095` mit `objs::channel_info`) summiert MAIN, PM und PATCH (auf 4 KiB
  aufgerundet) sowie die globalen Puffer 3, 4, 5, 6, 9, 10, 11 ohne diesen Ausrichtungszuschlag.
- Die Differenz kommt also zumindest größtenteils aus der **Rechenformel**, nicht aus anderen Puffern. Das ist ein
  Paritätsfehler der Antwort (eigener Folgepunkt; die Ausrichtungen pro Puffer müssen dafür aus den statischen
  GR-Infos kommen). Als Ursache der halben Tensor-Rate kommt es kaum infrage.
- Ob Stock zusätzlich globale Puffer anlegt, die nvidia_rs nicht zählt (GFXP-Pool und GFXP-Kontrollblock, IDs 7
  und 8), lässt sich aus der Summe nicht trennen.

## Nächster Schritt

Kernel-Profil auch für FP16, TF32 und FP8 bei 4096² (nvrs-kprof, nvd31). Dabei wird geklärt, ob cuBLAS für die
Präzisionen mit halber Rate unter nvdriver andere Kernels wählt, wie bisher nur für FP16 8192 und den Transformer
geprüft.

## nvdiag 31, zweiter Lauf (`nvdiag31b/`, Vergleich im Stock-Ordner): Kernels der Halbraten-Präzisionen

| GEMM 4096² | Kernel (gleich unter beiden Treibern, gleiche Startparameter) | nvdriver/Stock |
|---|---|---|
| FP16 | `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nn` | ×1,39 |
| TF32 | `cutlass_80_tensorop_s1688gemm_256x128_16x3_nn` | **×1,82** |
| FP8 | `sm89_xmma_gemm_e4m3f16_e4m3f32_f32_tn_n_tilesize128x128x64_stage3` | **×1,72** |

- **cuBLAS wählt unter beiden Treibern dieselben Kernels**, auch für TF32 und FP8. Die halbe Rate liegt also in
  der Ausführung derselben Instruktionen bei gleichem SM-Takt (Fall 34), nicht in der Auswahl.
- Damit bleibt eine Einstellung im GPU-Inneren, die nur der Treiber setzt.

## Spur: GSP-RM-Registry beim Booten

nvidia_rs schickt GSP-RM beim Booten Registry-Schlüssel, die Stock 615 von sich aus nicht schickt
(`src/nvidia/src/gpu/ga10x_gsp.rs`, `for_each_boot_registry_entry`, Voreinstellung):
`EnableResizableBar=1` (wenn BAR1 da ist), `RMDynBar1P2PEnable=1`, **`RMDisableFeatureDisablement=1`**,
`RMForceP2PType=2` (Modulparameter `dyn_bar1_p2p`, Vorgabe 1) und `RMRestrictProfilingToAdminUsers=0`
(`unpriv_profiling`, Vorgabe 1).

`RMDisableFeatureDisablement` gehört laut `reports/gpu-clock-gating-providers-validation.json` zu den Schlüsseln, die
RM neben `RMPowerFeature`, `RMClkSlowDown`, `RMElcg`, `RMBlcg`, `RMSlcg` und `RMFspg` einliest. Er hängt also mit
der Abschaltung bzw. Drosselung von Funktionen zusammen. Was er in GSP-RM genau bewirkt, ist nicht belegt.

Test ohne Neubau: Stage 1 mit `dyn_bar1_p2p=0 unpriv_profiling=0` laden (Alias `nvstartxreg`; `reload_stage1.sh`
nimmt die beiden Schalter dafür über `NV_RS_EXTRA_ARGS`), dann `nvd35`. Erreichen TF32 und FP8 dann die
Stock-Werte, liegt die Ursache in diesen Schlüsseln.

### Ergebnis (`nvdiag35-registry/`): Registry-These widerlegt

Mit `dyn_bar1_p2p=0 unpriv_profiling=0` (geprüft: beide `N`) gilt unverändert: TF32 78,9 / 77,6 (Stock 151 / 145),
FP8 292 / 284 (Stock 459 / 514), FP16 mit FP16-Reduktion bei 4096 143,9 (Stock 253). Die zusätzlichen
Registry-Schlüssel sind nicht die Ursache. Abweichend von Stock bleibt in der Registry nur `EnableResizableBar=1`.

Als Nächstes wird der Dekoder auf die übrigen abweichenden Controls ohne Kennungen ausgeweitet, vor allem
`RC_GET_WATCHDOG_INFO`. Dessen `watchdogStatusFlags` unterscheiden sich und passen zu Attribut 17
(`KERNEL_EXEC_TIMEOUT`, Stock 1 / nvdriver 0).

## Auflösung: die halbe Tensor-Rate kommt vom externen `gpu_unlock`, nicht von nvdriver

- Die Maschine bootet mit `gpu_unlock.targets=0000:0d:00.0` auf der Kernel-Befehlszeile. Das Kernel-Log zeigt dazu
  das Modul außerhalb des Kernelbaums (`gpu_unlock: loading out-of-tree module taints kernel`). Dieses externe Werkzeug setzt die
  Tensor-Core-Speed-Select der GeForce (FP32-Akkumulation u. a.) beim Booten auf volle Rate. Damit läuft Stock.
- nvidia_rs liest diese Register vor dem Start von GSP-RM nur aus
  (`src/nvidia/src/gpu/ada_tensor_unlock.rs`, `probe_tensor_speed_select`). In **jedem** nvdriver-Kernel-Log steht:
  `pre-GSP tensor speed-select probe (rate, plm, ss0, readout) 1 ffffff8f 0 410080`. Das heißt: rate 1 = **Half**,
  SS0 = 0, PLM ohne Level-0-Schreibrecht. Wenn nvidia_rs die GPU übernimmt, ist die Freischaltung also schon
  wieder weg, wahrscheinlich durch den Reset beim Treiberwechsel (Stage 1). nvidias Werte entsprechen deshalb genau
  den veröffentlichten GeForce-Raten (TF32 ≈ 78–82, FP8 mit FP32-Akkumulation ≈ 290–330 TFLOPS).
- Alle Befunde passen dazu: gleicher Takt, gleiche Kernels, gleiche Startparameter. TF32 und FP8 laufen mit
  genau halber Rate. INT8 und FP32 ohne Tensor-Cores sind gleich. Die feste Obergrenze unter nvdriver ist die
  Halbrate.
- **Der Vergleich „nvdriver gegen Stock“ war für Tensor-Arbeit nicht fair**: Stock war freigeschaltet, nvdriver
  nicht. Ein sauberer Vergleich braucht beide im selben Zustand, also z. B. Stock ohne `gpu_unlock`. Dann ist dort
  dieselbe halbe Rate zu erwarten.
- nvidia_rs' eigene opt-in Freischaltung (`unlock_ada_tensor=1`) hilft hier nicht: Sie schreibt nur, wenn die PLM
  Level-0-Schreiben erlaubt, und die gelesene PLM `ffffff8f` erlaubt es nicht (Bit 4 = 0).

## Nebenbefunde aus nvd37v (Paritätspunkte, unabhängig von der Leistung)

| Control | Stock | nvdriver | Einordnung |
|---|---|---|---|
| `RC_GET_WATCHDOG_INFO` watchdogStatusFlags | 0x6 | 0x0 | Watchdog an/aktiv unter Stock; passt zu Attribut 17 (`KERNEL_EXEC_TIMEOUT` 1/0) |
| `OS_UNIX_MEMACCT_GET_IMPL` | 1 | 0 | Speicher-Accounting-Implementierung |
| `SYSTEM_GET_P2P_CAPS_MATRIX` +0x48 | 0 | 0x67 | ein P2P-Fähigkeitswort |
| `BUS_GET_INFO_V2` +0x28 | 0x00456904 | 0x00466904 | ein Bus-Info-Wert, ein Bit anders |
| `GR_GET_CTX_BUFFER_SIZE` | 42,10 MiB | 38,04 MiB | Formel ohne Ausrichtungszuschlag (s. o.) |
| COPY4–7 `CE_GET_CE_PCE_MASK` | NOT_SUPPORTED | GV100-Masken | behoben in nvdriver/nvdriver#2300 |
| Attribut 113 `READ_ONLY_HOST_REGISTER` | 0 | 1 | noch offen |

`CLIENT_SET_INHERITED_SHARE_POLICY` (Handle im ersten Wort) und `FB_GET_INFO_V2` (freier Speicher) sind
lauf-abhängig.

### Gegenprobe bestätigt (`nvdiag35-stock-ohne-unlock/`)

Stock ohne `gpu_unlock` (Boot mit `module_blacklist=gpu_unlock`, ohne `gpu_unlock.targets`), gegen nvdriver:

| Präzision | Stock ohne Unlock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| TF32 4096 / 8192 | 81,5 / 80,8 | 78,9 / 77,6 | 0,97 / 0,96 |
| FP8 4096 / 8192 | 296,8 / 293,1 | 292,3 / 283,7 | 0,99 / 0,97 |
| FP16 FP16-Red. 4096 / 8192 | 153,9 / 157,6 | 143,9 / 151,4 | 0,94 / 0,96 |
| BF16 4096 / 8192 | 148,0 / 161,7 | 138,2 / 154,8 | 0,93 / 0,96 |
| INT8 4096 / 8192 | 518,9 / 576,2 | 499,6 / 530,5 | 0,96 / 0,92 |
| FP32 4096 / 8192 | 55,2 / 57,7 | 54,0 / 55,5 | 0,98 / 0,96 |

- **Die halbe Rate ist erklärt**: Ohne Unlock läuft auch Stock mit halber Tensor-Rate. Die Lücke von 40–50 %
  verschwindet.
- Übrig bleibt ein **gleichmäßiger Rest von 2–8 % über alle Präzisionen**, auch bei FP32 ohne Tensor-Cores und bei INT8.
  Die Läufe stammen aus verschiedenen Boots mit verschiedener Vorgeschichte (Temperatur, Desktop). Ob der Rest echt ist,
  zeigt erst ein Vergleich unter gleichen Bedingungen (beide ohne Unlock, gleiche Vorgeschichte, mehrere Läufe,
  z. B. nvd36).
- Für künftige Leistungsvergleiche gilt: **beide Treiber im selben Unlock-Zustand** messen, oder `gpu_unlock` beim
  Stock-Boot weglassen.
