---
title: README
status: idea
week: extra-link
kind: talk
created: '2026-04-27'
updated: '2026-04-27'
---

# Unified Link Parsing Service (Extra-Link)

一个统一的视频链接解析服务，支持从文本中自动提取并解析 **抖音 (Douyin)**、**快手 (Kuaishou)**、**小红书 (Xiaohongshu)** 和 **哔哩哔哩 (Bilibili)** 的视频直链及元数据。

## 功能特性

- **多平台支持**：自动识别并解析四大主流短视频平台。
- **统一接口**：通过单一 API 入口处理不同平台的链接。
- **元数据提取**：返回视频标题、话题标签、视频 ID、无水印直链等信息。
- **文本识别**：支持直接输入包含链接的混合文本，自动提取 URL。

## 环境要求

- **Python**: 3.9 或更高版本
- **操作系统**: Linux / macOS / Windows

## 快速开始

### 方式一：使用 venv（Python 内置，推荐）

```bash
# 1. 克隆项目
git clone <repository-url>
cd Extra-Link

# 2. 创建虚拟环境
python -m venv .venv

# 3. 激活虚拟环境
# Linux/macOS
source .venv/bin/activate

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# Windows (CMD)
.\.venv\Scripts\activate.bat

# 4. 安装依赖
pip install -r requirements.txt

# 5. 启动服务
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 方式二：使用 virtualenv

```bash
# 1. 安装 virtualenv（如果未安装）
pip install virtualenv

# 2. 克隆项目
git clone <repository-url>
cd Extra-Link

# 3. 创建虚拟环境
virtualenv .venv

# 4. 激活虚拟环境
# Linux/macOS
source .venv/bin/activate

# Windows
.\.venv\Scripts\activate

# 5. 安装依赖
pip install -r requirements.txt

# 6. 启动服务
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 方式三：使用 pipenv

```bash
# 1. 安装 pipenv
pip install pipenv

# 2. 克隆项目
git clone <repository-url>
cd Extra-Link

# 3. 安装依赖（自动创建虚拟环境）
pipenv install

# 4. 激活虚拟环境
pipenv shell

# 5. 启动服务
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 方式四：使用 Poetry

```bash
# 1. 安装 poetry
# macOS/Linux
curl -sSL https://install.python-poetry.org | python3 -

