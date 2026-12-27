#!/bin/sh
# Erzeugt uebersicht.svg und die PDFs. Braucht python3, pandoc, Node mit Playwright und einmal `npm install mermaid@11`.
set -eu
cd "$(dirname "$0")"
python3 uebersicht.py
for name in nvdriver-plan-stage2 staging; do
    pandoc "$name.md" -s --metadata lang=de -c style.css --embed-resources -o raw.html
    # <pre class="mermaid"><code>…</code></pre> -> <pre class="mermaid">…</pre>
    perl -0pe 's{<pre class="mermaid"><code>(.*?)</code></pre>}{<pre class="mermaid">$1</pre>}gs' raw.html > "$name.html"
    node render.js "$name"
    rm -f raw.html "$name.html"
done
