#!/usr/bin/env python3
"""Check that each component is even across the zones.

Usage: zone_balance.py <namespace> [<namespace> ...]

Groups the running pods of each namespace by app.kubernetes.io/component and
counts them per topology.kubernetes.io/zone. A component with 2 or more pods
fails when two zones differ by more than one pod, or when a pod is not Running.
"""
import collections
import json
import subprocess
import sys

ZONE = "topology.kubernetes.io/zone"
COMPONENT = "app.kubernetes.io/component"


def kubectl(*args):
    return json.loads(subprocess.check_output(["kubectl", *args, "-o", "json"]))


node_zone = {
    n["metadata"]["name"]: n["metadata"].get("labels", {}).get(ZONE)
    for n in kubectl("get", "nodes")["items"]
}
zones = sorted({z for z in node_zone.values() if z})
failed = False

for ns in sys.argv[1:]:
    counts = collections.defaultdict(collections.Counter)
    for pod in kubectl("get", "pods", "-n", ns)["items"]:
        component = pod["metadata"].get("labels", {}).get(COMPONENT)
        if not component or pod["status"].get("phase") == "Succeeded":
            continue
        if pod["status"].get("phase") != "Running":
            print(f"FAIL {ns}/{pod['metadata']['name']}: {pod['status'].get('phase')}")
            failed = True
            continue
        counts[component][node_zone.get(pod["spec"].get("nodeName"))] += 1

    for component, per_zone in sorted(counts.items()):
        total = sum(per_zone.values())
        row = " ".join(f"{z}={per_zone.get(z, 0)}" for z in zones)
        outside = per_zone.get(None, 0)
        if outside:
            row += f" no-zone={outside}"
        if total < 2:
            print(f"ok   {ns}/{component}: {row} (single pod, not checked)")
            continue
        spread = [per_zone.get(z, 0) for z in zones]
        if outside or max(spread) - min(spread) > 1:
            print(f"FAIL {ns}/{component}: {row}")
            failed = True
        else:
            print(f"ok   {ns}/{component}: {row}")

print("RESULT: FAIL" if failed else "RESULT: PASS")
sys.exit(1 if failed else 0)
