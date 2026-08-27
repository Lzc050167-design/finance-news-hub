"""News Agent service — orchestrates LLM calls with tool calling."""

import json
from typing import Any

import httpx

from app.agent.tools.definitions import TOOL_DEFINITIONS
from app.agent.tools.executors import TOOL_EXECUTORS
from app.core.config import settings
from app.core.logging import logger
from app.models.agent_message import AgentMessage
from app.models.agent_session import AgentSession
from app.repositories.agent_repo import AgentRepository
from app.schemas.agent import Citation, ChatResponse, ToolCallInfo
from sqlalchemy.ext.asyncio import AsyncSession

SYSTEM_PROMPT = """你是一个专业的财经新闻智能助手。你的职责是帮助用户了解最新的财经动态、分析新闻趋势、回答金融相关问题。

你可以使用以下工具来辅助回答：
- search_local_news：搜索本地新闻数据库中的历史新闻
- get_latest_news：获取最新的新闻标题
- get_news_sources：查看可用的新闻来源

回答要求：
1. 基于事实和数据，不编造信息
2. 如果不确定或信息不足，使用工具查询相关数据
3. 引用具体新闻时，在回答末尾以 [1]、[2] 格式标注引用
4. 语言简洁专业，适合财经从业者阅读
5. 使用中文回答（除非用户使用其他语言提问）
"""

LLM_TIMEOUT = 120.0
MAX_TOOL_ROUNDS = 5


class AgentService:
    """Manages the conversation loop: send messages to the LLM, execute
    any requested tool calls, and feed results back until the model
    produces a final text response."""

    def __init__(self, session: AsyncSession, agent_session: AgentSession):
        self._db = session
        self._agent_session = agent_session
        self._history: list[dict] = []

    async def chat(self, user_message: str) -> ChatResponse:
        """Process a user message through the full agent loop."""
        # Save user message
        user_msg = await AgentRepository.save_message(
            self._db,
            session_id=self._agent_session.id,
            role="user",
            content=user_message,
        )

        # Load conversation history (user message already in DB from save above)
        messages = await self._build_history()

        tool_call_records: list[ToolCallInfo] = []
        citations: list[Citation] = []
        total_tokens = 0

        for round_idx in range(MAX_TOOL_ROUNDS):
            response = await self._call_llm(messages)
            total_tokens += response.get("usage", {}).get("total_tokens", 0)

            choice = response["choices"][0]
            assistant_message = choice["message"]

            tool_calls = assistant_message.get("tool_calls")
            if not tool_calls:
                # Final text response
                content = assistant_message.get("content", "")

                # Extract citations from content
                citations = self._extract_citations(content, tool_call_records)

                break

            # Process tool calls
            messages.append(assistant_message)

            for tc in tool_calls:
                func_name = tc["function"]["name"]
                try:
                    func_args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    func_args = {}

                logger.info("Agent tool call: {}({})", func_name, func_args)

                executor = TOOL_EXECUTORS.get(func_name)
                if executor:
                    result = await executor(self._db, **func_args)
                else:
                    result = {"error": f"Unknown tool: {func_name}"}

                result_str = json.dumps(result, ensure_ascii=False, default=str)

                tool_call_records.append(ToolCallInfo(
                    name=func_name,
                    arguments=func_args,
                    result_summary=result_str[:200],
                ))

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_str,
                })
        else:
            content = "抱歉，我进行了多轮查询但仍无法找到完整答案。请尝试简化你的问题。"

        # Save assistant message
        assistant_msg = await AgentRepository.save_message(
            self._db,
            session_id=self._agent_session.id,
            role="assistant",
            content=content,
            tool_calls=[tc.model_dump() for tc in tool_call_records] if tool_call_records else None,
            citations=[c.model_dump() for c in citations] if citations else None,
            token_usage=total_tokens,
        )

        # Update session
        await AgentRepository.touch_session(self._db, self._agent_session)
        await self._db.commit()

        return ChatResponse(
            message_id=assistant_msg.id,
            content=content,
            citations=citations,
            tool_calls=tool_call_records,
            token_usage=total_tokens,
        )

    async def _build_history(self) -> list[dict]:
        """Build the message history for the LLM call."""
        messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

        # Load recent messages from DB (last 20)
        history = await AgentRepository.get_recent_messages(
            self._db, self._agent_session.id, limit=20
        )
        for msg in history:
            messages.append({
                "role": msg.role,
                "content": msg.content,
            })

        return messages

    async def _call_llm(self, messages: list[dict]) -> dict:
        """Call the OpenAI-compatible LLM API."""
        url = f"{settings.LLM_BASE_URL}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "tools": TOOL_DEFINITIONS,
            "temperature": 0.7,
            "max_tokens": 2000,
        }

        async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    def _extract_citations(
        content: str, tool_calls: list[ToolCallInfo]
    ) -> list[Citation]:
        """Extract citation markers [1], [2] etc. from content and map
        them to tool call results."""
        import re

        citations: list[Citation] = []
        cited_indices = set()

        for match in re.finditer(r"\[(\d+)\]", content):
            idx = int(match.group(1))
            if idx not in cited_indices and idx >= 1:
                cited_indices.add(idx)

        # Build citations from tool call results that contain article data
        article_idx = 0
        for tc in tool_calls:
            if tc.name in ("search_local_news", "get_latest_news"):
                try:
                    result = json.loads(tc.result_summary)
                except json.JSONDecodeError:
                    continue

                items = result.get("articles", result.get("headlines", []))
                for item in items:
                    article_idx += 1
                    if article_idx in cited_indices:
                        citations.append(Citation(
                            index=article_idx,
                            title=item.get("title", ""),
                            source=item.get("source", ""),
                            published_at=item.get("published_at", ""),
                            url=item.get("url", ""),
                            origin="local",
                        ))

        citations.sort(key=lambda c: c.index)
        return citations
