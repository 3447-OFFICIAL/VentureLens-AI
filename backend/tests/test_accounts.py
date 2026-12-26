import io

from docx import Document as WordDocument
from openpyxl import Workbook

from app.core import totp
from app.engine import jobs
from app.engine.graph import unsupported_figures
from app.engine.retrieval import extract_pages, ocr_available
from tests.conftest import new_client

API = "/api/v1"
PASSWORD = "correct horse battery"


async def invite(client, email="bo@example.com", role="member"):
    response = await client.post(f"{API}/firm/members", json={"email": email, "full_name": "Bo", "role": role})
    assert response.status_code == 201, response.text
    return response.json()


def token_of(path: str) -> str:
    return path.split("#token=")[1]


async def login(c, email, password=PASSWORD, code=None):
    return await c.post(f"{API}/auth/login", json={"email": email, "password": password, "code": code})


async def join(member, client, email="bo@example.com", role="member"):
    added = await invite(client, email, role)
    accepted = await member.post(f"{API}/auth/accept",
                                 json={"token": token_of(added["invite_path"]), "password": PASSWORD})
    assert accepted.status_code == 204, accepted.text
    assert (await login(member, email)).status_code == 200
    return added


async def test_invite_links_work_once(client):
    added = await invite(client)
    token = token_of(added["invite_path"])
    async with new_client() as member:
        assert (await login(member, "bo@example.com", "!")).status_code == 401  # no password yet
        body = {"token": token, "password": PASSWORD}
        assert (await member.post(f"{API}/auth/accept", json=body)).status_code == 204
        assert (await member.post(f"{API}/auth/accept", json=body)).status_code == 400
        assert (await login(member, "bo@example.com")).status_code == 200
    # A removed member can be invited again, and the old password no longer works.
    assert (await client.delete(f"{API}/firm/members/{added['id']}")).status_code == 204
    await invite(client)
    async with new_client() as member:
        assert (await login(member, "bo@example.com")).status_code == 401
    assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"] is True
    assert token not in (await client.get(f"{API}/firm/audit")).text


async def test_changing_the_password_signs_out_other_sessions(client):
    async with new_client() as laptop:
        await login(laptop, "ada@example.com")
        wrong = await client.post(f"{API}/auth/password",
                                  json={"current_password": "nope nope nope", "new_password": "another long one"})
        assert wrong.status_code == 403
        changed = await client.post(f"{API}/auth/password",
                                    json={"current_password": PASSWORD, "new_password": "another long one"})
        assert changed.status_code == 200
        assert (await client.get(f"{API}/auth/me")).status_code == 200
        assert (await laptop.get(f"{API}/auth/me")).status_code == 401


async def test_two_factor_codes_cannot_be_reused(client):
    secret = (await client.post(f"{API}/auth/mfa/setup", json={"password": PASSWORD})).json()["secret"]
    step = totp.current_step()
    enabled = await client.post(f"{API}/auth/mfa/enable", json={"code": totp.code_at(secret, step)})
    recovery = enabled.json()["recovery_codes"]
    async with new_client() as device:
        assert (await login(device, "ada@example.com")).json()["detail"] == "mfa_required"
        used = totp.code_at(secret, step)
        assert (await login(device, "ada@example.com", code=used)).status_code == 401
        assert (await login(device, "ada@example.com", code=totp.code_at(secret, step + 1))).status_code == 200
        assert (await login(device, "ada@example.com", code=recovery[0])).status_code == 200
        assert (await login(device, "ada@example.com", code=recovery[0])).status_code == 401


