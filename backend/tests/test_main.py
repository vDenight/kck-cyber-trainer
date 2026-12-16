from httpx import ASGITransport, AsyncClient

from kck_cyber_trainer.main import app


async def test_read_root() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
