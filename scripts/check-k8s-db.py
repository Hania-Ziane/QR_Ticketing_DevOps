"""Offline check of k8s/db: YAML parses, and the names referenced by the
Deployment exist in the other files. Not a replacement for a real cluster."""
import sys
from pathlib import Path

import yaml

folder = Path(sys.argv[1])
objs = {}
for f in sorted(folder.glob("*.yaml")):
    for doc in yaml.safe_load_all(f.read_text()):
        objs[(doc["kind"], doc["metadata"]["name"])] = doc
        print(f"OK  {f.name:24} {doc['apiVersion']:8} {doc['kind']:22} {doc['metadata']['name']}")

dep = objs[("Deployment", "postgres")]["spec"]["template"]["spec"]
needed = set()
for e in dep["containers"][0]["env"]:
    ref = e.get("valueFrom", {})
    if "secretKeyRef" in ref:
        needed.add(("Secret", ref["secretKeyRef"]["name"], ref["secretKeyRef"]["key"]))
    if "configMapKeyRef" in ref:
        needed.add(("ConfigMap", ref["configMapKeyRef"]["name"], ref["configMapKeyRef"]["key"]))
for kind, name, key in sorted(needed):
    data = objs[(kind, name)].get("stringData") or objs[(kind, name)].get("data")
    assert key in data, f"{kind}/{name} has no key {key}"
    print(f"ref {kind}/{name}:{key} found")
for v in dep["volumes"]:
    if "persistentVolumeClaim" in v:
        assert ("PersistentVolumeClaim", v["persistentVolumeClaim"]["claimName"]) in objs
    if "configMap" in v:
        assert ("ConfigMap", v["configMap"]["name"]) in objs
print("ref volumes: postgres-pvc and postgres-init found")
svc = objs[("Service", "postgres")]["spec"]
assert svc["selector"] == objs[("Deployment", "postgres")]["spec"]["selector"]["matchLabels"]
print(f"Service postgres -> selector {svc['selector']} matches the Deployment, port {svc['ports'][0]['port']}")
init = objs[("ConfigMap", "postgres-init")]["data"]["01-schema.sql"]
same = init == (folder.parents[1] / "db" / "init" / "01-schema.sql").read_text()
print("configmap-init matches db/init/01-schema.sql:", same)
assert same
