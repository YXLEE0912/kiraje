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
                "receiptNo": "01953",
                "date": "13/11/2026",
                "lineItems": [
                    {"rawName": "Small", "quantity": 10, "unitPrice": 8, "amount": 80, "unclear": False},
                    {"rawName": "Medium", "quantity": 4, "unitPrice": 18, "amount": 72, "unclear": False},
                ],
                "printedTotal": 152,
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
