# 小雪的声音

[手机使用指南](../mobile/README.md) · [手机测速](performance.md) · [模型转换](../mobile/tool/voice_export/README.md)

## 选哪一种声音

| 方式 | 依赖 | 数据去向 |
| --- | --- | --- |
| 原版小雪 | [v1 音色包](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-v1.zip) | 普通话合成在本机完成，不需要语音密钥。 |
| 系统朗读 | 手机的中文语音服务 | 取决于选用的系统引擎，可能联网。 |
| 硅基流动 | 独立的语音密钥 | 待朗读的回复分句发送给服务商，可能收费。 |
| 其他语音接口 | 兼容 OpenAI 的 HTTPS 语音接口 | 文本和独立密钥发给填写的服务，需直接返回 MP3。 |

语音识别仍由手机系统提供，聊天使用单独的模型服务。合成失败后有可能回退到系统朗读。若要单独验证本机合成，可在完成导入后开启飞行模式试听。

## 已经安装过音色包

Alpha 4 和 Alpha 5 共用 v1 音色包。新用户在声音设置中选择 ZIP 文件导入，老用户直接覆盖安装 APK。下载地址沿用首次发布的 Alpha 4 附件，避免中断已发布客户端的下载。

- [试听样本](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/HER-Voice-sample.wav) 来自 ARM64 Linux 模拟环境。
- [音色包校验值](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v3.0.0-alpha.4/SHA256SUMS.txt) 与 APK 的校验文件按各自的发布版本保存。
- 每次变更权重都应使用新的音色包版本，保留旧包及其链接。

## 维护入口

[VoicePack.java](../mobile/android/app/src/main/java/app/her/companion/VoicePack.java) 校验 ZIP 内的文件并管理安装目录。[OfflineVoice.java](../mobile/android/app/src/main/java/app/her/companion/OfflineVoice.java) 管理串行推理、测速和回收。[HerVoice.java](../mobile/android/app/src/main/java/app/her/companion/HerVoice.java) 负责普通话前端、模型调用和 WAV 输出。
