import base64, socket, json, urllib.error, os, re, sys, shutil, subprocess, threading, time, uuid, webbrowser, urllib.request
from pathlib import Path
import webview
import webchat

VERSION = "0.17.0"
REPO = "Anipar-rachel/AiAll"
INSTANCE_PORT = 47391
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA = Path(os.environ.get("APPDATA", str(Path.home()))) / "AIProfile"
CHATS = DATA / "chats"
WORK = DATA / "workspace"
MEMORY = DATA / "memory.md"
SETTINGS = DATA / "settings.json"
MODELS_CACHE = DATA / "models_cache.json"
ACCESS = DATA / "model_access.json"
STATUS_CACHE = DATA / "status_cache.json"
ACCOUNTS = DATA / "accounts.json"
LIMITS = DATA / "limits.json"
CUSTOM = DATA / "custom_ais.json"
ACC_DIR = DATA / "accounts"
HOME = Path.home()
WIN = os.name == "nt"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_PROMPT = 30000  # keeps command lines under the Windows limit

PROVIDERS = {
    "claude": {"name": "Claude", "tool": "Claude Code", "bin": "claude", "npm": "@anthropic-ai/claude-code",
               "login": ["auth", "login"]},
    "gemini": {"name": "Gemini", "tool": "Antigravity CLI", "bin": "agy", "npm": None,
               "ps_install": "https://antigravity.google/cli/install.ps1", "login": ["login"]},
    "chatgpt": {"name": "ChatGPT", "tool": "Codex CLI", "bin": "codex", "npm": "@openai/codex", "login": ["login"]},
}
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
EFFORTS_ALL = ["minimal", "low", "medium", "high", "xhigh", "max"]
EFF_SUFFIX = re.compile(r"^(.*?)-(minimal|low|medium|high|xhigh|max)$")

MODEL_SOURCES = {
    "claude": "https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/types/model_param.py",
    "chatgpt": "https://raw.githubusercontent.com/openai/codex/main/codex-rs/models-manager/models.json",
}
ALIASES = {
    "claude": [{"id": "", "name": "Default"}, {"id": "opus", "name": "Opus (newest)"},
               {"id": "sonnet", "name": "Sonnet (newest)"}, {"id": "haiku", "name": "Haiku (newest)"}],
    "gemini": [{"id": "", "name": "Default"}],
    "chatgpt": [{"id": "", "name": "Default"}],
}
WEB_MODEL = {"id": "web", "name": "Web chat (manual, any plan)", "group": "web",
             "desc": "You paste the prompt into the official website and paste the answer back. Works on free plans."}
PLAN_NAMES = {"plus": "ChatGPT Plus", "pro": "ChatGPT Pro", "prolite": "ChatGPT Pro Lite", "promax": "ChatGPT Pro Max",
              "go": "ChatGPT Go", "free": "ChatGPT Free", "team": "ChatGPT Team", "business": "ChatGPT Business",
              "enterprise": "ChatGPT Enterprise", "edu": "ChatGPT Edu"}
NOISE = re.compile(r"256-color|Ripgrep is not available|Loaded cached credentials|DeprecationWarning|ExperimentalWarning|sign-in can end at any time|Renewing it does not|^\s*$", re.I)
AUTH_ERR = re.compile(r"not logged in|not signed in|please (log|sign) ?in|log ?in required|authentication required|run .{0,20}(login|/login)|invalid (api key|token|credentials)|unauthori[sz]ed|\b401\b|token (has )?expired|session expired", re.I)
ACCESS_ERR = re.compile(r"requires? (usage|extra) credits|usage credits|extra usage|switch to another model|not available (on|for|in|with) your|not included in your|(upgrade|subscribe) (your|to)|requires? (a |an )?(pro|max|plus|paid|team|subscription)|do(es)? not have access|no access to|not allowed (on|for) your|isn.t available on your", re.I)
UNKNOWN_ERR = re.compile(r"invalid model|unknown model|model .{0,40}not found|not a valid model", re.I)
EFFORT_ERR = re.compile(r"effort|reasoning|thinking", re.I)

DEFAULT_SETTINGS = {"history_limit": 30, "timeout": 600, "team_rounds": 3, "team_max_calls": 20,
                    "last_participants": [{"id": "p1", "provider": "claude", "model": "", "effort": "", "label": "Claude"}]}

lock = threading.Lock()
models_lock = threading.Lock()


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# ---------------- finding programs ----------------

