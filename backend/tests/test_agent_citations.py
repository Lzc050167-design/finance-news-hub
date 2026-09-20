"""Offline regressions: no database, search provider or LLM connection."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.agent.service import AgentService
from app.repositories.agent_repo import AgentRepository


class CitationFlowTests(unittest.IsolatedAsyncioTestCase):
    async def answer(self, results, content):
        service = AgentService(AsyncMock(), SimpleNamespace(id=1))
        responses = []
        for index, (name, _) in enumerate(results):
            responses.append({"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": str(index), "type": "function", "function": {"name": name, "arguments": "{}"}}
            ]}}]})
        responses.append({"choices": [{"message": {"content": content}}]})
        executors = {name: AsyncMock(side_effect=[result for n, result in results if n == name]) for name, _ in results}
        with (
            patch.object(service, "_build_history", AsyncMock(return_value=[])),
            patch.object(service, "_call_llm", AsyncMock(side_effect=responses)),
            patch("app.agent.service.TOOL_EXECUTORS", executors),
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
        self.assertLessEqual(len(answer.tool_calls[0].result_summary), 200)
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

    async def test_uncited_sources_and_unknown_indices_not_fabricated(self):
        answer, _ = await self.answer([("get_latest_news", {"headlines": [
            {"title": "Only result", "source": "Official", "url": "https://example.com"}
        ]})], "Unverified [99]")
        self.assertEqual(answer.citations, [])

    async def test_unsafe_url_is_not_returned_as_a_link(self):
        answer, _ = await self.answer([("web_search", {"results": [
            {"title": "Unsafe", "url": "javascript:alert(1)"}
        ]})], "Result [1]")
        self.assertEqual(len(answer.citations), 1)
        self.assertIsNone(answer.citations[0].url)


if __name__ == "__main__":
    unittest.main()

