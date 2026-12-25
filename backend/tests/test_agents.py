import re
import uuid
from types import SimpleNamespace

from app.agents.graph import Claim, Claims, verify_claims
from app.agents.workflow import AIAgentCoordinator
from app.core.qdrant import _result, generate_embedding, search_documents, upsert_document_chunks
from app.worker import extract_pages

FACT = "Acme Corp generated $2.1M ARR in 2025 with 78% gross margins across 40 customers."


class FakeLLM:
    """Quotes the first retrieved chunk and also invents one citation."""

    def with_structured_output(self, schema):
        async def ainvoke(messages):
            found = re.search(r'<chunk id="([^"]+)">\n(.+?)\n</chunk>', messages[-1][1], re.S)
            invented = Claim(claim="Invented", chunk_id="nope:0", quote="x" * 40)
            real = Claim(claim="ARR is $2.1M", chunk_id=found[1], quote=found[2][:50])
            return Claims(claims=[invented, real])

        return SimpleNamespace(ainvoke=ainvoke)

    async def ainvoke(self, messages):
        return SimpleNamespace(content="Opinion")


async def index_fact(tenant_id, company_id):
    await upsert_document_chunks(
        tenant_id=tenant_id,
        company_id=company_id,
        doc_id=str(uuid.uuid4()),
        filename="acme_dd.pdf",
        chunks=[FACT],
        pages=[3],
    )


async def test_embeddings_and_tenant_isolation():
    tenant_id, company_id = str(uuid.uuid4()), str(uuid.uuid4())
    assert len(await generate_embedding("Series A term sheet")) == 1536
    await index_fact(tenant_id, company_id)
    results = await search_documents(tenant_id=tenant_id, query="What is Acme ARR?", limit=2)
    assert results[0]["filename"] == "acme_dd.pdf"
    assert results[0]["page"] == 3
    assert await search_documents(tenant_id=str(uuid.uuid4()), query="ARR") == []


def test_verification_rejects_unsupported_claims():
    docs = [{"chunk_id": "d:0", "text": FACT, "filename": "a.pdf", "page": 1}]
    claims = [
        Claim(claim="ok", chunk_id="d:0", quote="generated $2.1M ARR in   2025"),
        Claim(claim="bad id", chunk_id="d:9", quote=FACT),
        Claim(claim="bad quote", chunk_id="d:0", quote="profitable since the first year"),
    ]
    assert [c["claim"] for c in verify_claims(claims, docs)] == ["ok"]


async def test_memo_has_five_cited_dimensions():
    tenant_id, company_id = str(uuid.uuid4()), str(uuid.uuid4())
    await index_fact(tenant_id, company_id)
    coordinator = AIAgentCoordinator(tenant_id, FakeLLM())
    result = await coordinator.generate_investment_memo(company_id, "Series A evaluation")
    memo = result["content"]
    for title in ("Revenue Trends", "Founder Risk", "Market Opportunity",
                  "Competitor Landscape", "Legal Risk"):
        assert f"## {title}" in memo
    assert len(result["metadata"]["dimensions"]) == 5
    assert "Invented" not in memo
    assert "ARR is $2.1M [1]" in memo
    assert '[1] acme_dd.pdf, p. 3: "' in memo


async def test_no_api_key_invents_nothing(monkeypatch):
    monkeypatch.setattr("app.agents.graph.settings.OPENAI_API_KEY", None)
    result = await AIAgentCoordinator(str(uuid.uuid4())).generate_investment_memo(
        str(uuid.uuid4()), "Series A evaluation"
    )
    assert result["metadata"]["llm_available"] is False
    assert "OPENAI_API_KEY is not set" in result["content"]
    assert "No documents retrieved" in result["content"]
    assert "$" not in result["content"]


async def test_stream_keeps_memo_lines_and_events():
    coordinator = AIAgentCoordinator(str(uuid.uuid4()), FakeLLM())
    events = [e async for e in coordinator.stream_memo_pipeline(str(uuid.uuid4()), "x")]
    stream = "".join(events)
    assert stream.count("event: specialist_done") == 5
    assert "data: ## Legal Risk\n" in stream
    assert stream.endswith("event: end\ndata: [DONE]\n\n")


async def test_chat_citations_match_listed_sources():
    tenant_id = str(uuid.uuid4())
    await index_fact(tenant_id, str(uuid.uuid4()))
    prompts = []

    class ChatLLM:
        async def astream(self, messages):
            prompts.append(messages[0][1])
            yield SimpleNamespace(content="ARR is $2.1M [1]")

    stream = "".join([e async for e in AIAgentCoordinator(tenant_id, ChatLLM()).stream_copilot_chat("ARR?")])
    assert '"filename": "[1] acme_dd.pdf, p. 3"' in stream
    assert '<chunk id="1">' in prompts[0]


def test_chunks_stored_without_an_id_get_distinct_ones():
    ids = [_result(1.0, {"doc_id": "d", "chunk_index": i, "text": FACT})["chunk_id"] for i in (0, 1)]
    assert ids == ["d:0", "d:1"]


def test_pdf_pages_are_kept_and_unreadable_files_yield_nothing(tmp_path):
    text = tmp_path / "note.txt"
    text.write_text(FACT, encoding="utf-8")
    assert extract_pages(str(text)) == [(None, FACT)]
    binary = tmp_path / "deck.pptx"
    binary.write_bytes(b"PK\x03\x04\x00\x00binary")
    assert extract_pages(str(binary)) == []
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a pdf")
    assert extract_pages(str(broken)) == []
