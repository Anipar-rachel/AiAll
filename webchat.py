"""Web chat helper for AI Profile.

auto   (по умолчанию) — окно открывается, промпт вставляется кликом по полю ввода,
                         Enter, ответ забирается со страницы, вкладка закрывается,
                         текст уходит в приложение. Только Win32: клики, клавиши,
                         буфер. Ни DevTools, ни CDP, ни расширений, ни UIA.
manual                 — промпт в буфере, сайт открыт, ответ, который ты скопировал,
                         подхватывается (старая схема).

Любая осечка → откат в manual (промпт остаётся в буфере).
"""
import json, re, sys, threading, time, uuid, webbrowser
from pathlib import Path

POLL_SECONDS = 0.6
WAIT_MINUTES = 30
AUTO_SEND = True
SETTLE = 2          # сколько одинаковых срезов страницы подряд = ответ готов

DEFAULT_SITES = [
    {"id": "claude", "name": "Claude", "provider": "claude", "url": "https://claude.ai/new"},
    {"id": "chatgpt", "name": "ChatGPT", "provider": "chatgpt", "url": "https://chatgpt.com/"},
    {"id": "gemini", "name": "Gemini", "provider": "gemini", "url": "https://gemini.google.com/app"},
]

BROWSERS = {"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe", "opera.exe",
            "chromium.exe", "browser.exe", "yandex.exe"}

VK_CTRL, VK_A, VK_C, VK_V, VK_W, VK_ENTER, VK_RIGHT = 0x11, 0x41, 0x43, 0x56, 0x57, 0x0D, 0x27

JUNK = re.compile(
    r"^(copy|копировать|read aloud|озвучить|regenerate|заново|retry|повторить|"
    r"edit|править|share|поделиться|sonnet|claude|чат|cowork|вечерние мысли|"
    r"good response|плохой ответ|хороший ответ)\b", re.I)


# ---------------- sites ----------------

def sites_file():
    here = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else here
    for d in (exe_dir, here):
        if (d / "webchat_sites.json").exists():
            return d / "webchat_sites.json"
    return exe_dir / "webchat_sites.json"


def load_sites():
    try:
        sites = json.loads(sites_file().read_text(encoding="utf-8"))
        return [s for s in sites if s.get("id") and s.get("url")] or DEFAULT_SITES
    except Exception:
        return DEFAULT_SITES


def site_by_id(site_id):
    return next((s for s in load_sites() if s["id"] == site_id), None)


def open_site(site_id):
    s = site_by_id(site_id)
    if s:
        webbrowser.open(s["url"])
    return bool(s)


def _log(note):
    try:
        with (sites_file().parent / "webchat_debug.log").open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {note}\n")
    except Exception:
        pass


# ---------------- win32 ----------------

import ctypes
from ctypes import wintypes

_u32, _k32 = ctypes.windll.user32, ctypes.windll.kernel32
_u32.OpenClipboard.argtypes = [wintypes.HWND]
_u32.GetClipboardData.argtypes = [wintypes.UINT]
_u32.GetClipboardData.restype = wintypes.HANDLE
_u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_u32.SetClipboardData.restype = wintypes.HANDLE
_u32.GetClipboardSequenceNumber.restype = wintypes.DWORD
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.SetForegroundWindow.argtypes = [wintypes.HWND]
_u32.SetForegroundWindow.restype = wintypes.BOOL
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
_u32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
_u32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                             wintypes.DWORD, ctypes.c_size_t]
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalAlloc.restype = wintypes.HGLOBAL
_k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalLock.restype = wintypes.LPVOID
_k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                            wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]

CF_UNICODETEXT = 13


def _open_clip():
    for _ in range(20):
        if _u32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    return False


def clip_get():
    if not _open_clip():
        return None
    try:
        h = _u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        ptr = _k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(ptr) if ptr else ""
        finally:
            _k32.GlobalUnlock(h)
    finally:
        _u32.CloseClipboard()


def clip_set(text):
    if not _open_clip():
        return False
    try:
        _u32.EmptyClipboard()
        buf = ctypes.create_unicode_buffer(text)
        h = _k32.GlobalAlloc(0x0002, ctypes.sizeof(buf))
        ptr = _k32.GlobalLock(h)
        ctypes.memmove(ptr, buf, ctypes.sizeof(buf))
        _k32.GlobalUnlock(h)
        return bool(_u32.SetClipboardData(CF_UNICODETEXT, h))
    finally:
        _u32.CloseClipboard()


