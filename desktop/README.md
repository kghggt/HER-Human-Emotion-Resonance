# ✨ HER — Human Emotion Resonance (v2.6)

[项目首页](../README.md) · [Android 版](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android) · [所有发布](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases)

[![License](https://img.shields.io/github/license/kghggt/HER-Human-Emotion-Resonance?color=blue)](../LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-0078d7.svg)](README.md)

**HER (Human Emotion Resonance)** 是一款基于 PyQt5 与本地嵌入式 **GPT-SoVITS 语音引擎** 构建的 **AI 情感伴侣聊天桌面应用**。后台搭载 **DeepSeek-V3** 大语言模型，带给你兼具视觉、文字与声音的沉浸式伴侣陪伴体验。

## 当前版本 v2.6

聊天窗旁边会多一个可拖动的半身形象。她会眨眼、看向鼠标、轻轻晃头，说话时张嘴。详见 [**HER v2.6.0**](../docs/changelogs/v2.6.md)。

> 当前 `win` 分支源码为 **v2.6.0**。Releases 中 Windows 安装包目前对应 v2.0；从源码运行即可体验 v2.6 的全部功能。

## 下载与使用（v2.0 安装包）

| 版本 | 包含内容 | 适用场景 | 文件大小 |
|---|---|---|---|
| **轻量版** (`AI._v2.0_lite.zip`) | 纯文字聊天，即开即用 | 适合仅需文本聊天的轻度体验 | ~100 MB |
| **完整版** (`AI._v2.0_full.*.zip`) | 包含 GPT-SoVITS 独立本地语音运行环境与模型权重 | **完整体验**，支持极致的本地真人声线合成 | ~4.8 GB |

完整版因体积较大采用分卷压缩，解压前请在分卷所在目录下打开 **PowerShell** 运行以下命令进行合并：

```powershell
cmd /c "copy /b AI._v2.0_full.zip.aa + AI._v2.0_full.zip.ab + AI._v2.0_full.zip.ac + AI._v2.0_full.zip.ad AI._v2.0_full.zip"
```

## 版本更新日志 (Changelogs)

* 🚀 [**HER v2.6.0**](../docs/changelogs/v2.6.md) — 桌面半身形象：眨眼、视线、张嘴（2026-09-27）
* 🚀 [**HER v2.5.0**](../docs/changelogs/v2.5.md) — 跨轮数保留的少量记忆（2026-09-27）
* 🚀 [**HER v2.4.0**](../docs/changelogs/v2.4.md) — 聊天界面重做（2026-09-27）
* 🚀 [**HER v2.3.0**](../docs/changelogs/v2.3.md) — 中文对话，语音说对应的日语（2026-09-27）
* 🚀 [**HER v2.2.0**](../docs/changelogs/v2.2.md) — 本地 TTS 从 GPT-SoVITS v1 换成 v2（2026-09-27）
* 🚀 [**HER v2.1.0**](../docs/changelogs/v2.1.md) — 流式回复、按句语音、对话存档、配置与线程修正（2026-09-27）
* 🚀 [**HER v2.0.0**](../docs/changelogs/v2.0.md) — 模块化重构、极光发光暗黑 UI、智能 TTS 括号动作过滤、高 DPI 支持（2026-05-25）
* 📝 [**HER v1.0.0**](../docs/changelogs/v1.0.md) — 首发版文字聊天伴侣、GPT-SoVITS 本地语音合成基础框架（2026-05-18）

## ⚡ 快速开始 (开发模式)

### 1. 安装依赖

确保本地 Python 环境为 3.10+，在 `desktop/` 目录下执行：

```bash
pip install -r requirements.txt
```

### 2. 启动应用

* **Windows 脚本快捷启动**：双击运行 `start.bat` 或 `start.ps1`
* **命令行启动**：

```bash
python assistant.py
```

### 3. 配置

首次启动将自动弹出**配置面板**。你只需要填写由 SiliconFlow 等平台提供的 **DeepSeek-V3 API Key** 即可开启对话。

### 4. 本地语音

`tts_service.py` 从同级的 `GPT-SoVITS/` 查找 `runtime/python.exe` 和 `api_v2.py`，并读取 v2ProPlus 的 SoVITS / GPT 权重与参考音频。源码不包含运行时、模型权重或参考录音；需要原版语音时请使用 Windows 完整版安装包，或参考 [GPT-SoVITS 说明](GPT-SoVITS/README.md) 自行准备。找不到语音环境时会自动退回纯文字模式。

## 🛠️ 技术栈

* **LLM**: DeepSeek-V3 (via SiliconFlow / OpenAI 兼容 API)
* **TTS**: GPT-SoVITS v2ProPlus (本地子进程 `api_v2.py`，默认端口 `9880`)
* **GUI Framework**: PyQt5 (Fusion Style + Custom Stylesheet)
* **Packaging**: PyInstaller

## 📜 许可证

本项目基于 [MIT License](../LICENSE) 许可开源。第三方组件和模型适用各自的许可，参见 [GPT-SoVITS](GPT-SoVITS/LICENSE)。
