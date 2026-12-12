from fastapi.testclient import TestClient


def test_create_and_read_item(client: TestClient) -> None:
    created = client.post("/items/", json={"name": "Pen", "price": 1.5})
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Pen"
    assert isinstance(body["id"], int)

    read = client.get(f"/items/{body['id']}")
    assert read.status_code == 200
    assert read.json() == body


def test_missing_item_returns_404(client: TestClient) -> None:
    response = client.get("/items/999")
    assert response.status_code == 404
    assert response.json() == {"detail": "Item not found"}


def test_partial_update_keeps_unsent_fields(client: TestClient) -> None:
    item = client.post("/items/", json={"name": "Pen", "description": "blue", "price": 1.5}).json()
    response = client.patch(f"/items/{item['id']}", json={"price": 2.0})
    assert response.status_code == 200
    assert response.json()["description"] == "blue"
    assert response.json()["price"] == 2.0


def test_null_for_required_field_is_rejected(client: TestClient) -> None:
    item = client.post("/items/", json={"name": "Pen", "description": "blue", "price": 1.5}).json()
    assert client.patch(f"/items/{item['id']}", json={"name": None}).status_code == 422
    # Nullable fields can be cleared with null
    response = client.patch(f"/items/{item['id']}", json={"description": None})
    assert response.status_code == 200
    assert response.json()["description"] is None


def test_invalid_input_is_rejected(client: TestClient) -> None:
    assert client.post("/items/", json={"name": "", "price": -1}).status_code == 422


def test_unknown_query_parameter_is_rejected(client: TestClient) -> None:
    assert client.get("/items/", params={"limit": 10, "debug": "1"}).status_code == 422


def test_json_without_content_type_is_rejected(client: TestClient) -> None:
    # Verify strict_content_type (enabled by default) has not been disabled (Item 40)
    response = client.post("/items/", content='{"name": "Pen", "price": 1.5}')
    assert response.status_code == 422


def test_oversized_body_is_rejected(client: TestClient) -> None:
    response = client.post("/items/", json={"name": "x" * 2_000_000, "price": 1})
    assert response.status_code == 413