def clip_seq():
    return _u32.GetClipboardSequenceNumber()


def _proc_name(hwnd):
    try:
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        h = _k32.OpenProcess(0x1000, False, pid.value)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                return Path(buf.value).name.lower()
        finally:
            _k32.CloseHandle(h)
    except Exception:
        pass
    return ""


def _is_browser(hwnd):
    return bool(hwnd) and _proc_name(hwnd) in BROWSERS


def _foreground():
    return _u32.GetForegroundWindow()


def _focus(hwnd):
    try:
        if hwnd and _u32.IsWindow(hwnd):
            _u32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def _ensure_front(hwnd):
    for _ in range(10):
        if _foreground() == hwnd:
            return True
        _u32.SetForegroundWindow(hwnd)
        time.sleep(0.15)
    return _foreground() == hwnd


def _title(hwnd):
    try:
        buf = ctypes.create_unicode_buffer(512)
        _u32.GetWindowTextW(hwnd, buf, 512)
        return buf.value
    except Exception:
        return ""


def _client_rect(hwnd):
    """Область страницы в экранных координатах: (x, y, w, h)."""
    r = wintypes.RECT()
    if not _u32.GetClientRect(hwnd, ctypes.byref(r)):
        return None
    pt = wintypes.POINT(r.left, r.top)
    _u32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right - r.left, r.bottom - r.top


def _wait_browser_window(before, alive, timeout=60):
    if _is_browser(before):
        time.sleep(0.8)
        return before
    end = time.time() + timeout
    while time.time() < end and alive():
        hwnd = _foreground()
        if hwnd and hwnd != before and _is_browser(hwnd):
            return hwnd
        time.sleep(0.15)
    return None


def _click(x, y):
    _u32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    _u32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    _u32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.12)


def _key(vk, mods=()):
    for m in mods:
        _u32.keybd_event(m, 0, 0, 0)
    time.sleep(0.03)
    _u32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    _u32.keybd_event(vk, 0, 2, 0)
    for m in reversed(mods):
        time.sleep(0.03)
        _u32.keybd_event(m, 0, 2, 0)
    time.sleep(0.06)


def _extract(text):
    lines = [l.rstrip() for l in text.splitlines()]
    while lines and (not lines[0].strip() or JUNK.match(lines[0].strip())):
        lines.pop(0)
    while lines and (not lines[-1].strip() or JUNK.match(lines[-1].strip())):
        lines.pop()
    return "\n".join(lines).strip()


# ---------------- Watcher ----------------

