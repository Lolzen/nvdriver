# Follow-up nach #2071 (uvm-r620-faults, cancel-only; in den Antworten Runde 2–4 zugesagt, gehört in die Managed-Stufe)

1. Push-Timeout bei Cancel/Replay: der UVM-Kernelkanal gilt als kaputt, die Pässe der GPU enden, der Puffer bleibt bei
   GSP-RM registriert, bis Teardown/Neuinit; GET ist schon vorgerückt (wie stock). Nötig: bei kaputtem Kanal
   UNREGISTER (bzw. den Puffer für die GPU abschreiben) und einen Batch mit unbekanntem Push-Ausgang abgleichen.
2. Die R620-Pässe warten auf Pushes (bis 4 s) unter RM-API-Node-Lock und `nv_rs_uvm_fault_legacy_mutex`: andere
   RM-API-Aufrufer und die Legacy-Übergabe an stock nvidia-uvm.ko warten mit. Waits aus dem Lock ziehen.
3. Die R620-Cancel-Zeile loggt Fault-VA und Instanzadresse auf info-Level; hinter einen Diagnose-Parameter legen.
4. Legacy-Ringe starten nach `own_page_fault_intr(own=false)` nicht wieder (älter als #2071).
5. REGISTER ohne Antwort (Transport, kein Status-Header, NV_ERR_TIMEOUT; seit Runde 4 alle `NoAnswer`): die Seiten
   bleiben, aber ein von GSP-RM übernommener Ring hat keinen Linux-Verbraucher bis Teardown. Nötig: Abgleich nach
   ausbleibender Antwort (UNREGISTER versuchen oder den Ring nachträglich übernehmen), zusammen mit Punkt 1.

Aus der Approval-Runde (COMMENTED-Review 6431820909 auf db27fe9d, Architektur, ohne Thread; Approval 6431821477):

6. Das neue Pflichtfeld `uvm_faults` im Profil bricht die Offline-Regeneration für einen gecachten, früher
   vollständigen Release-Stand ohne dieses Feld: die Validierung prüft nur Begleitdateien und Vektoren und lässt die
   alten Facts durch, der Renderer greift dann auf den fehlenden Abschnitt zu und bricht ab, bevor er irgendein Profil
   schreibt. Die drei mitgelieferten Facts sind aktualisiert; ein älterer Cache braucht pro Release eine Neuextraktion
   aus dem Quellbaum. Nötig: fehlende Abschnitte in der Validierung melden (welches Release, welches Feld) oder im
   Renderer für Releases ohne den Abschnitt den Basis-Wert nehmen.
