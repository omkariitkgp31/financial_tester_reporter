"""Create qwen3.5-text:4b: the same weights as qwen3.5:4b without the image reader.

Saves about 0.9 GB of GPU memory. Reuses the downloaded files, so it takes no extra space.
Run once after `ollama pull qwen3.5:4b`.
Usage: python scripts/make_text_model.py [models folder]
"""
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "D:/ollama/models")
library = root / "manifests/registry.ollama.ai/library"
manifest = json.loads((library / "qwen3.5/4b").read_text())
manifest["layers"] = [x for x in manifest["layers"] if not x["mediaType"].endswith("projector")]
target = library / "qwen3.5-text/4b"
target.parent.mkdir(exist_ok=True)
target.write_text(json.dumps(manifest))
print("wrote", target)
