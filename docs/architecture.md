# 代码结构

[首页](../README.md) · [开发与发布](development.md) · [语音](voice.md) · [记忆](memory.md)

## Android

移动端由 Flutter 界面、Dart 对话逻辑和 Android 原生服务组成。对话请求由手机直接发给用户配置的服务商。开发机只负责构建、测试和音色转换。

```mermaid
flowchart LR
    User["文字输入或系统语音识别"] --> Session["对话控制器"]
    Vault["本机设置、历史与记忆"] <--> Session
    Session -->|按当前配置组装上下文| API["聊天模型"]
    API -->|流式文字| Session
    Session --> UI["光球、字幕和聊天记录"]
    Session --> Queue["分句队列"]
    Queue --> Native["原版小雪 · 本地 ONNX"]
    Queue --> System["系统朗读"]
    Queue --> Remote["可选的云端合成"]
```

### 从哪里开始读

| 要修改的内容 | 入口 |
| --- | --- |
| 首页和光球 | [main.dart](../mobile/lib/main.dart)、[orb.dart](../mobile/lib/orb.dart)、[光球着色器](../mobile/shaders/orb.frag) |
| 聊天界面、声音和人格设置 | [thread.dart](../mobile/lib/thread.dart)、[panels.dart](../mobile/lib/panels.dart) |
| 对话状态、提示词、打断和历史 | [companion.dart](../mobile/lib/companion.dart) |
| 模型接口和流式响应 | [completions.dart](../mobile/lib/completions.dart) |
| 本地记忆提取与 AI 建议 | [memory.dart](../mobile/lib/memory.dart) |
| 语音分句、试听、合成服务选择 | [speech.dart](../mobile/lib/speech.dart)、[voice.dart](../mobile/lib/voice.dart) |
| Android 识别、播放、音色包与存储 | [原生实现](../mobile/android/app/src/main/java/app/her/companion/) |
| 回归测试 | [mobile/test](../mobile/test/) |

用户打断或结束通话时，控制器会取消当前请求、清空预合成队列并忽略迟到的回调。只有完成的对话才进入历史。修改语音或记忆前，先查看对应测试里的取消、故障回退和数据隔离场景。

## Windows

[桌面版](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/win/desktop) 使用 PyQt5 和本地 GPT-SoVITS 进程，独立于 Android 构建。移动端的[音色导出工具](../mobile/tool/voice_export/README.md)会读取桌面版的模型定义。运行已安装的 Android 应用无需 Windows 进程。
