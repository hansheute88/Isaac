import tempfile
import unittest
from pathlib import Path

from scripts.firecrawl_research import (
    extract_search_items,
    extract_records,
    render_model_report,
    run_model_radar,
    write_research_digest,
)


class FirecrawlResearchTests(unittest.TestCase):
    def test_extract_search_items_preserves_source_url_and_summary(self):
        payload = {
            "success": True,
            "data": {
                "web": [
                    {
                        "title": "Agent memory paper",
                        "url": "https://example.org/paper",
                        "description": "A new memory evaluation.",
                        "publishedDate": "2026-12-20",
                    }
                ]
            },
        }
        items = extract_search_items(payload, source="firecrawl_research")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Agent memory paper")
        self.assertEqual(items[0]["url"], "https://example.org/paper")
        self.assertEqual(items[0]["summary"], "A new memory evaluation.")
        self.assertEqual(items[0]["published"], "2026-12-20")
        self.assertTrue(items[0]["id"])

    def test_extract_records_handles_alexandria_wrapper(self):
        payload = {
            "success": True,
            "data": {
                "alexandria": [
                    {
                        "provider": "artificialanalysis-ai",
                        "capability": "benchmarks/search_models",
                        "data": {"results": [{"name": "Model A"}]},
                    }
                ]
            },
        }
        self.assertEqual(extract_records(payload), [{"name": "Model A"}])

    def test_extract_records_handles_direct_records(self):
        self.assertEqual(extract_records({"data": {"records": [{"id": 1}]}}), [{"id": 1}])

    def test_write_research_digest_deduplicates_existing_marker(self):
        item = {
            "source": "firecrawl_research_web",
            "id": "same-id",
            "title": "Agent memory paper",
            "url": "https://example.org/paper",
            "published": "2026-12-20",
            "summary": "A new memory evaluation.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = write_research_digest(out, [item], [])
            second = write_research_digest(out, [item], [])
            self.assertIsNotNone(first)
            self.assertIsNone(second)
            self.assertEqual(first.read_text(encoding="utf-8").count("same-id"), 1)

    def test_model_report_formats_provider_pricing_and_speed(self):
        report = render_model_report(
            {
                "models": [{
                    "name": "Open Model", "creator_name": "Lab",
                    "intelligence_index": 42, "pricing_usd_per_1m_tokens": {"input": 0.2, "output": 0.8},
                    "context_window_tokens": 128000,
                }],
                "endpoints": [{
                    "label": "Open Model hosted", "host": {"name": "Provider"},
                    "pricing_usd_per_1m_tokens": {"input": 0.1, "output": 0.4},
                    "performance": {"output_speed_tokens_per_s": {"median": 150}, "time_to_first_token_s": {"median": 0.5}},
                }],
                "pricing": [{"name": "Open Model", "organization": "Lab", "input_price": 0.2, "output_price": 0.8, "provider_count": 2}],
            },
            observed_at="2026-12-31T12:00:00+00:00",
        )
        self.assertIn("Open Model", report)
        self.assertIn("Provider", report)
        self.assertIn("150.0", report)
        self.assertIn("$0.2", report)

    def test_model_radar_queries_provider_endpoints_for_selected_open_models(self):
        class FakeClient:
            def __init__(self):
                self.calls = []

            def run_alexandria(self, provider, capability, options):
                self.calls.append((provider, capability, options))
                if capability == "benchmarks/search_models":
                    return {"data": {"results": [
                        {"name": "Model A", "slug": "model-a", "intelligence_index": 50},
                        {"name": "Model B", "slug": "model-b", "intelligence_index": 40},
                    ]}}
                if capability == "benchmarks/search_provider_endpoints":
                    return {"data": {"results": [{
                        "label": f"{options['model']} hosted",
                        "host": {"name": "Provider"},
                        "pricing_usd_per_1m_tokens": {"input": 0.1, "output": 0.2},
                    }]}}
                return {"data": {"items": [{"name": "Model A", "input_price": 0.1, "output_price": 0.2}]}}

        fake = FakeClient()
        with tempfile.TemporaryDirectory() as tmp:
            result = run_model_radar(fake, Path(tmp), limit=5)
            self.assertEqual(result, 0)
            reports = list(Path(tmp).glob("model-provider-radar-*.md"))
            self.assertEqual(len(reports), 1)
            report = reports[0].read_text(encoding="utf-8")
            self.assertIn("model-a", report)
        endpoint_slugs = [
            call[2]["model"]
            for call in fake.calls
            if call[1] == "benchmarks/search_provider_endpoints"
        ]
        self.assertEqual(endpoint_slugs, ["model-a", "model-b"])

    def test_write_research_digest_separates_successive_runs(self):
        first = {
            "source": "firecrawl_research_web",
            "id": "first-id",
            "title": "First source",
            "url": "https://example.org/first",
            "published": "2026-12-20",
            "summary": "First summary.",
        }
        second = {
            "source": "firecrawl_developer_web",
            "id": "second-id",
            "title": "Second source",
            "url": "https://example.org/second",
            "published": "2026-12-21",
            "summary": "Second summary.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            path = write_research_digest(out, [first], [])
            write_research_digest(out, [second], [])
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("## Firecrawl Run"), 2)
            self.assertIn("<!-- id:firecrawl_developer_web:second-id -->", text)


if __name__ == "__main__":
    unittest.main()
