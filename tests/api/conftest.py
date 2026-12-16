from __future__ import annotations

import pytest
from api_fakes import Api, make_api


@pytest.fixture
def api() -> Api:
    return make_api()
