import json
from argparse import Namespace

import httpx
import pytest
from sqlalchemy import select

from app.collectors.base import NormalizedNewsItem
from app.collectors.cleaner import MAX_CONTENT_BYTES, NewsCleaner
from app.collectors.content_fetcher import fetch_article_content
from app.collectors.pipeline import CollectionPipeline
from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from app.scripts import audit_news_quality
from tests.conftest import TestSessionLocal


@pytest.mark.parametrize(('body', 'issue'), [
    ('<p>$$/$/$</p>', 'symbol_heavy'),
    ('<h2>Resources</h2>', 'too_short'),
    ('<span hidden>Full article hidden behind a subscription.</span>', 'empty'),
    ('<h1>Access Denied</h1><p>Please enable JavaScript to continue.</p>', 'block_page'),
    ('<p>Broken encoding \ufffd\ufffd\ufffd is not a usable article.</p>', 'encoding_damage'),
    ('The Investing Club holds its "Morning Meeting" every weekday at 10:20 a.m. ET.', 'boilerplate'),
])
def test_unusable_bodies_are_rejected(body, issue):
    assert NewsCleaner.content_issue(body) == issue
    assert NewsCleaner.prepare_content(body) == ''


def test_real_article_financial_table_and_security_reporting_are_preserved():
    body = '<p>The company reported revenue and profit. CAPTCHA access denied errors were discussed in the report.</p><table><tr><th>Revenue</th>'
    body += '<td>123,456,789.00</td>' * 40 + '</tr></table>'
    assert NewsCleaner.content_issue(body) is None
    prepared = NewsCleaner.prepare_content(body)
    assert '<table>' in prepared
    assert '123,456,789.00' in prepared


def test_newsletter_intro_with_actual_story_is_not_boilerplate():
    body = "This is today’s edition of The Download, our weekday newsletter that provides a daily dose of what’s going on in the world of technology. Scientists kept a human liver alive for seven weeks."
    assert NewsCleaner.content_issue(body) is None


def test_sanitizer_does_not_reintroduce_hidden_or_executable_html():
    prepared = NewsCleaner.prepare_content('<p onclick="alert(1)">This is a real article about artificial intelligence.</p><script>alert(1)</script><span hidden>secret hidden text</span><img src="javascript:alert(1)">')
    assert 'onclick' not in prepared
    assert '<script' not in prepared
    assert 'javascript:' not in prepared
    assert 'secret hidden text' not in prepared
    assert 'real article' in prepared


def test_content_is_limited_by_utf8_bytes():
    prepared = NewsCleaner.prepare_content('<p>' + '中文财经新闻' * 20000 + '</p>')
    assert len(prepared.encode('utf-8')) <= MAX_CONTENT_BYTES
    assert NewsCleaner.content_issue(prepared) is None


def test_short_summary_is_kept_without_promoting_it_to_body():
    summary = '公司今日发布新品。'
    assert NewsCleaner.prepare_summary(summary) == summary
    row = {'title': '普通公司动态', 'category_id': 9, 'summary': summary, 'content': '$$/$/$'}
    assert audit_news_quality.proposed_changes(row, {'other': 9}) == {'content': None}


def test_replacement_is_validated_and_monthly_category_preserved():
    row = {'title': 'AI模型发布', 'category_id': 1, 'summary': '', 'content': '$$/$/$'}
    assert audit_news_quality.proposed_changes(row, {'monthly-highlights': 1}, '<p>$$/$/$</p>') == {'content': None}
    valid = '<p>This is the restored original article from its publisher.</p>'
    assert audit_news_quality.proposed_changes(row, {'monthly-highlights': 1}, valid) == {'content': valid}


def test_collection_rejects_symbol_body_and_boilerplate_summary():
    item = NormalizedNewsItem(title='Example article', original_url='https://example.com/news', content='<p>$$/$/$</p>', summary='The Investing Club holds its "Morning Meeting" every weekday at 10:20 a.m. ET.')
    cleaned = CollectionPipeline._clean_item(item)
    assert not cleaned.content
    assert not cleaned.summary


@pytest.mark.parametrize(('html', 'expected'), [
    ('<article><p>$$/$/$</p></article><main><p>Navigation text must not become the article body.</p></main>', ''),
    ('<article><p>The publisher reports a complete article on current financial results.</p></article>', 'complete article'),
    ('<html><head><title>Access Denied</title></head><body><p>Please enable JavaScript to continue.</p></body></html>', ''),
])
def test_fetcher_uses_quality_policy_without_navigation_fallback(monkeypatch, html, expected):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=html, headers={'content-type': 'text/html'}, request=request))
    client_class = httpx.Client
    monkeypatch.setattr('app.collectors.content_fetcher.httpx.Client', lambda **kwargs: client_class(transport=transport, **kwargs))
    body = fetch_article_content('https://example.com/news')
    if expected:
        assert expected in body
    else:
        assert body == ''


@pytest.mark.asyncio
async def test_audit_is_read_only_by_default_and_apply_has_durable_preimages(db_session, tmp_path, monkeypatch):
    source = Source(name='Quality', source_type='rss', base_url='https://example.com', enabled=True)
    category = Category(name='Other', slug='other')
    db_session.add_all([source, category])
    await db_session.flush()
    rows = [News(source_id=source.id, category_id=category.id, title=f'Quality story {i}', content='<p>$$/$/$</p>', summary='This is a genuine source summary, not a full article.', status=status) for i, status in enumerate(['published', 'archived', 'draft'])]
    db_session.add_all(rows)
    await db_session.commit()
    monkeypatch.setattr(audit_news_quality, 'async_session_factory', TestSessionLocal)
    args = Namespace(report=str(tmp_path / 'dry.jsonl'), backup=None, apply=False, refetch=False, batch_size=2, request_interval=0)
    stats = await audit_news_quality.audit(args)
    assert stats['scanned'] == stats['expected_rows'] == 3
    assert stats['proposed'] == 3
    async with TestSessionLocal() as session:
        assert all(body == '<p>$$/$/$</p>' for body in (await session.execute(select(News.content))).scalars())
    args.report = str(tmp_path / 'apply.jsonl')
    args.backup = str(tmp_path / 'preimages.jsonl')
    args.apply = True
    stats = await audit_news_quality.audit(args)
    assert stats['applied'] == 3
    assert stats['result_summary_only'] == 3
    before = [json.loads(line) for line in (tmp_path / 'preimages.jsonl').read_text().splitlines()]
    assert len([row for row in before if row['type'] == 'before_update']) == 3
    async with TestSessionLocal() as session:
        stored = (await session.execute(select(News))).scalars().all()
        assert len(stored) == 3
        assert all(row.content is None and row.summary for row in stored)
    args.report = str(tmp_path / 'post.jsonl')
    args.apply = False
    stats = await audit_news_quality.audit(args)
    assert stats.get('proposed', 0) == 0