class Watcher:
    def __init__(self, on_status=None):
        self._token = None
        self._status = on_status or (lambda s: None)

    def stop(self):
        self._token = None

    def start(self, site_id, prompt, on_answer, app_hwnd=None):
        site = site_by_id(site_id)
        if not site:
            return {"ok": False, "watch": False, "auto": False}
        token = uuid.uuid4().hex
        self._token = token

        if AUTO_SEND and site.get("mode", "auto") == "auto":
            clip_set(prompt)
            threading.Thread(target=self._auto, daemon=True,
                             args=(token, site, prompt, on_answer, app_hwnd)).start()
            return {"ok": True, "watch": True, "auto": True}

        if not open_site(site_id):
            return {"ok": False, "watch": False, "auto": False}
        clip_set(prompt)
        threading.Thread(target=self._watch, daemon=True,
                         args=(token, prompt, on_answer, clip_seq(), None)).start()
        return {"ok": True, "watch": True, "auto": False}

    # ---- auto ----

    def _auto(self, token, site, prompt, on_answer, app_hwnd):
        def alive():
            return self._token == token

        head = prompt.strip()[:30]
        original = clip_get() or ""
        before = _foreground()
        try:
            self._status("open")
            if not open_site(site["id"]):
                _log("open failed")
                return self._fallback(token, prompt, on_answer, original)

            hwnd = _wait_browser_window(before, alive)
            if not hwnd:
                _log("no browser window")
                return self._fallback(token, prompt, on_answer, original)

            title = _title(hwnd)
            time.sleep(3.0)                       # дать странице отрисоваться
            if not alive():
                return

            self._status("paste")
            if not self._paste(hwnd, prompt, head, alive):
                _log("paste failed")
                return self._fallback(token, prompt, on_answer, original)

            self._status("send")
            if not self._send(hwnd, prompt, head, alive):
                _log("send failed")
                return self._fallback(token, prompt, on_answer, original)

            self._status("answer")
            text = self._collect(hwnd, prompt, alive)
            if not text:
                _log("no answer")
                return self._fallback(token, prompt, on_answer, original)
            if not alive():
                return

            self._status("close")
            if _title(hwnd) == title:
                _ensure_front(hwnd)
                _key(VK_W, (VK_CTRL,))
            self._token = None
            if original and (clip_get() or "").strip() in ("", text.strip()):
                clip_set(original)
            _focus(app_hwnd)
            on_answer(text)

        except Exception as e:
            _log(f"auto crashed: {e!r}")
            self._status("fallback")
            if alive():
                self._fallback(token, prompt, on_answer, original)

    def _copy_field(self, hwnd):
        seq0 = clip_seq()
        _key(VK_A, (VK_CTRL,))
        _key(VK_C, (VK_CTRL,))
        time.sleep(0.35)
        return (clip_get() or "") if clip_seq() != seq0 else ""

    def _copy_page(self, hwnd, prompt, alive):
        head = prompt.strip()[:40]
        rect = _client_rect(hwnd)
        if not rect:
            return ""
        cx, cy, w, h = rect
        for dy in (0.30, 0.45, 0.18, 0.60, 0.75):
            if not alive():
                return ""
            _click(cx + w * 0.5, cy + h * dy)
            time.sleep(0.15)
            text = self._copy_field(hwnd)
            if head in text:
                return text
        return ""

    def _paste(self, hwnd, prompt, head, alive):
        for dy in (0.635, 0.60, 0.67, 0.56, 0.71, 0.50, 0.44):
            if not alive():
                return False
            if not _ensure_front(hwnd):
                continue
            rect = _client_rect(hwnd)
            if not rect:
                return False
            cx, cy, w, h = rect
            _click(cx + w * 0.5, cy + h * dy)
            time.sleep(0.25)
            clip_set(prompt)
            _key(VK_V, (VK_CTRL,))
            time.sleep(0.5)
            if head in self._copy_field(hwnd):
                _log(f"paste ok dy={dy}")
                return True
            _log(f"paste dy={dy}: нет текста")
        return False

    def _send(self, hwnd, prompt, head, alive):
        for attempt in range(3):
            if not alive() or not _ensure_front(hwnd):
                return False
            rect = _client_rect(hwnd)
            if not rect:
                return False
            cx, cy, w, h = rect
            if attempt == 0:
                _key(VK_ENTER)
            else:
                _click(cx + w * 0.945, cy + h * 0.66)   # кнопка отправки
            time.sleep(1.2)
            if head not in self._copy_field(hwnd):
                _log(f"send ok, attempt={attempt}")
                return True
            _log(f"send attempt {attempt}: текст ещё в поле")
        return False

    def _collect(self, hwnd, prompt, alive):
        prompt = prompt.strip()
        end = time.time() + 5 * 60
        last_ans, same, no_progress = "", 0, time.time()
        while time.time() < end and alive():
            time.sleep(1.5)
            text = self._copy_page(hwnd, prompt, alive)
            if not text:
                if time.time() - no_progress > 60:
                    _log("page copy dead 60s")
                    return ""
                continue
            i = text.rfind(prompt)
            ans = _extract(text[i + len(prompt):]) if i >= 0 else ""
            if len(ans) > 2:
                if ans == last_ans:
                    same += 1
                    if same >= SETTLE:
                        _click(*_client_rect(hwnd)[:2]) if False else None
                        rect = _client_rect(hwnd)
                        if rect:
                            _click(rect[0] + rect[2] * 0.5, rect[1] + rect[3] * 0.3)
                        return ans
                else:
                    same, last_ans = 0, ans
                    no_progress = time.time()
            elif time.time() - no_progress > 60:
                _log("answer empty 60s")
                return ""
        return last_ans if len(last_ans) > 2 else ""

    # ---- manual ----

    def _fallback(self, token, prompt, on_answer, original):
        self._status("fallback")
        if self._token != token:
            return
        clip_set(prompt)
        self._watch(token, prompt, on_answer, clip_seq(), original)

    def _watch(self, token, prompt, on_answer, seq0, original):
        def wait():
            end = time.time() + WAIT_MINUTES * 60
            while time.time() < end and self._token == token:
                time.sleep(POLL_SECONDS)
                if clip_seq() == seq0:
                    continue
                text = (clip_get() or "").strip()
                if len(text) < 2 or text == prompt.strip():
                    continue
                self._token = None
                if original:
                    clip_set(original)
                on_answer(text)
                return
            if self._token == token:
                self._token = None

        threading.Thread(target=wait, daemon=True).start()