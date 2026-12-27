# Course Discussion Search

CS410 Text Information Systems final project · University of Illinois Urbana-Champaign · Fall 2026

Search 198 public CS50 Stack Exchange discussions and 402 replies. The tool finds discussions by keywords or meaning, shows the matching passage in a reply, and links to the original post.

## Project presentation

[Project presentation (Illinois MediaSpace)](https://mediaspace.illinois.edu/media/t/1_n49sgymi)

## Try it offline

1. [Download the project ZIP](https://github.com/fuarthur/cs410-course-discussion-search/releases/download/v2.0.0/CS410_Discussion_Search_Final_v2_Slim.zip) and extract it.
2. Open `CS410_Search_Offline_v2.html` in a current desktop browser. The search model and data are bundled. The first semantic search may take a moment while the model starts.
3. In **Compare**, search for `autograder abruptly stops processing`. Compare BM25 with Semantic. Semantic finds the [check50 discussion about unexpected end of input](https://cs50.stackexchange.com/q/1032) first.
4. In **Search**, choose **Answer passages**, then try the Hello.c filename example. The result shows the matching excerpt and links to [the reply about capitalization](https://cs50.stackexchange.com/a/12427).

## Run the Python version

Use Python 3.12 and run these commands from the project folder.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

In Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\python.exe` for the last two commands. Open <http://127.0.0.1:8765> and press Ctrl+C to stop the service. Installation downloads Python dependencies. Search runs locally using the bundled data and model.

## How it works

The app compares TF-IDF, BM25, MiniLM semantic search, reciprocal rank fusion, and a method that searches 1,153 passages across all replies. The [implementation notes](docs/implementation.md) describe the index, ranking rules, and how results link back to the original replies. [Data and attribution](data/README.md), [model details](models/README.md), and [the offline build](portable/README.md) document the shipped assets.

## Results

| Evaluation | What the results show |
| --- | --- |
| 40 fixed queries | Answer passages scored 0.9034 nDCG@10 and whole-thread semantic search scored 0.9012. This metric rewards placing relevant results near the top. The 95% interval for the difference was −0.0250 to +0.0311. |
| 115 titles with accepted answers | Hybrid search ranked the accepted reply first for 42 titles. The ranker used reply excerpts without acceptance flags. |
| 40 community-linked duplicate titles | Hybrid found the original thread in the first five results for 28 titles. The titles came from outside the indexed collection and linked to 25 distinct target threads. |

The first study used model-generated relevance labels. Independent human ratings were planned but were not collected. The other two studies use historical links and acceptance decisions from the forum. Open **Evaluation** in the app to inspect example rankings and source links. The app reads the same [recorded benchmark data](web/benchmark.json) in both editions.

### Replay the duplicate-title study

After installing the Python dependencies, run these commands from the project folder.

```sh
.venv/bin/python -m scripts.replay_duplicates
.venv/bin/python -m unittest discover -s tests -v
```

The first command checks the collection and linked question IDs, then runs all five methods on the 40 titles. It prints the top-five counts. It exits with an error if a count or the rank of the first linked thread differs from the recorded Python run. The [browser edition](portable/README.md) can order close matches differently.

The second command checks that the terminal credits the reply it quotes, even when a different reply appears first in the archive. Both checks run offline and leave the data intact.
