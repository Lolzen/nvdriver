# Follow-up nach #2020 (modeset-bridge-615, CodeRabbit approved auf bceac5de, Runden 6-8; als Folge-PRs umzusetzen)

Aus dem freigebenden Review (6428576224/6428577054, 2026-12-20, beide Minor, ohne Thread):

1. Live-Reload (`tools/reload_stage1.sh`) wählt Provider (`nvidia_rs.ko`) und Bridge unabhängig, jeweils Repo-Datei
   vor installierter Datei: eine neue 580-Bridge mit einem alten installierten Provider besteht die Vorprüfung, wird
   vor dem Desktop-Stopp installiert und lädt nach erfolgreichem Teardown nicht (fehlende `nv_rs_*`-Exporte); der
   Load-Schritt hat keinen Rollback, ein vorhandener 580-Stage-1-Eintrag nutzt dieselben Pfade. Nötig: das Paar vor
   dem Installieren gegeneinander prüfen (Bridge-Importe gegen Provider-Exporte bzw. Module.symvers).
2. GPU-Removal wartet auf gehaltene Modeset-/DRM-Referenzen, bevor der RMAPI-Knoten inaktiv wird; währenddessen lässt
   der normale Open-Pfad (prüft nur das RMAPI-Live-Bit, nicht die Modeset-Removal-Markierung) neue RMAPI-Opens auf
   die GPU zu. Nötig: Opens ab der Removal-Markierung abweisen (dma-buf-Widerruf läuft schon vorher).

Aus früheren Runden, in den Antworten als Follow-up zugesagt:

3. Runde 6/7: Rollback nach fehlgeschlagenem Teardown lädt die neue (gestagte) Bridge gegen den überlebenden alten
   Provider; Rollback braucht eine zum laufenden Provider passende Bridge (die alte sichern), nicht nur dasselbe
   Stock-Release.
4. ☑ (Runde 8, 4590dd84) Runde 7: `tools/check_modeset_symbol_conformance.py` prüft das Release des stock `nvidia.ko`, nicht das des
   gewählten stock `nvidia-modeset.ko` (des eigentlichen RM-ops-Konsumenten); dessen `modinfo -F version` ebenfalls
   gegen das Bridge-Release prüfen.
5. Runde 7: Der 580-Installer verweigert wegen einer 615-Bridge auch den Stage-2-Eintrag, der die Bridge nicht lädt;
   Stage 2 allein ohne Bridge veröffentlichen können (Stage 1 getrennt prüfen bzw. zurückhalten).

Aus Runde 8 (Review 6431654196 auf 7d035b15, Architektur, ohne Thread):

6. Live-Reload kopiert beim Wiederherstellen eines Basis-580-Paars erst den Core, dann die Bridge, direkt auf die
   Pfade des bestehenden Stage-1-Boot-Eintrags und noch vor dem Desktop-Stopp: bricht die Veröffentlichung zwischen
   den beiden Kopien ab, passt der neue Core nicht mehr zur alten Bridge (neue Bridge-Importe). Nötig: beide Dateien
   gestaget daneben schreiben und gemeinsam umbenennen (bzw. Paar vorher prüfen, siehe Punkt 1, das die Runde erneut
   als Major nennt).

Runde 8 in #2020 umgesetzt: Native DRM-Removal (`pr/drm-removal` a5e00890/c52b96e9 als 2cada15f/f7760e16) und Punkt 4
(Checker prüft das Release des stock `nvidia-modeset.ko`, 4590dd84).

Aus Runde 9 (Review 6431797048 auf 4590dd84, Architektur, ohne Thread):

