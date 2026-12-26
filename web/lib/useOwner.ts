"use client";
import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api, token, Persona } from "./api";

/** Protected-route guard: no/expired session -> /login, remembering where to come back to. */
export function toLogin(r: { replace: (u: string) => void }) {
  localStorage.removeItem("proxy_token");
  const back = location.pathname + location.search;
  localStorage.setItem("proxy_next", back);
  r.replace(`/login?next=${encodeURIComponent(back)}`);
}

export function useOwner() {
  const r = useRouter();
  const [me, setMe] = useState<any>(null);
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [loaded, setLoaded] = useState(false);
  // One account can hold more than one persona. The selection lives in localStorage so a reload
  // does not silently put the owner back on whichever persona happens to be first.
  const [selectedId, setSelectedId] = useState<string>(() => (typeof window === "undefined" ? "" : localStorage.getItem("standin_persona") || ""));
  const choosePersona = useCallback((id: string) => {
    setSelectedId(id);
    try { localStorage.setItem("standin_persona", id); } catch { /* private mode */ }
  }, []);
  const reload = useCallback(async () => { const p = await api("/api/me/personas"); setPersonas(p); setLoaded(true); return p; }, []);
  const reloadMe = useCallback(async () => setMe(await api("/api/me")), []);
  useEffect(() => {
    if (!token()) { toLogin(r); return; }
    api("/api/me").then((owner) => {
      // Older onboarding builds created a placeholder account without Google auth.
      if (/^creator_\d+@standin\.app$/i.test(owner.email || "")) {
        localStorage.removeItem("proxy_token");
        r.replace("/onboarding");
        return null;
      }
      setMe(owner);
      return reload();
    }).catch(() => toLogin(r));
  }, [r, reload]);
  // With nothing chosen, the newest persona is the one they just made, not the oldest one.
  const persona = personas.find((p) => p.id === selectedId) || personas[personas.length - 1];
  return { me, setMe, reloadMe, personas, persona, choosePersona, reload, loaded };
}
