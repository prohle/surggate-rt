#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
python3 -c 'import z3;print("Z3",z3.get_version_string())'
python3 evaluation/assurance/prove.py
bash evaluation/assurance/host.sh
python3 evaluation/assurance/mutations.py
python3 evaluation/test_live.py
python3 evaluation/test_compare.py
python3 evaluation/test_age.py
python3 evaluation/test_lease.py
python3 evaluation/test_certificate.py
python3 evaluation/assurance/observations.py
sha256sum evaluation/assurance/*.{c,py,sh,txt} qnx/live/{authority.h,client.h,studio.patch} qnx/lease/geometry.h evaluation/{leases,check_live,compare,certify_commands,age,test_age}.py
