"""Run from a clean 6fd6766 checkout after make -C qnx linux, with no other controller."""
import json, subprocess, time, sys
sys.path.insert(0,'.')
import evaluation.verify_replay as v
original = v.pack_openigtlink_transform
for enabled in (True,False):
    proc=subprocess.Popen(['qnx/build/linux/surggate_rt_linux','31946'],stdout=subprocess.DEVNULL)
    try:
        time.sleep(.2)
        assert proc.poll() is None
        v.pack_openigtlink_transform=lambda *a,**k:original(*a,**k,predict=enabled)
        print(json.dumps(dict(predict=enabled,report=v.evaluate(31946,'Linux'))))
    finally:
        proc.terminate()
        proc.wait()
