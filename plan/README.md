# Plan (general/plan)

- `nvdriver-plan-stage2.md`: der Plan von master bis Stage 2 (Mermaid-Diagramme, GitHub rendert sie direkt).
- `nvdriver-plan-stage2.pdf`: dasselbe als PDF (A4 quer).

PDF neu erzeugen (aus diesem Verzeichnis, mit pandoc, Node und Playwright; `npm install mermaid@11` vorher):

    pandoc nvdriver-plan-stage2.md -s --metadata lang=de -c style.css --embed-resources -o raw.html
    # <pre class="mermaid"><code>…</code></pre> -> <pre class="mermaid">…</pre>, dann:
    node render.js
