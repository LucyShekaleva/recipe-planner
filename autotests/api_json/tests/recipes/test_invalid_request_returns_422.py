"""GET /api/recipes/{id}."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "url",
    [
        "/api/recipes/1?servings=0",    # меньше минимума
        "/api/recipes/1?servings=21",   # больше максимума
        "/api/recipes/1?servings=abc",  # не число
        "/api/recipes/abc",             # id не число
    ],
)
def test_invalid_request_returns_422(url, client):
    response = client.get(url)

    assert response.status_code == 422
    api_schemas.ValidationError.model_validate(response.json())
