export interface FieldError { field: string; message: string }

export class ApiError extends Error {
  status: number;
  code: string;
  details: string[];
  constructor(status: number, code: string, message: string, details: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>;
export type Method = "GET" | "POST" | "PATCH";
export interface Transport {
  mode: "api" | "demo";
  request<T>(method: Method, path: string, options?: { query?: Query; body?: unknown }): Promise<T>;
}

export function queryString(query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** `details` is a list of {field, message} or of strings (HANDOFF, "Conventions"). */
export function toApiError(status: number, body: unknown): ApiError {
  const error = (body as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error;
  const details = Array.isArray(error?.details)
    ? (error.details as (string | FieldError)[]).map((d) => (typeof d === "string" ? d : `${d.field}: ${d.message}`))
    : [];
  return new ApiError(status, error?.code ?? "http_error", error?.message ?? `Request failed (${status}).`, details);
}

export function httpTransport(
  baseUrl: string,
  getToken: () => string | null,
  onUnauthorised: () => void,
  fetcher: typeof fetch = (input, init) => fetch(input, init),
): Transport {
  const base = baseUrl.replace(/\/+$/, "");
  return {
    mode: "api",
    async request<T>(method: Method, path: string, options: { query?: Query; body?: unknown } = {}) {
      const headers: Record<string, string> = {};
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      if (options.body !== undefined) headers["Content-Type"] = "application/json";
      let response: Response;
      try {
        response = await fetcher(`${base}${path}${queryString(options.query)}`, {
          method,
          headers,
          body: options.body === undefined ? undefined : JSON.stringify(options.body),
        });
      } catch {
        throw new ApiError(0, "network_error", `Cannot reach the API at ${base}. Check that the server is running.`);
      }
      const body: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        if (response.status === 401 && token) onUnauthorised();
        throw toApiError(response.status, body);
      }
      if (body === null) throw new ApiError(response.status, "bad_response", "The API returned an unreadable response.");
      return body as T;
    },
  };
}
