"""add performance indexes

Revision ID: 002_performance_indexes
Revises: 001_social_features
Create Date: 2026-08-25
"""
from alembic import op

revision = '002_performance_indexes'
down_revision = '001_social_features'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # news_views: composite index for view tracking + recommendation queries
    op.create_index('idx_news_views_user_news', 'news_views', ['user_id', 'news_id'])
    op.create_index('idx_news_views_news_id', 'news_views', ['news_id'])

    # follows: upgrade to composite indexes (single-column ones already exist from 001)
    # Keep existing ix_follows_follower_id / ix_follows_following_id,
    # add unique constraint to prevent duplicate follows
    op.create_unique_constraint('uq_follow_pair', 'follows', ['follower_id', 'following_id'])

    # messages: composite indexes for conversation listing + unread count
    op.create_index('idx_messages_sender_receiver_read', 'messages', ['sender_id', 'receiver_id', 'is_read'])
    op.create_index('idx_messages_receiver_unread', 'messages', ['receiver_id', 'is_read'])

    # comments: indexes for news listing + status filtering
    op.create_index('idx_comments_news_id', 'comments', ['news_id'])
    op.create_index('idx_comments_user_id', 'comments', ['user_id'])
    op.create_index('idx_comments_news_status', 'comments', ['news_id', 'status'])

    # agent_messages: composite index for session history queries
    op.create_index('idx_agent_messages_session_created', 'agent_messages', ['session_id', 'created_at'])

    # news: status index for published filtering
    op.create_index('idx_news_status', 'news', ['status'])


def downgrade() -> None:
    op.drop_index('idx_news_status', table_name='news')
    op.drop_index('idx_agent_messages_session_created', table_name='agent_messages')
    op.drop_index('idx_comments_news_status', table_name='comments')
    op.drop_index('idx_comments_user_id', table_name='comments')
    op.drop_index('idx_comments_news_id', table_name='comments')
    op.drop_index('idx_messages_receiver_unread', table_name='messages')
    op.drop_index('idx_messages_sender_receiver_read', table_name='messages')
    op.drop_constraint('uq_follow_pair', 'follows', type_='unique')
    op.drop_index('idx_news_views_news_id', table_name='news_views')
    op.drop_index('idx_news_views_user_news', table_name='news_views')
