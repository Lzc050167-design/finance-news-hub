from app.collectors.base import BaseCollector, NormalizedNewsItem, RawNewsItem
from app.collectors.classifier import NewsClassifier
from app.collectors.cleaner import NewsCleaner
from app.collectors.deduplicator import NewsDeduplicator
from app.collectors.mock import MockCollector
from app.collectors.pipeline import CollectionPipeline
from app.collectors.rss import RSSCollector

__all__ = [
    "BaseCollector",
    "NormalizedNewsItem",
    "RawNewsItem",
    "RSSCollector",
    "MockCollector",
    "NewsCleaner",
    "NewsDeduplicator",
    "NewsClassifier",
    "CollectionPipeline",
]
