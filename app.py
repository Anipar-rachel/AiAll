import json, os, re, sys, shutil, subprocess, threading, time, uuid, webbrowser, urllib.request
from pathlib import Path
import webview

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA = Path(os.environ.get("APPDATA", str(Path.home()))) / "AIProfile"
CHATS = DATA / "chats"
WORK = DATA / "workspace"
MEMORY = DATA / "memory.md"
SETTINGS = DATA / "settings.json"
MODELS_CACHE = DATA / "models_cache.json"
GEMINI_SYS = DATA / "gemini_system_settings.json"
HOME = Path.home()
WIN = os.name == "nt"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEWCON = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

PROVIDERS = {
    "claude": {"name": "Claude", "bin": "claude", "pkg": "@anthropic-ai/claude-code", "login": "claude",
               "hint": "In the new window choose to sign in with your Claude subscription. If a chat opens instead, type /login."},
    "gemini": {"name": "Gemini", "bin": "gemini", "pkg": "@google/gemini-cli", "login": "gemini",
               "hint": "In the new window choose \"Login with Google\" and use the account with your subscription."},
    "chatgpt": {"name": "ChatGPT", "bin": "codex", "pkg": "@openai/codex", "login": "codex login",
                "hint": "Your browser will open: click \"Sign in with ChatGPT\" and sign in."},
}

# Official sources the model lists are pulled from
MODEL_SOURCES = {
    "claude": "https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/types/model_param.py",
    "gemini": "https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/config/models.ts",
    "chatgpt": "https://raw.githubusercontent.com/openai/codex/main/codex-rs/models-manager/models.json",
}
BUILTIN_MODELS = {
    "claude": [{"id": "", "name": "Default"}, {"id": "opus", "name": "Opus (latest)"},
               {"id": "sonnet", "name": "Sonnet (latest)"}, {"id": "haiku", "name": "Haiku (latest)"}],
    "gemini": [{"id": "", "name": "Default"}, {"id": "auto", "name": "Auto"}, {"id": "pro", "name": "Pro (latest)"},
               {"id": "flash", "name": "Flash (latest)"}, {"id": "flash-lite", "name": "Flash-Lite (latest)"}],
    "chatgpt": [{"id": "", "name": "Default"}],
}
MODELS_TTL = 6 * 3600

DEFAULT_SETTINGS = {"history_limit": 30, "timeout": 600,
                    "last_participants": [{"id": "p1", "provider": "claude", "model": "", "label": "Claude"}]}

lock = threading.Lock()
models_lock = threading.Lock()


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def search_path():
    extra = [Path(os.environ.get("APPDATA", "")) / "npm", Path(os.environ.get("ProgramFiles", "")) / "nodejs"]
    return os.pathsep.join([os.environ.get("PATH", "")] + [str(e) for e in extra])


def which(name):
    return shutil.which(name, path=search_path())


def logged_in(pid):
    try:
        if pid == "claude":
            if (HOME / ".claude" / ".credentials.json").exists():
                return True
            j = HOME / ".claude.json"
            return j.exists() and "oauthAccount" in j.read_text(encoding="utf-8", errors="ignore")
        if pid == "gemini":
            return (HOME / ".gemini" / "oauth_creds.json").exists()
        if pid == "chatgpt":
            return (Path(os.environ.get("CODEX_HOME", HOME / ".codex")) / "auth.json").exists()
    except Exception:
        pass
    return False


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def read_settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(SETTINGS, {}))
    return s


def sync_memory():
    text = MEMORY.read_text(encoding="utf-8")
    for name in ("CLAUDE.md", "GEMINI.md", "AGENTS.md"):
        (WORK / name).write_text(text, encoding="utf-8")


def init_files():
    for d in (DATA, CHATS, WORK):
        d.mkdir(parents=True, exist_ok=True)
    if not MEMORY.exists():
        MEMORY.write_text("# Shared memory\n\nFacts about me and my projects that every AI should know.\n", encoding="utf-8")
    sync_memory()


# ---------------- models (online) ----------------

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AIProfile"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode("utf-8", "replace")


def ver_key(mid):
    m = re.search(r"-(\d+(?:[.-]\d+)?)", mid)
    return float(m.group(1).replace("-", ".")) if m else 0.0


