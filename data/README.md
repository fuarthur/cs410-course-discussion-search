# CS50 discussion collection

The snapshot contains 198 public questions and 402 linked answers from CS50 Stack Exchange. The questions were posted between May 12, 2014 and September 20, 2023. Some advice concerns older assignments and software, including the CS50 Appliance.

## Selection and extraction

On December 1, 2026, the first two pages of questions sorted by descending votes returned 200 distinct question IDs. Two had no answers and were excluded. Every answer returned for the remaining 198 questions is included. The collection favors older, highly voted discussions and does not represent the frequency of questions in a current course.

- [Questions, page 1](https://api.stackexchange.com/2.3/questions?site=cs50&sort=votes&order=desc&pagesize=100&filter=!20aKG._8Oscv*6djs8Pgm&page=1) and [page 2](https://api.stackexchange.com/2.3/questions?site=cs50&sort=votes&order=desc&pagesize=100&filter=!20aKG._8Oscv*6djs8Pgm&page=2) supply question bodies, associated answers, scores, author details, dates and identifiers.
- [The posts endpoint](https://api.stackexchange.com/docs/posts-by-ids) supplies a license for each question. The question endpoint sometimes omits that field. Answer licenses come from the individual answer objects.
- The importer decodes HTML entities, removes HTML formatting, keeps text and inline image descriptions, and collapses whitespace. Questions are shortened to 1,000 characters and answers to 1,800, at a word boundary where possible. Follow the source link for the complete post and original formatting.
- Every entry links to its original post and its author's public profile where available. Five entries are from deleted accounts. Their display names remain as reported by the API and their profile URLs are null. Instructor and TA roles are not supplied by this source.

Each thread stores the question ID, title, tags, question excerpt, posting date in UTC and attribution. The `answers` list puts the accepted answer first when present, then sorts by score with answer ID as a stable tie-breaker. `answer` is a copy of the first item for clients displaying one reply. There are 402 distinct answer IDs.

## Rebuild

From the project root, run:

```sh
python3 scripts/fetch_corpus.py --output /tmp/cs50-threads-new.json
```

The command uses two question pages by default. It needs internet access and no API key. Fetched records pass a question–answer count and ID check before the output is replaced. Voting, edits and deleted posts can change later snapshots. The bundled file fixes the collection used for the project evaluation.

## Attribution

Question and answer excerpts are adapted from the linked posts on CS50 Stack Exchange. Each entry names its original author and links the license supplied for that particular post. Of the 600 distinct excerpts, 511 use [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) and 89 use [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Each adapted excerpt is distributed under its original license. Attribution and links travel with the JSON.