def registry_path():
    if not WIN:
        return ""
    try:
        import winreg
        parts = []
        for root, key in ((winreg.HKEY_CURRENT_USER, r"Environment"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
            try:
                with winreg.OpenKey(root, key) as k:
                    parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
            except OSError:
                pass
        return os.pathsep.join(parts)
    except Exception:
        return ""


def search_path():
    la = os.environ.get("LOCALAPPDATA", "")
    extra = [Path(os.environ.get("APPDATA", "")) / "npm", Path(os.environ.get("ProgramFiles", "")) / "nodejs",
             HOME / ".local" / "bin", Path(la) / "Programs" / "agy", Path(la) / "agy" / "bin", Path(la) / "Antigravity" / "bin"]
    # programs installed while the app is open only appear in the registry PATH
    return os.pathsep.join([os.environ.get("PATH", ""), registry_path()] + [str(e) for e in extra])


def which(name):
    return shutil.which(name, path=search_path())


def env(extra=None):
    e = dict(os.environ, PATH=search_path(), NO_COLOR="1", FORCE_COLOR="0", TERM="dumb")
    e.update(extra or {})
    return e


def run(cmd, timeout=60, input=None, extra_env=None):
    return subprocess.run(cmd, input=input, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=WORK, timeout=timeout, creationflags=NOWIN, env=env(extra_env))


# ---------------- accounts (several sign-ins per AI) ----------------
# Claude Code keeps a sign-in in CLAUDE_CONFIG_DIR, Codex in CODEX_HOME: one folder per extra account.
# Antigravity keeps its sign-in in the Windows credential store, so Gemini has one account.
MULTI = {"claude": "CLAUDE_CONFIG_DIR", "chatgpt": "CODEX_HOME"}


def load_accounts():
    a = read_json(ACCOUNTS, {}) or {}
    for pid in PROVIDERS:
        lst = [x for x in a.get(pid, []) if x.get("id")]
        if not any(x["id"] == "default" for x in lst):
            lst.insert(0, {"id": "default", "name": "Main"})
        a[pid] = lst if pid in MULTI else lst[:1]
    return a


def acc_dir(pid, acc):
    return ACC_DIR / pid / re.sub(r"\W", "", acc)


def acc_env(pid, acc):
    if not acc or acc == "default" or pid not in MULTI:
        return {}
    d = acc_dir(pid, acc)
    d.mkdir(parents=True, exist_ok=True)
    return {MULTI[pid]: str(d)}


def codex_home(acc="default"):
    if acc and acc != "default":
        return acc_dir("chatgpt", acc)
    return Path(os.environ.get("CODEX_HOME", HOME / ".codex"))


def claude_home(acc="default"):
    return acc_dir("claude", acc) if acc and acc != "default" else HOME / ".claude"


def save_limits(key, windows, raw=None):
    if not windows:
        return
    with models_lock:
        lim = read_json(LIMITS, {}) or {}
        old = (lim.get(key) or {}).get("windows") or []
        if all(w.get("used") is None for w in windows) and any(w.get("used") is not None for w in old):
            # a status-only event ("allowed") must not wipe the percentages from a /usage report
            if any(w.get("status") == "rejected" for w in windows):
                old = [dict(w, status="rejected") for w in old]
            lim[key] = {"updated": (lim.get(key) or {}).get("updated", time.time()), "windows": old}
            write_json(LIMITS, lim)
            return
        lim[key] = {"updated": time.time(), "windows": windows}
        if raw:
            lim[key]["raw"] = raw[-3000:]
        write_json(LIMITS, lim)


def win_name(minutes, fallback=""):
    m = {300: "5-hour", 10080: "Weekly", 1440: "Daily", 43200: "Monthly"}
    return m.get(int(minutes or 0), fallback or (f"{int(minutes) // 60} h" if minutes else "Limit"))


def ts_seconds(v):
    try:
        v = float(v)
        return v / 1000 if v > 1e11 else v
    except Exception:
        return None


def clean_err(text):
    lines = [l for l in (text or "").splitlines() if not NOISE.search(l)]
    return "\n".join(lines).strip()[-1800:]


# ---------------- your own AIs (API key) ----------------
# Keys are encrypted with Windows DPAPI: only this Windows user on this PC can decrypt them.

API_KINDS = {
    "openai": "OpenAI-compatible (OpenAI, OpenRouter, Groq, DeepSeek, Ollama, LM Studio…)",
    "anthropic": "Anthropic API",
    "gemini": "Google Gemini API",
}

try:
    import ctypes as _ct
    from ctypes import wintypes as _wt

    class _BLOB(_ct.Structure):
        _fields_ = [("cbData", _wt.DWORD), ("pbData", _ct.POINTER(_ct.c_char))]

    _crypt = _ct.windll.crypt32
    _kern = _ct.windll.kernel32

    def _dpapi(data, protect):
        src = _BLOB(len(data), _ct.cast(_ct.create_string_buffer(data, len(data)), _ct.POINTER(_ct.c_char)))
        out = _BLOB()
        fn = _crypt.CryptProtectData if protect else _crypt.CryptUnprotectData
        if not fn(_ct.byref(src), None, None, None, None, 0, _ct.byref(out)):
            raise OSError("DPAPI failed")
        try:
            return _ct.string_at(out.pbData, out.cbData)
        finally:
            _kern.LocalFree(out.pbData)
    DPAPI = True
except Exception:
    DPAPI = False


def protect_key(key):
    if not key:
        return ""
    if DPAPI:
        return "dpapi:" + base64.b64encode(_dpapi(key.encode(), True)).decode()
    return "plain:" + base64.b64encode(key.encode()).decode()


def unprotect_key(stored):
    try:
        kind, data = (stored or "").split(":", 1)
        raw = base64.b64decode(data)
        return (_dpapi(raw, False) if kind == "dpapi" else raw).decode()
    except Exception:
        return ""


def load_custom():
    return [c for c in (read_json(CUSTOM, []) or []) if c.get("id")]


def custom_by_id(cid):
    return next((c for c in load_custom() if c["id"] == cid), None)


def is_custom(pid):
    return str(pid).startswith("x_")


def http_json(url, body=None, headers=None, timeout=60, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Content-Type": "application/json", "User-Agent": "AIProfile", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(txt)
            msg = (j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error") or j.get("message")
        except Exception:
            msg = txt[:300]
        raise RuntimeError(f"HTTP {e.code}: {msg or e.reason}")


def custom_call(c, prompt, timeout=600, model=None):
    key, kind, model = unprotect_key(c.get("key")), c.get("kind", "openai"), model or c.get("model", "")
    system = c.get("system", "").strip()
    if kind == "anthropic":
        body = {"model": model, "max_tokens": 8192, "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        j = http_json("https://api.anthropic.com/v1/messages", body,
                      {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout)
        return "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text").strip()
    if kind == "gemini":
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        j = http_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", body,
                      {"x-goog-api-key": key}, timeout)
        cands = j.get("candidates") or []
        return "".join(p.get("text", "") for p in ((cands[0].get("content") or {}).get("parts") or [])).strip() if cands else ""
    base = (c.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    j = http_json(f"{base}/chat/completions", {"model": model, "messages": msgs},
                  {"Authorization": f"Bearer {key}"} if key else {}, timeout)
    ch = j.get("choices") or []
    msg = (ch[0].get("message") or {}) if ch else {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
    return (content or "").strip()


def custom_list_models(c):
    key, kind = unprotect_key(c.get("key")), c.get("kind", "openai")
    if kind == "anthropic":
        j = http_json("https://api.anthropic.com/v1/models?limit=100", None, {"x-api-key": key, "anthropic-version": "2023-06-01"}, 20)
        return [m["id"] for m in j.get("data", [])]
    if kind == "gemini":
        j = http_json("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", None, {"x-goog-api-key": key}, 20)
        return [m["name"].split("/", 1)[-1] for m in j.get("models", [])
                if "generateContent" in (m.get("supportedGenerationMethods") or [])]
    base = (c.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    j = http_json(f"{base}/models", None, {"Authorization": f"Bearer {key}"} if key else {}, 20)
    return sorted(m["id"] for m in j.get("data", []) if m.get("id"))


# ---------------- accounts & plans ----------------

def jwt_payload(token):
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except Exception:
        return {}


def codex_auth(acc="default"):
    return read_json(codex_home(acc) / "auth.json", None)


def codex_plan(acc="default"):
    a = codex_auth(acc) or {}
    tok = (a.get("tokens") or {}).get("id_token") or ""
    if isinstance(tok, dict):
        tok = tok.get("raw_jwt", "")
    p = jwt_payload(tok).get("https://api.openai.com/auth", {})
    return p.get("chatgpt_plan_type") or ""


def claude_creds(acc="default"):
    return read_json(claude_home(acc) / ".credentials.json", None)


def claude_quick_logged(acc="default"):
    if claude_creds(acc):
        return True
    if acc and acc != "default":
        j = claude_home(acc) / ".claude.json"
        return j.exists() and "oauthAccount" in j.read_text(encoding="utf-8", errors="ignore")
    j = HOME / ".claude.json"
    try:
        return j.exists() and "oauthAccount" in j.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return False


def npm_latest(pkg):
    try:
        req = urllib.request.Request(f"https://registry.npmjs.org/{pkg}/latest", headers={"User-Agent": "AIProfile"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode()).get("version", "")
    except Exception:
        return ""


def parse_ver(text):
    m = re.search(r"(\d+\.\d+\.\d+)", text or "")
    return m.group(1) if m else ""


def newer(a, b):
    try:
        return tuple(map(int, a.split("."))) > tuple(map(int, b.split(".")))
    except Exception:
        return False


def parse_agy_models(text):
    out, seen = [], set()
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(?:[*>•\-]\s*)?([a-z][a-z0-9]*(?:[.\-][a-z0-9]+)+)\b\s*(.*)$", line)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        desc = re.sub(r"^[\s:|(\-–—]+|[)\s]+$", "", m.group(2))
        out.append({"id": m.group(1), "name": pretty_slug(m.group(1)), "desc": desc})
    return out


def group_agy(raw):
    """agy model slugs carry the effort level (gemini-x-low/-medium/-high): merge them into one model with efforts."""
    groups, order = {}, []
    for m in raw or []:
        mm = EFF_SUFFIX.match(m["id"])
        base, eff = (mm.group(1), mm.group(2)) if mm else (m["id"], "")
        if base not in groups:
            groups[base] = {"id": base, "name": pretty_slug(base), "desc": "", "efforts": [], "slugs": {}, "group": "latest"}
            order.append(base)
        g = groups[base]
        g["slugs"][eff] = m["id"]
        if eff:
            g["efforts"].append(eff)
            if "default" in (m.get("desc") or "").lower():
                g["default_effort"] = eff
        elif m.get("desc"):
            g["desc"] = m["desc"]
    out = []
    for b in order:
        g = groups[b]
        g["efforts"] = [e for e in EFFORTS_ALL if e in g["efforts"]]
        g.setdefault("default_effort", "medium" if "medium" in g["efforts"] else (g["efforts"][0] if g["efforts"] else ""))
        out.append(g)
    return out


def agy_model_args(model, effort):
    groups = group_agy(((read_json(STATUS_CACHE, {}) or {}).get("gemini") or {}).get("models"))
    g = next((x for x in groups if x["id"] == model), None)
    if g and g["efforts"]:
        slug = g["slugs"].get(effort) or g["slugs"].get(g["default_effort"]) or g["slugs"].get("") or model
        return ["--model", slug]
    if g:
        return ["--model", g["slugs"].get("", model)] + (["--effort", effort] if effort else [])
    return (["--model", model] if model else []) + (["--effort", effort] if effort and not model else [])


def pretty_slug(s):
    return " ".join(t.upper() if len(t) <= 2 and not t.isdigit() else t.capitalize() for t in s.split("-"))


def full_status(pid, acc="default"):
    """Slow check (runs programs): version, latest version, sign-in and plan."""
    p = PROVIDERS[pid]
    xe = acc_env(pid, acc)
    exe = which(p["bin"])
    st = {"installed": bool(exe), "logged": False, "plan": "", "version": "", "latest": "", "checked": time.time()}
    if not exe:
        return st
    try:
        st["version"] = parse_ver(run([exe, "--version"], 30).stdout)
    except Exception:
        pass
    if p["npm"]:
        st["latest"] = npm_latest(p["npm"])
    if pid == "claude":
        try:
            r = run([exe, "auth", "status", "--json"], 30, extra_env=xe)
            j = json.loads(r.stdout)
            st["logged"] = bool(j.get("loggedIn", r.returncode == 0))
            sub = j.get("subscriptionType") or j.get("subscription") or ""
            st["plan"] = f"Claude {sub.capitalize()}" if sub and "claude" not in sub.lower() else sub
        except Exception:
            st["logged"] = claude_quick_logged(acc)
        if not st["plan"]:
            sub = ((claude_creds(acc) or {}).get("claudeAiOauth") or {}).get("subscriptionType", "")
            st["plan"] = f"Claude {sub.capitalize()}" if sub else ""
        st["limited"] = st["logged"] and (not st["plan"] or "free" in st["plan"].lower())
    elif pid == "chatgpt":
        st["logged"] = bool(codex_auth(acc))
        plan = codex_plan(acc)
        st["plan_id"] = plan
        st["plan"] = PLAN_NAMES.get(plan, plan.capitalize() if plan else "")
        st["limited"] = plan == "free"
    else:
        try:
            st["logged"] = run([exe, "login", "--status"], 30).returncode == 0
        except Exception:
            pass
        if st["logged"]:
            try:
                st["models"] = parse_agy_models(run([exe, "models"], 60).stdout)
            except Exception:
                st["models"] = []
            st["plan"] = "Google account"
    return st


# ---------------- models ----------------

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AIProfile"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode("utf-8", "replace")


def parse_claude(text):
    ids = []
    for mid in re.findall(r'"(claude-[a-z0-9-]+)"', text):
        if re.search(r"-\d{8}$", mid) or "mythos" in mid or mid in ids:
            continue
        ids.append(mid)
    newest = {}
    for mid in ids:
        parts = mid.split("-")[1:]
        fam, ver = parts[0], tuple(int(x) for x in parts[1:] if x.isdigit())
        if fam not in newest or ver > newest[fam]:
            newest[fam] = ver
    out = []
    for mid in ids:
        parts = mid.split("-")[1:]
        fam, ver = parts[0], tuple(int(x) for x in parts[1:] if x.isdigit())
        out.append({"id": mid, "name": f"{fam.capitalize()} {'.'.join(map(str, ver))}",
                    "group": "latest" if ver == newest[fam] else "older"})
    return out


def parse_chatgpt(text):
    out = []
    for m in sorted([m for m in json.loads(text).get("models", []) if m.get("visibility") == "list"],
                    key=lambda m: m.get("priority", 999)):
        lv = [x.get("effort") if isinstance(x, dict) else x for x in m.get("supported_reasoning_levels") or []]
        desc = m.get("description", "")
        older = bool(m.get("upgrade")) or bool(re.search(r"legacy|previous", desc, re.I))
        out.append({"id": m["slug"], "name": m.get("display_name") or m["slug"], "desc": desc,
                    "efforts": [e for e in lv if e and e != "persistent"], "plans": m.get("available_in_plans") or [],
                    "group": "older" if older else "latest"})
    return out


PARSERS = {"claude": parse_claude, "chatgpt": parse_chatgpt}


def refresh_online_models():
    with models_lock:
        old = read_json(MODELS_CACHE, {}) or {}
        res = {"updated": time.time(), "models": {}, "errors": {}}
        for pid, url in MODEL_SOURCES.items():
            try:
                lst = PARSERS[pid](fetch(url))
                if not lst:
                    raise ValueError("empty list")
                res["models"][pid] = lst
            except Exception as e:
                res["errors"][pid] = str(e)[:200]
                res["models"][pid] = (old.get("models") or {}).get(pid, [])
        if len(res["errors"]) < len(MODEL_SOURCES):
            write_json(MODELS_CACHE, res)
        return res


def model_view(status):
    """Model lists with groups and availability for the signed-in plan."""
    cache = read_json(MODELS_CACHE, {}) or {}
    access = read_json(ACCESS, {}) or {}
    out = {}
    for pid in PROVIDERS:
        lst = [dict(m, group="alias") for m in ALIASES[pid]]
        st = status.get(pid, {})
        if pid == "gemini":
            lst += [dict(m, available=True) for m in group_agy(st.get("models", []))]
        else:
            for m in (cache.get("models") or {}).get(pid, []):
                m = dict(m)
                if pid == "chatgpt" and st.get("plan_id") and m.get("plans"):
                    m["available"] = st["plan_id"] in m["plans"]
                a = (access.get(pid) or {}).get(m["id"])
                if a is not None:
                    m["available"] = a
                m.pop("plans", None)
                lst.append(m)
        acc = access.get(pid) or {}
        for m in lst:
            m["effort_na"] = [e for e in EFFORTS_ALL if acc.get(f"{m['id']}|{e}") is False]
        if pid == "claude":  # Gemini and ChatGPT already work on free plans through their CLIs
            lst.append(dict(WEB_MODEL))
        out[pid] = lst
    return {"models": out, "updated": cache.get("updated", 0), "errors": cache.get("errors", {})}


def set_access(pid, model, ok):
    with models_lock:
        a = read_json(ACCESS, {}) or {}
        a.setdefault(pid, {})[model] = ok
        write_json(ACCESS, a)


# ---------------- chats ----------------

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


def chat_path(cid):
    return CHATS / f"{''.join(c for c in cid if c.isalnum())}.json"


def normalize(c):
    if not c.get("participants"):
        c["participants"] = [{"id": p, "provider": p, "model": "", "effort": "", "label": PROVIDERS[p]["name"]} for p in PROVIDERS]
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
    out, customs = [], {c["id"]: c for c in load_custom()}
    for p in parts or []:
        if p.get("provider") in customs:
            out.append({"id": re.sub(r"\W", "", str(p.get("id") or "")) or uuid.uuid4().hex[:6], "provider": p["provider"],
                        "model": "", "effort": "", "account": "default",
                        "label": str(p.get("label") or customs[p["provider"]].get("name", "AI"))[:80],
                        "parent": re.sub(r"\W", "", str(p.get("parent") or ""))})
        elif p.get("provider") in PROVIDERS:
            out.append({"id": re.sub(r"\W", "", str(p.get("id") or "")) or uuid.uuid4().hex[:6], "provider": p["provider"],
                        "model": re.sub(r"[^\w.\-]", "", str(p.get("model") or "")),
                        "effort": re.sub(r"[^a-z]", "", str(p.get("effort") or "").lower()),
                        "account": re.sub(r"\W", "", str(p.get("account") or "")) or "default",
                        "label": str(p.get("label") or PROVIDERS[p["provider"]]["name"])[:80],
                        "parent": re.sub(r"\W", "", str(p.get("parent") or ""))})
    ids = {p["id"] for p in out}
    by_id = {p["id"]: p for p in out}
    for p in out:  # drop unknown managers and loops
        seen, cur = {p["id"]}, p
        while cur.get("parent"):
            nxt = by_id.get(cur["parent"])
            if not nxt or nxt["id"] in seen:
                p["parent"] = ""
                break
            seen.add(nxt["id"])
            cur = nxt
    return out or list(DEFAULT_SETTINGS["last_participants"])


def title_from(text):
    t = " ".join(text.split())
    return (t[:48] + ("…" if len(t) > 48 else "")) or "New chat"


def build_prompt(c, me, question, limit):
    others = ", ".join(p["label"] for p in c["participants"] if p["id"] != me["id"]) or "nobody else"
    model_note = f"This request is being run on the model \"{me['model']}\" selected by the user. " if me.get("model") and me["model"] != "web" else ""
    head = (f"You are \"{me['label']}\", one of several AI assistants in a shared group chat with one user. {model_note}"
            f"Other AIs in this chat: {others}. Their messages are labeled with their names; you may build on them, "
            "correct them or disagree. Answer only the new request, in the user's language.\n\n")
    tail = f"\n\n=== New request from the user ===\n{question}"
    lines = []
    for m in c["messages"][-limit:]:
        if not m.get("error") and m["role"] in ("user", "assistant"):
            lines.append(f"[{'User' if m['role'] == 'user' else m.get('label', 'AI')}]: {m['text']}")
    while lines and len(head) + len(tail) + sum(len(l) + 2 for l in lines) > MAX_PROMPT:
        lines.pop(0)
    ctx = "\n\n".join(lines) or "(this is the start of the conversation)"
    return (head + f"=== Conversation so far ===\n{ctx}" + tail)[-MAX_PROMPT:]


def codex_session_info(since, acc="default"):
    """Codex writes each run to <CODEX_HOME>/sessions/.../rollout-*.jsonl: the model that actually ran
    and the plan's rate-limit windows (used %, reset time)."""
    root = codex_home(acc) / "sessions"
    try:
        files = [f for f in root.rglob("rollout-*.jsonl") if f.stat().st_mtime >= since - 2]
    except Exception:
        return "", []
    for f in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)[:3]:
        model, limits = "", None
        try:
            for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                if '"model"' not in line and '"rate_limits"' not in line:
                    continue
                j = json.loads(line)
                pl = j.get("payload") if isinstance(j.get("payload"), dict) else j
                if not isinstance(pl, dict):
                    continue
                if pl.get("model"):
                    model = pl["model"]
                if isinstance(pl.get("rate_limits"), dict):
                    limits = pl["rate_limits"]
        except Exception:
            continue
        wins = []
        for k in ("primary", "secondary"):
            w = (limits or {}).get(k)
            if isinstance(w, dict) and w.get("used_percent") is not None:
                wins.append({"name": win_name(w.get("window_minutes"), k.capitalize()), "used": round(float(w["used_percent"]), 1),
                             "resets_at": ts_seconds(w.get("resets_at"))})
        if model or wins:
            return model, wins
    return "", []


def parse_usage_text(text):
    """Parse a /usage text report ("Current session  42% used  Resets 5pm" and similar) into limit windows."""
    wins, prev = [], ""
    for raw in (text or "").splitlines():
        line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw).strip()
        if not line:
            continue
        m = re.search(r"(\d{1,3}(?:[.,]\d+)?)\s*%", line)
        if m:
            label = re.sub(r"[█▉▊▋▌▍▎▏░▒▓■□▇▆▅▄▃▂▁|\[\]#=\-]+", " ", line[:m.start()]).strip(" :·-")
            label = re.sub(r"\s{2,}", " ", label) or prev or "Usage"
            used = float(m.group(1).replace(",", "."))
            ctx = (prev + " " + line).lower()
            # "89% left", "Remaining: 89%", "quota available 89%" mean what is left, not what is used
            if re.search(r"\b(left|remaining|remain|available|available quota)\b", ctx) and not re.search(r"\bused\b", line, re.I):
                used = 100 - used
            label = re.sub(r"\b(remaining|left|available|used)\b[:]?", "", label, flags=re.I).strip(" :·-")
            label = label or prev or "Usage"
            wins.append({"name": label[:40], "used": round(used, 1)})
            rest = line[m.end():]
            r = re.search(r"(resets?.*)$", rest, re.I)
            if r:
                wins[-1]["resets_text"] = r.group(1).strip()[:60]
        elif wins and re.match(r"resets?\b", line, re.I) and "resets_text" not in wins[-1]:
            wins[-1]["resets_text"] = line[:60]
        else:
            prev = re.sub(r"\s{2,}", " ", line)[:40]
    return wins[:6]


def claude_stream(stdout):
    """Parse claude -p --output-format stream-json: final result object and rate_limit_event windows."""
    result, wins = None, {}
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            j = json.loads(line)
        except Exception:
            continue
        if j.get("type") == "result":
            result = j
        elif j.get("type") == "rate_limit_event":
            info = j.get("rate_limit_info") or j
            kind = str(info.get("rateLimitType") or info.get("rate_limit_type") or "limit")
            name = {"five_hour": "5-hour", "seven_day": "Weekly", "seven_day_opus": "Weekly (Opus)",
                    "seven_day_sonnet": "Weekly (Sonnet)"}.get(kind, kind.replace("_", " ").capitalize())
            used = info.get("utilization", info.get("used_percentage"))
            if used is not None:
                used = float(used) * (100 if float(used) <= 1 else 1)
            wins[name] = {"name": name, "used": round(used, 1) if used is not None else None,
                          "status": info.get("status", ""), "resets_at": ts_seconds(info.get("resetsAt") or info.get("resets_at"))}
    return result, list(wins.values())


def effName(e):
    return {"xhigh": "Extra high"}.get(e, e.capitalize())


def run_provider(part, prompt, s):
    if is_custom(part["provider"]):
        c = custom_by_id(part["provider"])
        if not c:
            return "This AI was deleted. Remove it in Participants.", True, ""
        try:
            text = custom_call(c, prompt, int(s.get("timeout", 600)))
            return (text, False, c.get("model", "")) if text else ("The API returned an empty answer.", True, "")
        except Exception as e:
            return f"**{c.get('name', 'Your AI')}** API error:\n\n```\n{str(e)[:1500]}\n```", True, ""
    pid, model, effort = part["provider"], part.get("model", "").strip(), part.get("effort", "").strip()
    acc = part.get("account") or "default"
    xe = acc_env(pid, acc)
    p = PROVIDERS[pid]
    exe = which(p["bin"])
    if not exe:
        return f"{p['tool']} is not installed. Open Accounts and click Install.", True, ""
    out_file, served, started = None, "", time.time()
    if pid == "claude":
        cmd = [exe, "-p", "--output-format", "stream-json", "--verbose"] + (["--model", model] if model else []) + (["--effort", effort] if effort else [])
        stdin = prompt
    elif pid == "gemini":
        margs = agy_model_args(model, effort)
        cmd = [exe, "-p", prompt, "--output-format", "json"] + margs
        stdin = ""
        if "--model" in margs:
            served = margs[margs.index("--model") + 1]  # headless agy never falls back to another model
    else:
        out_file = DATA / f"codex_{uuid.uuid4().hex[:8]}.txt"
        cmd = [exe, "exec", "--skip-git-repo-check", "--output-last-message", str(out_file)]
        cmd += (["-m", model] if model else []) + (["-c", f"model_reasoning_effort={effort}"] if effort else []) + ["-"]
        stdin = prompt
    try:
        r = run(cmd, int(s["timeout"]), stdin, xe)
    except subprocess.TimeoutExpired:
        return f"{part['label']} did not answer within {s['timeout']} s.", True, ""
    except Exception as e:
        return f"Could not start {p['tool']}: {e}", True, ""
    text, err = "", clean_err(r.stderr)
    if out_file and out_file.exists():
        text = out_file.read_text(encoding="utf-8", errors="replace").strip()
        out_file.unlink(missing_ok=True)
        served, wins = codex_session_info(started, acc)
        save_limits(f"{pid}@{acc}", wins)
    elif pid == "claude":
        try:
            j, wins = claude_stream(r.stdout)
            save_limits(f"{pid}@{acc}", wins)
            if j is None:
                j = json.loads(r.stdout)
            mu = j.get("modelUsage") or {}
            served = max(mu, key=lambda k: (mu[k] or {}).get("outputTokens", 0) if isinstance(mu[k], dict) else 0) if mu else (j.get("model") or "")
            if j.get("is_error") or j.get("subtype", "success") != "success":
                err = (str(j.get("result") or j.get("error") or "") + ("\n" + err if err else "")).strip()
                r.returncode = r.returncode or 1
            else:
                text = (j.get("result") or "").strip()
        except Exception:
            text = (r.stdout or "").strip()
    elif pid == "gemini":
        try:
            j = json.loads(r.stdout)
            text = (j.get("response") or "").strip() if j.get("status", "SUCCESS") == "SUCCESS" else ""
            err = str(j.get("error") or err)
        except Exception:
            text = (r.stdout or "").strip() if r.returncode == 0 else ""
    else:
        text = (r.stdout or "").strip()
    if r.returncode != 0 and text:
        # the CLIs print some errors to stdout: treat them as errors, not answers
        err = (clean_err(text) + ("\n" + err if err else "")).strip()
        text = ""
    if text and r.returncode == 0:
        if model:
            set_access(pid, model, True)
        if effort:
            set_access(pid, f"{model}|{effort}", True)
        return text, False, served
    if text:
        return text, False, served
    if AUTH_ERR.search(err):
        return f"Not signed in to {p['tool']}. Open Accounts and click Sign in.\n\n```\n{err}\n```", True, ""
    if effort and EFFORT_ERR.search(err) and (ACCESS_ERR.search(err) or UNKNOWN_ERR.search(err) or re.search(r"invalid|unsupported|not support", err, re.I)):
        set_access(pid, f"{model}|{effort}", False)
        return f"**{effName(effort)}** effort isn't available for **{part['label']}**. It is now hidden; pick another level.\n\n```\n{err}\n```", True, ""
    if model and (ACCESS_ERR.search(err) or UNKNOWN_ERR.search(err)):
        set_access(pid, model, False)
        why = ("needs paid usage credits, it is not included in your plan" if re.search(r"credit", err, re.I)
               else "is not available on your plan" if ACCESS_ERR.search(err) else "is not recognized for your account")
        return f"**{part['label']}** {why}. Pick another model in Participants.\n\n```\n{err}\n```", True, ""
    return f"{p['tool']} error (code {r.returncode}):\n\n```\n{err or 'empty answer'}\n```", True, ""


# ---------------- team mode ----------------

DELEGATE_RE = re.compile(r"<delegate\s+to\s*=\s*[\"']?([\w-]+)[\"']?\s*>(.*?)</delegate>", re.S | re.I)
FINAL_RE = re.compile(r"<final>(.*?)</final>", re.S | re.I)


def team_tree(parts):
    """Lead = first participant without a manager; other top-level participants report to the lead."""
    auto = [p for p in parts if p.get("model") != "web"]
    if not auto:
        return None, {}
    ids = {p["id"] for p in auto}
    tops = [p for p in auto if not p.get("parent") or p["parent"] not in ids]
    lead = tops[0]
    kids = {p["id"]: [] for p in auto}
    for p in auto:
        if p is lead:
            continue
        boss = p["parent"] if p.get("parent") in ids else lead["id"]
        kids[boss].append(p)
    return lead, kids


def chat_context(c, limit):
    lines = [f"[{'User' if m['role'] == 'user' else m.get('label', 'AI')}]: {m['text']}"
             for m in c["messages"][-limit:] if m["role"] in ("user", "assistant") and not m.get("error")]
    ctx = "\n\n".join(lines)
    return ctx[-12000:] if ctx else "(no earlier messages)"


def lead_prompt(me, team, request, task, boss, ctx, transcript, rounds_left, final_only):
    roster = "\n".join(f"- id \"{p['id']}\": {p['label']}" for p in team)
    who = f"the user's request" if not boss else f"a task from your manager {boss['label']}"
    parts = [f"You are \"{me['label']}\", the manager of a small AI team working on {who}.",
             f"Your team members:\n{roster}",
             "Split the work: give each member a clear, self-contained task. Members only see the task you write, "
             "plus the user's original request. You can give a member several tasks over the rounds, pass one member's "
             "result to another, or ask for corrections.",
             "To give tasks, reply ONLY with blocks like:\n<delegate to=\"MEMBER_ID\">task text</delegate>\n"
             "You get all results back in the next round. When the work is done, reply with:\n<final>the complete answer</final>\n"
             "Write the final answer in the user's language; it is shown to the user as your answer.",
             f"Rounds left: {rounds_left}." + (" No more delegation is possible now: reply with <final>…</final>." if final_only else ""),
             f"=== Chat so far ===\n{ctx}",
             f"=== User's request ===\n{request}"]
    if boss:
        parts.append(f"=== Task from {boss['label']} ===\n{task}\n(Your <final> goes back to {boss['label']}.)")
    if transcript:
        parts.append("=== Work so far ===\n" + "\n\n".join(transcript))
    return "\n\n".join(parts)[-MAX_PROMPT:]


def member_prompt(me, boss, request, task):
    return (f"You are \"{me['label']}\", a member of an AI team. Your manager {boss['label']} gave you a task. "
            "Do it completely and reply with the result only, in the language of the task.\n\n"
            f"=== The user's original request (context) ===\n{request}\n\n=== Your task from {boss['label']} ===\n{task}")[-MAX_PROMPT:]


# ---------------- API for the window ----------------

class Api:
    def __init__(self):
        self._window = None
        self._jobs = {}
        self._status = read_json(STATUS_CACHE, {}) or {}
        self._quick = {}
        self._web = webchat.Watcher()
        self._app_latest = ""
        threading.Thread(target=self._startup, daemon=True).start()

    def _js(self, code):
        try:
            self._window.evaluate_js(code)
        except Exception:
            pass

    def _startup(self):
        try:
            refresh_online_models()
        except Exception:
            pass
        try:
            self._app_latest = parse_ver(re.search(r'VERSION = "([^"]+)"', fetch(f"https://raw.githubusercontent.com/{REPO}/main/app.py")).group(1))
        except Exception:
            self._app_latest = ""
        for pid in PROVIDERS:
            for a in load_accounts()[pid]:
                self._refresh_status(pid, a["id"])
        self._js("window.onStatus && window.onStatus()")
        if self._status.get("gemini", {}).get("logged"):
            self.check_limits("gemini")
        # Claude has no list of plan models: test them once per plan (one tiny request per model)
        st = self._status.get("claude", {})
        checked = ((read_json(ACCESS, {}) or {}).get("_plans") or {}).get("claude")
        if st.get("logged") and st.get("plan") and checked != st.get("plan"):
            self.check_access("claude", efforts=False)

    def _refresh_status(self, pid, acc="default"):
        try:
            self._status[pid if acc == "default" else f"{pid}@{acc}"] = full_status(pid, acc)
            write_json(STATUS_CACHE, self._status)
        except Exception:
            pass

    def _quick_logged(self, pid, installed):
        if not installed:
            return False
        if pid == "claude":
            return claude_quick_logged() or self._status.get(pid, {}).get("logged", False)
        if pid == "chatgpt":
            return bool(codex_auth())
        q = self._quick.get(pid)
        if q and time.time() - q[0] < 15:
            return q[1]
        try:
            ok = run([which("agy"), "login", "--status"], 20).returncode == 0
        except Exception:
            ok = False
        self._quick[pid] = (time.time(), ok)
        return ok

    # ----- jobs (install / sign in / update) run hidden, progress shown in the app -----
    def _job(self, pid, kind, cmd, shell=False, acc="default"):
        key = pid if acc == "default" else f"{pid}@{acc}"
        if self._jobs.get(key, {}).get("state") == "running":
            return False
        job = {"kind": kind, "state": "running", "msg": "Starting…"}
        self._jobs[key] = job
        xe = acc_env(pid, acc) if pid in PROVIDERS else {}

        def work():
            try:
                pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      text=True, encoding="utf-8", errors="replace", cwd=WORK, env=env(xe),
                                      creationflags=NOWIN, shell=shell)
                for line in pr.stdout:
                    line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).strip()
                    if line and not NOISE.search(line):
                        job["msg"] = line[:160]
                code = pr.wait(timeout=1800)
                job["state"] = "ok" if code == 0 else "error"
                if code != 0:
                    job["msg"] = f"Failed (code {code}): {job['msg']}"
            except Exception as e:
                job["state"], job["msg"] = "error", str(e)[:200]
            self._quick.pop(pid, None)
            if pid in PROVIDERS:
                self._refresh_status(pid, acc)
            self._js("window.onStatus && window.onStatus()")

        threading.Thread(target=work, daemon=True).start()
        return True

    def install(self, pid):
        p = PROVIDERS[pid]
        if p["npm"]:
            npm = which("npm")
            if not npm:
                return "node"
            return self._job(pid, "install", [npm, "install", "-g", f"{p['npm']}@latest"])
        if WIN:
            return self._job(pid, "install", ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                                              f"irm {p['ps_install']} | iex"])
        return self._job(pid, "install", "curl -fsSL https://antigravity.google/cli/install.sh | bash", shell=True)

    def update(self, pid):
        return self.install(pid)

    def login(self, pid, acc="default"):
        exe = which(PROVIDERS[pid]["bin"])
        if not exe:
            return False
        return self._job(pid, "login", [exe] + PROVIDERS[pid]["login"], acc=acc or "default")

    def cancel(self, pid, acc="default"):
        self._jobs.pop(pid if acc in ("", "default") else f"{pid}@{acc}", None)
        return True

    # ----- your own AIs -----
    def custom_list(self):
        return [{k: v for k, v in c.items() if k != "key"} | {"has_key": bool(c.get("key"))} for c in load_custom()]

    def custom_kinds(self):
        return API_KINDS

    def _custom_merge(self, data):
        old = custom_by_id(data.get("id")) or {}
        c = {"id": old.get("id") or "x_" + uuid.uuid4().hex[:8],
             "name": (data.get("name") or "").strip()[:40] or "My AI",
             "avatar": str(data.get("avatar") or "")[:200000] if str(data.get("avatar") or "").startswith("data:image/") else "",
             "emoji": str(data.get("emoji") or "")[:4], "color": re.sub(r"[^#0-9a-fA-F]", "", str(data.get("color") or "#8b7cf6"))[:7],
             "kind": data.get("kind") if data.get("kind") in API_KINDS else "openai",
             "base_url": str(data.get("base_url") or "").strip()[:300], "model": str(data.get("model") or "").strip()[:120],
             "system": str(data.get("system") or "")[:4000],
             "key": protect_key(data["key"].strip()) if (data.get("key") or "").strip() else old.get("key", "")}
        return c

    def custom_save(self, data):
        c = self._custom_merge(data)
        if not c["model"]:
            return {"ok": False, "error": "Enter a model name."}
        lst = [x for x in load_custom() if x["id"] != c["id"]] + [c]
        write_json(CUSTOM, lst)
        return {"ok": True, "id": c["id"]}

    def custom_delete(self, cid):
        write_json(CUSTOM, [x for x in load_custom() if x["id"] != cid])
        return True

    def custom_test(self, data):
        c = self._custom_merge(data)
        try:
            t = custom_call(c, "Reply with just: OK", 60)
            return {"ok": bool(t), "text": t[:200] or "Empty answer"}
        except Exception as e:
            return {"ok": False, "text": str(e)[:400]}

    def custom_models(self, data):
        try:
            return {"ok": True, "models": custom_list_models(self._custom_merge(data))[:300]}
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}

    def refresh_limits(self):
        """Called when Accounts opens: refresh every signed-in account, without spamming the CLIs."""
        lim = read_json(LIMITS, {}) or {}
        for pid in PROVIDERS:
            if not which(PROVIDERS[pid]["bin"]):
                continue
            for a in load_accounts()[pid]:
                acc = a["id"]
                if acc == "default":
                    logged = self._status.get(pid, {}).get("logged")
                else:
                    logged = claude_quick_logged(acc) if pid == "claude" else bool(codex_auth(acc)) if pid == "chatgpt" else False
                if not logged:
                    continue
                age = time.time() - (lim.get(f"{pid}@{acc}") or {}).get("updated", 0)
                # /usage reports are local and cheap; Codex needs a tiny request, so at most every 5 minutes
                if age > (300 if pid == "chatgpt" else 20):
                    self.check_limits(pid, acc)
        return True

    # ----- accounts -----
    def add_account(self, pid, name):
        if pid not in MULTI:
            return None
        a = load_accounts()
        acc = {"id": "a" + uuid.uuid4().hex[:6], "name": (name or "").strip()[:40] or f"Account {len(a[pid]) + 1}"}
        a[pid].append(acc)
        write_json(ACCOUNTS, a)
        acc_env(pid, acc["id"])
        return acc

    def rename_account(self, pid, acc, name):
        a = load_accounts()
        for x in a[pid]:
            if x["id"] == acc and name.strip():
                x["name"] = name.strip()[:40]
        write_json(ACCOUNTS, a)
        return True

    def remove_account(self, pid, acc):
        if acc == "default":
            return False
        a = load_accounts()
        a[pid] = [x for x in a[pid] if x["id"] != acc]
        write_json(ACCOUNTS, a)
        shutil.rmtree(acc_dir(pid, acc), ignore_errors=True)
        self._status.pop(f"{pid}@{acc}", None)
        return True

    def check_limits(self, pid, acc="default"):
        """Limits come with each answer; this sends one tiny request to refresh them."""
        key = pid if acc == "default" else f"{pid}@{acc}"
        exe = which(PROVIDERS[pid]["bin"])
        if not exe or self._jobs.get(key, {}).get("state") == "running":
            return False
        job = {"kind": "limits", "state": "running", "msg": "Checking limits…"}
        self._jobs[key] = job

        def work():
            job["state"], job["msg"] = "ok", ""
            try:
                if pid == "chatgpt":  # Codex reports limits with every answer
                    text, err, _ = run_provider({"provider": pid, "model": "", "effort": "", "label": "check", "account": acc},
                                                "Reply with just: OK", {"timeout": 120})
                    if err:
                        job["state"], job["msg"] = "error", text[:200]
                else:  # Claude Code and Antigravity answer /usage themselves with a text report
                    xe = acc_env(pid, acc)
                    if pid == "claude":
                        r = run([exe, "-p", "/usage", "--output-format", "stream-json", "--verbose"], 120, "", xe)
                        res, events = claude_stream(r.stdout)
                        raw = (res or {}).get("result", "") if res else r.stdout
                        wins = parse_usage_text(raw)
                        byname = {w["name"]: w for w in events}
                        for w in wins:  # keep reset times from the events when the report has none
                            ev = next((e for e in events if e["name"].split()[0].lower() in w["name"].lower()), None)
                            if ev and not w.get("resets_text"):
                                w["resets_at"] = ev.get("resets_at")
                        wins = wins or list(byname.values())
                    else:
                        r = run([exe, "-p", "/usage"], 120, "", xe)
                        raw = r.stdout
                        wins = parse_usage_text(raw)
                    if wins:
                        save_limits(f"{pid}@{acc}", wins, clean_err(raw))
                    else:
                        job["state"], job["msg"] = "error", "The usage report had no limits in it: " + clean_err(r.stdout or r.stderr)[:160]
            except Exception as e:
                job["state"], job["msg"] = "error", str(e)[:200]
            self._js("window.onStatus && window.onStatus()")

        threading.Thread(target=work, daemon=True).start()
        return True

    def install_node(self):
        if WIN and which("winget"):
            return self._job("node", "install", [which("winget"), "install", "-e", "--id", "OpenJS.NodeJS.LTS",
                                                  "--accept-package-agreements", "--accept-source-agreements", "--silent"])
        webbrowser.open("https://nodejs.org")
        return True

    def check_access(self, pid, efforts=True):
        """Send a tiny prompt to each listed model to learn what the plan allows."""
        exe = which(PROVIDERS[pid]["bin"])
        if not exe or self._jobs.get(pid, {}).get("state") == "running":
            return False
        mv = model_view(self._status)["models"][pid]
        tests = []
        for m in mv:
            if m.get("group") not in ("latest", "older") or not m["id"] or m.get("available") is False:
                continue
            tests.append((m["id"], ""))
            if efforts and m.get("group") == "latest":
                lv = m.get("efforts") or (EFFORTS if pid == "claude" else [])
                tests += [(m["id"], e) for e in lv]
        job = {"kind": "check", "state": "running", "msg": "Checking models…"}
        self._jobs[pid] = job

        def work():
            bad = set()
            for i, (mid, eff) in enumerate(tests, 1):
                if mid in bad:
                    continue
                job["msg"] = f"Checking {mid}{' · ' + effName(eff) + ' effort' if eff else ''} ({i}/{len(tests)})…"
                part = {"provider": pid, "model": mid, "effort": eff, "label": mid}
                text, err, _ = run_provider(part, "Reply with just: OK", {"timeout": 180})
                if err and not eff:
                    bad.add(mid)
                    set_access(pid, mid, False)
                elif err and eff:
                    set_access(pid, f"{mid}|{eff}", False)
            job["state"], job["msg"] = "ok", f"Checked {len(tests)} model and effort combinations"
            with models_lock:
                a = read_json(ACCESS, {}) or {}
                a.setdefault("_plans", {})[pid] = self._status.get(pid, {}).get("plan", "")
                write_json(ACCESS, a)
            self._js("window.onStatus && window.onStatus()")

        threading.Thread(target=work, daemon=True).start()
        return True

    # ----- state -----
    def state(self):
        return {"providers": self.providers(), "chats": self.chats(), "settings": read_settings(),
                "models": self.models(), "version": VERSION, "app": self.app_info(), "custom": self.custom_list(),
                "kinds": API_KINDS}

    def app_info(self):
        return {"version": VERSION, "latest": self._app_latest, "repo": REPO,
                "update": bool(self._app_latest and newer(self._app_latest, VERSION))}

    def open_repo(self):
        webbrowser.open(f"https://github.com/{REPO}")
        return True

    def providers(self):
        out = {}
        for pid, p in PROVIDERS.items():
            inst = bool(which(p["bin"]))
            st = self._status.get(pid, {})
            ver, latest = st.get("version", ""), st.get("latest", "")
            out[pid] = {"name": p["name"], "tool": p["tool"], "installed": inst, "logged": self._quick_logged(pid, inst),
                        "plan": st.get("plan", ""), "version": ver, "latest": latest,
                        "update": bool(inst and ver and latest and newer(latest, ver)), "job": self._jobs.get(pid),
                        "limited": st.get("limited", False),
                        "needs_node": bool(p["npm"]) and not which("npm")}
        accs, lim = load_accounts(), read_json(LIMITS, {}) or {}
        for pid in PROVIDERS:
            lst = []
            for a in accs[pid]:
                key = pid if a["id"] == "default" else f"{pid}@{a['id']}"
                st = self._status.get(key, {})
                if a["id"] == "default":
                    logged = out[pid]["logged"]
                elif pid == "claude":
                    logged = out[pid]["installed"] and claude_quick_logged(a["id"])
                else:
                    logged = out[pid]["installed"] and bool(codex_auth(a["id"]))
                lst.append({"id": a["id"], "name": a["name"], "logged": logged, "plan": st.get("plan", ""),
                            "limited": st.get("limited", False), "job": self._jobs.get(key),
                            "limits": lim.get(f"{pid}@{a['id']}")})
            out[pid]["accounts"] = lst
            out[pid]["multi"] = pid in MULTI
        out["_node"] = {"job": self._jobs.get("node"), "installed": bool(which("npm"))}
        return out

    def recheck(self):
        threading.Thread(target=self._startup, daemon=True).start()
        return True

    def models(self, force=False):
        if force:
            refresh_online_models()
            if self._status.get("gemini", {}).get("logged"):
                self._refresh_status("gemini")
        return model_view(self._status)

    # ----- chats -----
    def chats(self):
        res = []
        for f in CHATS.glob("*.json"):
            c = read_json(f, None)
            if c:
                ps = [p["provider"] for p in c.get("participants") or []]
                provs = sorted({x for x in ps if x in PROVIDERS}, key=list(PROVIDERS).index) + sorted({x for x in ps if is_custom(x)})
                res.append({"id": c["id"], "title": c.get("title", "Chat"), "updated": c.get("updated", 0), "providers": provs})
        return sorted(res, key=lambda x: -x["updated"])

    def chat(self, cid):
        return load_chat(cid)

    def rename_chat(self, cid, title):
        with lock:
            c = load_chat(cid)
            if c:
                c["title"] = title.strip()[:80] or c["title"]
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

    def _remember(self, parts, target):
        s = read_settings()
        s["last_participants"], s["last_target"] = parts, target
        write_json(SETTINGS, s)

    def send(self, cid, text, target, parts=None):
        s = read_settings()
        with lock:
            c = load_chat(cid)
            if not c:
                c = {"id": uuid.uuid4().hex[:12], "title": title_from(text), "created": now(),
                     "participants": clean_parts(parts), "messages": []}
            targets = c["participants"] if target == "all" else [p for p in c["participants"] if p["id"] == target]
            targets = targets or c["participants"][:1]
            acc = read_json(ACCESS, {}) or {}
            skipped = [p["id"] for p in targets if p.get("model") and (acc.get(p["provider"]) or {}).get(p["model"]) is False]
            targets = [p for p in targets if p["id"] not in skipped]
            if not targets:
                return {"id": c["id"], "title": c["title"], "participants": c["participants"], "targets": [], "manual": {},
                        "skipped": skipped, "blocked": True}
            prompts = {p["id"]: build_prompt(c, p, text, int(s["history_limit"])) for p in targets}
            c["messages"].append({"role": "user", "text": text, "t": now()})
            save_chat(c)
        self._remember(c["participants"], target)
        manual = {}
        for p in targets:
            if p.get("model") == "web" and p["provider"] == "claude":
                manual[p["id"]] = prompts[p["id"]]
            else:
                if p.get("model") == "web":
                    p = dict(p, model="")
                threading.Thread(target=self._work, args=(c["id"], p, prompts[p["id"]], s), daemon=True).start()
        return {"id": c["id"], "title": c["title"], "participants": c["participants"],
                "targets": [p["id"] for p in targets if p["id"] not in manual], "manual": manual, "skipped": skipped}

    def send_team(self, cid, text, parts=None):
        s = read_settings()
        with lock:
            c = load_chat(cid) or {"id": uuid.uuid4().hex[:12], "title": title_from(text), "created": now(),
                                   "participants": clean_parts(parts), "messages": []}
            lead, kids = team_tree(c["participants"])
            if not lead:
                return {"ok": False, "error": "Team mode needs at least one AI that is not a web chat."}
            acc = read_json(ACCESS, {}) or {}
            bad = [p["label"] for p in [lead] + [k for v in kids.values() for k in v]
                   if p.get("model") and (acc.get(p["provider"]) or {}).get(p["model"]) is False]
            if bad:
                return {"ok": False, "error": "Not in your plan: " + ", ".join(bad)}
            ctx = chat_context(c, int(s["history_limit"]))
            c["messages"].append({"role": "user", "text": text, "t": now(), "team": True})
            save_chat(c)
        self._remember(c["participants"], "team")
        threading.Thread(target=self._team, args=(c["id"], lead, kids, text, ctx, s), daemon=True).start()
        return {"ok": True, "id": c["id"], "title": c["title"], "participants": c["participants"], "lead": lead["id"]}

    def _team_event(self, cid, msg):
        msg["t"] = now()
        with lock:
            c = load_chat(cid)
            if c:
                c["messages"].append(msg)
                save_chat(c)
        self._js(f"window.onTeam({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

    def _team_call(self, cid, part, prompt, s, budget):
        if budget["calls"] >= budget["max"]:
            return "[stopped: the team reached its request limit]", True
        budget["calls"] += 1
        self._js(f"window.onTeamBusy({json.dumps(cid)}, {json.dumps(part['label'])}, {budget['calls']}, {budget['max']})")
        text, err, _ = run_provider(part, prompt, s)
        return text, err

    def _team_node(self, cid, me, kids, request, task, boss, ctx, s, budget):
        team = kids.get(me["id"], [])
        if not team:
            text, err = self._team_call(cid, me, member_prompt(me, boss, request, task), s, budget)
            return text, err
        transcript, rounds = [], max(1, int(s.get("team_rounds", 3)))
        by_id = {p["id"]: p for p in team}
        for rnd in range(rounds + 1):
            final_only = rnd == rounds or budget["calls"] >= budget["max"] - 1
            prompt = lead_prompt(me, team, request, task, boss, ctx, transcript, rounds - rnd, final_only)
            reply, err = self._team_call(cid, me, prompt, s, budget)
            if err:
                return reply, True
            fin = FINAL_RE.search(reply)
            dels = [(m.group(1), m.group(2).strip()) for m in DELEGATE_RE.finditer(reply) if m.group(1) in by_id]
            if fin or not dels or final_only:
                return (fin.group(1).strip() if fin else DELEGATE_RE.sub("", reply).strip() or reply), False
            for to, t in dels:
                self._team_event(cid, {"role": "team", "kind": "task", "from": me["label"], "from_provider": me["provider"],
                                       "to": by_id[to]["label"], "to_provider": by_id[to]["provider"], "text": t})
            results = [None] * len(dels)

            def work(i, to, t):
                r, e = self._team_node(cid, by_id[to], kids, request, t, me, ctx, s, budget)
                results[i] = (r, e)
                self._team_event(cid, {"role": "team", "kind": "result", "from": by_id[to]["label"],
                                       "from_provider": by_id[to]["provider"], "to": me["label"],
                                       "to_provider": me["provider"], "text": r, "error": e})

            th = [threading.Thread(target=work, args=(i, to, t), daemon=True) for i, (to, t) in enumerate(dels)]
            for t_ in th:
                t_.start()
            for t_ in th:
                t_.join()
            for (to, t), (r, e) in zip(dels, results):
                transcript.append(f"[Round {rnd + 1}] You asked {by_id[to]['label']}: {t}\n{by_id[to]['label']} replied"
                                  f"{' (with an error)' if e else ''}:\n{r}")
        return "[the team could not finish]", True

    def _team(self, cid, lead, kids, request, ctx, s):
        budget = {"calls": 0, "max": max(2, int(s.get("team_max_calls", 20)))}
        try:
            text, err = self._team_node(cid, lead, kids, request, request, None, ctx, s, budget)
        except Exception as e:
            text, err = f"Team error: {e}", True
        msg = {"role": "assistant", "pid": lead["id"], "provider": lead["provider"], "label": lead["label"],
               "model": lead.get("model", ""), "effort": lead.get("effort", ""), "text": text, "error": err,
               "team": True, "calls": budget["calls"], "t": now()}
        with lock:
            c = load_chat(cid)
            if c:
                c["messages"].append(msg)
                save_chat(c)
        self._js(f"window.onReply({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

    def add_manual_reply(self, cid, pid, text, part=None):
        with lock:
            c = load_chat(cid)
            part = part or next((p for p in (c or {}).get("participants", []) if p["id"] == pid), None)
            if not c or not part or not text.strip():
                return None
            msg = {"role": "assistant", "pid": pid, "provider": part["provider"], "label": part["label"], "model": "web",
                   "effort": "", "text": text.strip(), "error": False, "manual": True, "t": now()}
            c["messages"].append(msg)
            save_chat(c)
        return msg

    # ----- web chat (see webchat.py and webchat_sites.json) -----
    def web_sites(self):
        return webchat.load_sites()

    def ask_web(self, cid, pid, prompt, part=None):
        """Participant on a website: copy prompt, open site, import the answer the user copies."""
        if not part:
            part = next((p for p in ((load_chat(cid) or {}).get("participants") or []) if p["id"] == pid), None)
        if not part:
            return {"ok": False}
        site = part.get("site") or part["provider"]

        def on_answer(text):
            msg = self.add_manual_reply(cid, pid, text, part)
            if msg:
                self._js(f"window.onReply({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

        return self._web.start(site, prompt, on_answer)

    def web_send(self, cid, text, site_id, parts=None):
        """The separate Web chat button: send this message to a chat website, whatever the participants are."""
        site = webchat.site_by_id(site_id)
        if not site:
            return {"ok": False}
        s = read_settings()
        provider = site.get("provider") if site.get("provider") in PROVIDERS else "claude"
        part = {"id": f"web-{site['id']}", "provider": provider, "model": "web", "effort": "",
                "label": f"{site.get('name', site['id'])} (web)", "site": site["id"]}
        with lock:
            c = load_chat(cid) or {"id": uuid.uuid4().hex[:12], "title": title_from(text), "created": now(),
                                   "participants": clean_parts(parts), "messages": []}
            prompt = build_prompt(c, part, text, int(s["history_limit"]))
            c["messages"].append({"role": "user", "text": text, "t": now(), "web": site["id"]})
            save_chat(c)
        return {"id": c["id"], "title": c["title"], "participants": c["participants"], "part": part, "prompt": prompt}

    def stop_web(self):
        self._web.stop()
        return True

    def open_web(self, pid):
        return webchat.open_site(pid)

    def reset_access(self):
        ACCESS.unlink(missing_ok=True)
        return True

    def _work(self, cid, part, prompt, s):
        text, err, served = run_provider(part, prompt, s)
        msg = {"role": "assistant", "pid": part["id"], "provider": part["provider"], "label": part["label"],
               "model": part.get("model", ""), "effort": part.get("effort", ""), "served": served,
               "text": text, "error": err, "t": now()}
        with lock:
            c = load_chat(cid)
            if c:
                c["messages"].append(msg)
                save_chat(c)
        self._js(f"window.onReply({json.dumps(cid)}, {json.dumps(msg, ensure_ascii=False)})")

    # ----- memory & settings -----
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


def already_running():
    """If AI Profile is already open, ask it to come to the front and return True."""
    try:
        with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=1) as c:
            c.sendall(b"show")
        return True
    except OSError:
        return False


def listen_for_second_start(window):
    try:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", INSTANCE_PORT))
        srv.listen(2)
    except OSError:
        return

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
                with conn:
                    if conn.recv(16) == b"show":
                        try:
                            window.restore()
                            window.show()
                            window.on_top = True
                            window.on_top = False
                        except Exception:
                            pass
            except Exception:
                time.sleep(1)

    threading.Thread(target=loop, daemon=True).start()


def set_window_icon(window):
    """Use the AI Profile icon for the window and the taskbar (also when started with python)."""
    if not WIN:
        return
    try:
        import clr  # pythonnet, used by pywebview on Windows
        from System.Drawing import Icon
        from System import Action
        form = window.native
        ico = Icon(str(BASE / "ui" / "icon.ico"))
        form.Invoke(Action(lambda: setattr(form, "Icon", ico)))
    except Exception:
        pass


if __name__ == "__main__":
    if already_running():
        sys.exit(0)
    if WIN:
        try:  # own taskbar group, so Windows shows our icon instead of Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AIProfile.App")
        except Exception:
            pass
    init_files()
    api = Api()
    w = webview.create_window(f"AI Profile {VERSION}", str(BASE / "ui" / "index.html"), js_api=api,
                              width=1280, height=820, min_size=(900, 600), background_color="#1f1e1d")
    api._window = w
    w.events.shown += lambda: set_window_icon(w)
    listen_for_second_start(w)
    webview.start()
