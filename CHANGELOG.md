# Changelog

## 0.17.0
- Your own AIs: Accounts → "Add your AI" (or "Create your AI" in Participants). Pick a name, a picture or an emoji with a color, the API (OpenAI-compatible: OpenAI, OpenRouter, Groq, DeepSeek, Ollama, LM Studio; Anthropic API; Google Gemini API), the key, the model ("Load list" fetches the models) and optional instructions. "Test" checks it right away.
- Your AIs work like any other participant: in chats, Everyone and Team mode (as lead or member).
- API keys are encrypted with Windows DPAPI, so only your Windows user on this PC can read them.
- Limits refresh every time Accounts opens: Claude and Gemini read their /usage reports (at most every 20 s), ChatGPT sends one tiny request at most every 5 minutes.

## 0.16.0
- App icon: three overlapping circles in the Claude, Gemini and ChatGPT colors. Used for the window, the taskbar (also when started with Python), `AIProfile.exe` (`build.bat` passes `--icon`) and inside the app.
- Visual refresh: gradient greeting with the icon, chips showing who is in the new chat and the mode, suggestion cards, a colored glow around the message box, provider-colored names, softer cards and backgrounds.
- Gemini stays with one account: Google allows the official agy CLI as a subprocess only with a single personal account and not with tools that cycle several AI Pro accounts.

## 0.15.0
- Fixed limits shown upside down when a /usage report gives what is left ("Remaining: 89%" was read as 89% used). Bars now always show the share used.
- "Show the CLI's report" under the limit bars shows the original /usage text, to check the numbers.
- New chats start with the same AIs and the same mode (one AI, Everyone or Team) as the last chat, without opening the participants window; the choice is remembered between app starts.

## 0.14.0
- Claude limits now show real percentages: the Limits button reads Claude Code's own `/usage` report (current session, current week). Status-only events from normal answers no longer wipe these numbers; they show "Within limit", "Close to the limit" or "Limit reached" when no % is known.
- Gemini limits: read from Antigravity's own `/usage` report (loaded on start and with the Limits button).
- Participants: a separate "+" button for every account (e.g. "ChatGPT · Main", "ChatGPT · Second"), with the plan shown; the Account menu lists all accounts and marks ones that need sign-in.
- Participant rows wrap so model names are never squeezed.

## 0.13.0
- Several accounts per AI: add extra Claude and ChatGPT accounts in Accounts; each signs in separately (Claude Code via `CLAUDE_CONFIG_DIR`, Codex via `CODEX_HOME`, one folder per account). Gemini keeps one account (Antigravity uses the Windows credential store).
- Each participant can use any signed-in account ("Account" in Participants); labels show the account name.
- Usage limits per account: 5-hour and weekly windows with % used and reset time, taken from each answer (Claude Code `rate_limit_event`, Codex session log). "Limits" button refreshes them with one tiny request. Antigravity doesn't report limits.
- Sidebar shows the highest usage per AI, orange from 70%, red from 90%.
- Claude now runs with `--output-format stream-json --verbose` to receive the limit events.

## 0.12.0
- Math formulas are rendered: `$$…$$`, `\[…\]`, `$…$` and `\(…\)` via KaTeX, bundled in `ui/katex` so it works offline. Code and prices like "$5" are left alone.
- Copy and Edit buttons under your own messages; Copy inside expanded team rows.

## 0.11.0
- Team mode: pick "Team" in the message menu and the lead AI gets the task, splits it into parts and gives them to the AIs that report to it. Managers can run several rounds, pass results between members and ask for fixes; members with their own reports manage them the same way. The lead's final answer appears in the chat.
- Team tree in Participants: every AI has a "Reports to" setting; the first AI without a manager is the lead (rows are indented by level).
- The whole exchange (tasks and results) is shown in the chat as collapsible rows; the final answer shows how many requests the team used.
- Limits in Settings: rounds per manager (default 3) and most requests per task (default 20), to protect subscription limits.
- Web chat participants are not used in team mode.

## 0.10.0
- New "Web chat" button next to the message box: sends the current message (with the chat history) to any chat website from `webchat_sites.json`, with a one-time warning about account blocks. Same flow as the Claude web participant: the app copies the prompt and opens the site, you paste it, and the answer you copy there appears in the chat.
- Web chat code moved to `webchat.py` (clipboard, site list, answer watcher) and the site list to `webchat_sites.json`, both easy to edit. `build.bat` puts an editable copy of the JSON next to `AIProfile.exe`.
- ChatGPT model list is labelled as Codex models, with a note that chatgpt.com shows a different list.

## 0.9.0
- Models that are not in your plan are hidden from the model list and can't be sent to: "Everyone" skips them, a single target is blocked with a message, and the Participants window marks them in red.
- Only one copy of the app runs: starting it again brings the open window to the front.
- App version is shown in the window title and the sidebar; a newer version on GitHub (Anipar-rachel/AiAll) is announced there.

## 0.8.0
- Claude models are tested automatically once per plan (one tiny request per model); models the plan doesn't include, such as ones that need usage credits, are greyed out.
- "Requires usage credits" errors are recognised as "not in your plan".
- Every answer shows the model that actually ran, as reported by the CLI: Claude Code JSON output, the Codex session log, or the exact Antigravity model (headless mode never falls back). Green check if it matches the chosen model.
- Each AI is told which model it is running on, so its self-description matches.

## 0.7.0
- Web chat for Claude is now one click: sending copies the prompt and opens claude.ai; after you paste it there and click the answer's Copy button, the answer appears in the chat by itself (clipboard watch, no site automation).
- "Web chat" is offered only for Claude; Gemini and ChatGPT work on free plans through their CLIs. Old Gemini/ChatGPT web participants fall back to the CLI.
- Fixed Claude errors shown as "Not signed in": the sign-in expiry warning is no longer mistaken for a sign-in error, and errors printed to stdout are shown properly.

## 0.6.0
- Fixed Gemini (Antigravity) requests failing with "invalid model selection": agy model names already contain the effort level, so models are now merged (e.g. Gemini 4 Hydrogen + Low/Medium/High) and the right slug is used.
- Fixed errors being reported as "not available on your plan" when they were not.
- Effort levels are checked too: "Check models & effort levels" (Claude and ChatGPT) tests each model and level, and levels that fail are hidden.
- New "Web chat (manual, any plan)" model for every AI: copy the prompt with the whole conversation, paste it on the official website, paste the answer back. Works on free plans.
- Free-plan notices for Claude and ChatGPT.
- In-app dialogs replace the browser's confirm and rename prompts.
- "Reset model checks" in Settings.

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
