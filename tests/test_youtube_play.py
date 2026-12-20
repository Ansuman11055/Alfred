from core.tools.youtube import top_video

PAGE = ('..."videoRenderer":{"videoId":"aircAruvnKk","thumbnail":{},"title":{"runs":[{"text":'
        '"But what is a neural network? | Deep learning \\u0026 more"}]}...'
        '"videoRenderer":{"videoId":"zzzzzzzzzzz","title":{"runs":[{"text":"Second"}]}}')


def test_first_video_and_its_title_are_read_from_the_results_page():
    assert top_video("x", PAGE) == ("aircAruvnKk", "But what is a neural network? | Deep learning & more")
    assert top_video("x", "no results here") is None