def test_totp_matches_the_published_vector():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # noqa: S105 (RFC 6238 test key)
    assert totp.code_at(secret, 59 // 30) == "287082"


async def test_admins_cannot_act_on_their_peers_or_the_owner(client):
    owner_id = (await client.get(f"{API}/auth/me")).json()["id"]
    async with new_client() as admin:
        await join(admin, client, "admin@example.com", "admin")
        peer = await invite(client, "admin2@example.com", "admin")
        for target in (owner_id, peer["id"]):
            assert (await admin.post(f"{API}/firm/members/{target}/reset-link")).status_code == 403
            assert (await admin.delete(f"{API}/firm/members/{target}/mfa")).status_code == 403
            assert (await admin.delete(f"{API}/firm/members/{target}")).status_code in (400, 403)


async def test_another_firm_cannot_reset_a_member(client, other):
    added = await invite(client)
    assert (await other.post(f"{API}/firm/members/{added['id']}/reset-link")).status_code == 404


async def test_csv_import_and_safe_export(client):
    rows = b'Name,Sector,Website\n=HYPERLINK("x"),Fintech,\nAcme,Health,https://acme.test\nacme,,\nBad,,ftp://x\n'
    result = (await client.post(f"{API}/companies/import", files={"file": ("c.csv", rows)})).json()
    assert (result["created"], result["skipped"], len(result["errors"])) == (2, 1, 1), result
    exported = (await client.get(f"{API}/companies/export.csv")).text
    assert "'=HYPERLINK" in exported


async def test_word_and_excel_files_are_indexed(client):
    word, excel = io.BytesIO(), io.BytesIO()
    document = WordDocument()
    document.add_paragraph("Net revenue retention was 117 percent.")
    document.save(word)
    book = Workbook()
    book.active.append(["Month", "Revenue"])
    book.active.append(["June", 70000])
    book.save(excel)
    company = (await client.post(f"{API}/companies", json={"name": "Acme"})).json()["id"]
    for name, content in (("a.docx", word.getvalue()), ("b.xlsx", excel.getvalue())):
        response = await client.post(f"{API}/companies/{company}/documents", files={"file": (name, content)})
        assert response.status_code == 202, response.text
    await jobs.run_pending()
    for query in ("retention", "June revenue"):
        assert (await client.post(f"{API}/search", json={"query": query})).json()["results"], query


def test_scanned_pages_are_read(tmp_path):
    if not ocr_available():
        import pytest

        pytest.skip("needs the tesseract program")
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 300), "white")
    ImageDraw.Draw(image).text((50, 100), "Gross margin is 58 percent", fill="black",
                               font=ImageFont.load_default(size=60))
    path = tmp_path / "scan.pdf"
    image.save(path)
    assert "58 percent" in extract_pages(str(path))[0][1]


def test_figures_absent_from_the_quote_are_reported():
    quote = "Annual recurring revenue reached 840,000 dollars with 11 paying customers"
    assert unsupported_figures("ARR is $840K from 11 customers", quote) == []
    assert unsupported_figures("ARR is $1.2 million", quote) == ["1.2 million"]


async def test_a_person_can_move_between_firms(client, other):
    first = await invite(client)  # never accepted
    assert (await client.delete(f"{API}/firm/members/{first['id']}")).status_code == 204
    second = await invite(other)
    async with new_client() as member:
        stale = {"token": token_of(first["invite_path"]), "password": PASSWORD}
        assert (await member.post(f"{API}/auth/accept", json=stale)).status_code == 400
        fresh = {"token": token_of(second["invite_path"]), "password": PASSWORD}
        response = await member.post(f"{API}/auth/accept", json=fresh)
        assert response.status_code == 204, response.text
    assert (await other.get(f"{API}/firm/audit/verify")).json()["intact"] is True


async def test_role_changes_follow_rank_take_effect_at_once_and_are_audited(client, other):
    async def join(email, role):
        added = (await client.post(f"{API}/firm/members", json={
            "email": email, "full_name": email, "role": role})).json()
        person = new_client()
        await person.post(f"{API}/auth/accept", json={
            "token": added["invite_path"].split("token=")[1], "password": "correct horse battery"})
        await person.post(f"{API}/auth/login", json={"email": email, "password": "correct horse battery"})
        return person, added["id"]

    def change(who, user_id, role):
        return who.patch(f"{API}/firm/members/{user_id}", json={"role": role})

    member, member_id = await join("m@example.com", "member")
    admin, admin_id = await join("ad@example.com", "admin")
    owner_id = (await client.get(f"{API}/auth/me")).json()["id"]

    assert (await change(member, admin_id, "viewer")).status_code == 403
    assert (await change(admin, owner_id, "viewer")).status_code == 403  # above them
    assert (await change(admin, admin_id, "viewer")).status_code == 403  # themselves
    assert (await change(client, owner_id, "admin")).status_code == 403
    assert (await change(client, member_id, "owner")).status_code == 422
    assert (await change(other, member_id, "viewer")).status_code == 404  # another firm

    assert (await change(admin, member_id, "viewer")).status_code == 204
    assert (await member.post(f"{API}/companies", json={"name": "Acme"})).status_code == 403
    assert (await member.get(f"{API}/auth/me")).json()["role"] == "viewer"  # same session

    entry = (await client.get(f"{API}/firm/audit")).json()[0]
    assert (entry["action"], entry["resource"]) == ("update", "memberships")
    assert entry["changes"] == {"user_id": member_id, "role": ["member", "viewer"]}
    assert (await client.get(f"{API}/firm/audit/verify")).json()["intact"]

    # Only the owner can take the admin role away again.
    assert (await change(admin, member_id, "admin")).status_code == 204
    assert (await change(admin, member_id, "member")).status_code == 403
    assert (await change(client, member_id, "member")).status_code == 204
    await member.aclose()
    await admin.aclose()
