# Prints each storage variable's slot from the compiled artifacts' STORAGE_LAYOUT global.
# Run after compiling both packages: python3 -I slots.py
import json
import os

here = os.path.dirname(os.path.abspath(__file__))
for v in (2, 3):
    art = json.load(open(os.path.join(here, f"target/layout_v{v}-LayoutV{v}.json")))
    layout = art["outputs"]["globals"]["storage"][0]["value"]["fields"]
    fields = next(f for f in layout if f["name"] == "fields")["value"]["fields"]
    print(f"v{v}: " + ", ".join(f"{f['name']}={int(f['value']['fields'][0]['value']['value'], 16)}" for f in fields))
