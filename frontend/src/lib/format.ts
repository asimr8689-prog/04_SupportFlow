export const label = (value: string | null | undefined) =>
  value ? value.replace(/[_.]/g, " ").replace(/^\w/, (c) => c.toUpperCase()) : "Not set";

export function dateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export const percent = (value: number) => `${Math.round(value * 100)}%`;

export const hours = (value: number | null) => (value === null ? "No data" : `${value.toFixed(2)} h`);

export const isMockProvider = (provider: string) => provider.startsWith("mock");

export function auditDetails(details: Record<string, unknown>): string {
  return Object.entries(details)
    .map(([key, value]) => `${label(key)}: ${typeof value === "object" ? JSON.stringify(value) : String(value)}`)
    .join(" · ");
}
