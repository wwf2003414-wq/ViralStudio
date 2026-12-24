# 逐帧 · 爆款拆解台

在一个工作台内查找对标账号、筛选热门作品、查看作者近期视频，选定素材后由视觉 Agent 分析脚本结构、全片节奏、分镜、画面文字、声音和制作思路。支持导出离线 HTML 图文报告和 Markdown，存在可信口播时还可导出 SRT。

## 在 Windows 上恢复

准备 64 位 Python 3.12、GitHub CLI、Chrome 和 FFmpeg。请确认命令行能运行 `ffmpeg`、`ffprobe` 和 `gh`，并用有权访问本仓库的账号登录 GitHub CLI。以下命令在项目根目录执行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe restore_models.py
.\.venv\Scripts\python.exe -X utf8 server.py --open
```

三个 ONNX 文件保存在 [模型附件 models-v1](https://github.com/wwf2003414-wq/ViralStudio/releases/tag/models-v1)。恢复脚本只下载缺失的模型，逐个校验 SHA-256，遇到已有文件校验失败时会停下并保留原文件。语音模型来源见 [speech/README.md](speech/README.md)。

## 第一次使用

1. 打开 [本机工作台](http://127.0.0.1:18761/)。在右上角连接已登录的 Codex CLI 或支持图像与 JSON 的本机模型。使用 Codex 时，请确保命令行能找到 `codex.exe`。
2. 如需 Chrome 多词检索，在 Chrome 扩展管理页启用开发者模式，选择「加载已解压的扩展程序」，指定 `browser-connector` 文件夹。在抖音和小红书原站自行登录，然后点击扩展图标启用连接。请保留连接页。
3. 搜索并选择作品，或直接导入有权处理的视频。云端拆解会发送取样画面、语音候选、时间码与声音测量值，并消耗所选账号额度。

本机服务使用 127.0.0.1 的 18761 和 18762 端口。仓库不包含用户视频、历史报告、下载队列、搜索缓存、登录凭据及本机 Python 环境。换机需重新登录。详见[使用说明](使用说明.md)。
