import 'dart:convert';
import 'dart:io';
import 'package:companion/voice.dart';
import 'package:flutter_test/flutter_test.dart';

/// Route only the exact provider URL to a loopback server in tests.
class _Loopback implements HttpClient {
  _Loopback(
    this.port, [
    this.target = 'https://api.siliconflow.cn/v1/audio/speech',
  ]);
  final String target;
  final int port;
  final HttpClient _client = HttpClient();
  @override
  Future<HttpClientRequest> postUrl(Uri url) {
    expect(url.toString(), target);
    return _client.postUrl(Uri.http('127.0.0.1:$port', url.path));
  }

  @override
  set connectionTimeout(Duration? timeout) {
    _client.connectionTimeout = timeout;
  }

  @override
  void close({bool force = false}) => _client.close(force: force);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test(
    'compatible endpoint receives only the specified model, voice, sentence and independent key',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      const config = SpeechService(
        'https://speech.example/api/v2/audio/speech',
        'vendor/voice-1',
        'speaker-B',
      );
      server.listen((request) async {
        expect(request.uri.path, '/api/v2/audio/speech');
        expect(request.headers.value('Authorization'), 'Bearer independent');
        expect(jsonDecode(await utf8.decoder.bind(request).join()), {
          'model': 'vendor/voice-1',
          'voice': 'speaker-B',
          'input': '你好',
          'response_format': 'mp3',
        });
        request.response.add([0x49, 0x44, 0x33, 4]);
        await request.response.close();
      });
      try {
        final client = _Loopback(server.port, config.url);
        final audio = await HttpOverrides.runZoned(
          () => CosyVoice.compatible(
            config,
          ).render('你好', Voice.custom, 'independent'),
          createHttpClient: (_) => client,
        );
        expect(audio, [0x49, 0x44, 0x33, 4]);
      } finally {
        await server.close(force: true);
      }
    },
  );

  test(
    'POST sends only TTS data, supports chunked MP3, refuses redirects and hides response bodies',
    () async {
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final seen = <String>[];
      const sample = [0xff, 0xfb, 0x94, 0x64, 0, 1, 2];
      server.listen((request) async {
        final res = request.response;
        if (request.uri.path != '/v1/audio/speech') {
          seen.add('unexpected redirect');
          res.statusCode = 403;
          await res.close();
          return;
        }
        expect(request.method, 'POST');
        expect(request.headers.value('Authorization'), 'Bearer voice-only');
        final body = jsonDecode(await utf8.decoder.bind(request).join()) as Map;
        final text = body['input'] as String;
        expect(body, CosyVoice.body(text, Voice.claire));
        seen.add(text);
        switch (text) {
          case '第一句。':
            res.headers.contentType = ContentType('audio', 'mpeg');
            res.add(sample.sublist(0, 2));
            await res.flush();
            res.add(sample.sublist(2));
          case '禁止重定向':
            res.statusCode = 307;
            res.headers.set(
              'location',
              'http://127.0.0.1:${server.port}/blocked',
            );
          default:
            res.statusCode = 401;
            res.write('sensitive response');
        }
        await res.close();
      });
      try {
        for (final text in ['第一句。', '禁止重定向', '错误的密钥']) {
          final client = _Loopback(server.port);
          final task = HttpOverrides.runZoned(
            () => CosyVoice().render(text, Voice.claire, 'voice-only'),
            createHttpClient: (_) => client,
          );
          if (text == '第一句。') {
            expect(await task, sample);
          } else {
            await expectLater(
              task,
              throwsA(
                isA<VoiceError>().having(
                  (e) => e.message,
                  'sanitized error',
                  allOf(
                    isNot(contains('sensitive')),
                    contains(text == '禁止重定向' ? '307' : '密钥'),
                  ),
                ),
              ),
            );
          }
        }
        expect(seen, ['第一句。', '禁止重定向', '错误的密钥']);
      } finally {
        await server.close(force: true);
      }
    },
  );
}
