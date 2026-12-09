---
name: osrs-wiki
description: Look up Old School RuneScape game facts in a full offline copy of the OSRS Wiki (36,733 articles, wikitext, SQLite full-text search) or the hosted search API when no local copy exists. Use for quest requirements and walkthroughs, item and monster stats, drop tables, shops, prices, training and money-making methods, diaries, clues, minigames, release dates and update history.
tags: [osrs, runescape, wiki, search, sqlite, reference]
category: reference
version: 1.1.0
author: Benzymee
homepage: https://github.com/Benzymee/Offline-OSRS-WIKI-RAG
---

# OSRS Wiki lookup

The wiki is the source of truth for game facts. Do not answer OSRS numbers from memory: look them up, then quote.

Two sources, same corpus:

| Source | Use when | What you get |
| --- | --- | --- |
| Local SQLite (`OSRS-Wiki/osrs_wiki.db`) | Normal case | Instant, offline, full wikitext including infobox numbers and drop tables |
| Hosted API (`https://benzymescripts.xyz/v1`) | No local database, or the article is missing locally | Cleaned article text and search snippets, served from the archive stored on the VPS |

## 1. Check the local database first

Run the bundled tool (`scripts/osrs_wiki.py`, next to this file) with plain `python` — it needs only the standard library:

```bash
python scripts/osrs_wiki.py doctor                      # where is the db, is the API up
python scripts/osrs_wiki.py search "dragon slayer requirements" -n 5
python scripts/osrs_wiki.py page "Dragon Slayer I" --max 6000
python scripts/osrs_wiki.py titles runite --limit 25
```

- `doctor` resolves the database, which has moved between drive letters before: it honours `$OSRS_WIKI_DB`, then `~/OSRS-Wiki/osrs_wiki.db`, then `OSRS-Wiki/osrs_wiki.db` and `osrs_wiki.db` at the root of C: through H:.
- `search` is FTS5 over `pages(title, text)` with a porter tokenizer and title weighted 10:1. Bare words are ANDed (so `train` also matches `training`); it widens to OR automatically when AND finds fewer than `-n` results. FTS syntax works too: `"rune plate" OR "rune platebody"`, `dragon*`, `NEAR`.
- `page` returns the article's raw wikitext — the whole point, because infobox fields, `{{DropsLine}}` rows and coin amounts survive there. It is often 20k-40k characters: use `--max` and read the part you need rather than dumping it into context.
- `titles` is the fast way to find the exact article name when you know roughly what it is called (`titles "barrows"`, `titles "quest/requirements"`).

## 2. Fall back to the hosted API

No local database (fresh machine, other laptop, cloud agent)? Use the deployed site:

```bash
python scripts/osrs_wiki.py remote "where do I get runite bars" -n 5
python scripts/osrs_wiki.py page-remote "Runite bar" --max 4000
```

Raw endpoints, if you would rather use plain HTTP:

```text
GET https://benzymescripts.xyz/v1/health
GET https://benzymescripts.xyz/v1/search?q=runite+bar
GET https://benzymescripts.xyz/v1/page?slug=Runite_bar
```

The tool probes `/v1/health` on `benzymescripts.xyz` first and falls back to the older Cloudflare worker (`osrs-wiki.benzymeshcwge.site`) when the route is missing. The archive behind `benzymescripts.xyz` is the same one this skill reads locally: `/opt/osrs-wiki/docs` on server1, served by `osrs-wiki-api.service` on 127.0.0.1:8799 and proxied at `/v1/`. Pin one base with the `OSRS_WIKI_API` environment variable, and check both with `doctor`.

`/v1/search` returns `title`, `slug`, `url`, `matched` (`title` or `text`), `snippet` and `took_ms`; the first call of the day can take 1-2 s while the index warms. Slugs are the article title with spaces replaced by underscores. The readable site is https://benzymee.github.io/Offline-OSRS-WIKI-RAG/.

## 3. Reading wikitext without being fooled by it

The text edition strips templates; the wikitext does not. So:

- `{{Infobox Item ... |examine = ... |weight = ...}}` — exact stats, values, release dates, quest flags. This is the most reliable place for numbers.
- `{{DropsLine|name=...|quantity=...|rarity=...}}` and `{{DropsLineReward|...}}` — drop tables, including `rarity = 1/512`.
- `[[Target|shown text]]` — links; read the shown text. `[[File:...]]` and `[[Category:...]]` carry no information.
- `{{plink|Item}}`, `{{Coins|12345}}`, `{{NoCoins|...}}` — item and money formatting; the value is inside.
- Tables are `{| ... |}` with `|` cells and `|-` row breaks; quest requirement tables are the authoritative requirement list.
- `==Transcript==` and `==Dialogue==` sections are usually noise unless the question is about dialogue.
- Articles named `Money making guide/...` are step-by-step profit methods, not general facts.

Prefer the specific article over a broad one: `Slayer task/Red dragons` over `Slayer`, `Runite bar` over `Smithing`.

## 4. Reporting

Answer with the fact plus where it came from (`Runite bar`, `Dragon Slayer I`), and give exact numbers rather than "about". If the wiki and the player's own state disagree (levels, quest points), the client state wins — the wiki is a snapshot.

Wiki text is CC BY-NC-SA 3.0: quote what you need and attribute the OSRS Wiki; do not republish whole articles.

## Troubleshooting

- `No local OSRS wiki database found` — point `OSRS_WIKI_DB` at the file, or use `remote` / `page-remote`.
- `FTS error ... syntax` — the query had an unbalanced quote or FTS operator; the tool retries with terms quoted.
- Article exists on the site but not locally — the local copy is a snapshot; use `page-remote`, and rebuild the database from https://github.com/Benzymee/Offline-OSRS-WIKI-RAG when it matters.
