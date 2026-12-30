# Lease Evidence Retrieval

Find the lease language a reader can see on a given date. Ask up to 25 questions at once and get exact quotes, source IDs and effective dates. The search selects the applicable amendment and checks access before ranking excerpts.

## Try the offline skill

Run the fictional example with Python 3.11+ and SQLite 3.25+. It uses only the standard library and an in-memory database. No API key or network connection is needed.

```sh
git clone --depth 1 https://github.com/D33Ai/lease-evidence-retrieval.git
cd lease-evidence-retrieval
python3 skills/lease-evidence-retrieval/scripts/search.py --demo
```

| Question | What the example returns |
| --- | --- |
| How much does base rent increase? | **O4** · “Base rent increases by 3% each January.” |
| Who pays for roof repairs and inspection? | **O5** · The owner pays for repairs. The script flags `inspection` as missing from the quote. |
| Is the deposit waived? | **Abstain** · No supporting excerpt in this scope. |

**Use with an agent.** Copy the entire [lease-evidence-retrieval folder](skills/lease-evidence-retrieval) into your agent’s skills directory. Keep the scripts and example alongside [SKILL.md](skills/lease-evidence-retrieval/SKILL.md). Try “Run the lease evidence demo. Cite each supported answer and flag anything the quotes leave unresolved.”

**Use your own data.** Adapt the [sample JSON](skills/lease-evidence-retrieval/assets/example.json) outside the repository, following the [input rules](skills/lease-evidence-retrieval/SKILL.md#run-the-search). Supply a trusted membership snapshot and revision history. Choose a file or standard input.

```sh
python3 skills/lease-evidence-retrieval/scripts/search.py --input /path/to/request.json
python3 skills/lease-evidence-retrieval/scripts/search.py --input - < /path/to/request.json
```

Results follow question order. Each contains candidate citations or an abstention. Missing query terms help identify gaps, but a word match alone cannot establish the answer. Invalid input exits with code 2 and no partial results.

**Privacy boundary.** The local operator controls the data and can read the whole file. The script trusts the supplied identity, memberships and date. For a multi-user corpus, run the CLI in a trusted service that authenticates the reader and controls the export. Give an approved agent only the permitted results. Never let the agent read the multi-user corpus or choose the scope. Keep private inputs and outputs out of source control. Results can include exact lease text and words from the questions.

## Reproduce the benchmark

An analyst asks how much base rent increases each year. The lease says **3%**. A restricted negotiation note mentions **4%** and matches more words in the question. A search that takes the first hit and then checks permissions returns nothing. Searching only the clauses the analyst can read brings back the lease.

The original experiment uses 11 invented records, two workspaces and 14 labeled questions. Run the comparison and tests from the repository root.

```sh
python3 evaluate.py
python3 -m unittest -v
```

[Retrieval code](retrieval.py) · [Synthetic records](fixtures.py) · [Questions and scoring](evaluate.py) · [Retrieval tests](test_retrieval.py) · [Skill tests](test_skill.py)

## What changed when we moved the filter?

Each method returns one source ID or abstains. Both use the same word overlap score and the same rules for access and effective dates. The global comparison runs only on the hard-coded fixtures.

| Order of operations | Correct first source | Correct abstentions |
| --- | ---: | ---: |
| Rank all records, keep one, then filter | 4/10 | 4/4 |
| Filter in SQL, then rank eligible records | 9/10 | 4/4 |

Increasing the global shortlist closed the gap on this small example.

| Candidates kept before filtering | 1 | 2 | 3 | 4 | 5 | 6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Correct first source out of 10 | 4 | 6 | 7 | 9 | 9 | 9 |

**Why still filter first?** A four-record shortlist worked here. Another workspace could add enough close matches to push the right clause out again. Filtering in SQL keeps those rows away from the Python ranker. One test adds 100 matching records to a separate workspace and checks that the result stays identical.

## Two places order matters

1. **Select the applicable revision.** Use current membership for the requested workspace and asset. Within that scope, take the latest version of each clause effective on or before the requested date. A restricted amendment must suppress the older wording, even when the reader cannot see the amendment.
2. **Rank only visible evidence.** Check the current role for that asset. Count distinct matching words, use the source ID to break ties and return the exact text with its effective date. No matching terms means no result.

## Where it falls short

“Can I extend my tenancy?” misses the renewal clause because the two share no search terms. The roof clause covers repairs but says nothing about inspections. Finding the expected source can still leave part of a question unanswered.

The questions were designed to expose these cases. The scores describe these fixtures only. The example assumes a trusted caller supplies the reader identity and permitted date. Anyone with direct access to the local database can read every fixture. A deployed service would need authenticated identity, a policy for historical access and an independent check of those controls. A useful next experiment would compare lexical and semantic ranking on held-out paraphrases while keeping the same access tests.

*This standalone example was created with AI coding assistance using fictional data.*
