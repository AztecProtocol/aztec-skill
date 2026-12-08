#!/usr/bin/env python3
"""Turn groth16-verifier v0.1.0 test vectors (Noir globals in vector.nr) into JSON for check.mjs.
Usage: python3 -I vector_to_json.py <g16 checkout> > vectors.json
Reads tests/fixed_multiplier_vector/src/vector.nr and tests/runtime_multiplier_vector/src/vector.nr.
Numbers become decimal strings; Noir array literals become JSON arrays."""

import json
import re
import sys


def literal(text):
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"0x[0-9a-fA-F]+", lambda m: '"%d"' % int(m.group(0), 16), text)
    text = re.sub(r'(?<!["\w])(\d+)(?!["\w])', r'"\1"', text)
    text = text.replace("true", '"true"').replace("false", '"false"')
    text = re.sub(r",\s*([\]}])", r"\1", text)
    return json.loads(text)


def globals_of(path):
    src = open(path).read()
    out = {}
    for m in re.finditer(r"pub global (\w+): [^=]+=\s*(\[.*?\]);\n", src, re.S):
        out[m.group(1)] = literal(m.group(2))
    k = re.search(r"pub fn key\(\) -> RawVerificationKey<1> \{\s*RawVerificationKey \{(.*?)\n    \}\n\}", src, re.S)
    if k:
        body = re.sub(r"(\w+):", r'"\1":', k.group(1))
        out["KEY"] = literal("{" + body + "}")
    return out


root = sys.argv[1]
print(
    json.dumps(
        {
            "fixed": globals_of(f"{root}/tests/fixed_multiplier_vector/src/vector.nr"),
            "runtime": globals_of(f"{root}/tests/runtime_multiplier_vector/src/vector.nr"),
        }
    )
)
