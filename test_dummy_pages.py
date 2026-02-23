#!/usr/bin/env python3
"""
Standalone test for the dummy Wikipedia pages we added to the bz2 dump.

Mirrors the logic that DistRedirectsTest (Scala/JUnit) uses:
  - Reads the bz2 dump via XMLSource
  - Filters pages in Namespace.Main (ns=0) and Namespace.Template (ns=10)
  - Builds a redirect map (source title -> target title)
  - Validates:
      1. All 9 pages are present
      2. Exactly 4 redirect pages exist (2 template + 2 main)
      3. Redirect targets resolve to known non-redirect pages
      4. Non-redirect pages have actual wikitext content

Namespaces (matches MediaWiki / DBpedia):
  ns=0   -> Main article namespace
  ns=10  -> Template namespace
"""

import bz2
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict

DUMP = Path("extraction/src/test/resources/data/enwiki/20160407/"
            "enwiki-20160407-pages-articles-multistream.xml.bz2")

NS_MAIN     = 0
NS_TEMPLATE = 10
MW_NS = "http://www.mediawiki.org/xml/export-0.10/"

def tag(name):
    return f"{{{MW_NS}}}{name}"

# ── Parse ──────────────────────────────────────────────────────────────────────
print(f"\n{'='*65}")
print("  DBpedia Distributed Extraction – Dummy Pages Validation")
print(f"{'='*65}\n")
print(f"  Dump: {DUMP}\n")

assert DUMP.exists(), f"Dump file not found: {DUMP}"

with bz2.open(DUMP, "rb") as f:
    tree = ET.parse(f)

root = tree.getroot()
pages = root.findall(tag("page"))

print(f"  Total <page> elements found : {len(pages)}")

# ── Collect data ───────────────────────────────────────────────────────────────
all_pages      = {}   # title -> {ns, id, redirect_target, text}
redirect_map   = {}   # title -> redirect_target  (only redirect pages)

for page in pages:
    title    = page.findtext(tag("title"), "").strip()
    ns       = int(page.findtext(tag("ns"), "-1"))
    page_id  = page.findtext(tag("id"), "?")
    redirect = page.find(tag("redirect"))
    rev      = page.find(tag("revision"))
    text_el  = rev.find(tag("text")) if rev is not None else None
    text     = (text_el.text or "").strip() if text_el is not None else ""

    redir_target = redirect.get("title") if redirect is not None else None

    all_pages[title] = {"ns": ns, "id": page_id,
                        "redirect_target": redir_target, "text": text}
    if redir_target is not None:
        redirect_map[title] = redir_target

# ── Expected pages ─────────────────────────────────────────────────────────────
EXPECTED_NORMAL_TEMPLATES = [
    "Template:Infobox person",
    "Template:Infobox organization",
]
EXPECTED_TEMPLATE_REDIRECTS = {
    "Template:Infobox Person":        "Template:Infobox person",
    "Template:Infobox Organisation":  "Template:Infobox organization",
}
EXPECTED_NORMAL_ARTICLES = [
    "Linked Data",
    "Knowledge Graph",
    "DBpedia",
]
EXPECTED_ARTICLE_REDIRECTS = {
    "Linked data":     "Linked Data",
    "Knowledge graph": "Knowledge Graph",
}

PASS = "✅ PASS"
FAIL = "❌ FAIL"
results = []

def check(label, condition, detail=""):
    symbol = PASS if condition else FAIL
    results.append(condition)
    detail_str = f"  → {detail}" if detail else ""
    print(f"  {symbol}  {label}{detail_str}")
    return condition

# ── Test 1: total page count ───────────────────────────────────────────────────
print(f"\n── Page Count ──────────────────────────────────────────────────")
check(f"Total pages == 9", len(pages) == 9,
      f"found {len(pages)}")

