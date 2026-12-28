import Link from "next/link";

const LINKS = [["/how-it-works", "How it works"], ["/security", "Security"], ["/login", "Sign in"]];

/** The frame around the public pages. */
export function Site({ children }: { children: React.ReactNode }) {
  return (
    <>
      <header className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 px-6 py-5">
        <Link href="/" className="font-serif text-lg font-semibold">VentureLens AI</Link>
        <nav aria-label="Site" className="flex flex-wrap items-center gap-x-5 text-sm">
          {LINKS.map(([href, label]) => <Link key={href} href={href} className="py-2 hover:underline">{label}</Link>)}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-10">{children}</main>
      <footer className="border-t border-border">
        <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center justify-between gap-3 px-6 py-6 text-sm text-muted-foreground">
          <p>VentureLens AI helps a committee decide. It does not give investment advice.</p>
          <nav aria-label="Legal" className="flex gap-4">
            <Link href="/privacy" className="py-2 underline">Privacy</Link>
            <Link href="/terms" className="py-2 underline">Terms</Link>
          </nav>
        </div>
      </footer>
    </>
  );
}

export const SignUp = () => (
  <Link href="/signup" className="inline-block rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:opacity-90">
    Create your firm
  </Link>
);
