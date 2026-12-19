# Connect Google Calendar (read-only) — one-time, about 10 minutes

Alfred asks Google for **one permission only: read your calendar** (`calendar.readonly`).
It cannot see Gmail, Drive or Contacts, and it cannot change your calendar.

## 1. Create a Google Cloud project
1. Open https://console.cloud.google.com/ and sign in with the Google account whose calendar you want.
2. Top bar → project picker → **New project** → name it `Alfred` → **Create**, then select it.

## 2. Turn on the Calendar API
3. Menu → **APIs & Services → Library** → search **Google Calendar API** → **Enable**.

## 3. Set up the consent screen
4. Menu → **APIs & Services → OAuth consent screen** (may be called **Google Auth Platform**) → **Get started**.
5. App name `Alfred`, support email = your email → Next.
6. Audience: **External** → Next. Contact email = your email → Next → agree → **Create**.
7. **Audience** page → under **Test users** → **Add users** → add your own Gmail address → Save.
8. Still on **Audience**, click **Publish app** → Confirm.
   Why: while an app is in "Testing", Google expires the sign-in every 7 days. Published,
   it stays signed in. It is still private to you; nobody else can use it.

## 4. Create the desktop client
9. **Clients** (or **Credentials → Create credentials → OAuth client ID**) → **Create client**.
10. Application type: **Desktop app**, name `Alfred` → **Create**.
11. Click **Download JSON**.
12. Move the downloaded file to `%USERPROFILE%\.openjarvis\` and rename it to **`google_client.json`**.

## 5. Sign in once
13. In PowerShell:
    ```powershell
    cd <Alfred folder>; uv run python scripts/connect_google_calendar.py
    ```
14. A browser opens. Pick your account. Google will say **"Google hasn't verified this app"** —
    that's expected for a personal app: click **Advanced → Go to Alfred (unsafe)**.
15. Tick **See and download any calendar you can access** (the only permission asked) → **Continue**.
16. The terminal prints `Connected.` and today's events. Done — the morning brief now includes them.

To disconnect later: delete `%USERPROFILE%\.openjarvis\google_token.json`, and remove
Alfred at https://myaccount.google.com/permissions.
