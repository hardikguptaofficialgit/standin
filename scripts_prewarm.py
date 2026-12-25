"""Warm the Sarvam path a minute before the demo.

    cd api && ../.venv/bin/python ../scripts_prewarm.py

Makes one trivial call each to speech to text, the chat model and text to speech, so the first
real turn is not paying for a cold TLS connection and a cold model. Prints the timings it saw.
"""
import asyncio, io, pathlib, sys, time, wave

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "api"))
from app import config, voice, llm  # noqa: E402


def tone(seconds=1.0, rate=16000):
    b = io.BytesIO()
    w = wave.open(b, "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(b"\x00\x00" * int(rate * seconds))
    w.close()
    return b.getvalue()


async def main():
    print(f"provider={config.VOICE_PROVIDER} key={'yes' if config.SARVAM_API_KEY else 'NO'}")
    if not config.SARVAM_API_KEY:
        print("SARVAM IS UNCONFIGURED: the demo would run in mock. Stop and fix the key first.")
        return

    t0 = time.perf_counter()
    try:
        await voice.stt(tone(), "warm.wav")
        print(f"stt     {round((time.perf_counter() - t0) * 1000)} ms")
    except Exception as e:
        print(f"stt     failed: {type(e).__name__}")

    t0 = time.perf_counter()
    m, prov = await llm.complete([{"role": "user", "content": "Say ok."}], None, voice=True)
    print(f"chat    {round((time.perf_counter() - t0) * 1000)} ms via {prov}")

    t0 = time.perf_counter()
    try:
        await voice.tts("Namaste.", "hi-IN", "")
        print(f"tts     {round((time.perf_counter() - t0) * 1000)} ms")
    except Exception as e:
        print(f"tts     failed: {type(e).__name__}")

    t0 = time.perf_counter()
    first = None
    async for _ in voice.tts_stream("Namaste, main taiyaar hoon.", "hi-IN", ""):
        if first is None:
            first = round((time.perf_counter() - t0) * 1000)
    print(f"tts ws  first audio {first} ms")

    # the live turn starts from the streaming socket, so warm that too
    import websockets
    t0 = time.perf_counter()
    try:
        async with websockets.connect("ws://127.0.0.1:8100/ws/stt/hardik", open_timeout=10) as ws:
            ready = round((time.perf_counter() - t0) * 1000)
            await ws.send(b"\x00\x00" * 8000)   # half a second of silence
            await ws.send("end")
            closed = False
            try:
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                    if msg.get("type") in ("final", "error"):
                        closed = True
                        break
            except Exception:
                pass
            print(f"stt ws  connected {ready} ms, utterance closed={closed}")
    except Exception as e:
        print(f"stt ws  failed: {type(e).__name__} (is the API running on 8100?)")


asyncio.run(main())
