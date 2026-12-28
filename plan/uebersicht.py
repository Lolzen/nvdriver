"""Zeichnet uebersicht.svg: je Phase und Punkt ein Balken „erledigt“. Alle Werte sind geschätzt.

100 % heißt: gemergt bzw. auf der Karte belegt. Fertiger Code ohne Merge zählt weniger.
Der Wert einer Phase ist das gewichtete Mittel ihrer Punkte, auf 5 % gerundet.
"""
from pathlib import Path
from xml.sax.saxutils import escape

STAND = "28.12.2026"
# Phase, [(Punkt, Prozent, Gewicht, was noch fehlt)]
PHASEN = [
    ("Phase 2a · Stage-1-PRs", [
        ("Gemergte Serien (Warteschlange, Serie A, RC, Installer)", 100, 6, ""),
        ("Offen im Review: #2975, #3150, #3709, #3741", 90, 2, "Freigabe der Reviewer, Merge"),
        ("Follow-ups", 60, 2, "Code fertig; PRs öffnen, Review, Merge"),
    ]),
    ("Phase 2b · Lücken in Stage 1", [
        ("HMM H1–H4, H4f-1, H4f-2", 100, 4, ""),
        ("HMM H4f-3: Policy-Ioctls", 75, 2, "Code fertig; PR öffnen, Review, Merge"),
        ("HMM-Tempo: Migration in Blöcken", 65, 1, "Code fertig; Kartenlauf, PR"),
        ("Suspend/S3", 80, 2, "auf der Karte bestanden; #3712, HMM-Teil als PR"),
        ("Compute-Reste 615-2", 90, 1, "Heap-Abstand prüfen; FB_STATS_GET"),
    ]),
    ("Phase 2c · Evidenz Stage 1", [
        ("M4: Compute-Trial auf der 4090", 85, 3, "bestanden auf staging; reiner master-Build"),
        ("nvsuite Stage 1", 85, 3, "25/25 auf staging; reiner master-Build"),
        ("Spiele-Benchmarks", 0, 1, "Lauf E9"),
        ("PARITY Stage 1", 25, 2, "Field Report da; PARITY-Doku"),
    ]),
    ("Phase 3 · Stage 2 für 615", [
        ("nvkms 615/621: #3536; PRIME gemergt", 95, 3, "Freigabe der Reviewer, Merge"),
        ("Desktop-Skripte für Profile", 70, 1, "Code fertig; PR nach #3536"),
        ("Evidenz Stage 2", 15, 3, "nvt29 bestanden; Desktop-Lauf E10, nvsuite"),
        ("PARITY Stage 2, Daily Driver", 0, 2, "nach E10"),
    ]),
    ("Phase 4 · Wechsel auf 621.73.03", [
        ("Treiberprofil im Baum", 100, 1, ""),
        ("Trial, nvsuite, PARITY", 0, 4, "nach Phase 3"),
    ]),
]

BREITE, NAME_X, BAR_X, BAR_W = 1080, 22, 420, 300
PCT_X, NOTIZ_X = BAR_X + BAR_W + 52, BAR_X + BAR_W + 70
VOLL, SPUR, TINTE, TINTE2 = "#4d7c00", "#dfeccb", "#191919", "#57606a"
FONT = "DejaVu Sans, Verdana, Arial, sans-serif"


def phase_wert(punkte):
    gewicht = sum(p[2] for p in punkte)
    return round(sum(p[1] * p[2] for p in punkte) / gewicht / 5) * 5


def balken(y, hoehe, wert):
    r = min(4, hoehe / 2)
    teile = [f'<rect x="{BAR_X}" y="{y}" width="{BAR_W}" height="{hoehe}" rx="{r}" fill="{SPUR}"/>']
    if wert:
        teile.append(f'<rect x="{BAR_X}" y="{y}" width="{BAR_W * wert / 100:g}" height="{hoehe}" rx="{r}" fill="{VOLL}"/>')
    return teile


def text(x, y, inhalt, groesse, farbe=TINTE, fett=False, rechts=False):
    extra = (' font-weight="bold"' if fett else "") + (' text-anchor="end"' if rechts else "")
    return f'<text x="{x}" y="{y}" font-size="{groesse}" fill="{farbe}"{extra}>{escape(inhalt)}</text>'


def zeichne():
    teile, y = [], 14
    teile += [text(BAR_X, y + 4, "erledigt (geschätzt)", 12, TINTE2), text(NOTIZ_X, y + 4, "was noch fehlt", 12, TINTE2)]
    y += 14
    for name, punkte in PHASEN:
        wert = phase_wert(punkte)
        teile.append(f'<line x1="0" x2="{BREITE}" y1="{y}" y2="{y}" stroke="#d0d7de"/>')
        teile += [text(4, y + 23, name, 15, fett=True), *balken(y + 10, 16, wert)]
        teile.append(text(PCT_X, y + 23, f"{wert} %", 15, fett=True, rechts=True))
        y += 34
        for punkt, prozent, _, fehlt in punkte:
            teile += [text(NAME_X, y + 13, punkt, 12.5), *balken(y + 5, 8, prozent)]
            teile.append(text(PCT_X, y + 13, f"{prozent} %", 12.5, rechts=True))
            teile.append(text(NOTIZ_X, y + 13, fehlt or "✓ fertig", 12, TINTE2))
            y += 21
        y += 9
    kopf = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {BREITE} {y}" width="{BREITE}" height="{y}" '
            f'font-family="{FONT}" role="img"><title>Geschätzter Fortschritt je Phase, Stand {STAND}</title>'
            f'<rect width="{BREITE}" height="{y}" fill="#ffffff"/>')
    return "\n".join([kopf, *teile, "</svg>"]) + "\n"


if __name__ == "__main__":
    Path(__file__).with_name("uebersicht.svg").write_text(zeichne(), encoding="utf-8")
    for name, punkte in PHASEN:
        print(f"{phase_wert(punkte):3d} %  {name}")
