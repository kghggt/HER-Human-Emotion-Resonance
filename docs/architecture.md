# Windows 客户端代码结构

[首页](../README.md) · [开发与验证](development.md) · [Android 代码结构](https://github.com/kghggt/HER-Human-Emotion-Resonance/blob/android/docs/architecture.md)

[assistant.py](../desktop/assistant.py) 启动 PyQt5 应用，读取本地配置。第一次启动时会先打开设置窗口。聊天窗口显示后，后台线程尝试启动语音服务，并在聊天窗旁显示桌面半身形象。

| 要修改的内容 | 入口 |
| --- | --- |
| 会话窗口与后台任务 | [chat_window.py](../desktop/chat_window.py) |
| 消息气泡、语音播放按钮与等待动画 | [widgets.py](../desktop/widgets.py) |
| 模型请求和上下文 | [ai_client.py](../desktop/ai_client.py) |
| 跨轮保留的长期记忆 | [memory.py](../desktop/memory.py) |
| 桌面半身形象（眨眼、视线、口型） | [pet_window.py](../desktop/pet_window.py) · [live2d](../desktop/live2d/) |
| 设置界面、配置读取和保存 | [settings_dialog.py](../desktop/settings_dialog.py) · [config.py](../desktop/config.py) · [.env.example](../desktop/.env.example) |
| 管理语音进程、过滤朗读文字与生成音频 | [tts_service.py](../desktop/tts_service.py) |
| 本地语音接口与模型定义 | [api_v2.py](../desktop/GPT-SoVITS/api_v2.py) · [GPT_SoVITS](../desktop/GPT-SoVITS/GPT_SoVITS/) |

语音服务从 `desktop/GPT-SoVITS/` 读取 `runtime/` 和 v2ProPlus 模型权重，接口为 `api_v2.py`（默认端口 `9880`）。`live2d/companion/` 存放桌面形象的分层 PNG，`live2d/split_companion.py` 是用来切分立绘的离线脚本。更改模型结构前，检查 [Android 音色导出工具](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android/mobile/tool/voice_export) 依赖的定义。手机使用独立的 ONNX 音色包，运行时无需连接这台电脑。
