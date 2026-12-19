from core.agent import CLAIM, ClaimGuard


def test_claims_detected():
    for t in ("I have moved the folder to the Recycle Bin.", "I've opened Chrome, sir.", "Done.",
              "Opening AutoCAD now.", "I just added it to your calendar.",
              "I will now move the folder MyFolder to the Recycle Bin.", "I am deleting the folder now.",
              "I can delete the folder, but I must ask for your permission first.",
              "Are you certain you want to permanently delete the folder?", "Shall I open it?"):
        assert CLAIM.search(t), t
    for t in ("The weather is clear.", "Which folder do you mean, sir?", "It is 20 degrees.",
              "I found three files named beam."):
        assert not CLAIM.search(t), t


def test_plain_reply_passes_through_claim_is_held():
    said = []
    g = ClaimGuard(said.append)
    for chunk in ("The weather ", "is clear. ", "It is 20 degrees."):
        g(chunk)
    assert not g.finish() and "".join(said) == "The weather is clear. It is 20 degrees."
    said.clear()
    g = ClaimGuard(said.append)
    for chunk in ("I have moved ", "the folder. ", "Anything else?"):
        g(chunk)
    assert g.finish() and said == []  # nothing spoken until we know a tool ran
