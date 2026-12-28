# Maintaining Mica's Space

[README](../README.md) · Maintained by MicaLovesKPOP · AI-assisted documentation by Mekalori.

## Follow a feed from source to reader

Start with the [feed directory](../README.md). Each feed guide owns its selection criteria. Inspect the corresponding [workflow](../.github/workflows) before changing a generator. Distinguish editorial changes from an unavailable source or a failed update.

| Feed and workflow | Where to make changes |
| --- | --- |
| [AutoWeek and car news](../.github/workflows/autoweek-filtered-feed.yml) | [Filter AutoWeek](../feeds/autoweek/filter_feed.py) first. Its XML feeds the [car news builder](../feeds/cars/curated_feed.py), which the [runner](../feeds/cars/run_curated.py) adjusts. Check both outputs when changing the first filter. |
| [K-pop](../.github/workflows/kpop-curated-feed.yml) | Start with the [v3 overrides](../feeds/kpop/build_feed_v3.py) and trace inherited behavior to the [v2 builder](../feeds/kpop/build_feed_v2.py). |
| [Reuters World](../.github/workflows/reuters-world-feed.yml) | Check [publication and recovery](../feeds/news/README.md) first. The [builder](../feeds/news/build_reuters_world.py) handles source access and publishing data. The [selection rules](../feeds/news/world_selection.py) decide which stories qualify. |

For a filter change, compare a story that should appear with one that should stay out. Check titles, source links, dates and duplicate handling. Preserve subscription URLs and stable item identifiers to avoid replaying old stories. Follow the relevant guide's local checks. Record any untested reader behavior before changing compatibility claims.

## Corrections and rights

Include the feed name, article URL and approximate date when reporting a missing or duplicated item to the maintainer. Keep private subscription details out of reports. Linked material belongs to its respective publishers. Preserve attribution and review reuse terms before republishing content. Site and feed publication remain separate maintenance decisions.

## Review a feed change

Compare the current filter and the proposed filter against the same sample of source items. Would a simpler rule keep the useful stories? Identify missed items and duplicates separately. Record the source window, observed differences and next check with the filter change. Keep generated feeds separate from the editing source.

Use the General Project Rulebook v1.9 and Mica Labs Repository Design Standard 2.0 at `cc0187264760` for material changes. Explain the recommendation and its limits in the existing record. Keep operating details private.

---

Mica Labs Repository Design Standard 2.0 · Collection · Software · cc0187264760 · [Reviewed snapshot](https://github.com/MicaLovesKPOP/micas-space/tree/73304ae202713528138029aa7946fe0de9c3a8b5) · 2026-12-27
