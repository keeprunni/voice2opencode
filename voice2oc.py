# -*- coding: utf-8 -*-
"""voice2oc: 按住热键说话 -> 本地 SenseVoice(WhisperLiveKit) -> 发到 OpenCode 会话"""
import argparse, io, json, os, subprocess, sys, threading, time, wave
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import numpy as np
import requests

SR = 16000
WLK_URL = "http://127.0.0.1:8000/v1/audio/transcriptions"
OC_EXE = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\ai.opencode.desktop\resources\opencode-cli.exe")
CONFIG = Path(__file__).with_name("config.json")


def load_cfg():
    if CONFIG.exists():
        try:
            return json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def wav_bytes(pcm):
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.astype("<i2").tobytes())
    return bio.getvalue()


def transcribe(audio_bytes: bytes) -> str:
    r = requests.post(WLK_URL,
                      files={"file": ("speech.wav", audio_bytes, "audio/wav")},
                      data={"model": "whisper-1"}, timeout=120)
    r.raise_for_status()
    return (r.json().get("text") or "").strip()


def send_to_opencode(text: str, session_id: str, resume: bool = True):
    payload = {"text": text}
    if not resume:
        payload["resume"] = False
    cmd = [OC_EXE, "api", "post", f"/api/session/{session_id}/prompt",
           "--data", json.dumps(payload, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    ok = p.returncode == 0 and '"data"' in out
    return ok, out.strip()


def most_recently_viewed():
    """返回最近一次被查看（viewed）的会话 ID，即 OpenCode 窗口里当前打开的那个。"""
    try:
        p = subprocess.run([OC_EXE, "api", "get", "/api/session?limit=30"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        data = json.loads(p.stdout).get("data") or []
        best, best_t = "", -1
        for s in data:
            t = (s.get("time") or {}).get("viewed") or 0
            if t > best_t:
                best_t, best = t, s.get("id", "")
        return best
    except Exception:
        return ""


def list_sessions():
    cmd = [OC_EXE, "api", "get", "/api/session"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        data = json.loads(p.stdout)["data"]
    except Exception:
        print(p.stdout[:500]); print(p.stderr[:500]); return
    for s in data[:20]:
        print(f"{s['id']}  |  {s.get('title', '')}")


def handle_audio(audio_bytes, args):
    t0 = time.time()
    text = transcribe(audio_bytes)
    t1 = time.time()
    if not text:
        print("(空) 没听清", flush=True); return
    print(f"[ASR {t1-t0:.2f}s] {text}", flush=True)

    if args.dry_run:
        return

    if args.copy:
        try:
            import pyperclip
            pyperclip.copy(text)
            print("[已复制到剪贴板]", flush=True)
        except Exception as e:
            print("[剪贴板失败]", e, flush=True)
        return

    sid = args.session
    if getattr(args, "auto", False):
        auto_sid = most_recently_viewed()
        if auto_sid:
            sid = auto_sid
            print(f"[自动跟随] {sid[:16]}…", flush=True)

    if not sid:
        print("[未配置会话] 用 --session 或 config.json 的 session_id", flush=True)
        return

    ok, out = send_to_opencode(text, sid, resume=not args.no_resume)
    print(("[已发送] " if ok else "[发送失败] ") + f"{time.time()-t0:.2f}s", flush=True)
    if not ok:
        print(out[:500], flush=True)


def run_mic(args):
    import queue, sounddevice as sd, keyboard

    q = queue.Queue()
    st = {"rec": False, "frames": [], "stream": None, "press_t": 0.0, "mode": ""}

    def start():
        st["rec"] = True
        st["frames"] = []
        st["mode"] = "undecided"

        def cb(indata, n, t, s):
            st["frames"].append(indata.copy())

        st["stream"] = sd.InputStream(samplerate=SR, channels=1, dtype="int16", callback=cb)
        st["stream"].start()
        print("● 录音中…（松开发送 / 或再按一次结束）", flush=True)

    def finish():
        st["rec"] = False
        st["mode"] = ""
        s, st["stream"] = st["stream"], None
        if s is not None:
            try:
                s.stop(); s.close()
            except Exception:
                pass
        frames = st["frames"]
        pcm = np.concatenate(frames, axis=0) if frames else np.zeros((0, 1), dtype="int16")
        dur = len(pcm) / SR
        if dur < 0.4:
            print("(太短，忽略)", flush=True); return
        print(f"■ 录音结束 {dur:.1f}s，识别中…", flush=True)
        handle_audio(wav_bytes(pcm), args)

    def worker():
        while True:
            kind, t = q.get()
            if kind == "press":
                st["press_t"] = t
                if st["rec"]:
                    if st["mode"] == "toggle":
                        finish()
                else:
                    start()
            elif kind == "release":
                if st["rec"] and st["mode"] == "undecided":
                    if t - st["press_t"] >= 0.6:
                        finish()
                    else:
                        st["mode"] = "toggle"
                        print("（点按模式：再按一次 F9 结束）", flush=True)

    def on_press(_e):
        q.put(("press", time.time()))

    def on_release(_e):
        q.put(("release", time.time()))

    threading.Thread(target=worker, daemon=True).start()
    keyboard.on_press_key(args.key, on_press)
    keyboard.on_release_key(args.key, on_release)
    print(f"就绪。按住 [{args.key.upper()}] 说话松开，或点按一次开始/再点一次结束。", flush=True)
    keyboard.wait()

def main():
    cfg = load_cfg()
    ap = argparse.ArgumentParser(description="voice -> SenseVoice -> OpenCode")
    ap.add_argument("--session", default=cfg.get("session_id", ""))
    ap.add_argument("--key", default=cfg.get("hotkey", "f9"))
    ap.add_argument("--audio", help="测试：转写一个音频文件")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-resume", action="store_true", help="只入队不触发 agent")
    ap.add_argument("--copy", action="store_true", help="复制到剪贴板而不是发送")
    ap.add_argument("--list", action="store_true", help="列出 OpenCode 会话 ID")
    ap.add_argument("--auto", action="store_true", help="自动发到最近查看的会话（跟随当前窗口）")
    args = ap.parse_args()
    if cfg.get("auto_follow"):
        args.auto = True

    if args.list:
        list_sessions(); return
    if args.audio:
        handle_audio(Path(args.audio).read_bytes(), args); return
    run_mic(args)


if __name__ == "__main__":
    main()




