export type Cell = string | number | null;

export interface Result {
  columns: string[];
  rows: Cell[][];
  truncated: boolean;
}

export const FIELDS = ["sold_on", "product", "amount", "quantity", "order_id", "channel", "status"] as const;
export type Field = (typeof FIELDS)[number];
export type Mapping = Record<Field, number | null>;

export interface Inspection {
  headers: string[];
  preview: string[][];
  mapping: Mapping;
  rows: number;
}

export interface Shop {
  id: string;
  name: string;
  first_date: string;
  last_date: string;
  report: {
    imported: number;
    skipped: Record<string, number>;
    excluded: Record<string, number>;
    dates_assumed_day_first: boolean;
  };
  summary: { sales: number; orders: number; average_order: number };
  cards: { title: string; sql: string; result: Result }[];
}

export interface Answer {
  answerable: boolean;
  sql: string;
  explanation: string;
  result: Result | null;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(0, "The server could not be reached. Please try again.");
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
    throw new ApiError(response.status, typeof detail === "string" ? detail : "Something went wrong. Please try again.");
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});

function form(file: File, mapping?: Mapping): RequestInit {
  const body = new FormData();
  body.append("file", file);
  if (mapping) body.append("mapping", JSON.stringify(mapping));
  return { method: "POST", body };
}

export const inspect = (file: File) => request<Inspection>("/inspect", form(file));
export const createShop = (file: File, mapping: Mapping) => request<Shop>("/datasets", form(file, mapping));
export const createSample = () => request<Shop>("/datasets/sample", { method: "POST" });
export const getShop = (id: string) => request<Shop>(`/datasets/${encodeURIComponent(id)}`);
export const deleteShop = (id: string) => request<void>(`/datasets/${encodeURIComponent(id)}`, { method: "DELETE" });
export const runQuery = (id: string, sql: string) => request<Result>(`/datasets/${id}/query`, post({ sql }));
export const askQuestion = (id: string, question: string) => request<Answer>(`/datasets/${id}/ask`, post({ question }));
