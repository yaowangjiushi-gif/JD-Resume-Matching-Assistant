# JD Resume Matching Assistant

一个本地运行的中文简历匹配助手。上传 PDF/DOCX 简历，粘贴岗位 JD，工具会提取岗位要求、计算匹配分、分析缺口，并生成一版针对该岗位的中文完整简历草稿，可导出 Markdown 和 DOCX。

## 快速开始

1. 创建并安装本地虚拟环境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

2. 复制 `.env.example` 为 `.env`，填写 OpenAI-compatible API 配置：

```powershell
Copy-Item .env.example .env
```

3. 启动本地网页：

```powershell
.\start_app.ps1
```

打开浏览器访问：`http://localhost:8501`

## 配置项

- `MIMO_API_KEY`：API key
- `MIMO_BASE_URL`：OpenAI-compatible 接口地址，例如 `https://.../v1`
- `MIMO_MODEL`：模型名称
- `MIMO_QUICK_TIMEOUT_SECONDS`：快速匹配每一步 API 等待时间，默认 60 秒
- `MIMO_TIMEOUT_SECONDS`：生成完整简历草稿的 API 等待时间，默认 180 秒

## 隐私说明

应用不保存简历、JD 或历史记录。导出的 Markdown/DOCX 只在你点击下载时生成。