def parse_claude(text):
    ids = []
    for mid in re.findall(r'"(claude-[a-z0-9-]+)"', text):
        if re.search(r"-\d{8}$", mid) or "mythos" in mid or mid in ids:
            continue
        ids.append(mid)
    out = []
    for mid in ids:
        parts = mid.split("-")[1:]
        fam, ver = parts[0].capitalize(), ".".join(parts[1:])
        out.append({"id": mid, "name": f"{fam} {ver}".strip()})
    return out


def parse_gemini(text):
    ids = []
    for mid in re.findall(r"export const \w+\s*=\s*'(gemini-[\w.\-]+)'", text):
        if "embedding" in mid or "customtools" in mid or mid in ids:
            continue
        ids.append(mid)
    ids.sort(key=ver_key, reverse=True)
    return [{"id": mid, "name": " ".join(t.upper() if t in ("it",) else t.capitalize() for t in mid.split("-"))} for mid in ids]


def parse_chatgpt(text):
    ms = json.loads(text).get("models", [])
    ms = [m for m in ms if m.get("visibility") == "list"]
    ms.sort(key=lambda m: m.get("priority", 999))
    out = []
    for m in ms:
        lv = [x.get("effort") if isinstance(x, dict) else x for x in m.get("supported_reasoning_levels") or []]
        out.append({"id": m["slug"], "name": m.get("display_name") or m["slug"], "desc": m.get("description", ""),
                    "efforts": [e for e in lv if e and e != "persistent"], "default_effort": m.get("default_reasoning_level", "")})
    return out


PARSERS = {"claude": parse_claude, "gemini": parse_gemini, "chatgpt": parse_chatgpt}


def merge(pid, online):
    seen, out = set(), []
    for m in BUILTIN_MODELS[pid] + online:
        if m["id"] not in seen:
            seen.add(m["id"])
            out.append(m)
    return out


def cached_models():
    c = read_json(MODELS_CACHE, None)
    if not c:
        return {"updated": 0, "online": False, "models": {p: list(v) for p, v in BUILTIN_MODELS.items()}, "errors": {}}
    return c


def refresh_models():
    with models_lock:
        old = cached_models()
        res = {"updated": time.time(), "online": True, "models": {}, "errors": {}}
        for pid, url in MODEL_SOURCES.items():
            try:
                online = PARSERS[pid](fetch(url))
                if not online:
                    raise ValueError("empty list")
                res["models"][pid] = merge(pid, online)
            except Exception as e:
                res["errors"][pid] = str(e)[:200]
                res["models"][pid] = old["models"].get(pid) or list(BUILTIN_MODELS[pid])
        res["online"] = len(res["errors"]) < len(MODEL_SOURCES)
        if res["online"]:
            write_json(MODELS_CACHE, res)
        return res


# ---------------- chats ----------------

def chat_path(cid):
    return CHATS / f"{''.join(c for c in cid if c.isalnum())}.json"


def normalize(c):
    if not c.get("participants"):
        c["participants"] = [{"id": p, "provider": p, "model": "", "label": PROVIDERS[p]["name"]} for p in PROVIDERS]
    for m in c["messages"]:
        if m["role"] == "assistant":
            m.setdefault("pid", m.get("provider"))
            m.setdefault("label", PROVIDERS.get(m.get("provider"), {}).get("name", "AI"))
    return c


def load_chat(cid):
    c = read_json(chat_path(cid), None) if cid else None
    return normalize(c) if c else None


def save_chat(c):
    c["updated"] = time.time()
    write_json(chat_path(c["id"]), c)


def clean_parts(parts):
    out = []
    for p in parts or []:
        if p.get("provider") in PROVIDERS:
            eff = re.sub(r"[^a-z]", "", str(p.get("effort") or "").lower())
            out.append({"id": str(p.get("id") or uuid.uuid4().hex[:6]), "provider": p["provider"],
                        "model": re.sub(r"[^\w.\-]", "", str(p.get("model") or "")), "effort": eff,
                        "label": str(p.get("label") or PROVIDERS[p["provider"]]["name"])})
    return out or list(DEFAULT_SETTINGS["last_participants"])


def title_from(text):
    t = " ".join(text.split())
    return (t[:48] + ("…" if len(t) > 48 else "")) or "New chat"


