/** Worker timestamps are unix seconds; also accepts ms, numeric strings and ISO strings. */
export function toDate(v: number | string | null | undefined): Date {
  if (v === null || v === undefined || v === "") return new Date(NaN);
  const n = typeof v === "number" ? v : /^\d+(\.\d+)?$/.test(v) ? parseFloat(v) : NaN;
  if (!Number.isNaN(n)) return new Date(n < 1e11 ? n * 1000 : n);
  return new Date(v);
}
export const fmtDate = (v: number | string | null | undefined) => { const d = toDate(v); return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(); };
export const fmtDateTime = (v: number | string | null | undefined) => { const d = toDate(v); return Number.isNaN(d.getTime()) ? "" : d.toLocaleString(); };
export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
