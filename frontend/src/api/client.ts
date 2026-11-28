import createClient, { type Middleware } from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

const USER_KEY = "rfpw.userId";

export function getStoredUserId(): string | null {
  try {
    return localStorage.getItem(USER_KEY);
  } catch {
    return null;
  }
}

export function storeUserId(id: string): void {
  try {
    localStorage.setItem(USER_KEY, id);
  } catch {
    /* private mode: the switcher still works for this tab */
  }
  currentUserId = id;
}

let currentUserId: string | null = getStoredUserId();

const identity: Middleware = {
  onRequest({ request }) {
    if (currentUserId) request.headers.set("X-User-Id", currentUserId);
    return request;
  },
};

export const api = createClient<paths>({ baseUrl: "" });
api.use(identity);

/** Error with the API's {"error": {code, message}} envelope, shown to users in plain language. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export async function unwrap<T>(p: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await p;
  if (error !== undefined || !response.ok) {
    const env = (error as { error?: { code?: string; message?: string } } | undefined)?.error;
    throw new ApiError(
      response.status,
      env?.code ?? "error",
      env?.message ?? `Request failed (${response.status}). Please try again.`,
    );
  }
  return data as T;
}

/** Fetch a protected file (dev identity header) and save or open it. Plain links can't send headers. */
export async function fetchFile(url: string, opts: { filename?: string; open?: boolean } = {}): Promise<void> {
  const res = await fetch(url, { headers: { "X-User-Id": getStoredUserId() ?? "" } });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body?.error?.code ?? "error", body?.error?.message ?? "The file couldn't be downloaded.");
  }
  const href = URL.createObjectURL(await res.blob());
  if (opts.open) {
    window.open(href, "_blank", "noopener");
  } else {
    const a = document.createElement("a");
    a.href = href;
    a.download = opts.filename ?? "";
    a.click();
  }
  window.setTimeout(() => URL.revokeObjectURL(href), 60_000);
}