def build_prompt(c, me, question, limit):
    lines = []
    for m in c["messages"][-limit:]:
        if m.get("error"):
            continue
        who = "User" if m["role"] == "user" else m.get("label", "AI")
        lines.append(f"[{who}]: {m['text']}")
    others = ", ".join(p["label"] for p in c["participants"] if p["id"] != me["id"]) or "nobody else"
    ctx = "\n\n".join(lines) or "(this is the start of the conversation)"
    return (f"You are \"{me['label']}\", one of several AI assistants in a shared group chat with one user. "
            f"Other AIs in this chat: {others}. Their messages are labeled with their names; you may build on them, "
            "correct them or disagree. Answer only the new request, in the user's language.\n\n"
            f"=== Conversation so far ===\n{ctx}\n\n=== New request from the user ===\n{question}")


gemini_lock = threading.Lock()
GEMINI_BUDGET = {"minimal": 512, "low": 2048, "medium": 8192, "high": 24576}


def gemini_alias(model, effort):
    """Gemini CLI has no effort flag: register a custom alias with a thinking setting and use it as the model."""
    name = f"aip-{model}-{effort}"
    if model.startswith("gemini-2"):
        cfg, base = {"thinkingBudget": GEMINI_BUDGET.get(effort, 8192)}, "chat-base-2.5"
    else:
        cfg, base = {"thinkingLevel": effort.upper()}, "chat-base-3"
    with gemini_lock:
        data = read_json(GEMINI_SYS, {})
        aliases = data.setdefault("modelConfigs", {}).setdefault("customAliases", {})
        aliases[name] = {"extends": base, "modelConfig": {"model": model,
                         "generateContentConfig": {"thinkingConfig": cfg}}}
        write_json(GEMINI_SYS, data)
    return name


def run_provider(part, prompt, s):
    pid, model = part["provider"], part.get("model", "").strip()
    effort = part.get("effort", "").strip()
    p = PROVIDERS[pid]
    exe = which(p["bin"])
    if not exe:
        return f"{p['name']} is not installed. Open \"Accounts\" and click \"Install\".", True
    out_file = None
    env = dict(os.environ, PATH=search_path())
    if pid == "claude":
        cmd = [exe, "-p"] + (["--model", model] if model else []) + (["--effort", effort] if effort else [])
    elif pid == "gemini":
        if effort and model.startswith("gemini-"):
            model = gemini_alias(model, effort)
            env["GEMINI_CLI_SYSTEM_SETTINGS_PATH"] = str(GEMINI_SYS)
        cmd = [exe] + (["-m", model] if model else [])
    else:
        out_file = DATA / f"codex_{uuid.uuid4().hex[:8]}.txt"
        cmd = [exe, "exec", "--skip-git-repo-check", "--output-last-message", str(out_file)]
        cmd += (["-m", model] if model else []) + (["-c", f"model_reasoning_effort={effort}"] if effort else []) + ["-"]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=WORK, timeout=int(s["timeout"]), creationflags=NOWIN, env=env)
    except subprocess.TimeoutExpired:
        return f"{part['label']} did not answer within {s['timeout']} s.", True
    except Exception as e:
        return f"Could not start {p['name']}: {e}", True
    text = ""
    if out_file and out_file.exists():
        text = out_file.read_text(encoding="utf-8", errors="replace").strip()
        out_file.unlink(missing_ok=True)
    text = text or (r.stdout or "").strip()
    if text:
        return text, False
    err = (r.stderr or "").strip()[-2000:]
    if not logged_in(pid):
        return f"Not signed in to {p['name']}. Open \"Accounts\" and click \"Sign in\".\n\n```\n{err}\n```", True
    hint = "\n\nThis model or effort level may not be available on your plan. Try another one in Participants." if (model or effort) else ""
    return f"{p['name']} error (code {r.returncode}):\n\n```\n{err or 'empty answer'}\n```{hint}", True


def console(command):
    env = dict(os.environ, PATH=search_path())
    if WIN:
        subprocess.Popen(["cmd", "/k", command], cwd=WORK, creationflags=NEWCON, env=env)
        return True
    for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm"):
        if shutil.which(term):
            subprocess.Popen([term, "-e", command], cwd=WORK, env=env)
            return True
    return False


