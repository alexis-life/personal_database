#!/usr/bin/env python3
"""
Sync Dimoo, Pop Cube, movie, and restaurant data from Obsidian vault to dashboard JSON files.
Run from the repo root: python3 sync_from_obsidian.py
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VAULT      = Path(os.environ["OBSIDIAN_VAULT"]) if os.environ.get("OBSIDIAN_VAULT") \
             else Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/personal"
DIMOOS_DIR  = VAULT / "atlas/cards/dimoos"
POP_CUBES_FILE = VAULT / "atlas/cards/pop cubes.md"
POP_CUBES_DIR  = VAULT / "atlas/cards/pop cubes"
MOVIES_DIR  = VAULT / "atlas/cards/movies"
REST_DIR    = VAULT / "atlas/cards/restaurants"
DESSERT_DIR = VAULT / "atlas/cards/dessert shop"
OPTCG_DIR   = VAULT / "atlas/cards/op tcg cards"
PLAYING_DIR = VAULT / "atlas/cards/playing cards"
OUT_DIR    = Path(__file__).parent

# ── Shared helpers ────────────────────────────────────────────────────────────

def parse_frontmatter(filepath):
    """Parse Dataview inline frontmatter (key:: value lines at top of file)."""
    fields = {}
    with open(filepath, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                break
            m = re.match(r"^([\w]+)::\s*(.*)$", line)
            if m:
                fields[m.group(1)] = m.group(2).strip()
            elif not fields:
                continue
            else:
                break
    return fields


def to_iso_date(d):
    """Convert YYYY.MM.DD → YYYY-MM-DD."""
    return d.replace(".", "-") if d else ""


def _completeness(record):
    """Count non-empty fields, used to pick the "best" entry among duplicates."""
    count = 0
    for v in record.values():
        if isinstance(v, (list, tuple)):
            count += 1 if v else 0
        elif v not in (None, ""):
            count += 1
    return count


def dedupe_entries(entries, key_fields, label):
    """Collapse entries that share the same key_fields (e.g. title+watch_date)
    down to one, keeping the most complete record. This happens when multiple
    devices (Mac/PC/NAS) independently sync the same vault and a stray
    duplicate note briefly exists on one of their copies — rather than
    silently shipping N near-identical rows to the live dashboard, keep the
    best one and log what got collapsed."""
    groups = {}
    for e in entries:
        groups.setdefault(tuple(e.get(k) for k in key_fields), []).append(e)

    result = []
    for key, group in groups.items():
        if len(group) > 1:
            best = max(group, key=_completeness)
            print(f"  dedup: {label} {key} had {len(group)} matching entries, keeping most complete one")
            result.append(best)
        else:
            result.append(group[0])
    return result


# ── Dimoo ─────────────────────────────────────────────────────────────────────

MONTHS = {
    "january":1,"february":2,"march":3,"april":4,"may":5,"june":6,
    "july":7,"august":8,"september":9,"october":10,"november":11,"december":12
}

def parse_dimoo_date(s):
    """Convert 'april 11, 2025' → '04/11/2025', pass 'n/a' through."""
    if not s:
        return "n/a"
    s = s.strip().lower().replace(",", "")
    if s in ("n/a", ""):
        return "n/a"
    parts = s.split()
    if len(parts) == 3 and parts[0] in MONTHS:
        try:
            return f"{MONTHS[parts[0]]:02d}/{int(parts[1]):02d}/{parts[2]}"
        except (ValueError, IndexError):
            pass
    return "n/a"


def extract_inline_fields(cell_text):
    """Extract all (key:: value) patterns from a table cell string.

    Value may itself contain one level of parens (e.g. "cosmos (yasin)"),
    so the value pattern allows a single nested (...) group before the
    field's own closing paren.
    """
    return {
        m.group(1): m.group(2).strip()
        for m in re.finditer(r"\((\w+)::\s*((?:[^()]|\([^()]*\))*)\)", cell_text)
    }


def load_dimoos():
    dimoos = []

    for f in sorted(DIMOOS_DIR.glob("*.md")):
        fm = parse_frontmatter(f)
        file_series = fm.get("series_name", "").strip()
        is_misc = f.name.startswith("00 -")

        # Extract YYYY.MM date prefix from filename (e.g. "2022.05 - go on an outing.md" → "2022.05")
        # Misc file ("00 - misc dimoos.md") gets "9999.99" to sort last
        if is_misc:
            series_date = "9999.99"
        else:
            date_m = re.match(r"^(\d{4}\.\d{2})", f.name)
            series_date = date_m.group(1) if date_m else "9999.98"

        with open(f, encoding="utf-8") as fh:
            lines = fh.readlines()

        in_table = False
        for line in lines:
            line = line.rstrip("\n")

            # Detect table start
            if line.startswith("|") and "---" in line:
                in_table = True
                continue
            if not line.startswith("|"):
                in_table = False
                continue
            if not in_table:
                # Still try data rows even before separator (header already handled)
                pass

            # Skip separator rows
            if re.search(r"\|[-\s|]+\|", line):
                continue

            # Extract all inline fields from the full row
            fields = extract_inline_fields(line)
            if not fields:
                continue

            name = fields.get("name", "").strip()
            if not name:
                continue

            # Combine who + who_dup_* for multiple sources
            who_parts = [fields.get("who", "")]
            for k, v in sorted(fields.items()):
                if k.startswith("who_dup") and v and v != "n/a":
                    who_parts.append(v)
            who = "; ".join(p for p in who_parts if p and p != "n/a") or "n/a"

            # Files where each row has its own inline (series:: value)
            INLINE_SERIES_FILES = {"pop beans"}
            if is_misc:
                group  = "misc dimoos"
                series = fields.get("series", "misc dimoos")
            elif file_series in INLINE_SERIES_FILES:
                group  = file_series
                series = fields.get("series", file_series)
            else:
                group  = file_series
                series = file_series

            dimoos.append({
                "name":          name,
                "type":          fields.get("type", ""),
                "series":        series,
                "group":         group,
                "series_date":   series_date,
                "number":        fields.get("num", "?"),
                "owned":         fields.get("owned", "no"),
                "how":           fields.get("how", "n/a"),
                "who":           who,
                "purchase_date": parse_dimoo_date(fields.get("date", "n/a")),
            })

    dimoos.sort(key=lambda d: d["series_date"])
    return dimoos


# ── Pop Cubes ─────────────────────────────────────────────────────────────────

def _pop_cube_source_files():
    """Return Pop Cube Obsidian notes, or None if the collection hasn't been
    written yet. Supports a single note (`atlas/cards/pop cubes.md`) and/or a
    folder of series notes (`atlas/cards/pop cubes/*.md`)."""
    files = []
    if POP_CUBES_FILE.is_file():
        files.append(POP_CUBES_FILE)
    if POP_CUBES_DIR.is_dir():
        files.extend(sorted(POP_CUBES_DIR.glob("*.md")))
    return files or None


def _parse_pop_cube_file(filepath):
    cubes = []
    fm = parse_frontmatter(filepath)
    file_series = fm.get("series_name", "").strip()

    with open(filepath, encoding="utf-8") as fh:
        lines = fh.readlines()

    for line in lines:
        line = line.rstrip("\n")
        if re.search(r"\|[-\s|]+\|", line):
            continue
        if not line.startswith("|"):
            continue

        fields = extract_inline_fields(line)
        if not fields:
            continue

        name = fields.get("name", "").strip()
        if not name:
            continue

        owned = fields.get("owned", "yes").strip().lower() or "yes"
        if owned != "yes":
            continue

        who_parts = [fields.get("who", "")]
        for k, v in sorted(fields.items()):
            if k.startswith("who_dup") and v and v != "n/a":
                who_parts.append(v)
        who = "; ".join(p for p in who_parts if p and p != "n/a")

        series = fields.get("series", "").strip() or file_series or "pop cubes"

        cubes.append({
            "name":          name,
            "series":        series,
            "owned":         "yes",
            "how":           fields.get("how", "n/a") or "n/a",
            "who":           who,
            "purchase_date": parse_dimoo_date(fields.get("date", "n/a")),
        })
    return cubes


def load_pop_cubes():
    """Load owned Pop Cubes from Obsidian. Returns None when the source note
    is missing so a NAS sync cannot wipe the seeded pop_cubes.json."""
    files = _pop_cube_source_files()
    if files is None:
        return None

    cubes = []
    for f in files:
        cubes.extend(_parse_pop_cube_file(f))
    return cubes


# ── Movies ────────────────────────────────────────────────────────────────────

TMDB_READ_TOKEN = os.environ.get("TMDB_READ_TOKEN")


def load_imdb_cache():
    """Load title+year -> imdb_id from the existing movies.json so repeat
    syncs don't re-query TMDb for movies we've already resolved."""
    cache = {}
    existing = OUT_DIR / "movies.json"
    if not existing.exists():
        return cache
    try:
        with open(existing, encoding="utf-8") as f:
            for m in json.load(f):
                if m.get("imdb_id"):
                    cache[(m.get("title", ""), m.get("year"))] = m["imdb_id"]
    except (json.JSONDecodeError, OSError):
        pass
    return cache


def _tmdb_get(path, params):
    url = "https://api.themoviedb.org/3" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TMDB_READ_TOKEN}"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def fetch_imdb_id(title, year):
    """Look up a movie's IMDb ID via TMDb (search by title/year, then read
    the matched movie's external IDs). Returns '' on any failure (no token
    configured, network error, or no match) so a bad lookup never breaks
    the sync."""
    if not TMDB_READ_TOKEN:
        return ""
    try:
        params = {"query": title}
        if year:
            params["year"] = str(year)
        results = _tmdb_get("/search/movie", params).get("results", [])
        if not results:
            return ""
        tmdb_id = results[0]["id"]
        return _tmdb_get(f"/movie/{tmdb_id}/external_ids", None).get("imdb_id", "") or ""
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError):
        return ""


def load_movies():
    movies = []
    imdb_cache = load_imdb_cache()

    for year_dir in sorted(MOVIES_DIR.iterdir()):
        if not year_dir.is_dir():
            continue
        for f in sorted(year_dir.glob("*.md")):
            fm = parse_frontmatter(f)
            if not fm.get("movie_name"):
                continue

            raw_name = fm["movie_name"]
            year_match = re.search(r"\((\d{4})\)\s*$", raw_name)
            release_year = int(year_match.group(1)) if year_match else None
            title = re.sub(r"\s*\(\d{4}\)\s*$", "", raw_name).strip()

            try:
                rating = int(fm.get("rating", ""))
            except (ValueError, TypeError):
                rating = None

            genres = re.findall(r"#genre/(\S+)", fm.get("tags", ""))

            # Manual override (imdb_id:: tt1234567 in the note) always wins;
            # otherwise reuse a cached lookup, otherwise query TMDb.
            imdb_id = fm.get("imdb_id", "").strip()
            if not imdb_id:
                imdb_id = imdb_cache.get((title, release_year), "")
            if not imdb_id:
                imdb_id = fetch_imdb_id(title, release_year)

            movies.append({
                "title":      title,
                "year":       release_year,
                "watch_date": to_iso_date(fm.get("watch_date", "")),
                "location":   fm.get("location", ""),
                "people":     fm.get("people", ""),
                "rating":     rating,
                "overall":    fm.get("overall", ""),
                "genres":     genres,
                "imdb_id":    imdb_id,
            })

    movies = dedupe_entries(movies, ("title", "watch_date"), "movie")
    movies.sort(key=lambda m: m.get("watch_date") or "")
    return movies


# ── Restaurants ───────────────────────────────────────────────────────────────

def load_restaurants():
    restaurants = []
    for year_dir in sorted(REST_DIR.iterdir()):
        if not year_dir.is_dir():
            continue
        for f in sorted(year_dir.glob("*.md")):
            fm = parse_frontmatter(f)
            if not fm.get("restaurant_name"):
                continue

            # Extract cuisine from tags:: field (e.g. "#cuisine/japanese")
            cuisine = ""
            tags_raw = fm.get("tags", "")
            m = re.search(r"#cuisine/(\S+)", tags_raw)
            if m:
                cuisine = m.group(1).lower()

            restaurants.append({
                "name":         fm.get("restaurant_name", ""),
                "date":         to_iso_date(fm.get("date", "")),
                "location":     fm.get("location", ""),
                "people":       fm.get("people", ""),
                "would_return": fm.get("would_return", ""),
                "return_visit": fm.get("return_visit", ""),
                "cuisine":      cuisine,
                "food":         fm.get("food", ""),
                "service":      fm.get("service", ""),
                "atmosphere":   fm.get("atmosphere", ""),
                "value":        fm.get("value", ""),
                "overall":      fm.get("overall", ""),
            })

    restaurants = dedupe_entries(restaurants, ("name", "date"), "restaurant")
    restaurants.sort(key=lambda r: r.get("date") or "")
    return restaurants


# ── Dessert Shops ─────────────────────────────────────────────────────────────

def load_dessert_shops():
    shops = []
    for year_dir in sorted(DESSERT_DIR.iterdir()):
        if not year_dir.is_dir():
            continue
        for f in sorted(year_dir.glob("*.md")):
            fm = parse_frontmatter(f)
            if not fm.get("shop_name"):
                continue

            tags_raw = fm.get("tags", "")
            types  = [t.lower() for t in re.findall(r"#type/(\S+)",  tags_raw)]
            styles = [s.lower() for s in re.findall(r"#style/(\S+)", tags_raw)]
            visit_m = re.search(r"#visit/(\S+)", tags_raw)
            visit_type = visit_m.group(1).lower() if visit_m else ""

            shops.append({
                "name":         fm.get("shop_name", ""),
                "date":         to_iso_date(fm.get("date", "")),
                "location":     fm.get("location", ""),
                "people":       fm.get("people", ""),
                "would_return": fm.get("would_return", ""),
                "return_visit": fm.get("return_visit", ""),
                "type":         ", ".join(types),
                "style":        ", ".join(styles),
                "visit_type":   visit_type,
                "food":         fm.get("food", ""),
                "service":      fm.get("service", ""),
                "atmosphere":   fm.get("atmosphere", ""),
                "value":        fm.get("value", ""),
                "overall":      fm.get("overall", ""),
            })

    shops.sort(key=lambda s: s.get("date") or "")
    return shops


# ── OP TCG ────────────────────────────────────────────────────────────────────

def load_optcg():
    cards = []
    for f in sorted(OPTCG_DIR.glob("*.md")):
        fm       = parse_frontmatter(f)
        set_name = fm.get("series_name", f.stem).strip()
        is_don   = "don" in set_name.lower()

        with open(f, encoding="utf-8") as fh:
            lines = fh.readlines()

        current_owner = None
        in_table      = False
        for line in lines:
            line    = line.rstrip("\n")
            stripped = line.strip()

            # Owner section headers (### alexis / ### jordan)
            if stripped.startswith("### "):
                header = stripped[4:].lower()
                if "alexis" in header:
                    current_owner = "alexis"
                elif "jordan" in header:
                    current_owner = "jordan"
                in_table = False
                continue

            # Separator row → entering table
            if re.search(r"\|[-\s|]+\|", line):
                in_table = True
                continue

            if not line.startswith("|"):
                in_table = False
                continue

            fields = extract_inline_fields(line)
            if not fields or current_owner is None:
                continue

            name = fields.get("name", "").strip()
            if not name:
                continue

            try:
                count = int(fields.get("count", 1))
            except (ValueError, TypeError):
                count = 1

            cards.append({
                "set":        set_name,
                "is_don":     is_don,
                "owner":      current_owner,
                "count":      count,
                "region":     fields.get("region", "").lower(),
                "name":       name,
                "rarity":     fields.get("rarity", "").lower(),
                "number":     fields.get("number", ""),
                "alt":        fields.get("alt", ""),
                "sp":         fields.get("sp", ""),
                "color":      fields.get("color", "").lower(),
                "foil":       fields.get("foil", ""),
                "gold":       fields.get("gold", ""),
                "source_set": fields.get("set", ""),
                "date":       parse_dimoo_date(fields.get("date", "")),
            })
    return cards


# ── Playing Cards ──────────────────────────────────────────────────────────────

def load_playing_cards():
    cards = []
    # Files whose cards get grouped under a special sidebar filter instead of
    # their own brand entry — grouping follows the source file, not the brand
    # string, so adding a new brand row to misc.md just works.
    GROUP_FILES = {"misc": "misc", "cardmafia": "cardmafia"}

    for f in sorted(PLAYING_DIR.glob("*.md")):
        fm         = parse_frontmatter(f)
        file_brand = fm.get("brand", "").strip()
        group      = GROUP_FILES.get(f.stem, "")

        with open(f, encoding="utf-8") as fh:
            lines = fh.readlines()

        for line in lines:
            line = line.rstrip("\n")
            if re.search(r"\|[-\s|]+\|", line):
                continue
            if not line.startswith("|"):
                continue
            fields = extract_inline_fields(line)
            if not fields:
                continue
            name = fields.get("name", "").strip()
            if not name:
                continue
            brand = fields.get("brand", file_brand).strip() or file_brand
            cards.append({
                "brand": brand,
                "name":  name,
                "date":  parse_dimoo_date(fields.get("date", "")),
                "group": group,
            })
    return cards


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    dimoos = load_dimoos()
    with open(OUT_DIR / "dimoos.json", "w", encoding="utf-8") as f:
        json.dump(dimoos, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(dimoos)} dimoos → dimoos.json")

    pop_cubes = load_pop_cubes()
    if pop_cubes is None:
        print("Pop cubes note not found, leaving pop_cubes.json unchanged")
    else:
        with open(OUT_DIR / "pop_cubes.json", "w", encoding="utf-8") as f:
            json.dump(pop_cubes, f, ensure_ascii=False, indent=2)
        print(f"Wrote {len(pop_cubes)} pop cubes → pop_cubes.json")

    movies = load_movies()
    with open(OUT_DIR / "movies.json", "w", encoding="utf-8") as f:
        json.dump(movies, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(movies)} movies → movies.json")

    restaurants = load_restaurants()
    with open(OUT_DIR / "restaurants.json", "w", encoding="utf-8") as f:
        json.dump(restaurants, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(restaurants)} restaurants → restaurants.json")

    dessert_shops = load_dessert_shops()
    with open(OUT_DIR / "dessert_shops.json", "w", encoding="utf-8") as f:
        json.dump(dessert_shops, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(dessert_shops)} dessert shops → dessert_shops.json")

    optcg = load_optcg()
    with open(OUT_DIR / "optcg.json", "w", encoding="utf-8") as f:
        json.dump(optcg, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(optcg)} OP TCG cards → optcg.json")

    playing = load_playing_cards()
    with open(OUT_DIR / "playing_cards.json", "w", encoding="utf-8") as f:
        json.dump(playing, f, ensure_ascii=False, indent=2)
    print(f"Wrote {len(playing)} playing cards → playing_cards.json")

    with open(OUT_DIR / "meta.json", "w", encoding="utf-8") as f:
        json.dump({"synced_at": datetime.now(timezone.utc).isoformat()}, f, indent=2)
