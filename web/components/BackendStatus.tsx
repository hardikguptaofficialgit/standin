"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import { API } from "@/lib/api";

export default function BackendStatus() {
  // The landing page is read before anything is asked of the API, and a sleeping free instance
  // would greet a first-time visitor with an outage banner. It stays on every page that is
  // actually talking to the backend.
  const pathname = usePathname();
  const watches = pathname !== "/";
  const [unavailable, setUnavailable] = useState(false);
  const failures = useRef(0);

  const check = useCallback(async () => {
    if (!navigator.onLine) {
      setUnavailable(true);
      return;
    }

    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(`${API}/api/health`, {
        cache: "no-store",
        signal: controller.signal,
      });
      // Any answer at all proves the backend is up. A 404 or a 401 is the server replying, not
      // the server being gone, and only a 5xx or a dead connection counts against it. A free
      // instance can take 50 seconds or more to wake, and a visitor who lands during a wake
      // should see the page loader rather than an apology, so the banner waits six failed checks
      // (about two minutes) before it appears. By then the backend really is gone, not waking.
      if (response.status < 500) {
        failures.current = 0;
        setUnavailable(false);
      } else if (++failures.current >= 6) setUnavailable(true);
    } catch {
      if (++failures.current >= 6) setUnavailable(true);
    } finally {
      window.clearTimeout(timeout);
    }
  }, []);

  useEffect(() => {
    if (!watches) return;
    void check();
    const interval = window.setInterval(() => void check(), 20000);
    window.addEventListener("online", check);
    window.addEventListener("offline", check);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("online", check);
      window.removeEventListener("offline", check);
    };
  }, [check, watches]);

  // Only a real outage earns a banner. A slow answer is not a fault: the page already says how long
  // answers take where the visitor is looking, and a floating apology for the server is the first
  // thing they would read.
  const visible = watches && unavailable;
  return (
    <div
      role="status"
      aria-live="polite"
      aria-hidden={!visible}
      className={`pointer-events-none fixed left-1/2 top-4 z-[100] w-[min(calc(100vw-2rem),30rem)] -translate-x-1/2 transition-all duration-300 ease-out ${visible ? "translate-y-0 opacity-100" : "-translate-y-3 opacity-0"}`}
    >
      {/* Nothing is rendered until there is something to say. A hidden banner still ships its
          sentence in the HTML, and anything that reads the page as text, a crawler, a link
          preview or someone checking whether the site is up, reads it as a live outage. The
          sentence only exists while the outage does. */}
      {visible && (
        <div className="pointer-events-auto flex items-center justify-center gap-3 rounded-full border border-peach-deep/30 bg-peach/95 px-4 py-2.5 text-center text-[12.5px] leading-5 text-ink shadow-[0_10px_30px_rgba(36,31,48,0.12)] backdrop-blur-md">
          <span>StandIn’s backend or database is temporarily unreachable. It may be restarting or offline.</span>
          <button onClick={() => void check()} className="shrink-0 font-semibold underline underline-offset-2 hover:text-ink-soft">Retry</button>
        </div>
      )}
    </div>
  );
}
