import 'dart:async';
import 'dart:convert';
import 'package:companion/companion.dart';
import 'package:companion/completions.dart';
import 'package:companion/main.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class FakeDevice implements Device {
  String? snapshot;
  final heard = <String?>[];
  final spoken = <String>[];
  Completer<void>? playback;
  int stops = 0;
  @override
  Future<String?> read() async => snapshot;
  @override
  Future<void> write(String payload) async {
    snapshot = payload;
  }

  @override
  Future<String?> listen(
    ValueChanged<String> onPartial, {
    bool simultaneous = false,
  }) async => heard.isEmpty ? null : heard.removeAt(0);
  @override
  Future<void> play(Uint8List mp3) async {}
  @override
  Future<void> stopPlayback() async {
    stops++;
  }

  @override
  Future<void> speak(String text) async {
    spoken.add(text);
    await playback?.future;
  }

  @override
  Future<void> stop() async {
    stops++;
  }
}

class FakeRequest implements ReplyRequest {
  final Stream<String>? chunks;
  bool cancelled = false;
  FakeRequest([this.chunks]);
  @override
  Stream<String> stream(
    Uri endpoint,
    String apiKey,
    String model,
    List<Message> messages,
  ) => chunks ?? Stream.fromIterable(['你', '好']);
  @override
  void abort() {
    cancelled = true;
  }
}

