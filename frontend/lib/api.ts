const origin = (process.env.NEXT_PUBLIC_API_URL || "/support-api").replace(
  /\/$/,
  "",
);

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(origin + path, {
    cache: "no-store",
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });
  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as { detail?: unknown }).detail || "")
        : "";
    throw new Error(
      detail ||
        (response.status === 404
          ? "API endpoint not found. Verify NEXT_PUBLIC_API_URL."
          : "Request failed. Please try again."),
    );
  }
  if (data === null) throw new Error("Unexpected response from SupportOps.");
  return data as T;
}
export interface Customer {
  id: string;
  name: string;
  tier: string;
}
export interface Order {
  id: number;
  item: string;
  amount: number;
  remaining: number;
  status: string;
}
export interface Ticket {
  id: string;
  request: string;
  decision: string;
  status: string;
  name: string;
}
export interface Approval {
  id: string;
  tool: string;
  arguments: Record<string, unknown>;
  summary: string;
  reason: string;
  name: string;
  request: string;
}
export interface Step {
  id: number;
  tool: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
  reason: string;
}
export const money = (amount: number) =>
  Number(amount).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
export const problem = (err: unknown) =>
  err instanceof Error ? err.message : "Could not connect to SupportOps.";
