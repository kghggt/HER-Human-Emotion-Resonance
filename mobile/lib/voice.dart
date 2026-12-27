import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

enum Voice {
  system('系统朗读'),
  claire('温柔 · Claire'),
  anna('沉稳 · Anna'),
  diana('欢快 · Diana'),
  alex('沉稳 · Alex'),
  charles('磁性 · Charles');

  const Voice(this.label);
  final String label;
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
      if (key.isEmpty || voice == Voice.system) {
        throw const VoiceError('请先填写硅基流动 API Key');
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
    final req = await _client.postUrl(endpoint);
    req.followRedirects = false;
    req.headers
      ..contentType = ContentType.json
      ..set('Authorization', 'Bearer $key');
    req.add(utf8.encode(jsonEncode(body(text, voice))));
    final res = await req.close();
    if (res.statusCode != 200) {
      throw VoiceError(switch (res.statusCode) {
        401 || 403 => '请核对硅基流动密钥和权限',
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
