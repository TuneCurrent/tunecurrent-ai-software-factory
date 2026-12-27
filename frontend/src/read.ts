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
