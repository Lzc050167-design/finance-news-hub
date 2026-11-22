# FNH 阅读工作台升级与自检记录

日期：2026-09-14。状态：已于北京时间 2026-09-14 23:53:47 部署上线，2026-09-15 完成线上复查；未提交 Git。

## 上线结果（2026-09-15 补充）

- 网站：http://116.63.90.126 。阅读工作台、组合筛选和 AI 引用交互已上线。
- 保留线上既有修复：部署前发现 api/client.ts、types/index.ts、AdminNewsView.vue、NewsDetailView.vue、ProfileView.vue 与本地不同。构建时使用这 5 个文件的线上版本，没有用本地旧版本覆盖它们。
- 本地项目中上述 5 个文件尚未同步线上版本；下次全量部署前必须对齐，否则会带回旧问题。线上原文件副本保存在本次工作目录 production-before/frontend/src，实际打包源码位于 frontend/src。
- 线上采集 pipeline.py 也不同于本地，本次未上传或替换。线上 SHA256 为 e8b1991d8616ab3e126a34b49ebd5fc067e2e4578845ef1b3ada71ddccd64889；文末哈希是原本地核验值。
- 纳入线上差异后重新通过类型检查、生产构建、25 项前端单元测试、37 项离线浏览器检查。
- 部署后真实网站 20 项检查通过：真实新闻、速览、浏览器稍后读、组合筛选、刷新恢复、新闻详情、未登录 AI 入口、360–1440px 布局、白色粒子帧变化、减少动态效果、无页面运行时异常。2026-09-15 再次执行仍为 20/20。
- 实际 backend 容器运行 4 项 AI 引用模拟测试通过。未创建生产账号、未读取私人会话、未触发付费 LLM；不代表真实模型端到端验收。下方旧评论测试失败仍保留，不能宣称完整测试集全绿。
- 只替换清单内 16 个文件，短暂重启 backend、切换 frontend 并重载 Nginx。scheduler、MySQL、Redis、RSSHub 容器未重启；无数据库迁移、无磁盘清理；定时任务、额度规则、粒子组件保持不变。

### 备份和回滚

- 服务器发布目录：/opt/finance-news-hub/releases/reading-workspace-20260914 。包含文件备份、变更清单、构建产物、deployment.json 和回滚脚本。
- 旧前端镜像：finance-news-hub-frontend:before-reading-workspace-20260914，基于切换前运行容器制作快照，保留既有运行层配置。
- 人工回滚命令（仅需要回退时在服务器执行）：`python3 /opt/finance-news-hub/releases/reading-workspace-20260914/deploy-release.py --rollback`。会恢复本次文件和旧前端，短暂重启相关服务；没有为了测试回滚而再次切换线上。
- 已核验回滚镜像及备份文件；修正 Docker 弃用提示混入镜像 ID 的部署元数据问题，不涉及应用代码。
- 本地部署证据：工作目录中的 deployment.json、production-check-result.json、production-home-desktop.png、production-home-mobile.png。

以下为原本地实现与测试记录；其中“未连接生产”等描述仅指上线之前的本地测试阶段。

## 实现范围

- Feedly 式阅读组织：来源导航、全部资讯、北京时间今日简报、稍后读、紧凑/舒展列表、右侧摘要速览。
- 组合筛选：分类、来源、关键词、时间范围、发布时间排序。使用已有新闻 API，所有条件取交集；切换筛选重置页码，条件保存到 URL，刷新及前进后退可恢复。
- 稍后读是当前浏览器的公开新闻摘要快照，不是账号云收藏。最多 100 条；浏览器存储失败会明确提示，不宣称保存成功；损坏记录不自动覆盖；同步同浏览器其他标签页的修改。
- AI 引用：正文编号可点击并定位来源卡片，显示来源/时间/原文链接；未知编号不伪造可点击来源，不安全 URL 不渲染为链接，回答文本不按 HTML 执行。
- 引用后端修复：用完整工具结果建立本轮证据索引，编号传给模型，再按实际引用提取；不再解析截断到 200 字符的工具摘要。跨工具去重，支持已配置的网络搜索结果。
- AI 对话隔离：按会话保存消息、草稿及发送状态；迟到的消息不进入其他对话；防重复发送；新建/删除与旧列表请求之间增加版本校验。发送结果不确定时要求刷新记录核对，不自动重试付费调用。
- 从新闻速览跳到 AI 时只创建可编辑提问草稿，用户点击发送后才请求模型。
- 保留原有 FNH 黑底、铜色强调和白色粒子。动画组件未改，仍保留原有粒子上限、帧率控制、屏外暂停和减少动态效果适配。

## 本轮修改文件

前端既有文件：HomeView.vue、AgentChatView.vue、api/agent.ts。

前端新增：CitedAnswer.vue；useAgentDesk、useReadingList 及对应测试；reading、citations 工具及对应测试；reading-workspace.css；package-lock.json。

后端生产文件只改：app/agent/service.py、app/agent/tools/executors.py。

后端测试：新增 test_agent_citations.py、test_reading_workspace.py；conftest.py 改用独立临时 SQLite 文件，并隔离测试间的内存限流计数及 Redis。限流规则仍启用，有独立用例确认同一测试内第 4 次注册返回 429。

