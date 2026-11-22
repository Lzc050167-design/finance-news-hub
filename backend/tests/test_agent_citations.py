"""Offline regressions: no database, search provider or LLM connection."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.agent.service import AgentService
from app.repositories.agent_repo import AgentRepository


class CitationFlowTests(unittest.IsolatedAsyncioTestCase):
    async def answer(self, results, content):
        db = AsyncMock()
        # AsyncSession.begin_nested() synchronously returns an async context manager.
        db.begin_nested = MagicMock(return_value=AsyncMock())
        service = AgentService(db, SimpleNamespace(id=1))
        responses = []
        for index, (name, _) in enumerate(results):
            responses.append({"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": str(index), "type": "function", "function": {"name": name, "arguments": "{}"}}
            ]}}]})
        responses.append({"choices": [{"message": {"content": content}}]})
        # Mandatory preflight is independent of the model-requested citation fixtures.
        queued = {"search_local_news": [{
            "status": "ok", "searched": True, "articles": [], "count": 0,
            "related_candidates": [], "match_mode": "none", "scope": {},
        }]}
        for name, result in results:
            queued.setdefault(name, []).append(result)
        executors = {name: AsyncMock(side_effect=items) for name, items in queued.items()}

        async def execute(name, arguments):
            return await executors[name](db, **arguments)

        with (
            patch.object(service, "_build_history", AsyncMock(return_value=[])),
            patch.object(service, "_call_llm", AsyncMock(side_effect=responses)),
            patch.object(service, "_execute_tool", AsyncMock(side_effect=execute)),
            patch.object(AgentRepository, "save_message", AsyncMock(return_value=SimpleNamespace(id=20))) as save,
            patch.object(AgentRepository, "touch_session", AsyncMock()),
        ):
            response = await service.chat("fixture question")
        return response, save

    async def test_full_result_survives_200_character_summary(self):
        answer, save = await self.answer([("search_local_news", {"articles": [
            {"title": "Long article", "summary": "x" * 400, "source": "Official", "url": "https://example.com/a"}
        ]})], "Facts [1]")
        self.assertEqual(len(answer.citations), 1)
        self.assertEqual(answer.citations[0].url, "https://example.com/a")
        searches = [call for call in answer.tool_calls if call.name == "search_local_news"]
        self.assertEqual(len(searches), 2)
        self.assertEqual(len(searches[-1].result_summary), 200)
        self.assertEqual(save.await_args.kwargs["citations"][0]["index"], 1)

    async def test_numbering_deduplicates_across_tools_and_supports_web(self):
        article = {"title": "Local", "source": "Official", "url": "https://example.com/a"}
        web = {"title": "Web evidence", "url": "https://example.org/b"}
        answer, _ = await self.answer([
            ("get_latest_news", {"headlines": [article]}),
            ("search_local_news", {"articles": [dict(article)]}),
            ("web_search", {"results": [web]}),
        ], "Facts [2] [1] [2] [99]")
        self.assertEqual([c.index for c in answer.citations], [1, 2])
        self.assertEqual(answer.citations[1].origin, "web")
        self.assertEqual(web["citation_index"], 2)

    async def test_unknown_indices_stay_as_written_without_evidence_links(self):
        answer, _ = await self.answer([("get_latest_news", {"headlines": [
            {"title": "Only result", "source": "Official", "url": "https://example.com"}
        ]})], "Unverified [99]")
        self.assertEqual(answer.content, "Unverified [99]")
        self.assertEqual(answer.citations, [])
        self.assertEqual(AgentService._extract_citations("Unverified [99]", answer.citations), [])
        self.assertEqual(AgentService._extract_citations("No citation", answer.citations), [])

    async def test_unsafe_url_is_not_returned_as_a_link(self):
        answer, _ = await self.answer([("web_search", {"results": [
            {"title": "Unsafe", "url": "javascript:alert(1)"}
        ]})], "Result [1]")
        self.assertEqual(len(answer.citations), 1)
        self.assertIsNone(answer.citations[0].url)


if __name__ == "__main__":
    unittest.main()

