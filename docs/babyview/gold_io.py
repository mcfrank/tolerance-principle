"""Read the paper's annotation sheets (xlsx exports of the Drive sheets) without openpyxl."""

import re
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path):
    """Return {sheet name: DataFrame of strings}, first row as header."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in wb.find("m:sheets", NS):
        target = rels[s.get("{%s}id" % NS["r"])].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        rows = []
        for row in ET.fromstring(z.read(target)).iter("{%s}row" % NS["m"]):
            vals = {}
            for c in row.findall("m:c", NS):
                v, t = c.find("m:v", NS), c.get("t")
                if t == "s" and v is not None:
                    x = shared[int(v.text)]
                elif t == "inlineStr":
                    x = "".join(e.text or "" for e in c.iter("{%s}t" % NS["m"]))
                else:
                    x = v.text if v is not None else ""
                vals[_col(c.get("r"))] = x
            rows.append(vals)
        if not rows:
            continue
        width = max(max(r) for r in rows if r) + 1
        grid = [[r.get(i, "") for i in range(width)] for r in rows]
        head = [h if h else f"col{i}" for i, h in enumerate(grid[0])]
        out[s.get("name")] = pd.DataFrame(grid[1:], columns=head)
    return out


def words(s):
    """Lowercase word list of a transcript cell; bracketed codes and punctuation dropped."""
    s = re.sub(r"\[.*?\]|\(.*?\)|<.*?>", " ", str(s).lower())
    return re.findall(r"[a-z]+(?:'[a-z]+)?", s)
