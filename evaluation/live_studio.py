"""Exercise the actual Studio replay and socket implementation against the guest."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'studio'))
import server

due = time.monotonic()
for i in range(100):
    time.sleep(max(0, due-time.monotonic()))
    due = max(due+.01, time.monotonic()+.005)
    q = server.advance()['qnx']
    print(json.dumps(q), flush=True)
    if q.get('phase') != (i+1)%100 or not q.get('lease_seq'):
        raise ValueError(f'No verified Studio lease at sample {i}')
    if q['actuator'] != ('ESTOP' if i<2 else 'RUN'):
        raise ValueError(f'Unexpected Studio authority at sample {i}')
