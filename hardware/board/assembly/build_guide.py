"""Put the board-map JSON into template.html -> a self-contained soldering guide.
Usage: python3 build_guide.py <board.json> <out.html>"""
import json
import sys
from pathlib import Path

data = json.load(open(sys.argv[1]))
html = (Path(__file__).parent / "template.html").read_text()
assert html.count("__BOARD_DATA__") == 1
blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
Path(sys.argv[2]).write_text(html.replace("__BOARD_DATA__", blob))
