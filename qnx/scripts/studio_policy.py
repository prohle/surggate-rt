"""Label the isolated Studio build from the geometry actually compiled."""
from pathlib import Path
import sys

POLICIES = {
    "replay-v1": "if (replay) r_m = fmax(r_m, MIN_CLEARANCE_MM + 3.63);",
    "sphere-v1": "if (replay) r_m = fmax(r_m, MIN_CLEARANCE_MM + 5.70);",
    "capsule-v1": "#define SG_PATH_RADIUS (MIN_CLEARANCE_MM + 0.10)",
}


def label(source):
    matches = [name for name, marker in POLICIES.items() if marker in source]
    key = r'\"model\":\"cycle-template-v2\",'
    if len(matches) != 1 or source.count(key) != 1:
        raise ValueError("Unknown or ambiguous Studio build")
    return source.replace(key, key + r'\"policy\":\"' + matches[0] + r'\",')


if __name__ == '__main__':
    path = Path(sys.argv[1])
    path.write_text(label(path.read_text()))
