---
name: Web Research
description: Search the web, Persian academic sources, scholarly articles, patents and standards with Payesta SearXNG; read evidence, resolve DOI/open-access candidates, and audit multi-step research.
---
# Web research — discovery is not evidence

Use the `searxng-search` MCP for research. Do not make the user explain the tool sequence when the request clearly maps to this workflow.

## Choose the tool
- General/current search: `web_search` or `research_smart`.
- Multi-query topic research: `web_research` / `research_smart`.
- Persian articles: `persian_article_search` (Civilica, SID, Magiran, Noormags, IranDoc/Ganj, Ensani as indexed sources).
- Read a known public source: `web_read`.
- DOI/metadata/open-access candidates: `scholarly_resolve`.
- Patents: `patent_search`.
- Standards metadata: `standards_search`.
- Multi-step evidence audit: `research_audit`.

## Operating workflow
1. For multi-step work, choose one shared `research_id` and pass it to every accepting tool.
2. Search with the most relevant profile/source. Known local preference: do not use Google unless the user explicitly requests it; use working alternatives/fallbacks.
3. Evaluate relevance before selecting results. A technically successful search with irrelevant results is not research success.
4. Read selected sources. Keep evidence labels exact: search/snippet, abstract/metadata, `page_text`, or `pdf_text`.
5. For publisher blocks/CAPTCHA/paywalls, do not bypass them. Use legitimate metadata and open-access candidates/repositories. A candidate link is not confirmed full text until `web_read` succeeds.
6. For important work, run `research_audit` and reconcile counts with your claims.

Read `references/evidence-policy.md` for source quality, Persian-source labeling, CAPTCHA/redirect handling, and scholarly verification rules.