未修改：数据库模型/迁移、采集流水线、采集额度、04:00 定时任务、评论审核策略、私信与认证业务、原有 WhiteParticleField.vue。

注意：工作区开始时已有多处未提交的修改，Git diff 中的 NewsCard、DefaultLayout、pipeline、collection、scheduler 等差异不属于本轮新增修改。

## 自检结果

| 检查 | 结果 | 范围 |
| --- | --- | --- |
| Vue/TypeScript 类型检查 | 通过 | 完整前端源码 |
| Vite 生产构建 | 通过 | 完整前端，1726 个模块 |
| 前端单元测试 | 25/25 通过 | 筛选、时区、存储异常、引用安全、会话竞态 |
| Edge/Playwright 浏览器检查 | 37/37 通过 | 桌面/手机、筛选、分页、刷新/后退、速览、收藏、引用、会话切换、既有详情及登录入口 |
| 后端完整测试集 | 47 通过，1 失败；另有 7 个 subtests 通过 | SQLite/ASGI 实际接口、AI 模拟、原有北京时间额度与 04:00 定时规则 |
| npm audit --omit=dev | 0 个已知漏洞 | 当前锁文件的生产依赖，不等于全面安全审计 |
| git diff --check | 通过 | 无空白错误；存在 Git 的 LF/CRLF 提示 |

浏览器检查在 360、390、768、1024、1440px 宽度确认首页与 AI 页面无横向溢出；检查粒子有实际绘制和帧变化、覆盖视口宽度、减少动态效果时隐藏。

全部浏览器 API 使用测试数据，WebSocket 使用协议模拟；未连接生产服务器、未修改生产数据、未调用付费 LLM。后端接口测试使用独立 SQLite 和模拟 LLM，不是华为云 MySQL/Redis/真实模型端到端验收。

### 唯一未通过项：旧评论测试与既有实现冲突

`test_api_comments.py::test_create_and_list_comments` 期待创建后状态为 `pending` 且不公开；现有 CommentRepository.create 明确写入 `approved`。

这两个文件本轮均未修改，Git 对它们无差异。未通过不是本轮新增前端导致的；没有为了让测试变绿而修改评论策略或降低断言。后续需要明确选择「先审后发」还是「直接发布」，再统一实现与测试。

### 构建提示与剩余边界

- 入口 JS 仍约 1.12 MB（gzip 约 371 KB），Vite 有大于 500 KB 的提示。现有 Element Plus 全量注册未改，后续可单独做按需加载；本轮未引入新的运行时依赖。
- AI 客户端单次等待上限改为 180 秒；服务器/反向代理也可能先超时。超时不等于服务器取消执行，界面会要求核对记录。
- 引用编号绑定的是工具返回的来源，不是对 AI 分析正确性的认证；历史已丢失的引用不会被凭空补造。
- “最近 7/30 天”是滚动时间窗口；“今天”以北京时间零点为起点。数据库请求仍使用 UTC 时间值，精确零点使用最小 1 毫秒区间避免 start=end 被 API 拒绝。

## 本地复核与构建环境

标准开发环境：前端 `npm ci`、`npm test`、`npm run build`；后端安装项目测试依赖后运行 `python -m pytest tests -q`。完整后端测试当前仍会因上面的旧评论断言返回非零状态，不能宣称全绿。

本次沙箱不允许构建器枚举用户目录祖先，因此在工作目录的源码镜像中运行同样的 Vue 插件/别名设置，直接传入 Vite 配置。已逐文件比较镜像和项目 src 的 SHA256，全部一致。未通过改动项目构建配置规避检查。

测试环境和备份位于：`C:/Users/vivi/Documents/Codex/2026-09-11/he/work/fnh-workspace-20260914/`。

- verify-frontend.mjs：类型检查另行执行；此脚本执行 Vite 构建，带 --test 执行单元测试。
- browser-check.mjs：37 项离线浏览器检查；需先运行 preview.mjs，并以 `node --preserve-symlinks` 运行浏览器脚本。
- frontend/dist：本次构建产物；frontend-src、backend-agent、conftest-before.py：修改前备份。
- 项目 frontend/node_modules 是指向本次隔离依赖目录的本地 Junction，未提交 Git。部署应在干净环境按锁文件安装；Docker 的 .dockerignore 已排除 node_modules。

## 保持不变的关键文件 SHA256

- WhiteParticleField.vue：1983E1580F1511F52D0D9E96866D1AF30ABEBB2C1BA2C2B193078A5944C6EF11
- scheduler.py：64275BB7F263A12FF1F5913F11AB9D6F51543F19AB7E28AA50C2EBDDF762B090
- pipeline.py：3E5A74CB4D17FCF773CBA3753563E6B96F79695C3AA3C03581E4179610FD4B17
- collection.py：951442ACC39424AC260DB94B37052FE81FB1EB236672432A7E9D409738EC7777
- collection_quota.py：872340A284055D4CB785D4D605192CD51E6F7B4181E667C9C3C596DDA10204B3

以上值在本轮修改前后完全相同。没有操作线上服务器；上线前仍需确认部署文件映射，并对真实数据与模型做小范围验收。

