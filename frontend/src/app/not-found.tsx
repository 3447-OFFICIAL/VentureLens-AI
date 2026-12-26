import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center gap-3 p-6">
      <h1 className="text-2xl font-semibold">This page does not exist</h1>
      <p className="text-sm text-muted-foreground">Check the address, or go to your workspace.</p>
      <Link href="/dashboard" className="self-start rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground">Open the workspace</Link>
    </main>
  );
}
