"""Rank linked CS50 questions and answers using lexical or pretrained sentence search."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
from functools import cached_property

DATA = Path(__file__).resolve().parent / "data" / "threads.json"
METHODS = ("tfidf", "bm25", "semantic", "hybrid", "passage")
TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
FUSION_DEPTH = 50
FUSION_CONSTANT = 60


def tokenize(text):
    return TOKEN_PATTERN.findall(text.casefold())


def document_text(thread):
    answer = thread.get("answer") or {}
    parts = [
        thread["title"], " ".join(thread.get("tags", [])),
        thread["question_excerpt"], answer.get("excerpt", ""),
    ]
    return "\n".join(part for part in parts if part)


def ranked_ids(scores):
    return sorted(scores, key=lambda thread_id: (-scores[thread_id], thread_id))


class SearchIndex:
    def __init__(self, threads, *, load_semantic=True):
        ordered = sorted(threads, key=lambda thread: thread["question_id"])
        self.threads = {thread["question_id"]: thread for thread in ordered}
        if len(self.threads) != len(ordered):
            raise ValueError("Question IDs must be unique in the discussion collection.")
        self.answer_count = sum(len(row.get("answers") or ([row["answer"]] if row.get("answer") else [])) for row in ordered)
        self.ids = list(self.threads)
        self.postings = defaultdict(list)
        self.lengths = {}
        documents = [document_text(t) for t in self.threads.values()]
        for thread_id, document in zip(self.ids, documents):
            counts = Counter(tokenize(document))
            self.lengths[thread_id] = sum(counts.values())
            for term, count in counts.items():
                self.postings[term].append((thread_id, count))

        document_count = len(documents)
        self.average_length = sum(self.lengths.values()) / max(document_count, 1)
        self.tfidf_idf = {}
        self.bm25_idf = {}
        squared_norms = defaultdict(float)
        for term, posting in self.postings.items():
            frequency = len(posting)
            tfidf_idf = math.log((document_count + 1) / (frequency + 1)) + 1
            self.tfidf_idf[term] = tfidf_idf
            self.bm25_idf[term] = math.log1p((document_count - frequency + 0.5) / (frequency + 0.5))
            for thread_id, count in posting:
                squared_norms[thread_id] += (tfidf_idf * (1 + math.log(count))) ** 2
        self.document_norms = {thread_id: math.sqrt(value) for thread_id, value in squared_norms.items()}
        self.sentence_index = None
        if load_semantic:
            from semantic import SentenceIndex
            self.sentence_index = SentenceIndex(documents)

    def tfidf_scores(self, query_counts):
        scores = defaultdict(float)
        query_norm_squared = 0
        for term, count in query_counts.items():
            if term not in self.tfidf_idf:
                continue
            idf = self.tfidf_idf[term]
            query_weight = idf * (1 + math.log(count))
            query_norm_squared += query_weight**2
            for thread_id, frequency in self.postings[term]:
                document_weight = idf * (1 + math.log(frequency))
                scores[thread_id] += query_weight * document_weight
        query_norm = math.sqrt(query_norm_squared)
        return {
            thread_id: score / (query_norm * self.document_norms[thread_id])
            for thread_id, score in scores.items()
        }

    def bm25_scores(self, query_counts):
        k1, b = 1.2, 0.75
        scores = defaultdict(float)
        for term in query_counts:
            for thread_id, frequency in self.postings.get(term, []):
                length_ratio = self.lengths[thread_id] / self.average_length
                normalizer = k1 * (1 - b + b * length_ratio)
                scores[thread_id] += self.bm25_idf[term] * frequency * (k1 + 1) / (frequency + normalizer)
        return scores

    @cached_property
    def passage_index(self):
        if self.sentence_index is None:
            raise ValueError("This index was built in keyword-only mode.")
        from passage import PassageIndex
        return PassageIndex(self.threads, self.sentence_index)

    def search_hits(self, query, method="hybrid", limit=10):
        if method == "passage":
            if limit <= 0 or not self.ids or not tokenize(query):
                return []
            return self.passage_index.search_hits(query.strip(), self.threads, tokenize, limit)
        return [{"thread": thread, "score": score}
                for thread, score in self.search(query, method, limit)]

    def search(self, query, method="hybrid", limit=10):
        if method == "passage":
            return [(hit["thread"], hit["score"]) for hit in self.search_hits(query, method, limit)]
        if method not in METHODS:
            raise ValueError(f"Unknown search method: {method}")
        query = query.strip()
        counts = Counter(tokenize(query))
        if not counts or limit <= 0 or not self.ids:
            return []
        if method == "tfidf":
            scores = self.tfidf_scores(counts)
        elif method == "bm25":
            scores = self.bm25_scores(counts)
        else:
            if self.sentence_index is None:
                raise ValueError("This index was built in keyword-only mode.")
            dense = dict(zip(self.ids, map(float, self.sentence_index.scores(query))))
            if method == "semantic":
                scores = dense
            else:
                scores = defaultdict(float)
                for ranking in (ranked_ids(self.bm25_scores(counts)), ranked_ids(dense)):
                    for rank, thread_id in enumerate(ranking[:FUSION_DEPTH], start=1):
                        scores[thread_id] += 1 / (FUSION_CONSTANT + rank)
        return [(self.threads[i], scores[i]) for i in ranked_ids(scores)[:limit]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", help="Query to search for, quoted if it contains spaces")
    parser.add_argument("--method", choices=METHODS, default="hybrid")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--prepare-index", action="store_true", help="Save verified document vectors for faster startup")
    args = parser.parse_args()
    if not args.query and not args.prepare_index:
        parser.error("Provide a query or use --prepare-index.")
    if args.limit < 1:
        parser.error("--limit must be positive")
    threads = json.loads(DATA.read_text(encoding="utf-8"))
    index = SearchIndex(threads, load_semantic=args.prepare_index or args.method in ("semantic", "hybrid", "passage"))
    if args.prepare_index:
        index.sentence_index.save_cache()
        index.passage_index.save_cache()
        print(f"Saved embeddings for {len(threads)} threads and {len(index.passage_index.passages)} answer passages.")
    if args.query:
        results = index.search_hits(args.query, args.method, args.limit)
        print(f"{args.method.upper()} | {len(threads)} indexed CS50 discussions")
        if not results:
            print("No matching threads.")
        for rank, hit in enumerate(results, start=1):
            thread, score = hit["thread"], hit["score"]
            print(f"\n{rank}. {thread['title']} ({score:.4f})")
            print(f"   {thread['question_excerpt']}")
            print(f"   Question: {thread['source_url']} | {thread['author']} | {thread['license']}")
            answer = thread.get("answer")
            if "evidence" in hit:
                evidence = hit["evidence"]
                replies = thread.get("answers") or [answer]
                answer = next(reply for reply in replies if reply["answer_id"] == evidence["answer_id"])
                print(f"   Matched passage: {evidence['excerpt']}")
            elif answer:
                print(f"   Community answer: {answer['excerpt']}")
            if answer:
                print(f"   Answer: {answer['source_url']} | {answer['author']} | {answer['license']}")


if __name__ == "__main__":
    main()
