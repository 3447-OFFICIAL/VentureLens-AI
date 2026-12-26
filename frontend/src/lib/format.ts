export const money = (value?: number | null) =>
  value == null ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2 }).format(value);

export const percent = (value?: number | null) => (value == null ? "—" : `${Math.round(value * 1000) / 10}%`);

export const multiple = (value?: number | null) => (value == null ? "—" : `${value.toFixed(2)}x`);

export const day = (value?: string | null) =>
  value ? new Date(value).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—";
