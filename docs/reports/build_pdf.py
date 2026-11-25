"""Build the PDF of a report: markdown -> html -> pdf with headless Edge/Chrome.
Usage: python docs/reports/build_pdf.py docs/reports/student2-database-storage.md
Needs: pip install markdown pillow, and Microsoft Edge or Google Chrome.
"""

import re
import subprocess
import sys
from pathlib import Path

import markdown
from PIL import Image

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/usr/bin/chromium",
    "/usr/bin/google-chrome",
]

CSS = """
@page { size: A4; margin: 18mm 18mm 18mm 18mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.4; color: #111; }
h1 { font-size: 17pt; margin: 0 0 4px 0; }
h1 + p { margin-top: 0; color: #333; border-bottom: 1px solid #999; padding-bottom: 8px; }
h2 { font-size: 12.5pt; margin: 16px 0 6px 0; }
p, li { margin: 4px 0; }
table { border-collapse: collapse; width: 100%; margin: 6px 0; font-size: 9.5pt; }
th, td { border: 1px solid #bbb; padding: 3px 6px; text-align: left; vertical-align: top; }
th { background: #eee; }
code { font-family: Consolas, monospace; font-size: 9pt; }
pre { background: #f4f4f4; padding: 6px 8px; font-size: 8.5pt; line-height: 1.25; }
figure { margin: 8px 0 10px 0; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; border: 1px solid #ccc; }
figcaption { font-size: 9pt; color: #444; margin-top: 2px; }
"""

# same scale for every screenshot (mm per pixel) so the terminal text has the
# same size everywhere; 174 mm is the width of the page between the margins
MM_PER_PX = 0.15
MAX_MM = 174


def figure(match: re.Match, md_dir: Path, counter=[0]) -> str:
    alt, src = match.group(1), match.group(2)
    counter[0] += 1
    with Image.open(md_dir / src) as img:
        width = min(MAX_MM, img.width * MM_PER_PX)
    return (f'<figure><img src="{src}" style="width:{width:.0f}mm" alt="{alt}">'
            f"<figcaption>Figure {counter[0]}: {alt}</figcaption></figure>")


def main(md_path: Path) -> None:
    text = md_path.read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    # title block: keep the lines under the title on separate lines
    body = re.sub(r"(</h1>\s*<p>)(.*?)(</p>)",
                  lambda m: m.group(1) + m.group(2).replace("\n", "<br>") + m.group(3),
                  body, count=1, flags=re.S)
    body = re.sub(r'<p><img alt="([^"]*)" src="([^"]+)" /></p>',
                  lambda m: figure(m, md_path.parent), body)
    html_path = md_path.with_suffix(".html")
    html_path.write_text(f"<!doctype html><html><head><meta charset='utf-8'>"
                         f"<title>{md_path.stem}</title><style>{CSS}</style></head>"
                         f"<body>{body}</body></html>", encoding="utf-8")

    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if browser is None:
        sys.exit("no Edge/Chrome found, open the .html and print it to PDF by hand")
    pdf_path = md_path.with_suffix(".pdf")
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()],
                   check=True, capture_output=True)
    html_path.unlink()
    print("written", pdf_path)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
