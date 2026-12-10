/* Client-side retrieval for the single-file edition. The Python builder exports the same
   postings, document vectors, and model weights used by SearchIndex. */
(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("archive-data").textContent);
  const rows = new Map(data.threads.map(thread => [thread.question_id, thread]));
  const terms = new Map(data.terms);
  const vocab = new Map(data.vocab.map((word, i) => [word, i]));
  const base64 = id => document.getElementById(id).textContent.trim();
  function bytes(encoded) {
    const raw = atob(encoded);
    const result = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) result[i] = raw.charCodeAt(i);
    return result;
  }

  const vectors = new Float32Array(bytes(base64("archive-vectors")).buffer);
  const passageVectors = new Float32Array(bytes(base64("archive-passage-vectors")).buffer);
  const answers = new Map(data.threads.flatMap(thread =>
    thread.answers.map(answer => [answer.answer_id, answer])
  ));

  function lexicalTokens(text) {
    const folded = Array.from(text, ch => data.casefold[ch] ?? ch.toLowerCase()).join("");
    return folded.match(/[a-z0-9ı]+/g) || [];
  }

  function wordPieces(text) {
    // This encoder's BertNormalizer cleans controls, spaces Chinese characters,
    // lowercases, strips accents, then splits punctuation. Keep its five special tokens.
    const specials = new Set(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]);
    const tokenIds = [101];
    for (const segment of text.split(/(\[PAD\]|\[UNK\]|\[CLS\]|\[SEP\]|\[MASK\])/u)) {
      if (specials.has(segment)) {
        tokenIds.push(vocab.get(segment));
        continue;
      }
      const clean = segment.replace(/[\t\r\n\p{Zs}]/gu, " ").replace(/[\p{Cc}\p{Cf}\uFFFD]/gu, "")
        .replace(/[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\u{20000}-\u{2A6DF}\u{2A700}-\u{2B73F}\u{2B740}-\u{2B81F}\u{2B820}-\u{2CEAF}\u{2F800}-\u{2FA1F}]/gu, " $& ")
        .toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "")
        .replace(/[\p{P}!-/:-@\[-`{-~]/gu, " $& ").trim();
      if (!clean) continue;
      for (const token of clean.split(/\s+/u)) {
        const chars = Array.from(token);
        if (chars.length > 100) {
          tokenIds.push(100);
          continue;
        }
        const pieces = [];
        for (let start = 0; start < chars.length;) {
          let end = chars.length;
          let piece;
          while (end > start) {
            piece = (start ? "##" : "") + chars.slice(start, end).join("");
            if (vocab.has(piece)) break;
            end--;
          }
          if (end === start) {
            pieces.splice(0, pieces.length, 100);
            break;
          }
          pieces.push(vocab.get(piece));
          start = end;
        }
        tokenIds.push(...pieces);
      }
    }
    return [...tokenIds.slice(0, data.max_tokens - 1), 102];
  }

  let sessionPromise;
  async function encode(text) {
    if (!sessionPromise) {
      ort.env.wasm.numThreads = 1;
      ort.env.wasm.simd = true;
      ort.env.wasm.wasmPaths = {"ort-wasm-simd.wasm": "data:application/octet-stream;base64," + base64("archive-wasm")};
      sessionPromise = ort.InferenceSession.create(bytes(base64("archive-model")), {executionProviders: ["wasm"]});
    }
    const session = await sessionPromise;
    const ids = wordPieces(text);
    const tensors = {};
    for (const [name, values] of Object.entries({
      input_ids: ids, attention_mask: ids.map(() => 1), token_type_ids: ids.map(() => 0),
    })) {
      tensors[name] = new ort.Tensor("int64", BigInt64Array.from(values, BigInt), [1, ids.length]);
    }
    const outputs = await session.run(tensors);
    const hidden = outputs[session.outputNames[0]].data;
    const mean = new Float64Array(data.dimensions);
    for (let i = 0; i < hidden.length; i++) mean[i % data.dimensions] += hidden[i];
    const norm = Math.max(Math.hypot(...mean), 1e-12);
    return mean.map(x => x / norm);
  }

  function sorted(scores) {
    return Array.from(scores).sort(([id1, a], [id2, b]) => b - a || id1 - id2);
  }

  function lexical(tokens, method) {
    const scores = new Map();
    const counts = new Map();
    for (const term of tokens) counts.set(term, (counts.get(term) || 0) + 1);
    let queryNorm = 0;
    for (const [term, count] of counts) {
      const entry = terms.get(term);
      if (!entry) continue;
      const [tfIdf, bmIdf, posting] = entry;
      const queryWeight = tfIdf * (1 + Math.log(count));
      queryNorm += queryWeight * queryWeight;
      for (const [id, freq] of posting) {
        let value;
        if (method === "tfidf") {
          value = queryWeight * tfIdf * (1 + Math.log(freq));
        } else {
          const norm = 1.2 * (0.25 + 0.75 * data.lengths[id] / data.average_length);
          value = bmIdf * freq * 2.2 / (freq + norm);
        }
        scores.set(id, (scores.get(id) || 0) + value);
      }
    }
    if (method === "tfidf") {
      for (const [id, value] of scores) scores.set(id, value / (Math.sqrt(queryNorm) * data.norms[id]));
    }
    return sorted(scores);
  }

  function cosine(queryVector, matrix, row) {
    let value = 0;
    const offset = row * data.dimensions;
    for (let i = 0; i < data.dimensions; i++) value += queryVector[i] * matrix[offset + i];
    return value;
  }

  function passageHits(threadScores, queryVector, queryTokens, limit) {
    const best = new Map();
    data.passages.forEach((passage, row) => {
      const similarity = cosine(queryVector, passageVectors, row);
      const current = best.get(passage.question_id);
      // Rows are sorted by answer ID, then offset; retain the first on a tie.
      if (!current || similarity > current.similarity) {
        best.set(passage.question_id, {passage, similarity});
      }
    });
    const scores = new Map();
    for (const [id, match] of best) {
      scores.set(id, data.thread_weight * threadScores.get(id) + (1 - data.thread_weight) * match.similarity);
    }
    return sorted(scores).slice(0, limit).map(([id, score]) => {
      const {passage, similarity} = best.get(id);
      const words = new Set(lexicalTokens(passage.excerpt));
      return [id, score, {
        question_id: id, answer_id: passage.answer_id, source_url: answers.get(passage.answer_id).source_url,
        excerpt: passage.excerpt, start: passage.start, end: passage.end,
        matched_terms: [...new Set(queryTokens.filter(term => words.has(term)))].sort(),
        passage_cosine: similarity, thread_cosine: threadScores.get(id),
      }];
    });
  }

  async function rank(query, method, limit) {
    const tokens = lexicalTokens(query);
    if (!tokens.length) return [];
    if (method === "tfidf" || method === "bm25") return lexical(tokens, method).slice(0, limit);
    const queryVector = await encode(query);
    const dense = data.threads.map(({question_id}, row) => [question_id, cosine(queryVector, vectors, row)]);
    if (method === "passage") return passageHits(new Map(dense), queryVector, tokens, limit);
    const semantic = sorted(dense);
    if (method === "semantic") return semantic.slice(0, limit);
    const fusion = new Map();
    for (const list of [lexical(tokens, "bm25"), semantic]) {
      list.slice(0, data.fusion_depth).forEach(([id], i) => {
        fusion.set(id, (fusion.get(id) || 0) + 1 / (data.fusion_constant + 1 + i));
      });
    }
    return sorted(fusion).slice(0, limit);
  }

  window.archiveRequest = async function archiveRequest(input, options = {}) {
    const url = new URL(input, "https://archive.invalid/");
    const respond = (payload, status = 200) => new Response(JSON.stringify(payload), {
      status, headers: {"Content-Type": "application/json"},
    });
    if (url.pathname === "/api/benchmark") return respond(data.benchmark);
    if (url.pathname === "/api/collection") return respond({threads: rows.size, answers: answers.size});
    if (url.pathname !== "/api/search") return respond({error: "Page not found."}, 404);
    const query = (url.searchParams.get("q") || "").trim();
    const method = url.searchParams.get("method") || "hybrid";
    const limit = Number(url.searchParams.get("limit") || 5);
    if (!query || Array.from(query).length > 400) return respond({error: "Enter a search of 1 to 400 characters."}, 400);
    if (!["tfidf", "bm25", "hybrid", "semantic", "passage"].includes(method)) return respond({error: "Select a retrieval method."}, 400);
    if (!Number.isInteger(limit) || limit < 1 || limit > 20) return respond({error: "Choose a result limit from 1 to 20."}, 400);
    if (options.signal?.aborted) throw new DOMException("Search cancelled", "AbortError");
    const start = performance.now();
    try {
      const hits = await rank(query, method, limit);
      return respond({query, method, elapsed_ms: performance.now() - start,
        results: hits.map(([id, score, evidence]) => evidence ? {thread: rows.get(id), score, evidence} : {thread: rows.get(id), score})});
    } catch (error) {
      console.error(error);
      return respond({error: "The offline model could not start. Open this file in a current browser with WebAssembly SIMD, or choose BM25 or TF-IDF."}, 503);
    }
  };
})();
