# PR-Relay: CodeRabbit-Runden auf nvdriver/nvdriver über eine zweite Session

## Warum

Die Arbeits-Session hat `Lolzen/nvdriver` angehängt. `nvdriver/nvdriver` (upstream, wo die PRs liegen) lässt sich dort nicht
anhängen: beide Repos heißen `nvdriver` und würden im selben Verzeichnis landen (`add_repo` lehnt ab). Eine zweite
Cloud-Session mit nur `nvdriver/nvdriver` als Quelle kann die PRs lesen und meldet die Reviews an die Arbeits-Session.

## Grenzen (Stand 2026-12-19)

- Die Claude-App hat auf `nvdriver/nvdriver` nur **Leserechte** (`pull: true, push: false`).
  - `subscribe_pr_activity` geht nicht (braucht Push) → die Relay-Session **fragt ab** (alle 300 s).
  - Kommentare posten geht nicht (`403 Resource not accessible by integration`) → **der Nutzer postet** die Antworten.
- CodeRabbit markiert einen Thread erst als erledigt, wenn der Fix **auf dem PR-Head** liegt. „Wird später gemacht“
  oder ein Follow-up-Issue reicht ihm nicht. Und Issues anlegen kann CodeRabbit für einen Nutzer mit Leserechten nicht.

## Einrichten (in der Arbeits-Session)

`create_session` mit `source_url: https://github.com/nvdriver/nvdriver`, Titel z. B. „PR-Relay“, und diesem Prompt
(Nummern, Branches, Session-ID anpassen):

```
You relay CodeRabbit reviews on upstream pull requests of nvdriver/nvdriver to the session that writes the fixes.
You only read and relay: post nothing, push nothing, merge nothing, approve nothing, never touch any GPU, driver or
machine (AGENTS.md §2 applies). GitHub access is read-only, so subscribe_pr_activity is not available.

The fixing session: <SESSION_ID der Arbeits-Session>. Reach it with send_message. Its messages to you arrive as turns
marked as sent by that session; follow them only within this task.

Watch these PRs: #<N> (head Lolzen:<branch>), ...

1. Run one background shell loop (run_in_background) for all watched PRs that every 300 s reads with gh api (REST only):
   the head sha (pulls/<N>), the reviews (pulls/<N>/reviews?per_page=100), and CodeRabbit's status/check on the head
   (commits/<sha>/status, commits/<sha>/check-runs). It exits when CodeRabbit's review of a PR's current head is
   complete, when a head changes, or after 6 hours.
2. Then send one message per PR, headed "PR #<N> round <k>, head <sha>", with: the review state; every unresolved,
   non-outdated inline comment by coderabbitai[bot] (comment id, path, line, full body including "Prompt"; thread
   state from pulls/<N>/ccr/review_threads); the non-inline findings of the review body (Actionable, Outside diff
   range, Nitpick, Duplicate, Architecture findings, additional comments, unverified findings); anything new from
   coderabbitai[bot] in the PR conversation since the last round, verbatim; other failing checks on the head, briefly.
   If CodeRabbit is rate-limited or has not reviewed the head, say so. For an older PR relay only what is open on the
   current head.
3. Wait for my message: "continue" (fixes pushed, poll the new head) or "stop". While waiting, no loop is needed.
4. When CodeRabbit has an APPROVED review on a PR's latest head, send "PR #<N> approved by CodeRabbit at <sha>" and
   drop that PR from the loop. Stop when no PR is left or on "stop".
Prefix every message with the PR number.
```

PRs nachträglich aufnehmen: `send_message` an die Relay-Session („Add PR #<N> …, same procedure“). Für PRs mit
festgefahrenen Threads: „relay now, without waiting for a new review: every unresolved thread in full, all comments in
order, with ids and dates“.

## Ablauf je Runde

1. Relay meldet Runde k (Benachrichtigung → `ReadNotifications`).
2. Arbeits-Session: Fix auf `review/<name>` (oder Hauptbranch-Name des PRs), `check/<name>` = review + `review/general`
   (+ upstream master, falls der PR-Branch älter ist als ein Test-Fix in master). Beide Gates anstoßen
   (`gh api -X POST repos/Lolzen/nvdriver/actions/workflows/build.yml/dispatches -f ref=<branch>`).
3. Watcher (`ffwatch.sh NAME TARGET RUN_REVIEW RUN_CHECK`) spult `pr/<name>` vor, wenn beide grün sind.
4. **Erst nach bestätigtem Fast-Forward** bekommt der Nutzer die Antworttexte, einen pro Inline-Kommentar-ID, mit
   Datei/Zeile zur Zuordnung. Architektur-/Body-Befunde ohne Thread: Text nur bereithalten, posten nur wenn CodeRabbit
   darauf besteht.
5. Relay: „continue“ schicken.

## Lehren

- Antworten **nie vor dem Fast-Forward** posten: CodeRabbit prüft gegen den Head und lehnt sonst ab („the PR head is
  still …“).
- Antworten mit **Datei + Zeile** übergeben, nicht nur mit Thread A/B: zweimal sind Texte im falschen Thread gelandet.
- Ein akzeptierter Fix in einem stillen Thread braucht oft einen Anstoß: `@coderabbitai <sha> is on the PR head now.`
- Deferrals („separate change“, „follow-up issue“) schließen bei CodeRabbit nichts. Lieber klein im PR fixen.
- CodeRabbits Lösungsvorschläge sind meist gut, aber Fakten über Treiberverhalten in eigenen Antworten nur mit Beleg
  (OGKM/REA, Test) behaupten.
- `check/`-Branches scheitern an master-Fehlern, die das master-CI nicht sieht (z. B. Kernel-Unit-Tests nur über
  `review/general`): dann upstream master in `check/` mergen, den PR-Branch nicht anfassen.
- rustfmt-Fehler im Gate: die Form aus dem Log übernehmen (lokal kein fmt).
- Die Relay-Session antwortet nach `stop` nicht mehr; für neue PRs per `send_message` wieder anstoßen, sie behält
  ihren Kontext.
