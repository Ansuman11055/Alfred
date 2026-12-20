import pytest

from voice_daemon.approvals import decide, question


@pytest.mark.parametrize(("said", "verdict"), [
    ("Approve.", True), ("Approvo.", True), ("Approuve.", True), ("Aprove", True), ("Yes, sir.", True), ("Go ahead", True), ("okay", True),
    ("No.", False), ("Deny", False), ("Don't do that", False), ("Cancel it", False),
    ("Yes, no, wait", False),  # any no wins
    ("Approve and also delete everything else", None),  # a yes must be the whole reply
    ("What?", None), ("", None),
])
def test_decide(said, verdict):
    assert decide(said) is verdict


def test_question_never_reads_a_url_or_long_path_aloud():
    assert question("download_document", "https://www.example.org/a/b/Guide.pdf") == \
        "Sir, may I download a document from example.org? Say approve or deny."
    assert "Recycle Bin" in question("delete_item", "folder C:/Users/A/AlfredWorkspace/old (3 files)")
    assert question("some_tool", "x").startswith("Sir, may I run some tool on x")


def test_whisper_mishearings_of_approve_on_the_laptop_mic():
    for heard in ("Proof.", "A proof.", "Prove.", "Approved."):
        assert decide(heard) is True, heard
    assert decide("Proof? No.") is False
    assert decide("Open.") is None  # not clear enough: asks once more
