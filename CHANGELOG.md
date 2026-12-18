# Changelog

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
