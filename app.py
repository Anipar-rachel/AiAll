import json, os, sys, shutil, subprocess, threading, time, uuid, webbrowser
from pathlib import Path
import webview

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA = Path(os.environ.get("APPDATA", str(Path.home()))) / "AIProfile"
CHATS = DATA / "chats"
WORK = DATA / "workspace"
MEMORY = DATA / "memory.md"
SETTINGS = DATA / "settings.json"
HOME = Path.home()
WIN = os.name == "nt"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEWCON = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

PROVIDERS = {
    "claude": {"name": "Claude", "bin": "claude", "pkg": "@anthropic-ai/claude-code", "login": "claude",
               "hint": "В открывшемся окне выбери вход через подписку Claude. Если сразу открылся чат, введи /login."},
    "gemini": {"name": "Gemini", "bin": "gemini", "pkg": "@google/gemini-cli", "login": "gemini",
               "hint": "В открывшемся окне выбери «Login with Google» и войди аккаунтом с подпиской."},
    "chatgpt": {"name": "ChatGPT", "bin": "codex", "pkg": "@openai/codex", "login": "codex login",
                "hint": "Откроется браузер: нажми «Sign in with ChatGPT» и войди своим аккаунтом."},
}

DEFAULT_SETTINGS = {"history_limit": 30, "timeout": 600, "target": "claude",
                    "models": {"claude": "", "gemini": "", "chatgpt": ""}}

lock = threading.Lock()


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
    s["models"] = {**DEFAULT_SETTINGS["models"], **(s.get("models") or {})}
    return s


def sync_memory():
    text = MEMORY.read_text(encoding="utf-8")
    for name in ("CLAUDE.md", "GEMINI.md", "AGENTS.md"):
        (WORK / name).write_text(text, encoding="utf-8")


def init_files():
    for d in (DATA, CHATS, WORK):
        d.mkdir(parents=True, exist_ok=True)
    if not MEMORY.exists():
        MEMORY.write_text("# Общая память\n\nФакты обо мне и моих проектах, которые должны знать все ИИ.\n", encoding="utf-8")
    sync_memory()


def chat_path(cid):
    return CHATS / f"{''.join(c for c in cid if c.isalnum())}.json"


def load_chat(cid):
    return read_json(chat_path(cid), None) if cid else None


def save_chat(c):
    c["updated"] = time.time()
    write_json(chat_path(c["id"]), c)


def title_from(text):
    t = " ".join(text.split())
    return t[:48] + ("…" if len(t) > 48 else "") or "Новый чат"


def build_prompt(messages, question, limit):
    lines = []
    for m in messages[-limit:]:
        who = "Пользователь" if m["role"] == "user" else PROVIDERS.get(m.get("provider"), {}).get("name", "ИИ")
        if not m.get("error"):
            lines.append(f"[{who}]: {m['text']}")
    ctx = "\n\n".join(lines) or "(это начало разговора)"
    return ("Ты один из трёх ИИ (Claude, Gemini, ChatGPT), которые ведут общий разговор с одним пользователем. "
            "Ответы других ИИ помечены их именами, можешь на них опираться, спорить с ними или продолжать их работу. "
            "Отвечай только на новый запрос.\n\n"
            f"=== История разговора ===\n{ctx}\n\n=== Новый запрос пользователя ===\n{question}")


def run_provider(pid, prompt, s):
    p = PROVIDERS[pid]
    exe = which(p["bin"])
    if not exe:
        return f"{p['name']} не установлен. Открой «Аккаунты» и нажми «Установить».", True
    model = (s.get("models") or {}).get(pid, "").strip()
    out_file = None
    if pid == "claude":
        cmd = [exe, "-p"] + (["--model", model] if model else [])
    elif pid == "gemini":
        cmd = [exe] + (["-m", model] if model else [])
    else:
        out_file = DATA / f"codex_{uuid.uuid4().hex[:8]}.txt"
        cmd = [exe, "exec", "--skip-git-repo-check", "--output-last-message", str(out_file)]
        cmd += (["-m", model] if model else []) + ["-"]
    env = dict(os.environ, PATH=search_path())
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=WORK, timeout=int(s["timeout"]), creationflags=NOWIN, env=env)
    except subprocess.TimeoutExpired:
        return f"{p['name']} не ответил за {s['timeout']} с.", True
    except Exception as e:
        return f"Не удалось запустить {p['name']}: {e}", True
    text = ""
    if out_file and out_file.exists():
        text = out_file.read_text(encoding="utf-8", errors="replace").strip()
        out_file.unlink(missing_ok=True)
    text = text or (r.stdout or "").strip()
    if text:
        return text, False
    err = (r.stderr or "").strip()[-2000:]
    if not logged_in(pid):
        return f"Нет входа в {p['name']}. Открой «Аккаунты» и нажми «Войти».\n\n```\n{err}\n```", True
    return f"Ошибка {p['name']} (код {r.returncode}):\n\n```\n{err or 'пустой ответ'}\n```", True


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
                "node": bool(which("node"))}

    def providers(self):
        out = {}
        for pid, p in PROVIDERS.items():
            inst = bool(which(p["bin"]))
            out[pid] = {"name": p["name"], "installed": inst, "logged": inst and logged_in(pid), "hint": p["hint"]}
        return out

    def node(self):
        return bool(which("node"))

    def chats(self):
        res = []
        for f in CHATS.glob("*.json"):
            c = read_json(f, None)
            if c:
                res.append({"id": c["id"], "title": c.get("title", "Чат"), "updated": c.get("updated", 0)})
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

    def send(self, cid, text, target):
        s = read_settings()
        s["target"] = target
        write_json(SETTINGS, s)
        targets = list(PROVIDERS) if target == "all" else [target]
        with lock:
            c = load_chat(cid) or {"id": uuid.uuid4().hex[:12], "title": title_from(text), "created": now(), "messages": []}
            prompt = build_prompt(c["messages"], text, int(s["history_limit"]))
            c["messages"].append({"role": "user", "text": text, "t": now()})
            save_chat(c)
        for pid in targets:
            threading.Thread(target=self._work, args=(c["id"], pid, prompt, s), daemon=True).start()
        return {"id": c["id"], "title": c["title"], "targets": targets}

    def _work(self, cid, pid, prompt, s):
        text, err = run_provider(pid, prompt, s)
        msg = {"role": "assistant", "provider": pid, "text": text, "error": err, "t": now()}
        with lock:
            c = load_chat(cid)
            if c:
                c["messages"].append(msg)
                save_chat(c)
        self._js(f"window.onReply({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

    def login(self, pid):
        return console(PROVIDERS[pid]["login"])

    def install(self, pid):
        return console(f"npm install -g {PROVIDERS[pid]['pkg']} && echo. && echo Готово, вернись в AI Profile.")

    def install_node(self):
        if WIN and console("winget install -e --id OpenJS.NodeJS.LTS && echo. && echo Готово! Перезапусти AI Profile."):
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