const base = 'https://a.example/v1';
void main() {
  test('normalize HTTPS endpoints without doubling paths', () {
    expect(endpointFor('$base/').toString(), '$base/chat/completions');
    expect(
      endpointFor('$base/chat/completions/').toString(),
      '$base/chat/completions',
    );
    for (final bad in [
      'http://a.example',
      'https://u:p@a.example',
      'https://a.example?k=x',
      'https://{id}.example',
      ' ',
    ]) {
      expect(() => endpointFor(bad), throwsFormatException);
    }
  });
  test(
    'SSE over one-byte chunks, split Chinese UTF-8, comments, reasoning and finish',
    () async {
      const body =
          ': keepalive\r\n\r\ndata: {"choices":[{"delta":{"reasoning_content":"不显示"}}]}\n\n'
          'data: {"choices":[{"delta":{"content":"你"}}]}\r\n\r\ndata: {"choices":[{"delta":{"content":"好"}}]}\n\ndata: [DONE]';
      expect(
        await decodeReply(
          Stream.fromIterable(utf8.encode(body).map((n) => [n])),
        ).join(),
        '你好',
      );
    },
  );
  test(
    'reject truncated stream and provider errors, accept JSON-only provider',
    () async {
      for (final payload in [
        'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n',
        'data: {"error":{"message":"no"}}\n\n',
      ]) {
        await expectLater(
          decodeReply(Stream.value(utf8.encode(payload))).join(),
          throwsA(isA<ChatError>()),
        );
      }
      expect(
        await decodeReply(
          Stream.value(
            utf8.encode('{"choices":[{"message":{"content":"好"}}]}'),
          ),
          jsonBody: true,
        ).join(),
        '好',
      );
    },
  );
  test(
    'separate history, keys and manual memories per provider, reset and reload',
    () async {
      final device = FakeDevice();
      final m =
          Companion(device, newRequest: FakeRequest.new)
            ..configure(base, 'test', 'keyA')
            ..setNotes('我养了一只猫');
      await m.send('你好');
      m.setCustom(const Persona('朋友', '就像朋友一样。', '好久不见', ''));
      m.setLook(color: 2, reduced: true);
      expect(m.contextFor('继续').first['content'], contains('朋友'));
      expect(m.contextFor('继续').length, 4);
      expect(
        () => m.configure('https://b.example/v1', 'test', ''),
        throwsFormatException,
      );
      m.configure('https://b.example/v1', 'test', 'keyB');
      expect(m.contextFor('继续').length, 2);
      expect(m.contextFor('继续').first['content'], isNot(contains('猫')));
      await m.saved;
      expect(device.snapshot, isNot(contains('keyA')));
      final restored = Companion(device);
      await restored.load();
      expect(restored.tone, 2);
      expect(restored.quiet, true);
      expect(restored.persona.name, '朋友');
      restored.configure(base, 'test', 'return');
      expect(restored.chat.notes, contains('猫'));
      expect(restored.chat.turns.single.answer, '你好');
      restored.resetAll();
      await restored.saved;
      expect(device.snapshot, isNot(contains('猫')));
      expect(restored.ready, false);
    },
  );
  test('only last 10 complete turns sent and at most 100 retained', () async {
    final m = Companion(FakeDevice(), newRequest: FakeRequest.new)
      ..configure(base, 'test', 'key');
    for (int i = 0; i < 102; i++) {
      await m.send('问题$i');
    }
    final history = m.contextFor('test');
    expect(history.length, 22);
    expect(history[1]['content'], '问题92');
    expect(m.chat.turns.length, 100);
  });
  test(
    'cancel and discard late chunks even if transport ignores stop',
    () async {
      final c = StreamController<String>();
      final req = FakeRequest(c.stream);
      final m = Companion(FakeDevice(), newRequest: () => req)
        ..configure(base, 'test', 'key');
      final f = m.send('第一轮');
      c.add('半句');
      await Future<void>.delayed(Duration.zero);
      expect(m.draft, '半句');
      m.interrupt();
      expect(req.cancelled, true);
      c.add('迟到');
      await c.close();
      await f;
      expect(m.chat.turns, isEmpty);
      expect(m.phase, Phase.idle);
    },
  );
  test('voice cycles back to listening and pauses in silence', () async {
    final dev = FakeDevice()..heard.add('听我说');
    final m = Companion(dev, newRequest: FakeRequest.new)
      ..configure(base, 'test', 'key');
    await m.startCall();
    await Future<void>.delayed(Duration.zero);
    expect(dev.spoken, ['你好']);
    expect(m.phase, Phase.paused);
    m.end();
    expect(m.call, false);
  });
  test(
    'interrupting playback prevents a stale callback opening the microphone',
    () async {
      final dev =
          FakeDevice()
            ..heard.addAll(['一', '二'])
            ..playback = Completer<void>();
      final m = Companion(dev, newRequest: FakeRequest.new)
        ..configure(base, 'test', 'key');
      final task = m.startCall();
      await Future<void>.delayed(Duration.zero);
      expect(m.phase, Phase.speaking);
      m.interrupt();
      dev.playback!.complete();
      await task;
      expect(m.phase, Phase.paused);
      expect(dev.heard, ['二']);
      expect(m.chat.turns, isEmpty);
    },
  );
  testWidgets('phone sizes, persona, appearance, typing, memory and settings', (
    t,
  ) async {
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetDevicePixelRatio);
    addTearDown(t.view.resetPhysicalSize);
    final m = Companion(FakeDevice(), newRequest: FakeRequest.new)
      ..setLook(reduced: true);
    t.view.physicalSize = const Size(400, 866);
    await t.pumpWidget(HerApp(m));
    await t.pumpAndSettle();
    for (final size in [
      const Size(320, 568),
      const Size(844, 390),
      const Size(400, 866),
    ]) {
      t.view.physicalSize = size;
      await t.pumpAndSettle();
      expect(find.text('语音通话'), findsOneWidget);
      expect(t.takeException(), isNull);
    }
    Future<void> tap(String s) async {
      await t.tap(find.text(s).last);
      await t.pumpAndSettle();
    }

    await tap('温柔知性');
    await tap('活泼俏皮');
    expect(m.selected, 1);
    await tap('光球外观');
    await tap('鸢尾');
    expect(m.tone, 1);
    expect(m.selected, 1);
    await tap('配置模型后开始对话');
    final inputs = find.byType(TextField);
    for (final (i, v) in [base, 'test', 'test-key'].indexed) {
      await t.enterText(inputs.at(i), v);
    }
    await tap('保存');
    expect(m.ready, true);
    await tap('文字聊天');
    await t.enterText(inputs.last, '嗨');
    await t.tap(find.byTooltip('发送'));
    await t.pumpAndSettle();
    expect(m.chat.turns.single.answer, '你好');
    await t.tap(find.byTooltip('记忆'));
    await t.pumpAndSettle();
    await t.enterText(inputs.last, '周五汇报');
    await tap('保存');
    expect(m.chat.notes, '周五汇报');
    await t.tap(find.byType(BackButton));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  });
  test('TTS failure keeps a readable text reply', () async {
    final device =
        FakeDevice()
          ..heard.add('测试')
          ..playback = Completer<void>();
    final m = Companion(device, newRequest: FakeRequest.new)
      ..configure(base, 'test', 'key');
    final f = m.startCall();
    await Future<void>.delayed(Duration.zero);
    device.playback!.completeError(PlatformException(code: 'tts'));
    await f;
    expect(m.problem, contains('文字聊天'));
    expect(m.chat.turns.single.answer, '你好');
    expect(m.phase, Phase.paused);
    m.end();
  });
  testWidgets(
    'missing Android speech service pauses instead of pretending to listen',
    (t) async {
      final m = Companion(AndroidDevice())..base = base;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(AndroidDevice.channel, (call) async {
            if (call.method == 'listen') {
              throw PlatformException(code: 'unavailable');
            }
            return null;
          });
      m.configure(base, 'test', 'placeholder');
      await m.startCall();
      expect(m.phase, Phase.paused);
      expect(m.problem, contains('文字聊天'));
      m.end();
    },
  );
}