class Api:
    def __init__(self):
        self._window = None

    def _js(self, code):
        try:
            self._window.evaluate_js(code)
        except Exception:
            pass

    def state(self):
        return {"providers": self.providers(), "chats": self.chats(), "settings": read_settings(),
                "node": bool(which("node")), "models": cached_models()}

    def providers(self):
        out = {}
        for pid, p in PROVIDERS.items():
            inst = bool(which(p["bin"]))
            out[pid] = {"name": p["name"], "installed": inst, "logged": inst and logged_in(pid), "hint": p["hint"]}
        return out

    def node(self):
        return bool(which("node"))

    def models(self, force=False):
        c = cached_models()
        if force or time.time() - c.get("updated", 0) > MODELS_TTL:
            return refresh_models()
        return c

    def chats(self):
        res = []
        for f in CHATS.glob("*.json"):
            c = read_json(f, None)
            if c:
                provs = sorted({p["provider"] for p in c.get("participants") or []}, key=list(PROVIDERS).index)
                res.append({"id": c["id"], "title": c.get("title", "Chat"), "updated": c.get("updated", 0), "providers": provs})
        return sorted(res, key=lambda x: -x["updated"])

    def chat(self, cid):
        return load_chat(cid)

    def rename_chat(self, cid, title):
        with lock:
            c = load_chat(cid)
            if c:
                c["title"] = title.strip() or c["title"]
                save_chat(c)
        return True

    def delete_chat(self, cid):
        with lock:
            chat_path(cid).unlink(missing_ok=True)
        return True

    def set_participants(self, cid, parts):
        parts = clean_parts(parts)
        s = read_settings()
        s["last_participants"] = parts
        write_json(SETTINGS, s)
        if cid:
            with lock:
                c = load_chat(cid)
                if c:
                    c["participants"] = parts
                    save_chat(c)
                    return c
        return None

    def send(self, cid, text, target, parts=None):
        s = read_settings()
        with lock:
            c = load_chat(cid)
            if not c:
                c = {"id": uuid.uuid4().hex[:12], "title": title_from(text), "created": now(),
                     "participants": clean_parts(parts), "messages": []}
            targets = c["participants"] if target == "all" else [p for p in c["participants"] if p["id"] == target]
            if not targets:
                targets = c["participants"][:1]
            prompts = {p["id"]: build_prompt(c, p, text, int(s["history_limit"])) for p in targets}
            c["messages"].append({"role": "user", "text": text, "t": now()})
            save_chat(c)
        for p in targets:
            threading.Thread(target=self._work, args=(c["id"], p, prompts[p["id"]], s), daemon=True).start()
        return {"id": c["id"], "title": c["title"], "participants": c["participants"], "targets": [p["id"] for p in targets]}

    def _work(self, cid, part, prompt, s):
        text, err = run_provider(part, prompt, s)
        msg = {"role": "assistant", "pid": part["id"], "provider": part["provider"], "label": part["label"],
               "model": part.get("model", ""), "effort": part.get("effort", ""), "text": text, "error": err, "t": now()}
        with lock:
            c = load_chat(cid)
            if c:
                c["messages"].append(msg)
                save_chat(c)
        self._js(f"window.onReply({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

    def login(self, pid):
        return console(PROVIDERS[pid]["login"])

    def install(self, pid):
        return console(f"npm install -g {PROVIDERS[pid]['pkg']} && echo. && echo Done, go back to AI Profile.")

    def install_node(self):
        if WIN and console("winget install -e --id OpenJS.NodeJS.LTS && echo. && echo Done! Restart AI Profile."):
            return True
        webbrowser.open("https://nodejs.org")
        return True

    def get_memory(self):
        return MEMORY.read_text(encoding="utf-8")

    def save_memory(self, text):
        MEMORY.write_text(text.rstrip() + "\n", encoding="utf-8")
        sync_memory()
        return True

    def get_settings(self):
        return read_settings()

    def save_settings(self, s):
        cur = read_settings()
        cur.update(s)
        write_json(SETTINGS, cur)
        return True

    def open_folder(self):
        if WIN:
            os.startfile(DATA)
        return True


if __name__ == "__main__":
    init_files()
    api = Api()
    w = webview.create_window("AI Profile", str(BASE / "ui" / "index.html"), js_api=api,
                              width=1280, height=820, min_size=(900, 600), background_color="#262624")
    api._window = w
    webview.start()
