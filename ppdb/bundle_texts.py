"""Изолированное чтение UnityFS без нативного TypeTreeNode на CPython 3.10."""

import hashlib
import json
import sys

from ppdb.serialization import TextAsset


def main():
    sys.modules["UnityPy.UnityPyBoost"] = None
    import UnityPy

    bundle = UnityPy.load(sys.argv[1])
    payloads = []
    for obj in bundle.objects:
        if obj.type.name == "TextAsset":
            text = TextAsset.parse(obj.get_raw_data())
            payloads.append(
                [text.name, hashlib.sha256(text.payload.removeprefix(b"\xef\xbb\xbf")).hexdigest()]
            )
    print(json.dumps([len(bundle.objects), payloads]))


if __name__ == "__main__":
    main()
