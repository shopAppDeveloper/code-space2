"""وتوی مدل از راه OpenCode. هر خطا، تأخیر یا خروجی نامعتبر = رد."""
import json, os, re, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DENY = {"edit": "deny", "bash": "deny", "webfetch": "deny", "websearch": "deny", "task": "deny", "external_directory": "deny"}
SAFE_ENV = ("PATH", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "TEMP", "TMP", "PATHEXT", "COMSPEC")

def prepare(workdir):
    w = Path(workdir).expanduser()
    if ROOT in w.resolve().parents or w.resolve() == ROOT: raise ValueError("پوشه‌ی ایجنت باید بیرون از ریپو باشد")
    (w / "knowledge").mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "assistant" / "knowledge").glob("*.md"): shutil.copy(f, w / "knowledge" / f.name)
    shutil.copy(ROOT / "assistant" / "SYSTEM_PROMPT_v1.md", w / "AGENTS.md")
    (w / "opencode.json").write_text(json.dumps({"$schema": "https://opencode.ai/config.json", "permission": DENY,
                                                "instructions": ["knowledge/*.md"], "share": "disabled"}, indent=1))
    return w

def parse(text):
    for block in reversed(re.findall(r"\{[^{}]*\}", text or "")):
        try: d = json.loads(block)
        except ValueError: continue
        if d.get("decision") in ("approve", "reject"): return d["decision"], str(d.get("reason", ""))[:500]
    return "reject", "پاسخ مدل نامعتبر"

def opencode_veto(setup, workdir, model=None, timeout=180):
    prompt = ("ستاپ زیر را کد پیدا کرده و از محافظ ریسک گذشته است. تو فقط حق رد داری. عددها را تغییر نده. "
              'فقط یک JSON بده: {"decision":"approve" یا "reject","reason":"..."}\n' + json.dumps(setup, ensure_ascii=False))
    cmd = [shutil.which("opencode") or "opencode", "run"] + (["--model", model] if model else []) + [prompt]
    try:
        p = subprocess.run(cmd, cwd=prepare(workdir), capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                           env={k: v for k, v in os.environ.items() if k.upper() in SAFE_ENV})
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return "reject", f"مدل در دسترس نیست: {type(e).__name__}"
    return parse(p.stdout) if p.returncode == 0 else ("reject", "مدل با خطا تمام شد")
