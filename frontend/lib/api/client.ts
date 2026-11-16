// frontend/lib/api/client.ts

// ------------------------------------------------------
// Base URL for FastAPI
// ------------------------------------------------------
// Set NEXT_PUBLIC_API_BASE_URL in frontend/.env.local (see .env.example). It
// is baked in at build time; the fallback only suits a backend on this machine.
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

// ------------------------------------------------------
// Normalize Path
// ------------------------------------------------------
export function normalizePath(path: string): string {
  if (!path.startsWith("/")) path = "/" + path;
  return path.replace(/\/{2,}/g, "/");
}

// ------------------------------------------------------
// Error detail shape
// ------------------------------------------------------
type ErrorDetail = {
  detail?: unknown;
  message?: unknown;
};

// ------------------------------------------------------
// Core fetch wrapper
// ------------------------------------------------------
export async function apiFetch<TResponse = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<TResponse> {
  const normalizedPath = normalizePath(path);
  const url = `${API_BASE}${normalizedPath}`;

  const isFormData = options.body instanceof FormData;

  let res: Response;

  try {
    res = await fetch(url, {
      ...options,
      credentials: "include",
      headers: {
        ...(isFormData ? {} : { "Content-Type": "application/json" }),
        ...(options.headers || {}),
      },
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    throw new Error(`Network error contacting backend: ${message}`);
  }

  if (res.status === 204) {
    return null as TResponse;
  }

  if (!res.ok) {
    let errorText: string | undefined;
    let detail: ErrorDetail | null = null;

    try {
      detail = (await res.json()) as ErrorDetail;
    } catch {
      try {
        errorText = await res.text();
      } catch {
        // ignore
      }
    }

    const rawMsg =
      detail?.detail ??
      detail?.message ??
      errorText ??
      `HTTP ${res.status}`;

    const msg =
      typeof rawMsg === "string"
        ? rawMsg
        : JSON.stringify(rawMsg, null, 2);

    if (res.status === 401) {
      throw new Error("unauthorized");
    }

    throw new Error(`API error ${res.status}: ${msg}`);
  }

  const text = await res.text();

  if (!text) {
    return null as TResponse;
  }

  try {
    return JSON.parse(text) as TResponse;
  } catch {
    return text as TResponse;
  }
}

// ------------------------------------------------------
// Convenience methods
// ------------------------------------------------------
export const get = <TResponse = unknown>(path: string) =>
  apiFetch<TResponse>(path, { method: "GET" });

export const post = <TBody = unknown, TResponse = unknown>(
  path: string,
  data?: TBody
) =>
  apiFetch<TResponse>(path, {
    method: "POST",
    body: data !== undefined ? JSON.stringify(data) : undefined,
    headers: { "Content-Type": "application/json" },
  });

export const put = <TBody = unknown, TResponse = unknown>(
  path: string,
  data?: TBody
) =>
  apiFetch<TResponse>(path, {
    method: "PUT",
    body: data !== undefined ? JSON.stringify(data) : undefined,
    headers: { "Content-Type": "application/json" },
  });

export const patch = <TBody = unknown, TResponse = unknown>(
  path: string,
  data?: TBody
) =>
  apiFetch<TResponse>(path, {
    method: "PATCH",
    body: data !== undefined ? JSON.stringify(data) : undefined,
    headers: { "Content-Type": "application/json" },
  });

export const del = <TResponse = unknown>(path: string) =>
  apiFetch<TResponse>(path, { method: "DELETE" });