# Folgeliste #2138 (rmapi-internal-children-v5)

CodeRabbit approved 6435398667 (2026-12-21 05:46Z) auf `845add7e`, Runde 1. Befund aus der COMMENTED-Review 6435397823
ohne Thread (hat die Freigabe nicht blockiert):

1. ☐ Einzel-Free eines aufgezeichneten Legacy-Shares nach gescheitertem Kanal: Der Share-Destruktor löscht das
   Subcontext-Bit, aber nicht `hLegacykCtxShareSync/Async` der Gruppe und verlässt den Legacy-Modus nicht; ein
   späterer Kanal-Retry nimmt den Legacy-Zweig mit dem veralteten Handle (`kernel_channel.c:693-711`) und kann einen
   Kanal mit fehlendem Share veröffentlichen (bei Handle-Wiederverwendung: falsche Abhängigkeit).
   Stock [OGKM 615]: `kchangrpapiSetLegacyMode` (`kernel_channel_group_api.c:960-1007`) legt die Shares mit
   `AllocWithSecInfo(hClient, hTsg, &hkCtxShare = 0, ..., defaultSecInfo)` als gewöhnliche RM-Objekte des Clients an.
   Zu klären (REA): darf ein User-Client ein mit Kernel-SecInfo angelegtes Objekt einzeln freigeben
   (`serverFreeResourceTree`/Privileg-Prüfung), und was macht Stock dann beim Retry? Erst danach entscheiden, ob
   nvidia_rs den Einzel-Free ablehnen oder den Retry anpassen muss.
