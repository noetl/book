#!/usr/bin/env python3
"""Add <link rel="canonical"> to every rendered page of the book.

The book is served from several hostnames (book.noetl.ai / .io / .dev) out of one
Cloudflare Pages project. Search engines should index one of them, so every page
points at the canonical host. Usage: add-canonical.py <html-dir> <canonical-base>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
base = sys.argv[2].rstrip("/")
count = 0
for page in sorted(root.rglob("*.html")):
    rel = page.relative_to(root).as_posix()
    if rel == "404.html":
        continue
    text = page.read_text(encoding="utf-8")
    if 'rel="canonical"' in text or "</head>" not in text:
        continue
    url = base + "/" + ("" if rel == "index.html" else rel)
    tag = f'<link rel="canonical" href="{url}">\n'
    page.write_text(text.replace("</head>", tag + "</head>", 1), encoding="utf-8")
    count += 1
print(f"canonical link added to {count} pages -> {base}")
