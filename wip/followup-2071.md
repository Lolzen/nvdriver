# Follow-up nach #2071 (uvm-r620-faults, cancel-only; in den Antworten Runde 2/3 zugesagt, gehört in die Managed-Stufe)

1. Push-Timeout bei Cancel/Replay: der UVM-Kernelkanal gilt als kaputt, die Pässe der GPU enden, der Puffer bleibt bei
   GSP-RM registriert, bis Teardown/Neuinit; GET ist schon vorgerückt (wie stock). Nötig: bei kaputtem Kanal
   UNREGISTER (bzw. den Puffer für die GPU abschreiben) und einen Batch mit unbekanntem Push-Ausgang abgleichen.
2. Die R620-Pässe warten auf Pushes (bis 4 s) unter RM-API-Node-Lock und `nv_rs_uvm_fault_legacy_mutex`: andere
   RM-API-Aufrufer und die Legacy-Übergabe an stock nvidia-uvm.ko warten mit. Waits aus dem Lock ziehen.
3. Die R620-Cancel-Zeile loggt Fault-VA und Instanzadresse auf info-Level; hinter einen Diagnose-Parameter legen.
4. Legacy-Ringe starten nach `own_page_fault_intr(own=false)` nicht wieder (älter als #2071).
