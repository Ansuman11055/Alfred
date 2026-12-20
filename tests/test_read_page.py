from core.tools.read_page import MAX_CHARS, page_text


def test_page_text_keeps_the_article_and_drops_menus_and_scripts():
    html = """<html><head><style>p{}</style><script>alert(1)</script></head><body>
      <nav>Home | About</nav><main><h1>Tea guide</h1><p>Steep it   for 3 minutes.</p></main>
      <footer>Copyright</footer></body></html>"""
    text = page_text(html)
    assert text == "Tea guide\nSteep it for 3 minutes."


def test_page_text_is_capped():
    text = page_text("<p>" + "word " * 5000 + "</p>")
    assert len(text) <= MAX_CHARS + 20 and text.endswith("[page truncated]")


def test_source_urls_in_rank_order():
    out = "### A\nSource: https://a.example/x\nSummary: s\n\n---\n\n### B\nSource: http://b.example\n"
    from core.tools.read_page import source_urls
    assert source_urls(out) == ["https://a.example/x", "http://b.example"]
