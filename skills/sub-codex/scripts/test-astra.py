#!/usr/bin/env python3
# Checks quota-route.py's Astra rule: any day of the week, a spare of at least 5 points and Codex under 95%.
import importlib.util, os, sys

spec = importlib.util.spec_from_file_location("qr", os.path.join(os.path.dirname(__file__), "quota-route.py"))
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)

now, day, fail = 1_800_000_000, 86400, 0
for name, days_left, used, spare, expected in [
    ("6 days to the reset and spare 60: on", 6, 10, 60, True),
    ("4 days to the reset and spare 5: on", 4, 30, 5, True),
    ("4 days to the reset and spare 4: off", 4, 30, 4, False),
    ("1 day to the reset and negative spare: off", 1, 60, -2, False),
    ("Codex at 95% and spare 15: off, kept for the connectors", 1, 95, 15, False),
    ("Codex at 94% and spare 15: on", 1, 94, 15, True),
]:
    qr.spare = lambda w, now, s=spare: s
    got = qr.astra({"used": float(used), "reset": now + days_left * day}, now)
    print(f"{'ok  ' if got == expected else 'FAIL'} {name}")
    fail |= got != expected
sys.exit(fail)
