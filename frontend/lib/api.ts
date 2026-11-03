"use client";
import useSWR, { type SWRConfiguration } from "swr";
import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export const post = <T = any>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) });

export function useApi<T = any>(path: string | null, config?: SWRConfiguration) {
  return useSWR<T>(path, (p: string) => api<T>(p), { revalidateOnFocus: false, ...config });
}

/** Lance une tache longue cote API puis interroge /api/jobs/{id} jusqu'a la fin. */
export function useJob<T = any>() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<"idle" | "queued" | "running" | "done" | "error">("idle");
  const [result, setResult] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const t0 = useRef(0);

  const stop = () => {
    if (timer.current) clearInterval(timer.current);
    timer.current = null;
  };
  useEffect(() => stop, []);

  const start = useCallback(async (path: string, body: unknown) => {
    stop();
    setError(null);
    setResult(null);
    setStatus("queued");
    t0.current = Date.now();
    try {
      const { job_id } = await post<{ job_id: string }>(path, body);
      setJobId(job_id);
      timer.current = setInterval(async () => {
        setElapsed(Math.round((Date.now() - t0.current) / 1000));
        try {
          const j = await api<any>(`/api/jobs/${job_id}`);
          setStatus(j.status);
          if (j.status === "done") {
            setResult(j.result);
            stop();
          } else if (j.status === "error") {
            setError(j.error);
            stop();
          }
        } catch (e: any) {
          setError(e.message);
          setStatus("error");
          stop();
        }
      }, 1500);
    } catch (e: any) {
      setError(e.message);
      setStatus("error");
    }
  }, []);

  return { start, jobId, status, result, error, elapsed, running: status === "queued" || status === "running" };
}
