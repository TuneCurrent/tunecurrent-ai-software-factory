import { useState, useEffect } from "react";
const safe = (s: string) =>
  s.replace(/[\p{Cf}\p{Cc}]/gu, (c) => (c === "\n" || c === "\t" ? c : "�"));
async function read<T>(url: string, signal: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    signal,
    cache: "no-store",
    redirect: "error",
  });
  if (!res.ok)
    throw Error(
      (
        {
          503: "Database unavailable",
          409: "Integrity verification failed",
          404: "Review not found",
          412: "Source provenance unavailable",
        } as Record<number, string>
      )[res.status] ?? "Review unavailable",
    );
  const reader = res.body?.getReader();
  if (!reader) throw Error();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let raw = "",
    size = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > 98304) {
      await reader.cancel();
      throw Error();
    }
    raw += decoder.decode(value, { stream: true });
  }
  return JSON.parse(raw + decoder.decode(), (_, v) =>
    typeof v === "string" ? safe(v.slice(0, 32768)) : v,
  );
}
export function useRead<T>(url: string) {
  const [data, set] = useState<{ item?: T; error?: string }>({});
  useEffect(() => {
    if (!url) return;
    const c = new AbortController();
    read<T>(url, c.signal)
      .then((item) => {
        if (!c.signal.aborted) set({ item });
      })
      .catch((e) => {
        if (!c.signal.aborted)
          set({
            error: [
              "Database unavailable",
              "Integrity verification failed",
              "Review not found",
              "Source provenance unavailable",
            ].includes(e.message)
              ? e.message
              : "Review unavailable",
          });
      });
    return () => c.abort();
  }, [url]);
  return data;
}

export function useLive<T>(url: string) {
  const [state, set] = useState<{
    url: string;
    item?: T;
    error?: string;
    stale?: boolean;
  }>({ url });
  useEffect(() => {
    let ended = false,
      active = false,
      timer: number,
      controller: AbortController | undefined;
    async function load() {
      if (ended || active || document.hidden) return;
      active = true;
      window.clearTimeout(timer);
      controller = new AbortController();
      const deadline = window.setTimeout(() => controller?.abort(), 8000);
      try {
        const item = await read<T>(url, controller.signal);
        if (!ended) set({ url, item });
      } catch {
        if (!ended)
          set((old) =>
            old.url === url && old.item
              ? { ...old, stale: true }
              : { url, error: "Data unavailable" },
          );
      } finally {
        window.clearTimeout(deadline);
        active = false;
        if (!ended) timer = window.setTimeout(load, 30000);
      }
    }
    void load();
    document.addEventListener("visibilitychange", load);
    return () => {
      ended = true;
      window.clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", load);
    };
  }, [url]);
  return state.url === url ? state : { url };
}
