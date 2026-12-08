from enum import StrEnum

PRODUCTION_BASE_URL = "https://public.api.connect.skoda-auto.cz"
TEST_BASE_URL = "https://public.test-api.connect.skoda-auto.cz"
# Former name of PRODUCTION_BASE_URL, kept so existing imports keep working.
BETA_URL = PRODUCTION_BASE_URL


class Endpoints(StrEnum):
    PRODUCTION = "production"
    TEST = "test"
    # Former name of PRODUCTION, kept so existing code keeps working.
    BETA = "production"

    @classmethod
    def _missing_(cls, value: object) -> "Endpoints | None":
        # "beta" was the value of the endpoint now called "production".
        return cls.PRODUCTION if value == "beta" else None

    @property
    def url(self) -> str:
        return ENDPOINT_URLS[self]


ENDPOINT_URLS = {
    Endpoints.PRODUCTION: PRODUCTION_BASE_URL,
    Endpoints.TEST: TEST_BASE_URL,
}
