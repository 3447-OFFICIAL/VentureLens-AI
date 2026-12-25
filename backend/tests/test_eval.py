from eval.run import HERE, main, run_case
from tests.test_api import FakeClaude


async def test_the_evaluation_grades_a_case():
    class Fake(FakeClaude):
        async def structured(self, system, prompt, schema):
            if schema.__name__ == "Challenges":
                return schema(challenges=[])
            chunk_id = prompt.split('<chunk id="')[1].split('"')[0]
            quote = prompt.split(f'<chunk id="{chunk_id}">\n')[1][:60]
            return schema(rating=50, claims=[{"claim": "Stated", "chunk_id": chunk_id, "quote": quote},
                                             {"claim": "Invented", "chunk_id": chunk_id, "quote": "x" * 30}])

    report = await run_case(HERE / "cases" / "ledgerline.json", Fake())
    assert '"quote_accuracy": 0.5' in report and '"missed_facts"' in report


async def test_the_evaluation_refuses_to_run_without_a_key(capsys):
    assert await main([]) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().out
