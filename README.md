# Drama AI Studio — 国内短剧推广 AI 自动剪辑网页后台

基于 **Gemini 多模态拆剧 + Edge-TTS 爽剧配音 + FFmpeg 批量去重渲染** 的国内短剧投流自动剪辑系统（MVP）。

## 核心特性

1. **一次看剧，无限裂变**：上传分集后先压制 480p 低码率代理片调用 1 次 Gemini，提取黄金 3 秒倒叙 Hook、高潮主线片段、断崖卡点、爽剧解说词与高亮词存入 SQLite；后续批量生成 10~30 条变体不再重复消耗 AI 费用。
2. **双模式自动剪辑**：
   - **纯剧情高能卡点版 (`plot_highlight`)**：倒叙 Hook + 高密度主线 + 断崖卡点 + 顶部爆款金黄大标题 + 片尾 2.2 秒 CTA 引导贴片。
   - **爽剧解说混剪版 (`narration_mix`)**：Gemini 生成爽剧口播词 + Edge-TTS 免费中文配音 + 抖音安全区 `.ass` 爆款大字字幕（关键词金黄色高亮）+ 原声压低混音。
3. **国内平台防搬运去重**：支持随机微变速（`1.03x~1.06x` 音画同步不变调）、微缩放（`1.04x~1.08x`）、轻度调色指纹扰动、轮换不同 Hook 标题。
4. **轻量单机即开即用**：FastAPI + SQLite + 单页暗黑运营后台，无需前端打包构建。

---

## 在你自己的电脑上快速部署

### 1. 环境准备
- **Python >= 3.10**
- **FFmpeg & FFprobe**（必须安装，用于裁剪、去重、字幕烧录与合并）
  - Windows 推荐：`winget install Gyan.FFmpeg`
  - Linux (Ubuntu/Debian)：`sudo apt install ffmpeg`
  - macOS：`brew install ffmpeg`

### 2. 克隆与安装
```bash
git clone https://github.com/aimjiho-cyber/drama-ai-studio.git
cd drama-ai-studio

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

编辑 `.env`，填入你的 `GEMINI_API_KEY`（国内环境可配置 `HTTP_PROXY` / `HTTPS_PROXY` 走合规代理）。

### 3. 启动后台
```bash
python run.py
```
浏览器访问 `http://localhost:8000` 即可使用。

> 提示：未填 `GEMINI_API_KEY` 时，在界面勾选 **「使用演示拆剧方案」** 也可以完整体验拆剧编辑与批量剪辑流程。

---

## 目录结构

```text
drama-ai-studio/
├── app/
│   ├── api/routes.py               # REST API（剧目/上传/拆剧/批量渲染/成片下载）
│   ├── services/
│   │   ├── gemini_analyzer.py      # Gemini 多模态自动拆剧（低码率代理片 + 结构化 JSON）
│   │   ├── tts_service.py          # Edge-TTS 中文爽剧解说配音与分句时间戳
│   │   ├── subtitle_builder.py     # 抖音竖屏安全区 ASS 爆款大字字幕生成器
│   │   ├── ffmpeg_renderer.py      # FFmpeg 双模式批量剪辑与去重渲染引擎
│   │   └── job_worker.py           # 后台异步渲染队列（并发控制）
│   ├── config.py                   # 配置管理
│   ├── database.py                 # SQLite 持久化层
│   ├── schemas.py                  # Pydantic 模型与 Gemini 输出 Schema
│   └── main.py                     # FastAPI 应用入口
├── static/                         # 轻量现代单页网页运营后台
├── .env.example
├── requirements.txt
└── run.py
```
