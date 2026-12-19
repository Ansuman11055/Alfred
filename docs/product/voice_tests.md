# Alfred voice test, about 10 minutes

Start each line with "Wake up, Alfred" (or a double clap) unless you are still in the same conversation. Tick what worked and note anything odd. The voice log (`%USERPROFILE%\.openjarvis\logs\voice.err.log`) shows what Alfred heard.

| # | Say | Expect |
|---|-----|--------|
| 1 | "Make a folder called Site Visits in my workspace" | Asks to approve; after "approve" the folder exists |
| 2 | "Delete the Site Visits folder" | Asks to move it to the Recycle Bin; after "approve" it is gone |
| 3 | "Teach me why we provide minimum shear reinforcement" | Asks what you know first; formulas may appear on the HUD |
| 4 | "Save a card: why minimum shear steel? To prevent brittle shear failure" | "Card saved"; HUD REVISION panel shows 1+ due |
| 5 | "Quiz me" | Asks the question only, waits, then checks your answer |
| 6 | "Look at my screen, what's this?" (with a window open) | Asks first; HUD shows a red EYE; describes the window |
| 7 | "Search the latest IS 456 amendment" | A Google tab opens; Alfred answers with sources |
| 8 | "Research thoroughly: compare IS 456 and Eurocode 2 on minimum shear steel" | Asks first and names the cost (about 5 cents) |
| 9 | "Ask Gemini to explain the moment distribution method in five steps" | Asks to send it to the cloud; answers from Gemini |
| 10 | "Make that a PDF" (right after 9) | Saved in AlfredWorkspace\Documents |
| 11 | "Any new mail?" | Reads the newest unread senders and subjects |
| 12 | "Put a site visit on my calendar for 9 am tomorrow, remind me 30 minutes before" | Asks first; event appears on the Alfred calendar |
| 13 | "Remind me in 2 minutes to stretch" | Spoken reminder after 2 minutes |
| 14 | "Set the volume to 30" | Volume changes, no question asked |
| 15 | "Open Chrome" | Asks the first time this session; Chrome opens |

If a line fails, tell Claude the number; the log has the rest.
