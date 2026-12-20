"""Verify the frozen R01 cross-language fixture against the inherited R00 producer."""
import json
from pathlib import Path
from phimotion.core import MockAdapter, Request, digest

pins = json.loads((Path(__file__).with_name("python-frame-pins.json")).read_text(encoding="utf-8"))
assert len(pins) == 12
adapter = MockAdapter()
for pin in pins:
    r = Request(**pin["request"])
    assert digest(adapter.frame(r,pin["index"])) == pin["sha256"], pin
print("12 R00 Python frame fingerprints verified")
