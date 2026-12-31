import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";
import type { ErrorBody, ErrorCode } from "./types";

/** A refused or failed request. `body` is null when no VC Link error came back at all. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: ErrorBody | null,
  ) {
    super(body?.message ?? (status === 0 ? "network error" : `HTTP ${status}`));
    this.name = "ApiError";
  }

  get code(): ErrorCode | null {
    return this.body?.code ?? null;
  }
}

type SessionEndListener = (error: ApiError) => void;
let onSessionEnd: SessionEndListener = () => undefined;

/** Called for every 401 except a failed login, before the request's own error handling runs. */
export function setSessionEndListener(listener: SessionEndListener): void {
  onSessionEnd = listener;
}

function errorBody(payload: unknown): ErrorBody | null {
  if (typeof payload !== "object" || payload === null || !("error" in payload)) return null;
  const { error } = payload;
  if (typeof error !== "object" || error === null || !("code" in error)) return null;
  return error as ErrorBody;
}

const LOGIN_PATH = "/api/v1/auth/login";

const sessionGuard: Middleware = {
  async onResponse({ response, schemaPath }) {
    if (response.status !== 401 || schemaPath === LOGIN_PATH) return;
    const payload: unknown = await response
      .clone()
      .json()
      .catch(() => null);
    onSessionEnd(new ApiError(401, errorBody(payload)));
  },
};

export const http = createClient<paths>({
  // Same origin on purpose: the browser then sends the session cookie, and an Origin header that
  // the server compares with its own address on every write.
  baseUrl: window.location.origin,
  credentials: "same-origin",
  fetch: (request) => globalThis.fetch(request),
});
http.use(sessionGuard);

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

export async function unwrap<T>(call: Promise<Result<T>>): Promise<T> {
  let result: Result<T>;
  try {
    result = await call;
  } catch {
    throw new ApiError(0, null);
  }
  if (!result.response.ok || result.data === undefined) {
    throw new ApiError(result.response.status, errorBody(result.error));
  }
  return result.data;
}

/** The generated types describe a file as a string. This builds the form that carries the File. */
export function multipart(fields: Record<string, string>, file: File): () => FormData {
  return () => {
    const form = new FormData();
    for (const [name, value] of Object.entries(fields)) form.set(name, value);
    form.set("file", file);
    return form;
  };
}
