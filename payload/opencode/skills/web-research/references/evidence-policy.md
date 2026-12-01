# Payesta Research Evidence Policy

## Evidence hierarchy
- `pdf_text`: text actually extracted from a PDF.
- `page_text`: text actually extracted from an HTML/public page.
- abstract/metadata: bibliographic/abstract evidence; not full article.
- search snippet: discovery evidence only.

Never promote a lower evidence level to a higher one in prose.

## Relevance
For exact article lookups, verify title/author/year/DOI/PII where available. Ignore dictionary, translation, generic keyword pages, or similarly titled items that do not match the target.

## Engine vs source database
For Persian searches, report both the actual search engine (for example Bing/DuckDuckGo) and the target source database/domain (for example Civilica/SID). Do not call Civilica itself the search engine unless an actual Civilica API/tool was used.

## Fallbacks
Academic discovery can fall back among arXiv/Crossref/general engines as available. Record which engine actually returned useful results and the failure reason of earlier attempts. Avoid repeated rapid retries after CAPTCHA/rate-limit responses.

## Publisher restrictions
Do not bypass CAPTCHA, Cloudflare, paywalls, authentication, or robots restrictions. If a publisher page fails, attempt lawful public metadata and open-access copies (repositories, arXiv, DOI/OpenAlex/Crossref-discovered locations) and mark unresolved access honestly.

## Standards and patents
Official public metadata can support bibliographic claims. Do not imply access to protected full standards when only a catalog page/snippet was read. For patents, verify publication/application identifiers before treating a result as the target family.
