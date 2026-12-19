# AI Profile

Claude, Gemini and ChatGPT in one window, powered by your own subscriptions (no API keys).

| AI | Program used | Install |
|---|---|---|
| Claude | Claude Code | npm (Node.js) |
| Gemini | Antigravity CLI (`agy`) | official installer |
| ChatGPT | Codex CLI | npm (Node.js) |

## Features
- Group chats: any number of AIs per chat, each with its own model and effort level.
- Every AI sees the whole conversation; send to one AI or to everyone.
- Model lists from official sources, grouped into Latest and Older; models outside your plan are greyed out.
- Plan detection and version checks with one-click updates.
- Install and sign in from the app, no console windows.
- Shared memory that every AI reads.

## Getting started
1. Install Python 3.10+ (check "Add Python to PATH").
2. Run `run.bat`, or `build.bat` to get `dist\AIProfile.exe`.
3. Open **Accounts** and click **Install** and **Sign in** for each AI.

## Your own AIs
Accounts → **Add your AI**: name, picture or emoji, API (OpenAI-compatible, Anthropic or Gemini API), key and model. Keys are encrypted with Windows DPAPI. Your AIs can join any chat and Team mode.

## Accounts and limits
Add more Claude or ChatGPT accounts in **Accounts** and pick an account per participant. Usage limits (5-hour and weekly, % used, reset time) are shown per account; they update with every answer or with the **Limits** button. Use accounts you own: making extra accounts to get around a service's limits can break its terms.

## Team mode
Choose **Team** in the message menu. The lead AI splits the task and gives parts to the AIs that report to it (set "Reports to" in Participants); those can manage their own reports. The lead answers when the work is done. Limits for rounds and requests are in Settings.

## Web chat
The **Web chat** button sends a message to a chat website by hand: the app copies the prompt and opens the site, you paste it and copy the answer, and the answer appears in the chat.
- `webchat.py` — clipboard and answer-watching logic.
- `webchat_sites.json` — list of sites (`id`, `name`, `provider`, `url`); edit it to add sites.

The app never types into or reads these websites. Automating them breaks their terms and can get accounts blocked.

## Data
Chats, memory, settings and caches live in `%APPDATA%\AIProfile`.
