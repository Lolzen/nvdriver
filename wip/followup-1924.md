# Follow-up nach #1924 (rmapi-free-no-alloc, CodeRabbit approved auf fc53c4d6, Review 6431775654/6431775057)

Aus dem freigebenden Review (Architektur, ohne Thread):

1. Native Teardown gibt die Host-Mappings eines gespiegelten Kanals auch frei, wenn GSP-RM dessen Vorab-Free
   abgelehnt oder nicht bestätigt hat (RPC-Fehler, auch: GPU nach früherem RPC-Fehler in `failed`, Pass übersprungen).
   Bot: native Freigabe an die Bestätigung koppeln oder die betroffenen Mappings zur Wiederherstellung behalten.
   Stand heute bewusst wie stock: `serverFreeResourceRpcUnderLock`/`clientFreeResource` prüfen den RPC-Status nur per
   Assert und machen weiter (Doku an `free_channel_groups_first`, gsp_route.rs). Vor einer Änderung gegen 615
   `clientFreeResource`/`serverFreeResourceTree` klären, ob stock bei einem RPC-Fehler die CPU-Seite (Mappings) hält;
   nur dann nachziehen.