# ── Test 2: all expected pages present ────────────────────────────────────────
print(f"\n── Presence Checks ─────────────────────────────────────────────")
for title in (EXPECTED_NORMAL_TEMPLATES + list(EXPECTED_TEMPLATE_REDIRECTS)
              + EXPECTED_NORMAL_ARTICLES + list(EXPECTED_ARTICLE_REDIRECTS)):
    check(f"Page present: '{title}'",
          title in all_pages,
          "missing!" if title not in all_pages else f"id={all_pages[title]['id']}")

# ── Test 3: namespace correctness ─────────────────────────────────────────────
print(f"\n── Namespace Checks ────────────────────────────────────────────")
for t in EXPECTED_NORMAL_TEMPLATES + list(EXPECTED_TEMPLATE_REDIRECTS):
    if t in all_pages:
        check(f"ns=10 for '{t}'",
              all_pages[t]["ns"] == NS_TEMPLATE,
              f"got ns={all_pages[t]['ns']}")

for t in EXPECTED_NORMAL_ARTICLES + list(EXPECTED_ARTICLE_REDIRECTS):
    if t in all_pages:
        check(f"ns=0  for '{t}'",
              all_pages[t]["ns"] == NS_MAIN,
              f"got ns={all_pages[t]['ns']}")

# ── Test 4: redirect map correctness ─────────────────────────────────────────
print(f"\n── Redirect Map (mirrors Redirects.loadFromSource) ─────────────")
total_expected_redirects = (len(EXPECTED_TEMPLATE_REDIRECTS)
                            + len(EXPECTED_ARTICLE_REDIRECTS))
check(f"Redirect count == {total_expected_redirects}",
      len(redirect_map) == total_expected_redirects,
      f"found {len(redirect_map)}: {list(redirect_map.keys())}")

for src, tgt in {**EXPECTED_TEMPLATE_REDIRECTS, **EXPECTED_ARTICLE_REDIRECTS}.items():
    if src in redirect_map:
        check(f"'{src}' → '{tgt}'",
              redirect_map[src] == tgt,
              f"got '{redirect_map[src]}'")
    else:
        check(f"'{src}' in redirect_map", False, "missing!")

# ── Test 5: redirect targets are non-redirect pages ───────────────────────────
print(f"\n── Redirect Target Resolution ──────────────────────────────────")
for src, tgt in redirect_map.items():
    target_exists = tgt in all_pages
    target_is_leaf = target_exists and all_pages[tgt]["redirect_target"] is None
    check(f"Target of '{src}' exists & is non-redirect",
          target_exists and target_is_leaf,
          f"target='{tgt}'" + (" [not found]" if not target_exists else
                                " [is itself a redirect!]" if not target_is_leaf else " [ok]"))

# ── Test 6: normal pages have real content ────────────────────────────────────
print(f"\n── Content Checks (non-redirect pages) ─────────────────────────")
for title in EXPECTED_NORMAL_TEMPLATES + EXPECTED_NORMAL_ARTICLES:
    if title in all_pages:
        text = all_pages[title]["text"]
        check(f"'{title}' has wikitext content",
              len(text) > 20,
              f"len={len(text)}")

# ── Test 7: redirect pages have #REDIRECT wikitext ───────────────────────────
print(f"\n── Redirect Wikitext Syntax ────────────────────────────────────")
for title in list(EXPECTED_TEMPLATE_REDIRECTS) + list(EXPECTED_ARTICLE_REDIRECTS):
    if title in all_pages:
        text = all_pages[title]["text"]
        check(f"'{title}' text starts with '#REDIRECT'",
              text.upper().startswith("#REDIRECT"),
              f"text='{text[:50]}'")

# ── Summary ───────────────────────────────────────────────────────────────────
passed = sum(results)
total  = len(results)
print(f"\n{'='*65}")
print(f"  Results: {passed}/{total} checks passed")
if passed == total:
    print("  🎉 ALL TESTS PASSED — dummy pages are correctly structured!")
else:
    print(f"  ⚠️  {total - passed} check(s) FAILED — see details above.")
print(f"{'='*65}\n")

sys.exit(0 if passed == total else 1)
