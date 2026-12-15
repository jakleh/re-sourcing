"""Render ONE_PAGER.md to a printable one_pager.html and a one-page one_pager.pdf.

  python3 build_one_pager.py            # writes one_pager.html and one_pager.pdf next to this file
  python3 build_one_pager.py --no-pdf   # HTML only

Needs the `markdown` package (pip install markdown) and, for the PDF, Chrome or Chromium (set CHROME=/path if it is
not found). The markdown file is the source of truth: edit it, rebuild, then run verify_one_pager.py.
"""
import html
import os
import re
import shutil
import subprocess
import sys

import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ONE_PAGER.md")
OUT_HTML = os.path.join(HERE, "one_pager.html")
OUT_PDF = os.path.join(HERE, "one_pager.pdf")

SEARCH = ("A printable one-page brief for a Manhattan investment-sales brokerage. It reports a pre-registered test of "
          "whether public building filings flag sales early, describes a CRM hand-off file of past sales and flagged "
          "buildings, and lists a retail anchor screen, with numbered sources. A memo or fact sheet set in a results table "
          "and short sections.")

CSS = """
:root { --ink:#1b1f24; --muted:#59636e; --rule:#d0d7de; --accent:#1f4e79; --wash:#f3f6f9; --paper:#ffffff; }
@media screen and (prefers-color-scheme: dark) {
  :root:not([data-theme=light]) { --ink:#e6e9ed; --muted:#9aa4ae; --rule:#3a424b; --accent:#8cb8e6; --wash:#1d242c; --paper:#14191f; }
}
@media screen {
  :root[data-theme=dark] { --ink:#e6e9ed; --muted:#9aa4ae; --rule:#3a424b; --accent:#8cb8e6; --wash:#1d242c; --paper:#14191f; }
}
@page { size: Letter; margin: 0.4in 0.5in 0.36in 0.5in; }
* { box-sizing: border-box; }
html { background: var(--paper); }
body { margin: 0 auto; max-width: 7.5in; padding: 0.35in 0 0.5in; color: var(--ink); background: var(--paper);
  font: 8.9pt/1.34 Inter, "Helvetica Neue", Helvetica, Arial, sans-serif; }
@media print { body { padding: 0; max-width: none; } }
@media screen and (max-width: 8in) { body { padding: 20px 16px 32px; } }
@media screen and (max-width: 600px) { body { font-size: 10.5pt; } table { display: block; overflow-x: auto; } }
h1 { font-size: 14.2pt; line-height: 1.2; margin: 0 0 3pt; color: var(--accent); letter-spacing: -0.1pt; }
h1 + p { color: var(--muted); font-size: 7.9pt; margin: 0 0 6pt; padding-bottom: 5pt; border-bottom: 1.2pt solid var(--accent); }
h2 { font-size: 9.6pt; margin: 8pt 0 2.5pt; color: var(--accent); text-transform: uppercase; letter-spacing: 0.35pt; }
p { margin: 0 0 4pt; }
p.bottom-line { background: var(--wash); border-left: 3pt solid var(--accent); padding: 5pt 7pt; margin: 0 0 4pt; }
ul, ol { margin: 0 0 4pt; padding-left: 14pt; }
li { margin: 0 0 1.6pt; }
table { width: 100%; border-collapse: collapse; margin: 4pt 0 4pt; font-size: 8pt; line-height: 1.25; }
th { text-align: left; font-weight: 600; color: var(--muted); border-bottom: 1pt solid var(--ink); padding: 2pt 4pt; }
td { border-bottom: 0.5pt solid var(--rule); padding: 2.2pt 4pt; vertical-align: top; }
th:nth-child(2), th:nth-child(3), td:nth-child(2), td:nth-child(3) { white-space: nowrap; }
tr.exploratory td { color: var(--muted); }
td:first-child { width: 54%; }
code { font: 0.94em "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace; }
sup.ref { font-size: 0.72em; line-height: 0; color: var(--accent); margin-left: 0.5pt; }
hr { border: 0; border-top: 0.6pt solid var(--rule); margin: 7pt 0 4pt; }
.sources { font-size: 6.9pt; line-height: 1.3; color: var(--muted); margin: 0; }
.sources b { color: var(--ink); font-weight: 600; }
a { color: inherit; text-decoration: underline; text-decoration-color: var(--rule); text-underline-offset: 1.5pt; }
"""


def render_html(md_text):
    body = markdown.markdown(md_text, extensions=["tables", "sane_lists"], output_format="html5")
    main, _, sources = body.partition("<hr>")
    main = re.sub(r"\s\[(\d{1,2})\]", r'&#160;<sup class="ref">[\1]</sup>', main)   # keep each reference on its line
    main = main.replace("<p><strong>Bottom line.</strong>", '<p class="bottom-line"><strong>Bottom line.</strong>', 1)
    main = re.sub(r"<tr>\s*<td>Exploratory:", '<tr class="exploratory">\n<td>Exploratory:', main)
    sources = re.sub(r"\[(\d{1,2})\]", r"<b>[\1]</b>", sources).replace("<p>", '<p class="sources">', 1)
    title = re.search(r"<h1>(.*?)</h1>", main, re.S).group(1)
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<meta name=\"color-scheme\" content=\"light dark\">\n"
            "<title>%s</title>\n<meta name=\"claude:search\" content=\"%s\">\n<style>%s</style>\n</head>\n<body>\n%s<hr>\n%s"
            "</body>\n</html>\n" % (html.escape(html.unescape(re.sub("<[^>]+>", "", title))), SEARCH, CSS, main, sources))


def find_chrome():
    cands = [os.environ.get("CHROME", ""), "google-chrome", "chromium", "chromium-browser", "/opt/pw-browsers/chromium",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    for c in cands:
        if c and (shutil.which(c) or (os.path.isfile(c) and os.access(c, os.X_OK))):
            return shutil.which(c) or c
    return None


def print_pdf(html_path, pdf_path):
    chrome = find_chrome()
    if not chrome:
        sys.exit("Chrome/Chromium not found: set CHROME=/path/to/chrome, or open one_pager.html and print to PDF.")
    cmd = [chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", "--hide-scrollbars",
           "--no-first-run", "--disable-component-update", "--disable-background-networking",
           "--run-all-compositor-stages-before-draw", "--virtual-time-budget=3000",
           "--print-to-pdf=" + pdf_path, "file://" + html_path]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


if __name__ == "__main__":
    with open(SRC, encoding="utf-8") as f:
        page = render_html(f.read())
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    print("wrote", os.path.relpath(OUT_HTML, HERE))
    if "--no-pdf" not in sys.argv:
        print_pdf(OUT_HTML, OUT_PDF)
        print("wrote", os.path.relpath(OUT_PDF, HERE))