7. ☑ (Runde 11, c5fefa36: Poll liest nach der Removal die disownte Host-Kopie unter `gem_lock`, erreichte Fence ohne
   Fehler; noch nicht disownt oder Videospeicher → weiter `-ENODEV`) PRIME-Fence, die nach der Removal gepollt wird, signalisiert `-ENODEV`, auch wenn ihre Semaphore schon erreicht war:
   `nv_rs_prime_fence_read_sem` liest nur über `nv_rs_kms_enter` + `ctx_gem->kms_mem`. Möglich: die disownte
   Host-Kopie des Kontexts weiterlesen (Seiten bleiben bis zur letzten GEM-Freigabe). Stock 615: `nv_drm_remove`
   (`nvidia-drm-drv.c:2276-2285`) fasst Fence-Kontexte nicht an; erst `__nv_drm_prime_fence_context_destroy`
   (`nvidia-drm-fence.c:212-240`, beim Freigeben des Kontext-GEM) signalisiert alle offenen Fences über
   `nv_drm_gem_prime_force_fence_signal` (:157-170) **ohne** Fehlercode.

Runde 9 in #2020 umgesetzt (6e1cac65): SEMSURF-Waiter werden in `nv_rs_drm_detach_kms` nach dem SRCU-Grace-Period vor
`close_device` zurückgegeben; disownter Eintrag mit unbestätigtem DMA-Unmap hat zwei Besitzer (RM-Liste, GEM), der
letzte gibt frei (`nv_rs_kms_disowned_lock`); Async-Flip ohne KMS-Gerät → `-ENODEV` vor dem Blick auf das Backing;
vier VM-Fixtures (dp_dsc ×2, wayland_syncobj, 0x40_nvos02_flags) repariert (zwei davon waren schon seit a5e00890 kaputt;
`tests/vm` läuft nicht in CI).

Bewusst nicht geändert (Antwort Runde 6/7): 580-Major-Target verlangt das exakte Patch-Release (stock
`nvidia-modeset.ko` akzeptiert nur sein eigenes Release); der Checker setzt stabile Build-Eingaben während des Laufs
voraus (Installer und Reload snapshotten die Bridge).

Aus Runde 11 (Review 6431913180 auf 6e1cac65, Architektur, ohne Thread; beide Minor):

8. ☑ (Runde 12, 8b11b184: KMS-Referenz geht vor der Override-Kopie) EDID-Override-Kopie hält eine KMS-Referenz über eine User-Kopie (`copy_from_user` innerhalb des KMS-Abschnitts);
   die Removal wartet dann auf einen Page-Fault des Aufrufers. Nötig: in einen Kernel-Puffer kopieren, bevor der
   Abschnitt betreten wird.
9. Unterbrochenes Upgrade des 580-Installers bei gleicher Form (Bridge und Core bleiben ungleich, wenn der Lauf
   zwischen den Kopien abbricht); gehört zu Punkt 1/6 (gestagtes Paar, gemeinsam umbenennen).

Runde 11 in #2020 umgesetzt (c5fefa36): Unload mit zurückgehaltener Session übergibt die Sysmem-Backings der
`retained_mem_list` an das Core-Modul (`nv_rs_modeset_sysmem_park`, eingebetteter Datensatz, Freigabe nur bei
bestätigtem Free / Stopp-Verdikt / anderweitig bestätigtem Free, beim Exit von `nvidia_rs` ohne Pin); Removal wartet
auf laufende SEMSURF-Waiter-Cancels des Geräts (`semsurf_cancels`), auch auf die eines letzten Close; Punkt 7; Fixture
`test_modeset_unload_retained_backing.py` (fehlgeschlagener Free → Unload → erfolgreicher Teardown), dp_dsc-Extrakt
ohne `kms_dev_removing_locked`, fehlendes `<stddef.h>` im Boot-Route-Harness. Auf master schon vorher kaputt (nicht
Teil von #2020, nur notiert): `test_drm_imported_framebuffer.test_registration_and_plane_eligibility` (Mock-
`drm_plane_state` ohne `src_*`) und `test_modeset_c67d_bounds.test_recorded_method_payloads` (`nvdisp_core_is_c9_plus`).

