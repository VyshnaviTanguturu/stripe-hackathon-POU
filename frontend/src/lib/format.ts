/** Format cents as dollars, e.g. 120000 → "$1,200.00" */
export function money(cents: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
  }).format(cents / 100);
}

/** Format 1K-token units to raw token count, e.g. 5 (units) → "5,000 tokens" */
export function tokens(val: number): string {
  return `${new Intl.NumberFormat("en-US").format(Math.round(val * 1000))} tokens`;
}

/** @deprecated Use tokens() instead */
export const minutes = tokens;

/** Format a date string to local short form */
export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Truncate a hash for display: "9f3a…c21" (first 4, last 3) */
export function shortHash(hash: string): string {
  if (hash.length <= 10) return hash;
  return `${hash.slice(0, 4)}…${hash.slice(-3)}`;
}

/** Copy text to clipboard */
export async function copyToClipboard(text: string): Promise<void> {
  await navigator.clipboard.writeText(text);
}

/** Format a number with commas */
export function formatNumber(val: number): string {
  return new Intl.NumberFormat("en-US").format(val);
}
