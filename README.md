# Unified Link Parsing Service (Extra-Link)

一个统一的视频链接解析服务，支持从文本中自动提取并解析 **抖音 (Douyin)**、**快手 (Kuaishou)**、**小红书 (Xiaohongshu)** 和 **哔哩哔哩 (Bilibili)** 的视频直链及元数据。

## 功能特性

- **多平台支持**：自动识别并解析四大主流短视频平台。
- **统一接口**：通过单一 API 入口处理不同平台的链接。
- **元数据提取**：返回视频标题、话题标签、视频 ID、无水印直链等信息。
- **文本识别**：支持直接输入包含链接的混合文本，自动提取 URL。

## 快速开始

### 1. 安装依赖

确保已安装 Python 3.9+，然后运行：

```bash
pip install -r requirements.txt
# 或者手动安装核心依赖
pip install fastapi uvicorn requests aiohttp pydantic
```

### 2. 启动服务

```bash
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```

服务默认运行在 `http://127.0.0.1:8000`。
API 文档地址：`http://127.0.0.1:8000/docs`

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

---

## 目录结构
