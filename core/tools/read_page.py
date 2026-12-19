"""read_page: fetch one web page and return its readable text, so Alfred can answer from the
page itself instead of web_search's short snippets. GET only; every redirect hop is SSRF-checked
by OpenJarvis's http_request helper (no private, local or cloud-metadata addresses)."""
import os
import re
from typing import Any

import httpx
import lxml.html
from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.security.ssrf import check_ssrf
from openjarvis.tools._stubs import BaseTool, ToolSpec
from openjarvis.tools.http_request import HttpRequestTool, _SSRFRedirectError

MAX_CHARS = 8000  # ~2k tokens: room for two or three pages in the 16k context
NOISE = ("script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AlfredReader/1.0"}


def page_text(html: str) -> str:
    """Visible text of an HTML page, without menus, scripts and footers, capped at MAX_CHARS."""
    doc = lxml.html.fromstring(html)
    for el in doc.xpath("|".join(f"//{t}" for t in NOISE)):
        el.drop_tree()
    main = (doc.xpath("//main") or doc.xpath("//article") or [doc])[0]
    for el in main.iter("p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6"):
        el.tail = "\n" + (el.tail or "")  # text_content() would glue blocks together
    text = re.sub(r"\s*\n\s*", "\n", re.sub(r"[ \t\r\f\v]+", " ", main.text_content())).strip()
    return text[:MAX_CHARS] + ("\n[page truncated]" if len(text) > MAX_CHARS else "")


@ToolRegistry.register("read_page")
class ReadPageTool(BaseTool):
    is_local = False  # web content; its output gets OpenJarvis's injection scan

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="read_page",
            description=("Read the text of one web page. Use it after web_search when the "
                         "snippets are not enough to answer properly: open the one or two most "
                         "relevant result links and answer from what the pages say."),
            parameters={"type": "object", "properties": {
                "url": {"type": "string", "description": "Full http(s) address of the page."}},
                "required": ["url"]},
            category="network",
            timeout_seconds=30,
        )

    def execute(self, **params: Any) -> ToolResult:
        url = str(params.get("url") or "")
        if err := check_ssrf(url):
            return ToolResult(tool_name="read_page", success=False, content=f"Blocked: {err}")
        if os.environ.get("YOUDOTCOM_API_KEY"):  # the user's You.com credits: cleaner text, reads JS pages
            from openjarvis.tools.web_search import WebSearchTool
            if md := WebSearchTool(engine="youcom")._youcom_extract(url):  # None on any failure
                return ToolResult(tool_name="read_page", content=md[:MAX_CHARS] + (
                    "\n[page truncated]" if len(md) > MAX_CHARS else ""), metadata={"extractor": "youcom"})
        try:
            r = HttpRequestTool._request_following_redirects(
                "GET", url, headers=HEADERS, content=None, timeout=20.0)
        except (httpx.HTTPError, _SSRFRedirectError) as exc:
            return ToolResult(tool_name="read_page", success=False,
                              content=f"Could not open the page ({type(exc).__name__}).")
        if r.status_code >= 400:
            return ToolResult(tool_name="read_page", success=False,
                              content=f"The page answered with HTTP {r.status_code}.")
        if "html" not in r.headers.get("content-type", "html"):
            return ToolResult(tool_name="read_page", success=False,
                              content="That address is not a web page (maybe a PDF or image).")
        return ToolResult(tool_name="read_page", content=page_text(r.text) or "The page has no text.")


def source_urls(search_output: str) -> list[str]:
    """Result links from web_search's text output ("Source: <url>" lines), in rank order."""
    return re.findall(r"^Source:\s*(https?://\S+)", search_output, re.MULTILINE)


def backup_search(result: ToolResult, query: str, max_results: int = 5) -> ToolResult:
    """The first engine (You.com, set in start_alfred.ps1) fell back to the DuckDuckGo scrape or
    found nothing: try Tavily when its key is set, then the scrape once more."""
    from openjarvis.tools.web_search import WebSearchTool
    meta = result.metadata or {}
    if result.success and not meta.get("degraded"):
        return result
    if os.environ.get("TAVILY_API_KEY") and meta.get("fallback_from") != "tavily":
        tavily = WebSearchTool(engine="tavily").execute(query=query, max_results=max_results)
        if tavily.success and not (tavily.metadata or {}).get("degraded"):
            return tavily
    if not result.success and "No results" in str(result.content):  # the scrape fails now and then
        return WebSearchTool(engine="duckduckgo").execute(query=query, max_results=max_results)
    return result


@ToolRegistry.register("research")
class ResearchTool(BaseTool):
    """web_search + read_page in one step: the small model rarely chains them by itself."""
    is_local = False
    PAGES, PAGE_CHARS = 2, 3500

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="research",
            description=("Search the web AND read the top result pages. Use it for any question "
                         "that needs current, specific or detailed facts. Returns the result "
                         "list plus the text of the best pages; answer from the page text."),
            parameters={"type": "object", "properties": {
                "query": {"type": "string", "description": "What to search for."}},
                "required": ["query"]},
            category="network",
            timeout_seconds=60,
        )

    def execute(self, **params: Any) -> ToolResult:
        from openjarvis.tools.web_search import WebSearchTool
        query = str(params.get("query") or "")
        found = backup_search(WebSearchTool().execute(query=query), query)
        if not found.success:
            return ToolResult(tool_name="research", success=False, content=str(found.content))
        pages = []
        for url in source_urls(str(found.content)):
            if len(pages) == self.PAGES:
                break
            page = ReadPageTool().execute(url=url)
            if page.success and len(str(page.content)) > 200:  # skip empty or script-only pages
                pages.append(f"=== {url} ===\n{str(page.content)[:self.PAGE_CHARS]}")
        return ToolResult(tool_name="research",
                          content="\n\n".join([f"SEARCH RESULTS\n{found.content}", *pages]))