# Windows (PowerShell)
(Invoke-WebRequest -Uri https://install.python-poetry.org -UseBasicParsing).Content | py -

# 2. 克隆项目
git clone <repository-url>
cd Extra-Link

# 3. 初始化并安装依赖
poetry init --no-interaction --name extra-link --python "^3.9"
poetry add fastapi "uvicorn[standard]" requests aiohttp pydantic

# 4. 激活虚拟环境
poetry shell

# 5. 启动服务
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 方式五：使用 conda

```bash
# 1. 克隆项目
git clone <repository-url>
cd Extra-Link

# 2. 创建 conda 环境
conda create -n extra-link python=3.9

# 3. 激活环境
conda activate extra-link

# 4. 安装依赖
pip install -r requirements.txt

# 5. 启动服务
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

### 配置环境变量（可选）

创建 `.env` 文件用于配置可选功能：

```bash
# 钉钉通知配置（可选）
DINGTALK_WEBHOOK=https://oapi.dingtalk.com/robot/send?access_token=xxx
DINGTALK_KEYWORD=关键词
DINGTALK_PROJECT=extra-link

# 队列模式配置（可选，用于后台任务处理）
QUEUE_URL=http://your-queue-service
QUEUE_NAME=video-parse
WORKER_NUM=4
EXTRA_CALLBACK_URL=http://your-callback-url

# 内置队列 Redis 后端（可选；不配置则使用服务内存队列）
REDIS_URL=redis://localhost:6379/0
INTERNAL_QUEUE_NAME=extra-link
QUEUE_RESULT_TTL=86400

# B站高清晰度视频（可选）
SESSDATA=your_bilibili_sessdata
```

### 启动服务

**API 服务模式**（推荐用于开发测试）：

```bash
# 开发模式（带热重载）
uvicorn server:app --host 0.0.0.0 --port 8000 --reload

# 生产模式
uvicorn server:app --host 0.0.0.0 --port 8000 --workers 4
```

**队列工作模式**（用于后台异步处理）：

```bash
python server.py
```

API 服务启动后也会自动启动内置队列 worker。调用方可以通过 `POST /api/queue/parse` 提交异步解析任务，并在请求中提供 `callbackUrl`，任务完成后服务会主动 POST 解析结果到该地址。

不配置 `REDIS_URL` 时，队列由当前服务进程内存实现；配置 `REDIS_URL` 后，队列任务会写入 Redis，适合多进程或独立 worker 部署。

服务默认运行在 `http://127.0.0.1:8000`
API 文档地址：`http://127.0.0.1:8000/docs`

### 方式六：使用 Docker（推荐生产环境）

#### 1. 构建镜像

```bash
docker build -t extra-link:latest .
```

#### 2. 运行容器

```bash
docker run -d \
  --name extra-link \
  -p 8000:8000 \
  --env-file .env \
  extra-link:latest
```

## 依赖说明

### 核心依赖

| 包名 | 用途 |
| :--- | :--- |
| `fastapi` | Web 框架，构建 REST API |
| `uvicorn` | ASGI 服务器 |
| `requests` | 同步 HTTP 请求 |
| `aiohttp` | 异步 HTTP 请求 |
| `pydantic` | 数据验证与模型定义 |

### 可选依赖

| 包名 | 用途 | 安装命令 |
| :--- | :--- | :--- |
| `ffmpeg-python` | 音视频处理（音频提取） | `pip install ffmpeg-python` |
| `tqdm` | 进度条显示 | `pip install tqdm` |
| `dashscope` | 阿里云百炼语音识别 | `pip install dashscope` |
| `mcp` | MCP 服务器支持 | `pip install mcp` |

## 项目结构

```
Extra-Link/
├── server.py           # 主服务入口
├── models.py           # 数据模型定义
├── request.py          # HTTP 请求封装
├── dingtalk.py         # 钉钉通知模块
├── requirements.txt    # 依赖清单
├── .env                # 环境变量配置（需自行创建）
├── pharse/             # 平台解析器
│   ├── __init__.py
│   ├── douyin.py       # 抖音解析器
│   ├── bilibili.py     # B站解析器
│   ├── kuaishou.py     # 快手解析器
│   └── xhs.py          # 小红书解析器
└── tests/              # 测试用例
    └── test_xhs.py
```

## API 接口文档

### 视频解析

**接口地址**: `POST /api/parse`

**描述**: 接受包含视频链接的文本，识别平台并返回视频详情。

#### 请求参数 (Request)

| 字段名 | 类型 | 必选 | 描述 |
| :--- | :--- | :--- | :--- |
| `input` | `string` | 是 | 包含视频链接的文本（例如分享口令或直接 URL） |

**示例**:
```json
{
  "input": "4.66 复制打开抖音，看看【用户名为...的作品】... https://v.douyin.com/iFV.../"
}
```

#### 返回参数 (Response)

| 字段名 | 类型 | 描述 |
| :--- | :--- | :--- |
| `title` | `string` | 视频标题（已去除换行符和部分话题标签） |
| `topic` | `string` | 视频话题/标签 |
| `videoId` | `string` \| `int` | 视频唯一 ID |
| `url` | `string` | 视频直链（无水印，可直接播放/下载） |
| `rawUrl` | `string` | 原始输入或提取到的跳转前链接 |
| `resource` | `string` | 来源平台标识 (`douyin`, `kuaishou`, `xhs`, `bilibili`) |

**成功响应示例**:
```json
{
  "title": "视频标题内容",
  "topic": "#标签1 #标签2",
  "videoId": "73123456789",
  "url": "https://www.douyin.com/aweme/v1/play/...",
  "rawUrl": "https://v.douyin.com/iFV...",
  "resource": "douyin"
}
```

### 异步队列解析

**接口地址**: `POST /api/queue/parse`

**描述**: 提交解析任务到队列。调用方必须提供 `callbackUrl`，服务解析完成后会主动回调该地址。

#### 请求参数 (Request)

| 字段名 | 类型 | 必选 | 描述 |
| :--- | :--- | :--- | :--- |
| `input` | `string` | 是 | 包含视频链接的文本 |
| `callbackUrl` | `string` | 是 | 任务完成后的 HTTP 回调地址 |
| `taskId` | `string` | 否 | 调用方自定义任务 ID；不传则服务自动生成 |
| `metadata` | `object` | 否 | 透传元数据，回调时原样返回 |

`callbackUrl` 也兼容 `feedbackUrl`、`returnUrl`、`callback_url`、`return_url` 字段名。

**示例**:
```json
{
  "input": "https://www.bilibili.com/video/BVxxx",
  "callbackUrl": "https://example.com/video-parse/callback",
  "taskId": "task-001",
  "metadata": {
    "traceId": "trace-001"
  }
}
```

#### 提交响应

```json
{
  "taskId": "task-001",
  "status": "queued",
  "queue": "memory"
}
```

#### 回调数据

```json
{
  "taskId": "task-001",
  "status": "success",
  "rawUrl": "https://www.bilibili.com/video/BVxxx",
  "url": "https://...",
  "title": "视频标题",
  "topic": "视频描述或话题",
  "videoId": "BVxxx",
  "source": "bilibili",
  "error": null,
  "metadata": {
    "traceId": "trace-001"
  }
}
```

## 错误码说明 (Error Codes)

当请求失败时，接口会返回 HTTP 状态码及如下格式的错误信息：

```json
{
  "code": "ERROR_CODE",
  "message": "错误描述信息"
}
```

| 错误代码 (`code`) | HTTP 状态码 | 描述 (`message`) | 原因与解决方案 |
| :--- | :--- | :--- | :--- |
| `VALIDATION_ERROR` | 422 | `未检测到链接` | 输入的文本中未发现合法的 http/https 链接，请检查输入。 |
| `UNSUPPORTED_PLATFORM` | 422 | `不支持的链接来源` | 提取到的域名不在支持列表（抖音、快手、小红书、B站）中。 |
| `DISPATCH_ERROR` | 500 | `解析调度失败` | 服务器内部错误，无法分发请求到对应的解析器。 |
| `HTTP_ERROR` | Varies | *(具体错误信息)* | 解析过程中发生的网络请求错误或其他异常。 |

## 开发指南

### 运行测试

```bash
# 运行所有测试
python -m pytest tests/

# 运行单个测试文件
python -m pytest tests/test_xhs.py -v
```

### 命令行工具

各平台解析器支持命令行直接调用：

```bash
# 抖音解析
python pharse/douyin.py --url "https://v.douyin.com/xxx"

# B站解析
python pharse/bilibili.py --url "https://www.bilibili.com/video/BVxxx"

# 快手解析
python pharse/kuaishou.py --url "https://v.kuaishou.com/xxx"

# 小红书解析
python pharse/xhs.py --url "https://www.xiaohongshu.com/explore/xxx"
```

## 常见问题

### 1. 视频链接无法解析？

- 确认链接来自支持的平台
- 部分视频可能因隐私设置无法解析
- 尝试使用完整的分享文本而非短链接

### 2. B站视频画质低？

- 在 `.env` 中配置 `SESSDATA` 以获取更高画质
- SESSDATA 可从浏览器 Cookie 中获取

### 3. 如何获取无水印视频？

本服务返回的视频直链均为无水印版本，可直接下载使用。

## License

MIT License