Aus Runde 12 (Review 6432991259 auf 15267ad5, Architektur, ohne Thread; Minor):

10. Native DRM behält die Seiten eines bestehenden Sysmem-PRIME-Exports, nimmt einem Konsumenten aber den Zugriff:
    nach dem Unplug bekommt ein Importer, der einen frischen Kernel-vmap oder eine neue Scatterlist braucht, `-ENODEV`
    vom Exporter-Callback; ein bestehendes NVKMS-Sysmem-mmap bekommt nach dem Detach-Zap `SIGBUS`. Die Callbacks der
    Basis konnten die gehaltenen Host-Seiten ohne lebenden KMS-Zeiger bedienen. Nötig: disownte Sysmem-Objekte in
    `map_dma_buf`/`vmap`/Fault über die Host-Seiten bedienen (kein BAR1 nötig).
11. Stage-1-Downgrade per Live-Reload ersetzt den gemeinsamen Core durch das Basis-Artefakt, lässt aber die installierten
    nativen Head-Module (Stage 2) stehen: der native Head-Modeset braucht dann einen Core-Export, den die Basis nicht
    hat (z. B. `nv_rs_modeset_sysmem_park` aus Runde 11). Stage 2 braucht einen passenden Core oder muss zurückgehalten
    werden, bis ihr Satz wiederhergestellt ist (gehört zu 1/5/6).
12. Live-Rollback eines laufenden Basis-Stage-2-Desktops nach vollständigem Head-Install: Preflight prüft nur, dass die
    beiden nativen Dateien existieren. Entlädt sich DRM, Modeset aber nicht, lädt der Rollback das installierte Head-DRM
    gegen den residenten Basis-Modeset (KMS-Handshake verweigert); überlebt der Basis-Core, fehlt dem Head-Modeset ein
    Core-Export. Rollback braucht die native Generation, die zu den residenten Modulen passt.

Runde 12 in #2020 umgesetzt (8b11b184): PRIME-Poll hält die Fence im Disown-Hand-off pending (Sysmem noch auf der
GEM-Liste und nicht disownt → erneut pollen; vom Walk freigegeben oder Videospeicher → `-ENODEV`), Punkt 8.
Out-of-Scope-Hinweis zu `ga10x_hwmon_session,-u` im Makefile ist ein Fehlalarm: der Eintrag steht unverändert auf
master (#1570), der PR fügt nur sechs Exporte davor ein (eine einzige Zeile, daher im Diff sichtbar).

Aus dem freigebenden Review (6433072366/6433072934 auf 8b11b184, 2026-12-20; Merge Risk Moderate):

- **Major, inline ohne Thread (offen, Entscheidung Nutzer):** NOTIFY_VBLANK (`copy_to_user` der Null-Antwort, ~10721)
  und FLIP (`copy_from_user` von `p_flip_head`, ~11535) kopieren noch unter der temporären KMS-Referenz; ein Page-Fault
  hält dann die Removal (Wait in `rmapi_node.c` ~13003). Fix klein: Kopie vor `nv_rs_modeset_get_device_info`, danach
  Gerät nehmen und prüfen; Waiter erst nach erfolgreicher Kopie veröffentlichen.
- Architektur (ohne Thread), Ergänzungen zu 6/11/12:
  13. Unterbrochener 580-Install mit gleichem Hook kopiert natives Modeset und DRM einzeln auf die Pfade des
      veröffentlichten Stage-2-Eintrags, ohne ihn zurückzuziehen: v2/v3-Paar scheitert am KMS-Handshake.
  14. Live-Reload nach kohärentem Stage-1-Downgrade: lädt der Basis-Core, scheitert aber ein späterer Schritt, lässt die
      Recovery den Basis-Core resident und versucht die unveränderten Head-Native-Module dagegen (Head-Modeset linkt
      nicht); Recovery braucht den vorherigen kompatiblen Core.
