import argparse
import asyncio
import json
import os
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select, update

from app.collectors.classifier import NewsClassifier
from app.collectors.cleaner import NewsCleaner
from app.collectors.content_fetcher import fetch_article_content
from app.core.database import async_session_factory, engine
from app.models.category import Category
from app.models.news import News


FIELDS = ("id", "title", "category_id", "summary", "content", "original_url", "updated_at", "status")


def write_record(handle, record: dict, durable: bool = False) -> None:
    handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    handle.flush()
    if durable:
        os.fsync(handle.fileno())


def proposed_changes(row: dict, categories: dict[str, int], replacement: str | None = None) -> dict:
    changes = {}
    summary = NewsCleaner.prepare_summary(row["summary"])
    if row["summary"] and summary != row["summary"]:
        changes["summary"] = summary or None
    if row["category_id"] != categories.get("monthly-highlights", -1):
        slug = NewsClassifier.classify(row["title"], summary)
        if slug not in categories:
            raise ValueError(f"Missing category in database: {slug}")
        if row["category_id"] != categories[slug]:
            changes["category_id"] = categories[slug]
    if NewsCleaner.content_issue(row["content"]):
        new_content = NewsCleaner.prepare_content(replacement) or None
        if (row["content"] or None) != new_content:
            changes["content"] = new_content
    return changes


async def audit(args) -> dict:
    stats = Counter()
    with ExitStack() as stack:
        report = stack.enter_context(Path(args.report).open("x", encoding="utf-8"))
        backup = stack.enter_context(Path(args.backup).open("x", encoding="utf-8")) if args.apply else None
        async with async_session_factory() as session:
            categories = dict((await session.execute(select(Category.slug, Category.id))).all())
            watermark = (await session.execute(select(func.max(News.id)))).scalar() or 0
            total = (await session.execute(select(func.count()).select_from(News).where(News.id <= watermark))).scalar() or 0
        metadata = {
            "type": "metadata", "started_at": datetime.now(timezone.utc).isoformat(),
            "scope": "all statuses", "max_id": watermark, "expected_rows": total,
            "apply": args.apply, "refetch": args.refetch,
            "categories": categories,
        }
        write_record(report, metadata)
        if backup:
            write_record(backup, metadata, durable=True)
        last_id = 0
        while last_id < watermark:
            async with async_session_factory() as session:
                rows = (await session.execute(
                    select(*(getattr(News, name) for name in FIELDS))
                    .where(News.id > last_id, News.id <= watermark)
                    .order_by(News.id).limit(args.batch_size)
                )).mappings().all()
            if not rows:
                break
            for mapping in rows:
                row = dict(mapping)
                last_id = row["id"]
                stats["scanned"] += 1
                issue = NewsCleaner.content_issue(row["content"])
                if issue:
                    stats["content_" + issue] += 1
                replacement = None
                if issue and args.refetch and row["original_url"]:
                    replacement = await asyncio.to_thread(fetch_article_content, row["original_url"])
                    replacement = NewsCleaner.prepare_content(replacement)
                    stats["refetch_ok" if replacement else "refetch_unavailable"] += 1
                    await asyncio.sleep(args.request_interval)
                changes = proposed_changes(row, categories, replacement)
                status = "unchanged"
                if changes:
                    stats["proposed"] += 1
                    status = "proposed"
                    if backup:
                        # Persist the exact pre-image before attempting any database write.
                        write_record(backup, {"type": "before_update", "before": row, "proposed": changes}, durable=True)
                        async with async_session_factory() as session:
                            current = (await session.execute(
                                select(*(getattr(News, name) for name in FIELDS))
                                .where(News.id == row["id"]).with_for_update()
                            )).mappings().one_or_none()
                            if current is None or dict(current) != row:
                                await session.rollback()
                                status = "concurrent_change_skipped"
                                stats["concurrent_change_skipped"] += 1
                            else:
                                await session.execute(update(News).where(News.id == row["id"]).values(**changes))
                                await session.commit()
                                status = "applied"
                                stats["applied"] += 1
                        write_record(backup, {"type": "update_result", "id": row["id"], "status": status}, durable=True)
                effective_content = changes.get("content", row["content"])
                effective_summary = NewsCleaner.prepare_summary(changes.get("summary", row["summary"]))
                content_state = "available" if NewsCleaner.prepare_content(effective_content) else "summary_only" if effective_summary else "unavailable"
                stats["result_" + content_state] += 1
                write_record(report, {
                    "type": "article", "id": row["id"], "title": row["title"],
                    "status": row["status"], "content_issue": issue,
                    "old_category_id": row["category_id"], "changes": changes,
                    "result": status,
                    "content_state": content_state,
                    "body_unavailable": content_state == "unavailable",
                })
        stats["expected_rows"] = total
        write_record(report, {"type": "summary", **stats})
        return dict(stats)


def parse_args():
    parser = argparse.ArgumentParser(description="Audit all stored news; writes only with --apply and a durable backup.")
    parser.add_argument("--report", required=True, help="New JSONL report path; existing files are never overwritten")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup", help="Required with --apply; new JSONL pre-image backup path")
    parser.add_argument("--refetch", action="store_true", help="Attempt real original-page retrieval for unavailable bodies")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--request-interval", type=float, default=1.0)
    args = parser.parse_args()
    if args.apply and not args.backup:
        parser.error("--apply requires --backup")
    if not 1 <= args.batch_size <= 500:
        parser.error("--batch-size must be between 1 and 500")
    if args.request_interval < 0.5:
        parser.error("--request-interval must be at least 0.5 seconds")
    if args.backup and Path(args.backup).resolve() == Path(args.report).resolve():
        parser.error("Report and backup must be different files")
    return args


async def main():
    try:
        result = await audit(parse_args())
        print(json.dumps(result, ensure_ascii=False))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
