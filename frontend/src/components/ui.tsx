"use client";

import { useId, useState, type ComponentProps, type FormEvent, type ReactNode } from "react";

const control =
  "w-full rounded-md min-w-0 border border-input bg-card px-3 py-2 text-base sm:text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50";

export function Button({ variant = "primary", className = "", ...props }: ComponentProps<"button"> & { variant?: "primary" | "ghost" | "danger" }) {
  const styles = {
    primary: "bg-primary text-primary-foreground hover:opacity-90",
    ghost: "border border-border hover:bg-accent",
    danger: "border border-bad/50 text-bad hover:bg-bad/10",
  }[variant];
  return (
    <button
      type="button"
      className={`rounded-md px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    />
  );
}

/** A labelled control that says what is wrong when you leave it, and stops saying so while you fix it. */
export function Field({ label, children, className = "" }: { label: string; children: ReactNode; className?: string }) {
  const [problem, setProblem] = useState("");
  const id = useId();
  type Control = HTMLInputElement;
  return (
    <div className={className}>
      <label className="block space-y-1 text-xs font-medium text-muted-foreground" aria-describedby={problem ? id : undefined}
        onBlur={(e) => setProblem((e.target as unknown as Control).validationMessage ?? "")}
        onFocus={() => setProblem("")} onChange={() => setProblem("")}>
        <span>{label}</span>
        {children}
      </label>
      {problem && <p id={id} role="alert" className="mt-1 text-xs text-bad">{problem}</p>}
    </div>
  );
}

export const Input = (props: ComponentProps<"input">) => <input {...props} className={`${control} text-foreground ${props.className ?? ""}`} />;
export const TextArea = (props: ComponentProps<"textarea">) => <textarea rows={3} {...props} className={`${control} text-foreground`} />;
export const Select = (props: ComponentProps<"select">) => <select {...props} className={`${control} text-foreground ${props.className ?? ""}`} />;

export function Card({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`min-w-0 rounded-lg border border-border bg-card p-5 ${className}`}>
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
    good: "border-good/40 text-good",
    warn: "border-warn/40 text-warn",
    bad: "border-bad/40 text-bad",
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

export function Pager({ label, page, more, onChange }: { label: string; page: number; more: boolean; onChange: (page: number) => void }) {
  return (
    <nav aria-label={`Pages of ${label}`} className="mt-4 flex items-center justify-between gap-3">
      <Button variant="ghost" disabled={page === 0} onClick={() => onChange(page - 1)}>Previous</Button>
      <span className="text-sm text-muted-foreground">Page {page + 1}</span>
      <Button variant="ghost" disabled={!more} onClick={() => onChange(page + 1)}>Next</Button>
    </nav>
  );
}

/** A list in a visible frame. The empty message stays inside it, under the headings. */
export function Table({ label, head, empty, children }: { label: string; head: string[]; empty?: ReactNode; children?: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto rounded-lg border border-border bg-card">
      <table className="w-full text-left text-sm [&_td]:px-4 [&_td]:py-3 [&_th]:px-4 [&_th]:py-2.5">
        <caption className="sr-only">{label}</caption>
        <thead className="bg-muted text-xs text-muted-foreground">
          <tr>{head.map((name) => <th key={name} scope="col" className="font-medium">{name}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-border">{children}</tbody>
      </table>
      {empty && <div className="border-t border-border px-4 py-6 text-center text-sm text-muted-foreground">{empty}</div>}
    </div>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted-foreground">{children}</p>;

export const ErrorNote = ({ message }: { message?: string }) =>
  message ? (
    <p role="alert" className="rounded-md border border-bad/50 bg-bad/10 px-3 py-2 text-sm text-bad">
      {message}
    </p>
  ) : null;

export function Loading({ error }: { error?: string }) {
  return error ? <ErrorNote message={error} /> : <p role="status" className="py-6 text-center text-sm text-muted-foreground">Loading…</p>;
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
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
export function Form({ onSubmit, submit, children, className = "", keepValues = false, done, readOnly = false }: {
  onSubmit: (values: Record<string, string>) => Promise<unknown>;
  submit: string;
  children: ReactNode;
  className?: string;
  keepValues?: boolean;
  done?: string;
  readOnly?: boolean;
}) {
  const { busy, error, run } = useAction();
  const [saved, setSaved] = useState(false);
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries([...new FormData(form)].filter(([, v]) => v !== "")) as Record<string, string>;
    setSaved(false);
    const ok = await run(() => onSubmit(values));
    setSaved(ok);
    if (ok && !keepValues) form.reset();
  }
  return (
    <form onSubmit={handle} className={`space-y-3 ${className}`}>
      {children}
      <ErrorNote message={error} />
      {!readOnly && (
        <Button type="submit" disabled={busy}>
          {busy ? "Working…" : submit}
        </Button>
      )}
      {done && <span role="status" className="ml-3 text-sm text-good">{saved && !busy ? done : ""}</span>}
    </form>
  );
}
