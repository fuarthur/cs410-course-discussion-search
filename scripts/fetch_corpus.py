"""Rebuild the CS50 discussion excerpts from the public Stack Exchange API."""

import argparse
from datetime import datetime, timezone
import gzip
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
API = "https://api.stackexchange.com/2.3"
SITE = "https://cs50.stackexchange.com"
# Public filter includes question.body, question.answers and answer.body.
QUESTION_FILTER = "!20aKG._8Oscv*6djs8Pgm"
LICENSE_URLS = {
    f"CC BY-SA {version}": f"https://creativecommons.org/licenses/by-sa/{version}/"
    for version in ("2.5", "3.0", "4.0")
}


class PlainText(HTMLParser):
    blocks = {"br", "p", "pre", "li", "ol", "ul", "blockquote", "div", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            self.parts.append(" ")
        elif tag == "img":
            self.parts.extend((" ", dict(attrs).get("alt", ""), " "))

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)


def excerpt(body, limit):
    reader = PlainText()
    reader.feed(body)
    reader.close()
    text = " ".join("".join(reader.parts).split())
    if len(text) <= limit:
        return text
    section = text[:limit - 1]
    boundary = section.rfind(" ")
    if boundary > limit - 75:
        section = section[:boundary]
    return section.rstrip() + "…"


def fetch_page(endpoint, **params):
    params.update(site="cs50", pagesize=100)
    url = f"{API}/{endpoint}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "CS410-Discussion-Search/1.0"})
    with urlopen(req, timeout=40) as response:
        body = response.read()
        if response.headers.get("Content-Encoding", "").lower() == "gzip" or body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        data = json.loads(body)
    if "items" not in data:
        raise ValueError(f"Unexpected API response: {data.get('error_message', 'no items')}")
    if data.get("backoff"):
        time.sleep(data["backoff"])
    return data


def collect_pages(pages):
    questions = {}
    licenses = {}
    for page in range(1, pages + 1):
        response = fetch_page("questions", sort="votes", order="desc", filter=QUESTION_FILTER, page=page)
        batch = response["items"]
        if batch:
            ids = ";".join(str(q["question_id"]) for q in batch)
            # The questions endpoint can omit content_license; /posts supplies it per question.
            meta = fetch_page(f"posts/{ids}", filter="default")
            licenses.update({p["post_id"]: p["content_license"] for p in meta["items"]})
            questions.update({q["question_id"]: q for q in batch})
        if not response["has_more"]:
            break
    return list(questions.values()), licenses


def attribution(post, license_name):
    if license_name not in LICENSE_URLS:
        raise ValueError(f"Missing or unsupported content license: {license_name!r}")
    return {
        "author": unescape(post["owner"]["display_name"]),
        "author_url": post["owner"].get("link"),
        "date": datetime.fromtimestamp(post["creation_date"], timezone.utc).date().isoformat(),
        "license": license_name,
        "license_url": LICENSE_URLS[license_name],
        "score": post["score"],
    }


def build_threads(questions, licenses):
    threads = []
    for q in questions:
        qid = q["question_id"]
        responses = q.get("answers", [])
        if len(responses) != q["answer_count"]:
            raise ValueError(f"Question {qid}: incomplete set of API replies.")
        if not responses:
            continue
        answers = []
        for a in responses:
            if a["question_id"] != qid:
                raise ValueError(f"Answer {a['answer_id']} belongs to another question.")
            aid = a["answer_id"]
            answers.append({
                "answer_id": aid, "question_id": qid, "excerpt": excerpt(a["body"], 1800),
                "source_url": f"{SITE}/a/{aid}", "is_accepted": a["is_accepted"],
                **attribution(a, a.get("content_license")),
            })
        answers.sort(key=lambda a: (not a["is_accepted"], -a["score"], a["answer_id"]))
        threads.append({
            "question_id": qid, "title": unescape(q["title"]), "tags": q["tags"],
            "question_excerpt": excerpt(q["body"], 1000), "source_url": f"{SITE}/q/{qid}",
            **attribution(q, licenses[qid]), "answer": answers[0], "answers": answers,
        })
    return sorted(threads, key=lambda t: t["question_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=2, help="Question pages, 100 questions per page")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "threads.json")
    args = parser.parse_args()
    if not 1 <= args.pages <= 25:
        parser.error("--pages must be between 1 and the anonymous API limit of 25")
    result = build_threads(*collect_pages(args.pages))
    if not result:
        raise ValueError("No answered questions returned; preserving the existing corpus.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        staged = Path(handle.name)
    staged.replace(args.output)
    print(f"Wrote {len(result)} threads and {sum(len(t['answers']) for t in result)} replies to {args.output}")


if __name__ == "__main__":
    main()
