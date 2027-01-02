import json
import unittest
from urllib.error import HTTPError

from firecrawl_client import FirecrawlClient, FirecrawlError


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def read(self):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FirecrawlClientTests(unittest.TestCase):
    def test_search_posts_to_v2_with_bearer_auth_and_structured_sources(self):
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["auth"] = request.get_header("Authorization")
            seen["payload"] = json.loads(request.data.decode("utf-8"))
            seen["timeout"] = timeout
            return FakeResponse({"success": True, "data": {"web": []}})

        client = FirecrawlClient(api_key="fc-test-secret", opener=opener)
        result = client.search("agent memory", limit=7, categories=["research"], date_range={"from": "2026-12-01", "to": "2026-12-31"})

        self.assertEqual(result["success"], True)
        self.assertEqual(seen["url"], "https://api.firecrawl.dev/v2/search")
        self.assertEqual(seen["auth"], "Bearer fc-test-secret")
        self.assertEqual(seen["payload"]["sources"], [{"type": "web"}])
        self.assertEqual(seen["payload"]["categories"], ["research"])
        self.assertEqual(seen["payload"]["limit"], 7)
        self.assertEqual(seen["payload"]["date"], {"from": "2026-12-01", "to": "2026-12-31"})

    def test_alexandria_uses_only_supported_scrape_body(self):
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["payload"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse({"success": True, "data": {"records": []}})

        client = FirecrawlClient(api_key="fc-test-secret", opener=opener)
        client.run_alexandria("artificialanalysis-ai", "benchmarks/search_models", {"limit": 5})

        self.assertEqual(seen["url"], "https://api.firecrawl.dev/v2/scrape")
        self.assertEqual(seen["payload"], {
            "alexandria": {
                "provider": "artificialanalysis-ai",
                "capability": "benchmarks/search_models",
                "options": {"limit": 5},
            }
        })

    def test_missing_api_key_fails_before_network(self):
        with self.assertRaises(FirecrawlError):
            FirecrawlClient(api_key="")

    def test_api_error_does_not_echo_secret(self):
        def opener(request, timeout):
            raise HTTPError(request.full_url, 401, "Unauthorized", {}, None)

        client = FirecrawlClient(api_key="fc-private-secret", opener=opener)
        with self.assertRaises(FirecrawlError) as caught:
            client.search("agent memory")
        self.assertNotIn("fc-private-secret", str(caught.exception))

    def test_scrape_uses_v2_and_live_fetch_max_age(self):
        seen = {}

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["payload"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse({"success": True, "data": {"markdown": "page"}})

        client = FirecrawlClient(api_key="fc-test-secret", opener=opener)
        result = client.scrape("https://example.org/page", max_age=0)
        self.assertEqual(result["data"]["markdown"], "page")
        self.assertEqual(seen["url"], "https://api.firecrawl.dev/v2/scrape")
        self.assertEqual(seen["payload"]["maxAge"], 0)


if __name__ == "__main__":
    unittest.main()
