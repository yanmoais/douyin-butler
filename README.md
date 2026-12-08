# Douyin Butler（抖音收藏整理与 AI 知识工作台）

本地优先的抖音「收藏 / 喜欢」整理、沉浸播放与 AI 干货拆解工具。把你刷到的技术教程、工具分享和灵感视频沉淀为本地 SQLite 知识库与 Markdown 笔记，支持自由接入任意**云端或本地 OpenAI 兼容大模型**。

## 界面预览

### 深色主题主工作台（6 列干货视频墙与分类导航）

![深色主题主工作台](./docs/screenshots/home-dark.png)

### 浮窗沉浸播放与 AI 拆解 / 多轮追问抽屉

![浮窗沉浸播放与 AI 拆解抽屉](./docs/screenshots/theater-ai.png)

### 云端 + 本地多模型中心与可选极速前置分流

![多模型中心与极速前置分流](./docs/screenshots/settings-routing.png)

### 浅色主题视图

![浅色主题主工作台](./docs/screenshots/home-light.png)

## 核心特性

- **干货筛选与 6 列沉浸视图**：按来源（收藏 / 喜欢 / 稍后再看）与自定义技术分类浏览，自动将娱乐/生活内容与干货内容分离，支持深浅色双主题切换。
- **可控的浏览器同步与单锁防卡死**：
  - 仅在点击「扫码登录」时弹出可见本机浏览器，仅在点击「同步收藏」或「刷新资料」时启动无头同步，平时浏览和悬停预览**绝不**私自拉起后台浏览器。
  - 每次浏览器任务运行在独立进程组中，自带超时守护，可在右上角通知中心随时一键**中止任务**并清理残留进程。
- **右上角统一通知中心**：登录引导、同步进度、AI 批量分析进度与报错全部收敛至顶栏铃铛抽屉，支持已读/清空与刷新后历史回看。
- **云端 + 本地多模型中心（双路由）**：
  - 内置本地（Ollama、LM Studio、vLLM / llama.cpp / LocalAI）与云端（OpenAI、Google Gemini、DeepSeek、OpenRouter、SiliconFlow、任意自定义 OpenAI 兼容接口）预设。
  - 支持直接向目标服务拉取真实 `/models` 列表、一键测活连接。
  - **独立双路由**：批量自动分类摘要与单视频多轮深聊可以分别指定不同模型（例如本地轻量模型跑批量整理 + 云端强模型做深度追问）。
- **每条视频独立持久对话与 Markdown 归档**：点击卡片弹出近全屏浮窗播放器，右侧抽屉提供 AI 拆解、4 步吸收进度（未看 / 已读 / 试做中 / 已吸收）、多轮追问记录与本地笔记导出。

## 目录结构

```text
douyin-butler/
├── server.py                  # 启动入口
├── run.sh                     # 便携启动脚本
├── .env.example               # 环境变量配置模板
├── pyproject.toml             # 项目元数据与依赖
├── requirements.txt           # pip 依赖清单
├── backend/
│   ├── app.py                 # FastAPI 路由与 SSE 流式接口
│   ├── config.py              # .env 与跨平台路径配置
│   ├── notifications.py       # 任务与通知总线
│   ├── browser/
│   │   ├── manager.py         # 单锁进程组调度与强制中止
│   │   ├── worker.py          # 独立 Playwright 浏览器子进程
│   │   ├── douyin_sync.py     # 收藏/喜欢同步与单条链接导入
│   │   └── video_resolver.py  # 视频播放地址解析与按需缓存
│   ├── llm/
│   │   ├── settings.py        # 多服务商注册表与双路由配置（0600 落盘）
│   │   ├── providers.py       # OpenAI 兼容拉取/对话/流式客户端
│   │   ├── decision.py        # 可选 Gemini Decision 1 极速前置分流
│   │   └── analyzer.py        # 分类、摘要、结构化拆解与对话组装
│   └── storage/
│       ├── db.py              # SQLite 数据层（WAL 模式）
│       └── notes.py           # Markdown 笔记导出
├── docs/
│   └── screenshots/           # README 脱敏展示截图
└── static/
    ├── index.html             # 单页工作台入口
    ├── styles.css             # 深浅双主题样式令牌
    └── app.js                 # 前端交互、通知抽屉与模型设置中心
```

