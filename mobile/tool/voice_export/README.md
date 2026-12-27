# 复现 HER Voice v1

一般用户直接安装发布页提供的音色包。以下步骤供维护者检查或更新模型。脚本针对仓库 v2.0 中该组权重、固定参考语音与普通话前端，其他模型的维度、符号表和采样率可能不同。

## 生成音色包

在仓库外的独立 Linux 工作目录放置已获授权的原文件。不要把原始数据、权重或生成的中间文件提交到 Git。只加载来源可信的权重。

- `GPT_weights/Her-e15.ckpt` 和 `SoVITS_weights/Her_e8_s880.pth`
- `flag.wav`，32 kHz，固定参考文本“不过，既然现在意识到了，还不算晚。”
- `chinese-hubert-base` 和 `chinese-roberta-wwm-ext-large`，各含 config.json 和 pytorch_model.bin。后者还需 tokenizer.json。
- 系统文件 `/usr/share/common-licenses/Apache-2.0`，用于生成 NOTICE。

本次导出环境为 Python 3.9、torch 和 torchaudio 2.1.0、transformers 4.40.2、numpy 1.26.4、onnx 1.16.2、onnxruntime 1.19.2、einops 0.7.0 和 pypinyin 0.51.0。还需要安装 GPT-SoVITS 模型模块的依赖。

将 `REPO` 设为 Android 源码根目录的绝对路径，`WIN_REPO` 设为 [`win` 分支](https://github.com/kghggt/HER-Human-Emotion-Resonance/tree/win)在本机的源码根目录。没有 Windows 源码时，可在独立工作目录运行以下命令获取。

```bash
git clone --branch win --depth 1 https://github.com/kghggt/HER-Human-Emotion-Resonance.git HER-Windows
export WIN_REPO="$PWD/HER-Windows"
```

在放有权重和参考录音的独立工作目录中运行以下命令。

```bash
set -eu
export GSV="$WIN_REPO/desktop/GPT-SoVITS/GPT_SoVITS"
test -f "$GSV/module/models_onnx.py"
export PYTHONPATH="$GSV:$GSV/..:${PYTHONPATH:-}"
tool="$REPO/mobile/tool/voice_export"
mkdir -p model
python3 "$tool/lexicon.py"
python3 "$tool/encoder.py"
python3 "$tool/semantic.py"
python3 "$tool/vocoder.py"
python3 "$tool/pack_voice.py"
```

结果在 `pack/HER-Voice-v1.zip`。时间戳、依赖和导出实现会影响字节级复现。重新发布模型时需使用新的包版本，审核生成的 8 个文件，更新 VoicePack.java 里的大小和摘要、安装目录以及 OfflineVoice.java 的下载地址，再重新构建 APK。不要放宽现有校验来加载未知模型。

## 在桌面检查实际推理代码

准备 JDK 17 和适合本机的 Maven 依赖 `com.microsoft.onnxruntime:onnxruntime:1.23.2`，把 ORT_JAR 指向该 JAR。设置 VOICE_ZIP 为已发布的音色包绝对路径。从 mobile 目录运行。

```bash
set -eu
out=$(mktemp -d)
src=android/app/src/main/java/app/her/companion
javac --release 11 -encoding utf8 -cp "$ORT_JAR" -d "$out" \
  "$src/HerVoice.java" "$src/VoicePack.java" tool/VoiceCheck.java
java -Xmx192m -cp "$out:$ORT_JAR" app.her.companion.VoiceCheck \
  "$VOICE_ZIP" '你好，我是小雪。' '今天过得怎么样？' \
  '如果你愿意，可以慢慢跟我说。' '听到你的声音，我很开心。'
```

检查程序会在临时目录验证拒绝无效文件、真实 ZIP 导入、推理、WAV 输出和取消，最后移除临时音色包。采样包含随机性，单句时长会有波动。

## 更新 Alpha 5 加速图

在 mobile 目录运行以下命令。脚本只处理固定摘要的 v1 语义模型。用 ONNX 1.16.2 生成后，需要检查文件摘要是否与 VoicePack.java 的 FAST_HASH 一致。

```bash
export FAST_GRAPH="$PWD/android/app/src/main/assets/her-v1-fast.onnx"
python3 tool/voice_export/fast_graph.py "$MODEL_DIR/semantic.onnx" "$FAST_GRAPH"
java -Xmx192m -Dher.graph="$FAST_GRAPH" -cp "$out:$ORT_JAR" app.her.companion.VoiceCheck \
  "$VOICE_ZIP" '你好，我是小雪。' '今天过得怎么样？' \
  '如果你愿意，可以慢慢跟我说。' '听到你的声音，我很开心。'
```

MODEL_DIR 指向 v1 音色包解压目录。加速图依赖同目录的原始 semantic.onnx。桌面检查程序会像应用一样把加速图放入解压后的私有临时目录。省略 -Dher.graph 即可用兼容模式执行相同测试。
