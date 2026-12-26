"use client";

import { Button } from "@/components/ui";

export default function ErrorPage({ retry }: { error: Error; retry: () => void }) {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center gap-3 p-6">
      <h1 className="text-2xl font-semibold">This page stopped working</h1>
      <p className="text-sm text-muted-foreground">Your saved work is safe. Load the page again.</p>
      <Button className="self-start" onClick={() => retry()}>Try again</Button>
    </main>
  );
}
