import os
import tempfile

# Must run before `app` is imported: tests use a throwaway DB, never ./kiraje.db.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["FRONTEND_URL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import ilmu_client as ic  # noqa: E402


class _StubIlmu:
    """Default ILMU stub: no test hits the real API unless it installs its own override."""

    def chat_json(self, system, user_text, images=None, model=None):
        if system.startswith("You extract expense drafts"):
            return {
                "storeName": "Kedai Bahan Kek Demo",
                "date": "30 Nov 2026",
                "category": "Ingredients",
                "lineItems": [
                    {"rawName": "TEPUNG GANDUM 1KG", "key": "", "qty": 1000, "unit": "g", "amount": 8.5},
                    {"rawName": "BUTTERCUP 250G", "key": "", "qty": 250, "unit": "g", "amount": 12.0},
                ],
                "printedTotal": 20.5,
            }
        return {
            "customer": "Customer B",
            "pickupSlot": "Friday 12PM–3PM",
            "paymentStatus": "unpaid",
            "items": [{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]",
                       "quantity": 2, "unitPrice": 32}],
            "cuePhrase": "jap i bayar",
        }

    def ocr_text(self, image_bytes, mime):
        return ""


app.dependency_overrides[ic.get_ilmu_client] = lambda: _StubIlmu()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan -> creates tables
        yield c
