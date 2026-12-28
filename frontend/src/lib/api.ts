"use client";

import { useCallback, useEffect, useState } from "react";

export class APIError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function request(path: string, method = "GET", body?: unknown): Promise<Response> {
  const form = body instanceof FormData;
  const headers: Record<string, string> = { "X-Requested-With": "venturelens" };
  if (body !== undefined && !form) headers["Content-Type"] = "application/json";
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : form ? (body as FormData) : JSON.stringify(body),
  }).catch(() => {
    throw new APIError(0, "Could not reach the server. Check your connection and try again.");
  });
  if (!response.ok) {
    // A failed sign-in also returns 401; every other 401 means the session is gone.
    if (response.status === 401 && path !== "/auth/login") window.location.assign("/login");
    const detail = (await response.json().catch(() => null))?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => `${d.loc?.at(-1) ?? "Input"}: ${d.msg}`).join(". ")
      : detail;
    throw new APIError(response.status, message || `Request failed (${response.status})`);
  }
  return response;
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await request(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function useData<T>(path: string) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>({ path });
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let live = true;
    api<T>(path)
      .then((data) => live && setState({ path, data }))
      .catch((error: Error) => live && setState({ path, error: error.message }));
    return () => {
      live = false;
    };
  }, [path, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const current = state.path === path ? state : { path, data: undefined, error: undefined };
  return { data: current.data, error: current.error, reload };
}

/** Read Server-Sent Events, keeping events that are split across network chunks. */
export async function readEvents(response: Response, onEvent: (event: string, data: unknown) => void) {
  const reader = response.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = /^event: (.*)$/m.exec(block)?.[1] ?? "message";
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (data !== undefined) onEvent(event, JSON.parse(data));
    }
  }
}
