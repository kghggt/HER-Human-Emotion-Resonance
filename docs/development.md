# 开发与发布

[项目首页](../README.md) · [代码结构](architecture.md) · [更新记录](../CHANGELOG.md)

## 分支与版本

| 分支 | 用途 |
| --- | --- |
| `master` | 默认入口，保存验证过的源码、文档和发布流程。 |
| `dev` | 日常开发和功能集成。复杂改动从这里创建短期的 `feature/*` 分支。 |
| `feature/her-v3-android` | 保留至 Alpha 5 的原始目录，兼容旧源码链接。新开发使用 `dev`。 |
| `android-apk` | 历史安装包的备用下载入口，停止追加新 APK。 |

Android 版本使用 `v3.0.0-alpha.N` 形式的源码标签。历史标签的目录可能与当前版本不同。下载 APK 请使用 [Releases](https://github.com/kghggt/HER-Human-Emotion-Resonance/releases)。

## 获取日常开发环境

```bash
git clone --branch dev --single-branch https://github.com/kghggt/HER-Human-Emotion-Resonance.git HER
cd HER
python3 .github/scripts/check_layout.py
```

只获取开发分支可以跳过独立的历史安装包分支。Windows 旧版使用独立的 [desktop 目录](../desktop/README.md)。

### 已有旧版检出

Android Alpha 1 到 Alpha 5 的提交署名已统一，对应的提交 ID 已改变。若另一台电脑上保留了早期开发分支，先用 `git status` 检查并保存自己的改动。可将原目录留作备份，再在新目录检出 `dev`，按需迁移自己的未合并提交。不要把整段旧 Android 历史重新合入主线。

旧版 Windows 桌面开发者请在更新前妥善保存本地的 `.env`、参考录音和模型权重。这些未跟踪文件不会跟着 Git 的目录重排自动迁移。

## 验证 Android 客户端

使用 Flutter 3.29.3、JDK 17、Android SDK 35 和 Gradle 8.10.2。先通过 `flutter doctor` 检查开发环境。从仓库根目录运行以下命令。

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
flutter build apk --release --target-platform android-arm64
```

产物位于 `mobile/build/app/outputs/flutter-apk/app-release.apk`。本项目使用个人开发签名。覆盖安装需要沿用原签名并递增 `pubspec.yaml` 中的版本代码。新电脑自行生成的调试密钥无法直接覆盖已发布的 APK。请将密钥、API Key、原始录音和训练权重保存在源码之外。

自动检查覆盖目录、相对链接、桌面端 Python 语法、Flutter 静态分析和测试。发布前另需构建安装包，检查升级兼容性，并在 ARM64 手机上试听和打断对话。语音变更另见[性能验证](performance.md)。

## 发布个人测试版

1. 将验证通过的改动合入 `master`，更新首页、使用说明、版本代码和更新记录。
2. 在待发布提交上创建并推送新的轻量标签。用原有开发签名构建并验证 APK，准备不含私人信息的 Markdown 发布说明。
3. 从仓库根目录运行发布脚本，依次传入已推送的源码标签、已签名 APK 和发布说明文件。脚本会向 GitHub 推送公开的临时分支。

```bash
bash .github/scripts/stage_android.sh "$TAG" "$APK" "$NOTES"
```

4. 工作流检查签名、包名、架构、对齐、摘要和源码标签，再发布预览版。安装包与 SHA-256 文件放在 Releases 中。核对附件后，使用脚本打印的精确命令清理本次临时分支。签名文件始终留在本地。

音色包沿用独立的版本号。仅在权重或格式更新时提供新包，已发布的旧包保留原有下载地址。
