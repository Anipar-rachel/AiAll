# Changelog

## 0.5.0
- Gemini now runs through Antigravity CLI (`agy`). Google stopped serving Google AI Pro/Ultra and free accounts in Gemini CLI on June 18, 2026.
- Install, sign-in and updates run in the background with progress inside the app; no console windows.
- One-step sign-in: `claude auth login`, `agy login` and `codex login` open the browser directly.
- Plan detection: Claude plan from `claude auth status`, ChatGPT plan from the Codex sign-in, Gemini models from `agy models`.
- Models your plan can't use are greyed out (ChatGPT from the official plan list, Claude from a one-click access check and from real errors).
- Models are grouped into Latest and Older models; CLI versions are compared with the newest release, with an Update button.
- Cleaner errors: terminal noise is removed and errors are shown in a red box.
- New UI: SVG icons instead of emoji, sans-serif text, participants button with stacked avatars, redesigned Accounts screen.
- Long chats are trimmed to fit command-line limits.

## 0.4.0
- Effort levels per AI: Claude (low to max via `--effort`), ChatGPT (levels supported by each model, from the official Codex model list), Gemini (thinking level or budget via a custom Gemini CLI model alias).
- Effort can be changed from the composer menu or in Participants; replies show the effort they were made with.
- "+" button next to Recents to start a new chat.
- Chat list grouped by Today / Yesterday / Previous 7 days / Older, with colored dots for the AIs in each chat.
- Visual polish: message animations, overlapping participant avatars, softer composer focus, custom dropdowns, modal animations, starter suggestions on the empty screen.

## 0.3.0
- UI translated to English.
- New chat opens a participant picker: add any number of Claude, Gemini and ChatGPT instances, each with its own model.
- Model lists are fetched online from official sources and cached; "Refresh" button in the picker and in Settings.
- Composer picker now lists the chat's participants plus "Everyone"; "Edit participants" available at any time.
- Each AI is told its own name and who else is in the chat.
- Removed global per-provider model settings (models are now set per participant).

## 0.2.0
- Claude-style desktop UI with chat list, accounts screen, shared memory and settings.
