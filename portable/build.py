"""Build a stand-alone HTML copy of the archive with local MiniLM inference."""
import argparse
import base64
import hashlib
import html
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from search import DATA, FUSION_CONSTANT, FUSION_DEPTH, SearchIndex
from passage import THREAD_WEIGHT
from semantic import DIMENSIONS, MAX_TOKENS, MODEL_DIR

BROWSER_ASSETS = {
    "ort.wasm.min.js": "1a0d3d3205155ddf9bf22676301540ec702ed304fc04b3062fbf003248975d27",
    "ort-wasm-simd.wasm": "9bd07bababc65f53d061f457233eeae501be7ceb8a2adb9eef52d87fe776d865",
}


def script(name, content, kind="text/javascript"):
    if "</script" in content.lower():
        raise ValueError(f"Unexpected end tag in {name}")
    return f'<script id="{name}" type="{kind}">{content}</script>'


def replace_once(template, anchor, replacement):
    if template.count(anchor) != 1:
        raise ValueError(f"Expected exactly one offline template anchor: {anchor}")
    return template.replace(anchor, replacement)


def binary(name, raw):
    return script(name, base64.b64encode(raw).decode("ascii"), "application/octet-stream")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ort-dist", type=Path, default=HERE / "node_modules/onnxruntime-web/dist")
    parser.add_argument("--out", type=Path, default=ROOT / "CS410_Search_Offline_v2.html")
    args = parser.parse_args()
    assets = {}
    for name, expected in BROWSER_ASSETS.items():
        contents = (args.ort_dist / name).read_bytes()
        if hashlib.sha256(contents).hexdigest() != expected:
            raise ValueError(f"Use onnxruntime-web 1.14.0. Unexpected bytes in {name}.")
        assets[name] = contents

    threads = json.loads(DATA.read_text(encoding="utf-8"))
    index = SearchIndex(threads)
    vocab = json.loads((MODEL_DIR / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    passage_index = index.passage_index
    passages = passage_index.passages
    if passage_index.vectors.shape != (len(passages), DIMENSIONS):
        raise ValueError("Passage text and embedding rows are out of sync.")
    # Older corpus exports include only the selected reply. Give the browser
    # the same reply list that PassageIndex used to build their passage rows.
    for thread in threads:
        if thread.get("answers") is None:
            thread["answers"] = [thread["answer"]] if thread.get("answer") else []
    payload = {
        "passages": passages, "thread_weight": THREAD_WEIGHT,
        "benchmark": json.loads((ROOT / "web" / "benchmark.json").read_text(encoding="utf-8")),
        "threads": list(index.threads.values()),
        "terms": [[term, [index.tfidf_idf[term], index.bm25_idf[term], posting]]
                  for term, posting in index.postings.items()],
        "lengths": index.lengths, "norms": index.document_norms, "average_length": index.average_length,
        "vocab": sorted(vocab, key=vocab.get), "dimensions": DIMENSIONS, "max_tokens": MAX_TOKENS,
        "fusion_depth": FUSION_DEPTH, "fusion_constant": FUSION_CONSTANT,
        "casefold": {chr(i): chr(i).casefold() for i in range(sys.maxunicode + 1)
                     if chr(i).casefold() != chr(i).lower()},
    }
    encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    web = ROOT / "web"
    template = (web / "index.html").read_text(encoding="utf-8")
    template = replace_once(template, '<link rel="stylesheet" href="/style.css">', '<style>' + (web / "style.css").read_text(encoding="utf-8") + '</style>')
    template = replace_once(template, '<script src="/app.js" defer></script>', "")
    template = replace_once(template, 'href="/" class="home"', 'href="#" class="home"')
    template = replace_once(template, 'action="/"', 'action=""')
    license_files = [(HERE / "ONNX-Runtime-LICENSE.txt", "ONNX Runtime Web 1.14.0"),
                     (MODEL_DIR / "LICENSE", "all-MiniLM-L6-v2 model and tokenizer")]
    extras = list(sorted(HERE.glob("*-NOTICES.txt")))
    license_files.extend((file, file.stem.replace("-", " ")) for file in extras)
    license_detail = "".join("<details><summary>" + html.escape(label) + "</summary><pre style='white-space:pre-wrap'>" +
                             html.escape(path.read_text(encoding="utf-8")) + "</pre></details>" for path, label in license_files)
    license_detail = "<details style='max-width:960px;margin:12px auto;padding:0 20px;font:12px system-ui'><summary>Software and model licenses</summary>" + license_detail + "</details>"
    runtime = re.sub(r"^//# sourceMappingURL=.*$", "", assets["ort.wasm.min.js"].decode("utf-8"), flags=re.M)
    app = (web / "app.js").read_text(encoding="utf-8")
    blocks = [
        license_detail,
        script("archive-data", encoded, "application/json"),
        binary("archive-vectors", index.sentence_index.vectors.astype("<f4").tobytes()),
        binary("archive-passage-vectors", passage_index.vectors.astype("<f4").tobytes()),
        binary("archive-model", (MODEL_DIR / "model.onnx").read_bytes()),
        binary("archive-wasm", assets["ort-wasm-simd.wasm"]),
        script("archive-runtime", runtime),
        script("archive-engine", (HERE / "archive.js").read_text(encoding="utf-8")),
        script("archive-ui", "(function(fetch) {\n" + app + "\n})(window.archiveRequest);"),
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    document = replace_once(template, "</body>", "\n".join(blocks) + "\n</body>")
    with tempfile.TemporaryDirectory(dir=args.out.parent) as staging:
        completed = Path(staging) / "archive.html"
        completed.write_text(document, encoding="utf-8")
        completed.replace(args.out)
    print(f"{args.out.name}: {len(threads)} threads, {args.out.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
