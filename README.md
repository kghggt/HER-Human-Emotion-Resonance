<div align="center">

# HER · Android

**和小雪说说今天的事。**

[Android 源码](mobile/)　·　[Windows 源码](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/win/desktop)　·　[所有安装包](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases)

一个面向个人使用的 AI 陪伴应用，支持中文语音对话、自定义人格和可管理的长期记忆。

[**下载 Android APK**](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.5/HER-3.0.0-alpha.5-arm64.apk) · [**下载小雪音色包**](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-v1.zip) · [试听](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-sample.wav) · [使用指南](mobile/README.md)

Android 8.0+　·　ARM64　·　[3.0 Alpha 5](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v3.0.0-alpha.5)　·　[MIT](LICENSE)

<img src="docs/images/home.png" width="23%" alt="首页，橘色动态光球和通话入口"> <img src="docs/images/speaking.png" width="23%" alt="小雪正在说话，轻触光球即可接话"> <img src="docs/images/thread.png" width="23%" alt="与小雪的文字聊天"> <img src="docs/images/memory.png" width="23%" alt="查看、确认或删除记忆">

<sub>移动端界面预览，使用示例对话。</sub>

</div>

## 在手机上开始

**已经安装 Alpha 4？** 直接覆盖安装新 APK，原有聊天、设置和小雪音色包会保留。请勿先卸载应用。

1. **安装**　下载上方 APK（约 35.4 MiB），用手机文件管理器打开。这是使用开发签名的个人测试版。
2. **选择声音**　可以直接用系统朗读。想听原版小雪，下载音色包（约 384 MiB），保留 ZIP，在首页点声波图标 → 原版 · 小雪 → 导入 ZIP → 试听 → 保存声音。
3. **开始对话**　在「模型设置」填入支持 Chat Completions 的 HTTPS 地址、模型 ID 和 API Key。点光球开始通话，小雪说话时轻触光球就能接话。
4. **管理记忆**　在文字聊天里点书签，添加备注，或打开「先确认」，逐条决定哪些称呼、喜好和近况值得记住。

原版小雪的普通话合成、试听和测速都在手机上完成。聊天模型和可选的云端音色可能收费。系统识别和系统朗读可能联网。详见[语音服务](docs/voice.md)与[记忆和数据范围](docs/memory.md)。

## 找到需要的版本

| 平台 | 版本 | 入口 |
| --- | --- | --- |
| Android | 3.0 Alpha 5 · 当前开发版本 | [下载与校验](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v3.0.0-alpha.5) · [手机使用指南](mobile/README.md) · [源码](mobile/) |
| Windows | 2.0 · 桌面版 | [轻量版和完整分卷](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v2.0) · [Windows 源码与使用指南](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/win/desktop) |

[全部发布](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases) · [更新记录](CHANGELOG.md) · [开发路线](ROADMAP.md)

## 参与开发

移动端使用 Flutter 和 Android 原生语音组件，直接访问用户选择的模型服务。开发和使用 Android 客户端无需启动 Windows 版。仅在重新导出音色包时需要桌面端的 [GPT-SoVITS 模型定义](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/win/desktop/GPT-SoVITS/GPT_SoVITS)。

[开发与发布](docs/development.md) · [代码结构](docs/architecture.md) · [语音性能](docs/performance.md) · [音色转换](mobile/tool/voice_export/README.md)

本仓库的 HER 源码采用 [MIT 许可证](LICENSE)。第三方组件及模型保留各自的许可和权利声明，见 [GPT-SoVITS](https://github.com/kghggt/HER-Human-Emotion-Resonance/blob/v3.0.0-alpha.5/GPT-SoVITS/LICENSE) 和音色包内的 `NOTICE.txt`。
