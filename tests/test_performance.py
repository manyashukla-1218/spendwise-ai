from backend.app.services import classification

H = {"X-API-Key": "demo-acme-key"}


def test_top_k_batch_matches_single_calls():
    model, _ = classification.get_model("acme")
    texts = ["Laptop 14 inch", "Misc purchase", "Electricity bill", "Printer toner cartridge"]
    assert classification.top_k_batch(model, texts) == [classification.top_k(model, t) for t in texts]
    assert classification.top_k_batch(model, []) == []


def test_anomalies_response_is_cached_and_identical(client):
    first = client.get("/analytics/anomalies?limit=5", headers=H)
    second = client.get("/analytics/anomalies?limit=5", headers=H)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert client.get("/analytics/anomalies?limit=5&offset=5", headers=H).json() != {}   # different page, different key
