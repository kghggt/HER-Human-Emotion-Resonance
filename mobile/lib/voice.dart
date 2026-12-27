import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/services.dart';

enum Voice {
  system('系统朗读'),
  local('原版 · 小雪'),
  custom('其他语音接口'),
  claire('温柔 · Claire'),
  anna('沉稳 · Anna'),
  diana('欢快 · Diana'),
  alex('沉稳 · Alex'),
  charles('磁性 · Charles');

  const Voice(this.label);
  final String label;
  bool get silicon => this != system && this != local && this != custom;
}

class SpeechService {
  final String url, model, speaker;
  const SpeechService(this.url, this.model, this.speaker);

  Uri get endpoint {
    final uri = Uri.tryParse(url.trim());
    if (uri == null ||
        !uri.isScheme('https') ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.hasFragment ||
        uri.hasQuery ||
        url.contains('\\') ||
        RegExp(r'\s').hasMatch(url.trim())) {
      throw const FormatException('请使用 HTTPS 地址，不要附带账号、密钥或查询参数');
    }
    if (model.trim().isEmpty || speaker.trim().isEmpty) {
      throw const FormatException('请填写语音模型和音色 ID');
    }
    final path = uri.path.replaceFirst(RegExp(r'/+$'), '');
    return uri.replace(
      path: path.endsWith('/audio/speech') ? path : '$path/audio/speech',
    );
  }

  Map<String, String> body(String input) => {
    'model': model.trim(),
    'voice': speaker.trim(),
    'input': input,
    'response_format': 'mp3',
  };
  Map<String, String> toJson() => {
    'url': url,
    'model': model,
    'speaker': speaker,
  };
}

class LocalVoice {
  const LocalVoice();
  static const channel = MethodChannel('app.her.companion/offline');

  Future<T?> _invoke<T>(String name, [Object? input]) async {
    try {
      return await channel.invokeMethod<T>(name, input);
    } on PlatformException catch (e) {
      throw VoiceError(e.message ?? '本机语音不可用');
    } on MissingPluginException {
      throw const VoiceError('当前设备不支持本机语音');
    }
  }

  Future<bool> installed() async => await _invoke<bool>('status') == true;
  Future<bool> install() async => await _invoke<bool>('install') == true;
  Future<void> remove() => _invoke<void>('remove');
  Future<void> download() => _invoke<void>('download');
  void cancel() => unawaited(_invoke<void>('cancel').catchError((_) {}));
  void release() => unawaited(_invoke<void>('release').catchError((_) {}));
  void warm({bool fast = true}) =>
      unawaited(_invoke<void>('warm', {'fast': fast}).catchError((_) {}));
  Future<Uint8List> render(String input, {bool fast = true}) async =>
      (await _invoke<Uint8List>('render', {'fast': fast, 'text': input}))!;
  Future<String> benchmark({bool fast = true}) async {
    final report = (await _invoke<Map>('benchmark', {'fast': fast}))!;
    final rtf = report['time'] / report['audio'] as double;
    String seconds(String key) => (report[key] / 1000).toStringAsFixed(2);
    final active = report['fast'] == true;
    final mode =
        active
            ? '加速'
            : fast
            ? '兼容（已自动回退）'
            : '兼容';
    return [
      'HER A5 · $mode · ${report['device']} · 可见内存 ${report['ram'].toStringAsFixed(1)} GiB',
      '加载 ${seconds('load')} 秒 · 首句合成 ${seconds('first')} 秒',
      '合成 ${seconds('audio')} 秒语音用时 ${seconds('time')} 秒',
      '实时率 RTF ${rtf.toStringAsFixed(3)} · 应用 PSS 采样最高 ${report['pss']} MiB',
      '文本处理 ${seconds('context')} 秒 · 语音编码 ${seconds('semantic')} 秒 · 波形生成 ${seconds('vocoder')} 秒',
      if (rtf < 0.8)
        '本轮合成快于播放，建议试听并连续通话测试。'
      else if (rtf < 1)
        '接近播放速度，长句或手机发热时可能停顿。'
      else
        '本轮合成跟不上播放速度。可关闭省电模式后复测或选系统朗读。',
    ].join('\n');
  }
}

class VoiceError implements Exception {
  final String message;
  const VoiceError(this.message);
}

abstract interface class Synthesizer {
  Future<Uint8List> render(String text, Voice voice, String key);
  void cancel();
}

/// Keys are specific to this host. Never follow redirects or echo response bodies.
class CosyVoice implements Synthesizer {
  CosyVoice() : service = null;
  CosyVoice.compatible(this.service);
  final SpeechService? service;
  static final endpoint = Uri.https('api.siliconflow.cn', '/v1/audio/speech');
  static const model = 'FunAudioLLM/CosyVoice2-0.5B';
  static const _limit = 2 * 1024 * 1024;
  final _client = HttpClient()..connectionTimeout = const Duration(seconds: 5);

  static Map<String, String> body(String text, Voice voice) => {
    'model': model,
    'voice': '$model:${voice.name}',
    'input': text,
    'response_format': 'mp3',
  };

  @override
  void cancel() => _client.close(force: true);

  @override
  Future<Uint8List> render(String text, Voice voice, String key) async {
    try {
      if (key.isEmpty ||
          (service == null ? !voice.silicon : voice != Voice.custom)) {
        throw const VoiceError('请检查语音接口和密钥');
      }
      return await _post(text, voice, key).timeout(const Duration(seconds: 12));
    } on TimeoutException {
      throw const VoiceError('云端合成超时');
    } on IOException {
      throw const VoiceError('无法连接语音服务');
    } finally {
      cancel();
    }
  }

  Future<Uint8List> _post(String text, Voice voice, String key) async {
    final req = await _client.postUrl(service?.endpoint ?? endpoint);
    req.followRedirects = false;
    req.headers
      ..contentType = ContentType.json
      ..set('Authorization', 'Bearer $key');
    req.add(utf8.encode(jsonEncode(service?.body(text) ?? body(text, voice))));
    final res = await req.close();
    if (res.statusCode != 200) {
      throw VoiceError(switch (res.statusCode) {
        401 || 403 => '请核对语音密钥和权限',
        402 => '语音服务余额不足',
        429 => '语音服务请求过于频繁',
        _ => '语音服务返回 HTTP ${res.statusCode}',
      });
    }
    return readMp3(res);
  }

  static Future<Uint8List> readMp3(Stream<List<int>> stream) async {
    final bytes = BytesBuilder(copy: false);
    await for (final chunk in stream) {
      if (bytes.length + chunk.length > _limit) {
        throw const VoiceError('语音文件过大');
      }
      bytes.add(chunk);
    }
    final data = bytes.takeBytes();
    if (data.length < 4 ||
        !(data[0] == 0x49 && data[1] == 0x44 && data[2] == 0x33 ||
            data[0] == 0xff && (data[1] & 0xe0) == 0xe0)) {
      throw const VoiceError('语音格式无效');
    }
    return data;
  }
}
