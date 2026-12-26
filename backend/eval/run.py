"""Measure claim accuracy on documents with known contents. Calls Claude, so it costs money.

    python -m eval.run                 # every case in eval/cases
    python -m eval.run my_case.json    # your own documents

Run it before and after any prompt or model change. The numbers it prints are mechanical checks.
Whether each claim follows from its quote still needs a person: the report lists them to mark.
"""

import asyncio
import json
import sys
from pathlib import Path

from app.core.config import settings
from app.engine.graph import PROMPT_VERSION, PROMPTS, build_graph
from app.engine.llm import get_llm
from app.engine.retrieval import bm25, chunk_text

HERE = Path(__file__).parent


def evidence_for(case: dict) -> dict[str, list[dict]]:
    chunks = [
        {"chunk_id": f"d{n}c{i}", "document_id": f"d{n}", "filename": d["filename"], "page": None,
         "source_type": d["source_type"], "text": piece}
        for n, d in enumerate(case["documents"]) for i, piece in enumerate(chunk_text(d["text"]))
    ]
    evidence = {}
    for key, (query, _) in PROMPTS.items():
        ranked = sorted(zip(bm25(query, [c["text"] for c in chunks]), range(len(chunks)), strict=True), reverse=True)
        evidence[key] = [chunks[i] for score, i in ranked[:6] if score > 0]
    return evidence


def grade(case: dict, result: dict) -> dict:
    claims = {k: f["claims"] for k, f in result["findings"].items()}
    quotes = {k: " ".join(c["quote"] for c in v).lower() for k, v in claims.items()}
    wanted = [(k, fact) for k, facts in case.get("expected", {}).items() for fact in facts]
    missed = [f"{k}: {fact}" for k, fact in wanted if fact.lower() not in quotes.get(k, "")]
    written = " ".join([c["claim"] for v in claims.values() for c in v] + [result.get("committee") or ""]).lower()
    kept = sum(len(v) for v in claims.values())
    dropped = sum(f["dropped"] for f in result["findings"].values())
    return {
        "claims_kept": kept,
        "claims_dropped_for_bad_quote": dropped,
        "quote_accuracy": round(kept / (kept + dropped), 3) if kept + dropped else None,
        "claims_with_unsupported_figures": sum(bool(c["unsupported_figures"]) for v in claims.values() for c in v),
        "expected_facts": len(wanted),
        "missed_facts": missed,
        "forbidden_text_found": [t for t in case.get("forbidden", []) if t.lower() in written],
        "failed_categories": [k for k, f in result["findings"].items() if f["error"]],
        "review_error": result.get("review_error"),
        "score": result["score"],
    }


async def run_case(path: Path, llm) -> str:
    case = json.loads(path.read_text())  # noqa: ASYNC240 (a command-line tool; nothing else runs)
    state = await build_graph(evidence_for(case), llm).ainvoke(
        {"company": case["company"], "stage": case["stage"]})
    result = state["result"]
    lines = [f"## {case['company']}", "", "```json", json.dumps(grade(case, result), indent=2), "```", "",
             "Mark each claim: does the quote support it?", ""]
    for key, finding in result["findings"].items():
        lines += [f"- [ ] ({key}) {c['claim']}\n  > {c['quote']}" for c in finding["claims"]]
    return "\n".join(lines)


async def main(paths: list[Path]) -> int:
    llm = get_llm()
    if llm is None:
        print("Set ANTHROPIC_API_KEY first. This command calls Claude and is billed to that key.")
        return 2
    sections = [await run_case(path, llm) for path in paths]
    report = "\n\n".join([f"# Evaluation: {llm.model}, effort {settings.LLM_EFFORT}, prompts {PROMPT_VERSION}",
                          f"Tokens used: {dict(llm.usage)}", *sections])
    out = HERE / "report.md"
    out.write_text(report + "\n")
    print(report)
    print(f"\nSaved to {out}")
    return 0


if __name__ == "__main__":
    chosen = [Path(a) for a in sys.argv[1:]] or sorted((HERE / "cases").glob("*.json"))
    sys.exit(asyncio.run(main(chosen)))
