"""Clone the demo persona's voice from one uploaded clip.

One command, after the API is running on :8100:

    ../.venv/bin/python scripts_clone_voice.py /path/to/hardik-15s.wav
    ../.venv/bin/python scripts_clone_voice.py clip.wav --handle hardik --email hardikgupta8792@gmail.com

It posts the clip to /api/personas/{id}/voice, which asks Sarvam for an instant voice clone
(POST /voices/create) and stores the voice_id in personas.voice_embedding as
{"provider":"sarvam","kind":"voice_clone","voice_id":"svc-...","language":"hi-IN"}.
Needs 10 to 15 seconds of clean single-speaker speech; longer clips are accepted and the
voice-first path cuts the best window.
"""
import argparse, json, subprocess, sys


def curl(args, timeout=120):
    out = subprocess.run(["curl", "-s", "-m", str(timeout)] + args, capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"curl failed: {out.stderr[:200]}")
    return out.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip", help="path to the voice sample (wav/mp3, 10 to 15 s of speech)")
    ap.add_argument("--handle", default="hardik")
    ap.add_argument("--email", default="hardikgupta8792@gmail.com")
    ap.add_argument("--api", default="http://127.0.0.1:8100")
    a = ap.parse_args()

    persona = json.loads(curl([f"{a.api}/api/p/{a.handle}"]))
    pid = persona.get("id")
    if not pid:
        sys.exit(f"no persona at /p/{a.handle}")

    token = json.loads(curl(["-X", "POST", f"{a.api}/api/auth/dev", "-H", "Content-Type: application/json",
                             "-d", json.dumps({"email": a.email})]))["token"]

    raw = curl(["-X", "POST", f"{a.api}/api/personas/{pid}/voice",
                "-H", f"Authorization: Bearer {token}",
                "-F", f"file=@{a.clip};type=audio/wav"])
    try:
        js = json.loads(raw)
    except Exception:
        sys.exit(f"unexpected response: {raw[:300]}")
    if js.get("ok"):
        print(f"cloned /p/{a.handle}: {js.get('seconds')}s sample, mock={js.get('mock')}")
    else:
        sys.exit(f"clone failed: {raw[:300]}")


if __name__ == "__main__":
    main()
