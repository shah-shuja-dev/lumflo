import re, pathlib
here = pathlib.Path(__file__).parent
icons = here / "icons"
html = (here / "template.html").read_text()

def sub(m):
    svg = (icons / f"{m.group(1)}.svg").read_text()
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    svg = re.sub(r'(<svg[^>]*>)', lambda k: re.sub(r'\s(width|height)="[^"]*"', "", k.group(1)), svg, count=1)
    svg = re.sub(r'stroke-width="[^"]*"', "", svg)
    svg = re.sub(r'class="[^"]*"', "", svg)
    return svg.replace("<svg", '<svg class="ic"', 1).strip()

(here / "index.html").write_text(re.sub(r"\{\{icon:([a-z0-9-]+)\}\}", sub, html))
print("built")
