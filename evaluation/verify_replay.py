"""Independent geometric checks against the compiled TCP gate, using simulation time."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cardiac"))
from mcsharry_igtl import pack_openigtlink_transform
from replay import BEAT, position
from catheter_plant import continuum_fk_mm


def require(condition, details):
    if not condition:
        raise AssertionError(details)


def evaluate(port, expected, predict=True):
    centers = [position(row[0]) for row in BEAT]
    n = len(centers)
    bound = max(math.dist(c, centers[(i+j) % n])
                for i, c in enumerate(centers) for j in range(7))
    require(n == 100 and bound < 3.629, bound)
    report = {"prediction_enabled": predict, "endpoint_os": expected, "max_60ms_displacement_mm": bound,
              "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                                for name in ("cardiac/naghavi.csv", "qnx/src/surggate_rt.c",
                                             "cardiac/replay.py", "evaluation/verify_replay.py")}}
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock, sock.makefile("rb") as rx:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        for speed in (1, 2):
            hits = holds = rejected = blocked = 0
            margins, errors, baseline = [], [], []
            for i in range(3000):
                # Six episodes of 5s each, alternating nominal and collision commands.
                cmd = (-34., 3.5, .5) if (i//500)%2 else (0., 0., 6.)
                phase = (speed*i) % n
                current = centers[phase]
                future = [centers[(phase+j)%n] for j in range(3*speed+1)]
                sock.sendall(pack_openigtlink_transform("SG_NAGHAVI", *current, *cmd,
                             ts=speed*100+i*.01, predict=predict, balloon_cmd_atm=6.))
                r = json.loads(rx.readline())
                require(r["os"] == expected and "error" not in r, r)
                requested = continuum_fk_mm(*cmd)
                output = continuum_fk_mm(*r["safe_joints"])
                require(math.dist(requested,r["tip"]) < 1e-6, r)
                require(math.dist(output,r["safe_tip"]) < 1e-6, r)
                hits += min(math.dist(requested,c) for c in future) < 6
                errors.append(math.dist(r["pred_vessel"],future[-1]))
                baseline.append(math.dist(current,future[-1]))
                blocked += r["balloon_inhibited"]
                if r["actuator"] != "RUN":
                    holds += 1
                    rejected += r["breach"]
                    require(r["balloon_safe_atm"] == 0, r)
                    continue
                require(not r["breach"] and math.dist(output,current) >= 9.62999, r)
                require(not r["deflected"] or r["balloon_safe_atm"] == 0, r)
                margins.append(min(math.dist(output,c) for c in future)-4)
            require(hits and len(margins) >= 2700 and min(margins) >= 2, (hits,len(margins)))
            rms = lambda a: math.sqrt(sum(x*x for x in a)/len(a))
            report[str(speed)+"x"] = dict(frames=3000, run=len(margins), estop=holds,
                rejected=rejected, raw_margin_violations=hits, blocked=blocked,
                run_margin_violations=sum(x<2 for x in margins),
                min_run_knot_clearance_mm=min(margins), prediction_rms_mm=rms(errors),
                hold_last_rms_mm=rms(baseline))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int)
    ap.add_argument("os", choices=["Linux","Windows","QNX 8.0"])
    ap.add_argument("--no-prediction", action="store_true")
    args = ap.parse_args()
    print(json.dumps(evaluate(args.port, args.os, not args.no_prediction), indent=2))
