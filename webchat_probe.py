"""webchat_probe.py — что UIA видит на странице. Ничего не отправляет.
Запуск:  python webchat_probe.py claude
Результат: webchat_probe.txt рядом — пришли его мне."""
import sys, time
sys.path.insert(0, ".")
import uiautomation as auto
import webchat as w

auto.SetGlobalSearchTimeout(2)
auto.InitializeUIAutomationInCurrentThread()

site_id = sys.argv[1] if len(sys.argv) > 1 else "claude"
out = open("webchat_probe.txt", "w", encoding="utf-8")

def p(s):
    print(s)
    out.write(str(s) + "\n")

before = w._foreground()
w.open_site(site_id)
hwnd = w._wait_browser_window(before, lambda: True, 60)
p(f"hwnd={hwnd} proc={w._proc_name(hwnd) if hwnd else '-'}")
if not hwnd:
    sys.exit(1)
win = auto.ControlFromHandle(hwnd)
time.sleep(6)
doc = w._doc(win)
wr = w._win_rect(win)
p(f"doc={doc}")
p(f"win_rect={wr}")
if doc and wr:
    p(f"composer={w._find_composer(doc, wr)}")
    for c in w._walk(doc):
        try:
            if c.ControlTypeName in ("EditControl", "DocumentControl", "ButtonControl"):
                r = c.BoundingRectangle
                p(f"{c.ControlTypeName}\tname={c.Name!r}\toff={c.IsOffscreen}"
                  f"\ten={c.IsEnabled}\trect={r.left},{r.top},{r.right},{r.bottom}")
        except Exception:
            pass
    p(f"page_text_len={len(w._page_text(doc))}")
out.close()