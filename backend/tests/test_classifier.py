import pytest

from app.collectors.classifier import NewsClassifier


@pytest.mark.parametrize(('title', 'summary', 'category'), [
    ('澳大利亚科学家创纪录体外存活人肝七周', 'This is today’s edition of The Download, our weekday newsletter that provides a daily dose of what’s going on in the world of technology. Researchers kept a human liver alive for seven weeks.', 'other'),
    ('YC孵化项目Onlook发布开源设计师开发工具', 'Design directly in code with the agent you already use.', 'open-source'),
    ('财联社11月19日讯，Anthropic向加拿大提交IPO招股说明书', '', 'funding-ma'),
    ('芯片新品陆续放量，三季度营收及毛利率均环比提升', '', 'compute-infra'),
    ('公司毛利率、净利率和盈利率均创新高', '', 'other'),
    ('公司毛利率上升，但央行利率保持稳定', '', 'policy-regulation'),
    ('基准利率与贷款利率下调', '', 'policy-regulation'),
    ('康迪科技前三季度营收8210万美元，同比增长38.5%', '', 'funding-ma'),
    ('工信部批复北京等八省市开展6G创新发展试点', '', 'policy-regulation'),
    ('工信部印发国家中小企业公共服务示范基地建设指引', '', 'policy-regulation'),
    ('美国联邦通信委员会批准监狱使用手机信号干扰器', '', 'policy-regulation'),
    ('工信部与农业农村部公布55个农业机器人典型应用场景', '加强政策支持和宣传推广。', 'embodied-ai'),
    ('英伟达扩大供应链合作以支持AI基础设施建设', '', 'compute-infra'),
    ('英伟达推出RTX Spark紧凑型台式机，支持本地AI模型运行', 'New desktops bring local AI agents to Windows PCs.', 'compute-infra'),
    ('全球首个医疗健康AI独立评测平台正式上线', '', 'ai-agent'),
    ('Osmo公司AI嗅觉模型达人类水平，已用于香精研发', '', 'ai-agent'),
    ('谷歌Gemini上线Mac端电脑操作功能', 'Google brings an AI agent to the Mac to organize files and complete tasks.', 'ai-agent'),
    ('华为系统升级支持重力感应的3D空间壁纸', '本次更新支持空间壁纸。相关阅读：《鸿蒙系统搭载智能体小艺》', 'other'),
    ('英伟达前CEO辞职后将出席听证', 'Nvidia held its quarterly earnings call yesterday.', 'other'),
    ('Palo Alto Networks财报超预期，加码开源大模型安全', '', 'funding-ma'),
    ('公司宣布开源模型，并披露季度财报', '', 'open-source'),
    ('新模型发布，支持长上下文窗口', '', 'llm-products'),
    ('Leverage and intelligence improve capital efficiency', '', 'other'),
    ('AMD股价大跌，机构质疑其业务风险', '', 'other'),
    ('AI   agent automates company workflows', '', 'ai-agent'),
    ('企业利用RAG构建AI搜索系统', '', 'ai-agent'),
    ('一个普通科学发现', 'biology research uses a rag to clean lab equipment', 'other'),
])
def test_news_topics_follow_explicit_evidence(title, summary, category):
    assert NewsClassifier.classify(title, summary) == category


@pytest.mark.parametrize(('text', 'keyword', 'expected'), [
    ('leverage', 'RAG', False),
    ('artificial intelligence', 'Intel', False),
    ('capital', 'API', False),
    ('rag', 'RAG', False),
    ('RAG systems', 'RAG', True),
    ('英伟达GPU芯片', 'GPU', True),
    ('AI   agent systems', 'AI agent', True),
    ('毛利率', '利率', False),
    ('净利率', '利率', False),
    ('贷款利率', '利率', True),
])
def test_keyword_boundaries(text, keyword, expected):
    assert NewsClassifier._matches(text, keyword) is expected