## 快速开始

### 1. 环境准备（Python 3.11+）

```bash
git clone https://github.com/yanmoais/douyin-butler.git
cd douyin-butler

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 准备浏览器运行时

程序默认 `DOUYIN_BUTLER_BROWSER_CHANNEL=auto`，会自动按 **本机 Chrome → Edge → Playwright Chromium** 顺序查找浏览器。如果你本机未安装 Chrome / Edge，或希望使用独立 Chromium，可执行：

```bash
.venv/bin/playwright install chromium
```

### 3. 启动服务

```bash
./run.sh
```

启动后在浏览器访问：http://127.0.0.1:8787

- 首次打开可先体验内置演示数据，或直接点击右上角「登录抖音」扫码同步自己的收藏与喜欢。
- 所有本地运行数据默认保存在仓库内的 `./data/` 目录（已在 `.gitignore` 中排除）。

## 配置云端与本地 AI 模型

点击页面右上角的 **AI 模型设置（齿轮图标）**，即可完成可视化配置，所有密钥仅保存在本机 `settings.json`（权限 `0600`），不会写入代码仓库：

1. **添加服务商**：从下拉列表选择预设（如 Ollama、LM Studio、OpenAI、Gemini、DeepSeek、OpenRouter、SiliconFlow 或自定义兼容网关），填入 `Base URL` 与 `API Key`（本地服务可留空）。
2. **拉取可用模型**：点击服务商卡片上的「拉取模型列表」，实时请求 `/v1/models` 获取可用模型；点击「测活」验证连通性。
3. **分别指定双路由**：
   - **批量分析模型**：用于同步后自动归类、生成标题/摘要/亮点与实用建议。
   - **视频对话模型**：用于播放页右侧的多轮深度追问。
   - **极速前置分流（可选 · Gemini Decision 1）**：完全可选，**没有 Google AI Studio API Key 也不会影响任何功能**。若开启并填入 Key（或自动复用你在服务商中已配好的 Google Gemini 密钥 / `GEMINI_API_KEY` 环境变量），同步时将先用 0 输出 token 的决策模型秒判分类与价值，自动过滤娱乐和水帖，只把高价值干货送给深度大模型拆解，大幅提速并省算力。
4. **自定义助手背景（可选）**：切到「助手与背景」标签，可修改助手称呼，并填写你自己的技术栈/关注方向，让 AI 给出的建议更贴合你的实际场景。

## 自定义存储路径（含外接盘 / NAS）

如需把数据库、视频缓存或浏览器会话存到自定义目录，复制模板并编辑 `.env`：

```bash
cp .env.example .env
```

常见可配置项：

| 环境变量 | 说明 | 默认值 |
| --- | --- | --- |
| `DOUYIN_BUTLER_PORT` | 本地 Web 服务端口 | `8787` |
| `DOUYIN_BUTLER_DATA_DIR` | SQLite、笔记与默认缓存根目录 | `./data` |
| `DOUYIN_BUTLER_MEDIA_DIR` | 封面与视频缓存目录（可指外接硬盘/NAS） | `<DATA_DIR>/media` |
| `DOUYIN_BUTLER_MEDIA_MOUNT_ROOT` | 外接卷挂载点检测路径，未挂载时自动回退本地 | 空 |
| `DOUYIN_BUTLER_PROFILE_DIR` | 独立浏览器登录态目录 | `<DATA_DIR>/chrome-profile` |
| `DOUYIN_BUTLER_BROWSER_CHANNEL` | `auto` / `chrome` / `msedge` / `chromium` | `auto` |

## 隐私与使用说明

- **本地优先**：你的抖音登录态、收藏数据库、笔记与模型 API Key 全部保存在本地磁盘，不会上传至任何第三方中转服务器（除你主动配置的 AI 模型 API）。
- **请勿提交私密文件**：`.gitignore` 已屏蔽 `.env`、`data/`、`settings.json`、`chrome-profile/`、`*.db` 与 `outputs/`，发布前请确认未手动 `git add -f` 这些文件。
- **合规提醒**：本项目仅供个人整理与学习自己账号下的公开/收藏内容，请遵守相关平台服务条款，控制合理的同步频率，切勿用于批量抓取或商业用途。

## License

[MIT](./LICENSE)
