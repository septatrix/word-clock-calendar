"""Download the Jost typeface (SIL Open Font License) used for numerals and month names.

usage: python fetch_fonts.py
Writes fonts/Jost-300.ttf and fonts/Jost-400.ttf next to this script.
"""
import os
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fonts")


def fetch(weight):
    css_url = f"https://fonts.googleapis.com/css2?family=Jost:wght@{weight}"
    # A plain user agent makes Google Fonts serve TrueType instead of WOFF2.
    req = urllib.request.Request(css_url, headers={"User-Agent": "python-urllib"})
    css = urllib.request.urlopen(req).read().decode()
    url = re.search(r"url\((https://[^)]+\.ttf)\)", css).group(1)
    path = os.path.join(OUT, f"Jost-{weight}.ttf")
    urllib.request.urlretrieve(url, path)
    print("saved", path)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for w in (300, 400):
        fetch(w)
