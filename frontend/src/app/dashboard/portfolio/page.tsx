"use client";

import Link from "next/link";
import { Card, Empty, Loading, PageHeader, Stat } from "@/components/ui";
import { useData } from "@/lib/api";
import { money, multiple, percent } from "@/lib/format";
import type { Performance } from "@/lib/types";

type Portfolio = {
  fund: Performance;
  companies: (Performance & { company_id: string; name: string; sector: string | null; arr: number | null; runway_months: number | null })[];
  sectors: { name: string; amount: number; share: number }[];
};

export default function PortfolioPage() {
  const { data, error } = useData<Portfolio>("/portfolio");
  if (!data) return <Loading error={error} />;
  const { fund } = data;

  return (
    <>
      <PageHeader title="Portfolio" subtitle="Calculated from booked cash flows. Gross figures, before fees and carry." />
      <div className="grid gap-4 sm:grid-cols-3 xl:grid-cols-5">
        <Stat label="Invested" value={money(fund.invested)} />
        <Stat label="Value today" value={money(fund.nav)} hint={fund.carried_at_cost ? `${fund.carried_at_cost} held at cost` : undefined} />
        <Stat label="MOIC" value={multiple(fund.moic)} />
        <Stat label="DPI" value={multiple(fund.dpi)} />
        <Stat label="Gross IRR" value={percent(fund.irr)} />
      </div>
      <Card title="Holdings">
        {data.companies.length === 0 ? <Empty>Book an investment on a company’s Numbers tab to build your portfolio.</Empty> : (
          <div role="region" aria-label="Holdings table" tabIndex={0} className="overflow-x-auto">
            <table className="w-full text-sm whitespace-nowrap [&_td]:pr-4 [&_th]:pr-4">
              <thead className="text-left text-xs text-muted-foreground">
                <tr><th>Company</th><th>Invested</th><th>Value</th><th>MOIC</th><th>IRR</th><th>ARR</th><th>Runway</th></tr>
              </thead>
              <tbody className="tabular-nums">
                {data.companies.map((c) => (
                  <tr key={c.company_id} className="border-t border-border">
                    <td className="py-2"><Link href={`/dashboard/companies/${c.company_id}`} className="hover:underline">{c.name}</Link></td>
                    <td>{money(c.invested)}</td><td>{money(c.nav)}</td><td>{multiple(c.moic)}</td><td>{percent(c.irr)}</td><td>{money(c.arr)}</td>
                    <td className={c.runway_months != null && c.runway_months < 9 ? "text-warn" : ""}>{c.runway_months == null ? "—" : `${c.runway_months} mo`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {data.sectors.length > 0 && (
        <Card title="Concentration by sector" className="max-w-xl">
          <ul className="space-y-2 text-sm">
            {data.sectors.map((s) => <li key={s.name} className="flex justify-between"><span>{s.name}</span><span className="tabular-nums">{percent(s.share)}</span></li>)}
          </ul>
        </Card>
      )}
    </>
  );
}
