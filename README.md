<div align="center">

# HER · Human Emotion Resonance

**Windows 桌面版**

和小雪聊聊今天的事。用自己的模型服务进行文字对话，也可以让她用本地合成的声音读出回复。

[**Windows 源码**](desktop/)　·　[**Android 源码**](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android)　·　[**所有安装包**](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases)

</div>

## 下载与使用

| 平台 | 下载 | 使用说明 |
| --- | --- | --- |
| Windows 2.0 | [文字轻量版](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v2.0/AI._v2.0_lite.zip) · [含语音的完整分卷](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v2.0) | [合并分卷、启动和配置](desktop/README.md) |
| Android 3.0 Alpha 5 | [ARM64 APK](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.5/HER-3.0.0-alpha.5-arm64.apk) · [小雪音色包](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-v1.zip) | [手机安装、音色导入和对话](https://github.com/kghggt/HER-Human-Emotion-Resonance/blob/android/mobile/README.md) |

只想在电脑上打字聊天，可以下载轻量版，解压后运行 `AI_Companion.exe`。如果需要原版小雪的语音，请下载 Windows 完整版的全部四个分卷。两端的设置和对话不会自动同步。

## 开发 Windows 版

默认分支 `win` 维护 Windows 客户端，当前源码为 **HER v2.6.0**（[更新记录](docs/changelogs/v2.6.md)）；Releases 中的 Windows 安装包目前对应 v2.0。使用 Python 3.10 或更高版本，在 Windows PowerShell 中运行以下命令。

```powershell
git clone https://github.com/kghggt/HER-Human-Emotion-Resonance.git HER-Windows
Set-Location HER-Windows\desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe assistant.py
```

首次启动时，在设置窗口填写模型接口、模型 ID 和 API Key。聊天服务可能收费。源码包含 GPT-SoVITS 的集成代码，语音所需的运行时、模型权重和参考录音随 Windows 完整版提供。

开发手机端请切换到 [`android` 分支](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android)，查看 [Flutter 开发指南](https://github.com/kghggt/HER-Human-Emotion-Resonance/blob/android/docs/development.md)。

[桌面代码结构](docs/architecture.md) · [开发与验证](docs/development.md) · [版本记录](CHANGELOG.md) · [开发路线](ROADMAP.md)

HER 源码采用 [MIT 许可证](LICENSE)。第三方组件和模型适用各自的许可，参见 [GPT-SoVITS](desktop/GPT-SoVITS/LICENSE)。
