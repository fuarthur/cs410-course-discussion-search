# Offline browser edition

Open `CS410_Search_Offline_v2.html` in a current desktop browser and enter a query. The page embeds the corpus, its indexes, the MiniLM model and ONNX Runtime Web 1.14.0. Semantic, Hybrid and Answer Passages run the model through WebAssembly SIMD. The browser and Python runtime can order near-ties differently.

## Rebuild the HTML

Install the [Python requirements](../requirements.txt). From the repository root, run:

```sh
npm install --prefix portable --no-save --package-lock=false --ignore-scripts onnxruntime-web@1.14.0
python portable/build.py --out CS410_Search_Offline_v2.html
```

The builder checks both browser runtime files against the pinned hashes. Use `--ort-dist PATH` to point to an existing copy of the distribution files. The npm package is used only when rebuilding.

The browser runtime [license](ONNX-Runtime-LICENSE.txt), its [third-party notices](ONNX-Runtime-1.14.0-NOTICES.txt), and the [MiniLM license](../models/minilm/LICENSE) are included in the package. Each result links to its source and shows the original author and content license.
