"""Fund arithmetic. All figures are gross: before fees, carry and fund expenses."""

from datetime import date


def xirr(flows: list[tuple[date, float]]) -> float | None:
    """Annualised internal rate of return for dated flows (money out negative). None if undefined."""
    if not flows or not any(a > 0 for _, a in flows) or not any(a < 0 for _, a in flows):
        return None
    start = min(d for d, _ in flows)
    if (max(d for d, _ in flows) - start).days < 30:
        return None  # annualising a few days gives meaningless numbers

    def value(rate: float) -> float:
        return sum(a / (1 + rate) ** ((d - start).days / 365) for d, a in flows)

    low, high = -0.9999, 100.0
    try:
        if value(low) * value(high) > 0:
            return None
        for _ in range(200):
            middle = (low + high) / 2
            if value(low) * value(middle) <= 0:
                high = middle
            else:
                low = middle
    except (ZeroDivisionError, OverflowError):
        return None  # dates centuries apart, saved before the date limit
    return round((low + high) / 2, 4)


def performance(flows: list, today: date) -> dict:
    """flows: rows with company_id, kind, amount, on_date.

    A company's NAV is its latest valuation, plus money put in and less money returned after that
    date. Money moved on the valuation date itself is taken to be inside the valuation.
    """
    invested = sum(f.amount for f in flows if f.kind == "investment")
    distributed = sum(f.amount for f in flows if f.kind == "distribution")
    marks: dict = {}
    for flow in sorted(flows, key=lambda f: (f.on_date, f.created_at)):
        if flow.kind == "valuation":
            marks[flow.company_id] = (flow.on_date, flow.amount)
    # A company with no mark is carried at cost, less what it has already returned.
    held: dict = {}
    for flow in flows:
        if flow.kind != "valuation":
            sign = 1 if flow.kind == "investment" else -1
            held[flow.company_id] = held.get(flow.company_id, 0) + sign * flow.amount
    unmarked = [c for c, cost in held.items() if c not in marks and cost > 0]
    since: dict = {}
    for flow in flows:
        if flow.kind != "valuation" and flow.company_id in marks and flow.on_date > marks[flow.company_id][0]:
            sign = 1 if flow.kind == "investment" else -1
            since[flow.company_id] = since.get(flow.company_id, 0) + sign * flow.amount
    nav = (sum(max(amount + since.get(c, 0), 0) for c, (_, amount) in marks.items())
           + sum(held[c] for c in unmarked))
    dated = [(f.on_date, -f.amount if f.kind == "investment" else f.amount) for f in flows if f.kind != "valuation"]
    if nav:
        dated.append((today, nav))
    return {
        "invested": invested, "distributed": distributed, "nav": nav,
        "moic": round((distributed + nav) / invested, 2) if invested else None,
        "dpi": round(distributed / invested, 2) if invested else None,
        "irr": xirr(dated), "carried_at_cost": len(unmarked),
    }


def concentration(amounts: dict[str, float]) -> list[dict]:
    total = sum(amounts.values())
    return [{"name": name, "amount": amount, "share": round(amount / total, 3)}
            for name, amount in sorted(amounts.items(), key=lambda kv: -kv[1])] if total else []
