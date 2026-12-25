"use client";

import { useState, type ComponentProps, type FormEvent, type ReactNode } from "react";

const control =
  "w-full rounded-md border border-input bg-card px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50";

export function Button({ variant = "primary", className = "", ...props }: ComponentProps<"button"> & { variant?: "primary" | "ghost" | "danger" }) {
  const styles = {
    primary: "bg-primary text-primary-foreground hover:opacity-90",
    ghost: "border border-border hover:bg-accent",
    danger: "border border-red-900 text-red-400 hover:bg-red-950",
  }[variant];
  return (
    <button
      type="button"
      className={`rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    />
  );
}

export function Field({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  return (
    <label className={`block space-y-1 text-xs font-medium text-muted-foreground ${className}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}

export const Input = (props: ComponentProps<"input">) => <input {...props} className={`${control} text-foreground ${props.className ?? ""}`} />;
export const TextArea = (props: ComponentProps<"textarea">) => <textarea rows={3} {...props} className={`${control} text-foreground`} />;
export const Select = (props: ComponentProps<"select">) => <select {...props} className={`${control} text-foreground ${props.className ?? ""}`} />;

export function Card({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-border bg-card p-5 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          {title && <h2 className="text-sm font-semibold">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "good" | "warn" | "bad" }) {
  const styles = {
    neutral: "border-border text-muted-foreground",
    good: "border-emerald-900 text-emerald-400",
    warn: "border-amber-900 text-amber-400",
    bad: "border-red-900 text-red-400",
  }[tone];
  return <span className={`inline-block rounded-full border px-2 py-0.5 text-xs ${styles}`}>{children}</span>;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>}
      </div>
      {actions}
    </header>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted-foreground">{children}</p>;

export const ErrorNote = ({ message }: { message?: string }) =>
  message ? (
    <p role="alert" className="rounded-md border border-red-900 bg-red-950/40 px-3 py-2 text-sm text-red-300">
      {message}
    </p>
  ) : null;

export function Loading({ error }: { error?: string }) {
  return error ? <ErrorNote message={error} /> : <p role="status" className="py-6 text-center text-sm text-muted-foreground">Loading…</p>;
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

/** Run one write at a time and keep the error it raised. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  async function run(work: () => Promise<unknown>) {
    setBusy(true);
    setError(undefined);
    try {
      await work();
      return true;
    } catch (failure) {
      setError((failure as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, run };
}

/** A form whose named fields arrive as an object; empty fields are left out. */
export function Form({ onSubmit, submit, children, className = "", keepValues = false }: {
  onSubmit: (values: Record<string, string>) => Promise<unknown>;
  submit: string;
  children: ReactNode;
  className?: string;
  keepValues?: boolean;
}) {
  const { busy, error, run } = useAction();
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries([...new FormData(form)].filter(([, v]) => v !== "")) as Record<string, string>;
    if ((await run(() => onSubmit(values))) && !keepValues) form.reset();
  }
  return (
    <form onSubmit={handle} className={`space-y-3 ${className}`}>
      {children}
      <ErrorNote message={error} />
      <Button type="submit" disabled={busy}>
        {busy ? "Working…" : submit}
      </Button>
    </form>
  );
}
