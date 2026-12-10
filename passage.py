"""Retrieve a question with a verbatim span in one of its linked answers."""

import re

import numpy as np

from semantic import MODEL_DIR, save_vectors

PASSAGE_WORDS = 56
OVERLAP_WORDS = 14
THREAD_WEIGHT = 0.5
PASSAGE_CACHE = MODEL_DIR / "passages.npz"
WORD = re.compile(r"\S+")


def spans(text):
    """Yield character offsets into the stored excerpt, including its original whitespace."""
    words = list(WORD.finditer(text))
    for position in range(0, len(words), PASSAGE_WORDS - OVERLAP_WORDS):
        stop = min(len(words), position + PASSAGE_WORDS)
        yield words[position].start(), words[stop - 1].end()
        if stop == len(words):
            return


class PassageIndex:
    def __init__(self, threads, encoder):
        self.encoder = encoder
        self.passages = []
        self.answer_urls = {}
        self.ranges = []
        for question_id, thread in threads.items():
            first = len(self.passages)
            answers = thread.get("answers")
            if answers is None:
                answers = [thread["answer"]] if thread.get("answer") else []
            for answer in sorted(answers, key=lambda row: row["answer_id"]):
                answer_id = answer["answer_id"]
                self.answer_urls[answer_id] = answer["source_url"]
                text = answer["excerpt"]
                for start, end in spans(text):
                    self.passages.append({"question_id": question_id, "answer_id": answer_id,
                                          "start": start, "end": end, "excerpt": text[start:end]})
            self.ranges.append((first, len(self.passages)))
        texts = [row["excerpt"] for row in self.passages]
        self.vectors, self.fingerprint, self.used_cache = encoder.load_vectors(texts, PASSAGE_CACHE)

    def save_cache(self):
        save_vectors(PASSAGE_CACHE, self.fingerprint, self.vectors)

    def search_hits(self, query, threads, tokenize, limit):
        query_vector = self.encoder.encode([query])[0]
        thread_scores = self.encoder.vectors @ query_vector
        passage_scores = self.vectors @ query_vector
        scores = []
        for (question_id, thread_score), (start, end) in zip(zip(threads, thread_scores), self.ranges):
            if start == end:
                continue
            # np.argmax picks the earliest row. Rows follow answer ID, then source offset.
            best = start + int(np.argmax(passage_scores[start:end]))
            thread_cosine, passage_cosine = float(thread_score), float(passage_scores[best])
            score = THREAD_WEIGHT * thread_cosine + (1 - THREAD_WEIGHT) * passage_cosine
            scores.append((score, question_id, best, thread_cosine, passage_cosine))
        scores.sort(key=lambda item: (-item[0], item[1]))
        query_terms = set(tokenize(query))
        hits = []
        for score, question_id, best, thread_cosine, passage_cosine in scores[:limit]:
            row = self.passages[best]
            evidence = {
                **row, "source_url": self.answer_urls[row["answer_id"]],
                "matched_terms": sorted(query_terms.intersection(tokenize(row["excerpt"]))),
                "passage_cosine": passage_cosine, "thread_cosine": thread_cosine,
            }
            hits.append({"thread": threads[question_id], "score": score, "evidence": evidence})
        return hits
