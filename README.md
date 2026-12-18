# AI Profile

Claude, Gemini and ChatGPT in one window, powered by your own subscriptions (no API keys).

## Features
- Group chats: add any number of AIs to a chat, each with its own model (e.g. Claude Opus + Claude Sonnet + Gemini).
- Every AI sees the whole conversation and can build on or correct the others.
- Send to one participant or to everyone at once; "Ask X" button under each reply.
- Effort level per AI (Claude, ChatGPT and Gemini thinking level).
- Model lists are fetched online from official sources (Anthropic SDK, Gemini CLI, Codex) and cached.
- Shared memory that every AI reads in every chat.
- One-click install and sign-in for each CLI.

## Getting started
1. Install Python 3.10+ (check "Add Python to PATH").
2. Run `run.bat`, or `build.bat` to get `dist\AIProfile.exe`.
3. Open **Accounts**: install Node.js if asked, then click **Install** and **Sign in** for each AI.

## Data
Chats, memory, settings and the model cache live in `%APPDATA%\AIProfile`.
