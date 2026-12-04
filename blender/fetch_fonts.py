"""Download the typefaces (SIL Open Font License) used in the artwork:
Jost for numerals and month names, Caveat for hand-written marker numbers (light variant).

usage: python fetch_fonts.py
Writes fonts/Jost-300.ttf, fonts/Jost-400.ttf and fonts/Caveat-500.ttf next to this script.
"""
import os
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fonts")


def fetch(weight, family="Jost"):
    css_url = f"https://fonts.googleapis.com/css2?family={family}:wght@{weight}"
    # A plain user agent makes Google Fonts serve TrueType instead of WOFF2.
    req = urllib.request.Request(css_url, headers={"User-Agent": "python-urllib"})
    css = urllib.request.urlopen(req).read().decode()
    url = re.search(r"url\((https://[^)]+\.ttf)\)", css).group(1)
    path = os.path.join(OUT, f"{family}-{weight}.ttf")
    urllib.request.urlretrieve(url, path)
    print("saved", path)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for w in (300, 400):
        fetch(w)
    fetch(500, "Caveat")
