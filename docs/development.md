# Windows 开发与验证

[首页](../README.md) · [运行客户端](../desktop/README.md) · [代码结构](architecture.md) · [Android 开发指南](https://github.com/kghggt/HER-Human-Emotion-Resonance/blob/android/docs/development.md)

## 源码目录

默认分支 `win` 用于 Windows 开发。启动程序、设置和语音服务都在 `desktop/` 下。需要同时维护手机端时，可以在同一父目录下单独检出 [Android 分支](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/android)。

```powershell
git clone --single-branch https://github.com/kghggt/HER-Human-Emotion-Resonance.git HER-Windows
git clone --single-branch --branch android https://github.com/kghggt/HER-Human-Emotion-Resonance.git HER-Android
```

两个平台分别提交和发布。跨端复用某个改动时，请只迁移所需文件，避免将另一端的整棵目录合入本分支。

## 从旧目录迁移

1. 在原目录执行 `git status`，先保存未提交的改动，并单独备份 `.env`、参考录音、模型权重和本地语音运行时。
2. 保留原目录，在新位置检出默认分支。旧版仓库根目录中的客户端现位于 `desktop/`。
3. 将本地设置和语音文件放回它们相对于 `assistant.py` 的原位置。不要把密钥、私人录音或模型权重提交到 Git。

## 提交前检查

在仓库根目录运行 `python .github/scripts/check_layout.py`。GitHub Actions 在 Windows 上运行相同的文件布局、文档链接与 Python 语法检查。

实际运行时，按[安装说明](../desktop/README.md)启动应用。验证首次配置、发送消息、保存设置和重启。使用完整语音环境时，再验证朗读、重播及退出后的进程清理。

安装包和分卷发布到 [Releases](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases)。按版本标签可以查看对应的源码，早期版本的目录布局与当前分支不同。
