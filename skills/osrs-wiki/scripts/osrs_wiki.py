#!/usr/bin/env python3
"""Search the offline Old School RuneScape Wiki.

Primary source: the local SQLite full-text copy (36,733 articles, wikitext).
Fallback: the hosted search API when no local database is present.

    python osrs_wiki.py search "dragon slayer requirements" -n 5
    python osrs_wiki.py page "Dragon Slayer I"          # full wikitext
    python osrs_wiki.py page "Runite bar" --max 5000    # trimmed
    python osrs_wiki.py titles runite --limit 20
    python osrs_wiki.py remote "how do I get runite bars"
    python osrs_wiki.py doctor
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import urllib.parse
import urllib.request

API_CANDIDATES = (
    "https://benzymescripts.xyz",
    "https://osrs-wiki.benzymeshcwge.site",
)
_api_base: str | None = None


def api_base() -> str:
    """Pick the first hosted API that answers /v1/health.

    benzymescripts.xyz is the intended home; the older Cloudflare worker stays as
    a fallback so the skill keeps working while a route is missing. Set
    OSRS_WIKI_API to pin one base and skip the probe.
    """
    global _api_base
    if _api_base:
        return _api_base
    pinned = os.environ.get("OSRS_WIKI_API")
    if pinned:
        _api_base = pinned.rstrip("/")
        return _api_base
    for base in API_CANDIDATES:
        try:
            with urllib.request.urlopen(
                urllib.request.Request(
                    base + "/v1/health", headers={"User-Agent": "osrs-wiki-skill/1.0"}
                ),
                timeout=10,
            ) as resp:
                json.load(resp)
            _api_base = base
            return base
        except Exception:  # noqa: BLE001 - try the next candidate
            continue
    raise SystemExit(
        "No hosted OSRS wiki API answered /v1/health:\n  "
        + "\n  ".join(API_CANDIDATES)
        + "\nSet OSRS_WIKI_API to the base URL that works, or use the local database."
    )


DB_NAME = os.path.join("OSRS-Wiki", "osrs_wiki.db")


def resolve_db() -> str | None:
    """Locate osrs_wiki.db, tolerating the drive letter moving between D: and E:."""
    env = os.environ.get("OSRS_WIKI_DB")
    candidates = [env] if env else []
    home = os.path.expanduser("~")
    candidates += [os.path.join(home, DB_NAME), os.path.join(home, "osrs_wiki.db")]
    for drive in "DEFGHC":
        candidates.append(f"{drive}:\\" + DB_NAME)
        candidates.append(f"{drive}:\\osrs_wiki.db")
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def connect() -> sqlite3.Connection:
    path = resolve_db()
    if not path:
        raise SystemExit(
            "No local OSRS wiki database found.\n"
            "Looked for OSRS-Wiki/osrs_wiki.db on C: D: E: F: G: H: and $OSRS_WIKI_DB.\n"
            "Use `remote` for the hosted API instead."
        )
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def fts_query(raw: str) -> str:
    """Make a natural-language query safe for FTS5 (bare words are ANDed)."""
    cleaned = raw.replace('"', " ").strip()
    if not cleaned:
        raise SystemExit("Empty query.")
    if any(op in cleaned for op in (" OR ", " AND ", " NOT ", '"', "*", ":", "^")):
        return cleaned
    return " ".join(cleaned.split())


def cmd_search(args: argparse.Namespace) -> int:
    con = connect()
    sql = (
        "select title, snippet(pages, 1, '>>', '<<', ' ... ', 26) as snip, "
        "bm25(pages, 10, 1) as rank from pages where pages match ? "
        "order by rank limit ?"
    )
    try:
        rows = con.execute(sql, (fts_query(args.query), args.n)).fetchall()
    except sqlite3.OperationalError as exc:
        print(f"FTS error ({exc}); retrying with all terms quoted.", file=sys.stderr)
        quoted = " ".join(f'"{w}"' for w in args.query.split())
        rows = con.execute(sql, (quoted, args.n)).fetchall()
    if len(rows) < args.n and len(args.query.split()) > 1:
        # AND is precise but misses articles that only share some words; widen once.
        wide = " OR ".join(args.query.replace('"', " ").split())
        try:
            more = con.execute(sql, (wide, args.n)).fetchall()
        except sqlite3.OperationalError:
            more = []
        seen = {r["title"] for r in rows}
        rows += [r for r in more if r["title"] not in seen][: args.n - len(rows)]
    if not rows:
        print(f"No article matches {args.query!r}.")
        return 1
    print(f"{len(rows)} match(es) for {args.query!r}:\n")
    for row in rows:
        print(f"## {row['title']}\n{row['snip']}\n")
    return 0


def cmd_page(args: argparse.Namespace) -> int:
    con = connect()
    row = con.execute(
        "select title, text from pages where title = ? collate nocase", (args.title,)
    ).fetchone()
    if not row:
        row = con.execute(
            "select title, text from pages where title like ? limit 1",
            (f"%{args.title}%",),
        ).fetchone()
    if not row:
        print(f"Article not found: {args.title!r}")
        return 1
    text = row["text"]
    print(f"# {row['title']}  ({len(text)} chars)\n")
    print(text[: args.max])
    if args.max and len(text) > args.max:
        print(f"\n[truncated at {args.max} of {len(text)} chars; raise --max for more]")
    return 0


def cmd_titles(args: argparse.Namespace) -> int:
    con = connect()
    rows = con.execute(
        "select title from pages where title like ? order by title limit ?",
        (f"%{args.pattern}%", args.limit),
    ).fetchall()
    for row in rows:
        print(row["title"])
    if not rows:
        print(f"No titles contain {args.pattern!r}.")
        return 1
    return 0


def http_json(path: str, timeout: int = 25, base: str | None = None) -> dict:
    req = urllib.request.Request(
        (base or api_base()) + path, headers={"User-Agent": "osrs-wiki-skill/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def cmd_remote(args: argparse.Namespace) -> int:
    data = http_json("/v1/search?q=" + urllib.parse.quote(args.query))
    results = data.get("results", [])[: args.n]
    print(f"{data.get('count', len(results))} match(es), {data.get('took_ms')} ms:\n")
    for item in results:
        print(f"## {item['title']} ({item.get('matched')})")
        print(item.get("snippet", "").strip() + "\n")
    return 0 if results else 1


def cmd_page_remote(args: argparse.Namespace) -> int:
    slug = args.title.replace(" ", "_")
    req = urllib.request.Request(
        f"{api_base()}/v1/page?slug={urllib.parse.quote(slug)}",
        headers={"User-Agent": "osrs-wiki-skill/1.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        print(resp.read().decode("utf-8", "replace")[: args.max])
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    path = resolve_db()
    if path:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        count = con.execute("select count(*) from pages").fetchone()[0]
        size = os.path.getsize(path) / (1024 * 1024)
        print(f"local db : {path}  ({size:.0f} MB, {count} pages)")
    else:
        print("local db : not found")
    for base in API_CANDIDATES:
        try:
            health = http_json("/v1/health", timeout=15, base=base)
            print(
                f"api      : {base}  ok={health.get('ok')} "
                f"articles={health.get('articles')}"
            )
        except Exception as exc:  # noqa: BLE001 - doctor should never crash
            print(f"api      : {base}  unreachable ({exc})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline OSRS Wiki search")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("search", help="full-text search the local database")
    p.add_argument("query")
    p.add_argument("-n", type=int, default=5)
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("page", help="print an article's wikitext from the local database")
    p.add_argument("title")
    p.add_argument("--max", type=int, default=8000)
    p.set_defaults(func=cmd_page)

    p = sub.add_parser("titles", help="list article titles containing a substring")
    p.add_argument("pattern")
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_titles)

    p = sub.add_parser("remote", help="search the hosted API instead")
    p.add_argument("query")
    p.add_argument("-n", type=int, default=5)
    p.set_defaults(func=cmd_remote)

    p = sub.add_parser("page-remote", help="fetch an article from the hosted site")
    p.add_argument("title")
    p.add_argument("--max", type=int, default=8000)
    p.set_defaults(func=cmd_page_remote)

    p = sub.add_parser("doctor", help="report database and API status")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
