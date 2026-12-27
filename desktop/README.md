# HER 2.0 · Windows 桌面版

[项目首页](../README.md) · [下载 Windows v2.0](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v2.0) · [v2.0 更新记录](../docs/changelogs/v2.0.md)

这里保留 PyQt5 桌面客户端和原始 GPT-SoVITS 集成。当前开发以 [Android](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android) 为主。

## 使用已有安装包

| 下载内容 | 用途 |
| --- | --- |
| [AI._v2.0_lite.zip](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/download/v2.0/AI._v2.0_lite.zip) | 仅文字聊天。解压后运行 `AI_Companion.exe`。 |
| [完整分卷](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases/tag/v2.0) | 含 Windows 语音运行时和权重。需要同一版本的四个分卷。 |

在发布页下载 `AI._v2.0_full.zip.aa` 到 `.ad` 四个文件，放在同一目录。打开该目录的 PowerShell，按 GitHub 附件名合并，确认生成了完整的 ZIP 再解压。

```powershell
cmd /c "copy /b AI._v2.0_full.zip.aa+AI._v2.0_full.zip.ab+AI._v2.0_full.zip.ac+AI._v2.0_full.zip.ad AI._v2.0_full.zip"
```

第一次启动会打开设置窗口。填入自己的 API 地址、模型 ID 和密钥。模型请求可能收费。

## 从源码运行

在 Windows 上使用 Python 3.10 或更高版本。在仓库根目录下打开 PowerShell。

```powershell
Set-Location desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe assistant.py
```

也可以在配置好依赖的环境下使用 `start.bat` 或 `start.ps1`。本地设置保存在应用目录的 `.env`，请勿提交。已有旧版开发环境时，将自己的本地配置和参考音频放在 `desktop/` 下，保留与启动程序相同的相对位置。

## 本地语音

`tts_service.py` 从同级的 `GPT-SoVITS/` 查找 `runtime/python.exe` 和 `api2.py`。源码不包含完整运行时、模型权重或参考录音。需要原版语音时使用上面的 Windows 完整分卷。移动端音色包是单独转换的 ONNX 模型，不能替代此处的 Windows 运行时。

[GPT-SoVITS 说明](GPT-SoVITS/README.md) · [第三方许可](GPT-SoVITS/LICENSE) · [HER 许可](../LICENSE)
