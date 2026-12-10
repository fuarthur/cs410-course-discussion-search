# From a question to a specific reply

The collection stores one record per historical CS50 question and separate records for its answers. The question ID identifies a search result; the answer ID identifies the person’s reply that the interface quotes. Preserving both IDs lets the reader check the source even when two replies offer different advice.

## Inputs and indexing

The fixed snapshot contains 198 answered discussions from the two most highly voted pages returned on the collection date. The importer retains plain-text excerpts, stable IDs, tags, dates, source links, author credits and license details. Answers are ordered by acceptance, then score and ID. The first answer is the archive’s default. Its selection reflects what was recorded on the source site. [Collection and transformation rules](../data/README.md)

The original four methods index the question title, tags, question excerpt and default answer together. The passage method also indexes every answer separately. It splits long answers into 56-word windows with 14 words of overlap, storing character offsets into the archived excerpt. Its 1,153 windows keep each quotation inside one reply. The largest possible text that can be returned is bounded by the snapshot’s excerpt limits.

## Ranking

| Method | Calculation |
| --- | --- |
| TF-IDF | Lowercase words and numbers; logarithmic term frequency, smoothed inverse document frequency, cosine similarity. |
| BM25 | Same tokenization, with term saturation and length normalization. The parameters are k1 = 1.2 and b = 0.75. |
| Semantic | Quantized pretrained all-MiniLM-L6-v2 embeds text into 384 dimensions. Masked mean pooling and normalization produce unit-length vectors. Rank by cosine similarity. Each input is capped at 256 word pieces. |
| Hybrid | Reciprocal rank fusion of BM25 and Semantic. Each occurrence in a list’s first 50 adds 1 / (60 + rank). |
| Answer passages | Encode the query once. For each thread, take its best answer-window cosine, average it with its whole-thread cosine, and return that thread and the winning window. |

Tied thread scores are resolved by question ID. Tied windows within a question prefer the lower answer ID, then the earlier start. Numeric similarities are retrieval scores. A high score alone cannot verify that the archived advice applies today. A thread containing many long answers also gets more chances to produce a strong window. [Results summary](../README.md#results)

## What gets displayed

**Search** shows the source question, date, replies and attributions. The passage mode includes the exact selected text and its answer link. Highlighted words are literal overlaps that help a reader scan the excerpt. The score also uses semantic similarity when the wording differs. **Compare** runs the same input through two selected methods and shows how a thread’s position changes. **Evaluation** serves recorded experiment results separately from live requests. Replaying a case submits its text to the current search engine.

## Run and verify the software

| Code | Responsibility |
| --- | --- |
| `search.py`, `semantic.py`, `passage.py` | Thread index, lexical and dense retrieval, answer windows and evidence. |
| `app.py`, `web/` | Local HTTP API and the three browser views. |
| `portable/` | Build the standalone HTML app and run retrieval in the browser. |
| `web/benchmark.json` | Recorded rankings and results used by the Evaluation view. |
| `scripts/fetch_corpus.py` | Collect and preprocess public discussion threads. |

The Python server listens only on 127.0.0.1. It validates query length and result limits. The UI receives complete source records and, in passage mode, a separate evidence object with the selected answer, offsets, source link and the two cosine scores. The precomputed indexes are fingerprinted against the texts and encoder settings, and the model files are checked against recorded hashes. Each typed query is encoded locally. The portable edition embeds the model, data and WebAssembly runtime. A browser can use the tool with networking turned off. [Offline build instructions](../portable/README.md)
