"""Strict synthetic request and adapter contracts. No model/network access."""
from dataclasses import dataclass
from hashlib import sha256
import json

SCHEMA = "phimotion.segment-request.v1"
RECEIPT = "phimotion.segment-receipt.v1"
ADAPTER = "mock-rgb-v1"
FPS = 12
MAX_PIXELS = 128 * 128

def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")

def digest(data):
    return sha256(data).hexdigest()

def exact_int(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("integer outside contract bounds")
    return value

@dataclass(frozen=True)
class Request:
    seconds: int = 3
    seed: int = 369
    width: int = 64
    height: int = 36

    def __post_init__(self):
        for value, low, high in ((self.seconds, 3, 6), (self.seed, 0, 2**32-1), (self.width, 8, 128), (self.height, 8, 128)):
            exact_int(value, low, high)
        if self.seconds not in (3, 6) or self.width*self.height > MAX_PIXELS:
            raise ValueError("unsupported dimensions or duration")

    @property
    def count(self):
        return self.seconds * FPS

    def wire(self):
        return {"schema": SCHEMA, "adapter": ADAPTER, "authority": "none", "seconds": self.seconds, "seed": self.seed, "width": self.width, "height": self.height, "fps": FPS}

    @classmethod
    def parse(cls, value):
        required = {"schema", "adapter", "authority", "seconds", "seed", "width", "height", "fps"}
        if type(value) is not dict or set(value) != required:
            raise ValueError("unexpected request fields")
        if value["schema"] != SCHEMA or value["adapter"] != ADAPTER or value["authority"] != "none" or type(value["fps"]) is not int or value["fps"] != FPS:
            raise ValueError("unsupported request or authority")
        return cls(value["seconds"], value["seed"], value["width"], value["height"])

def capabilities():
    return {"schema":"phimotion.capabilities.v1", "adapters":[{"id":ADAPTER,"evidence":"synthetic_cpu","generation":"procedural_rgb","seconds":[3,6],"fps":[FPS],"max_width":128,"max_height":128,"image_input":False,"encoded_video":False,"model_inference":False,"hardware_acceleration":False,"network":False,"authority":"none"}]}

def header(r):
    return f"P6\n{r.width} {r.height}\n255\n".encode("ascii")

class MockAdapter:
    """Periodic integer-only RGB pattern; no random state or external dependency."""
    def frames(self, r):
        if type(r) is not Request:
            raise ValueError("unvalidated request")
        for index in range(r.count):
            yield self.frame(r, index)

    def frame(self, r, index):
        if type(r) is not Request:
            raise ValueError("unvalidated request")
        exact_int(index, 0, 2**32-1)
        phase = (index % r.count) * 256 // r.count
        s = r.seed
        data = bytearray()
        for y in range(r.height):
            for x in range(r.width):
                data.extend(((x*7 + y*3 + phase + s)&255,
                             (x*2 + y*11 + phase*2 + (s>>8))&255,
                             ((x ^ y)*13 - phase + (s>>16))&255))
        return header(r) + bytes(data)
