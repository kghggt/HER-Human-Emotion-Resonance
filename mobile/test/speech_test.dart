import 'dart:async';

import 'package:companion/companion.dart';
import 'package:companion/completions.dart';
import 'package:companion/memory.dart';
import 'package:companion/speech.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'companion_test.dart' show FakeDevice, FakeRequest, base;

Future<void> tick() => Future.delayed(Duration.zero);

void main() {
  test(
    'stream speaks the first sentence before completion and drains in order',
    () async {
      final d =
          FakeDevice()
            ..heard.add('我喜欢听歌')
            ..playback = Completer<void>();
      final pieces = StreamController<String>();
      final m =
          Companion(d, newRequest: () => FakeRequest(pieces.stream))
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.automatic);
      final task = m.startCall();
      pieces.add('今天');
      await tick();
      expect(d.spoken, isEmpty);
      pieces.add('挺凉快的。想');
      await tick();
      expect(d.spoken, ['今天挺凉快的。']);
      expect(m.phase, Phase.speaking);
      expect(m.caption, '今天挺凉快的。');
      pieces.add('出去走走吗？一起吧');
      await tick();
      expect(d.spoken.length, 1);
      expect(m.draft, '今天挺凉快的。想出去走走吗？一起吧');
      expect(m.chat.memory.saved, isEmpty);
      await pieces.close();
      d.playback!.complete();
      await task;
      expect(d.spoken, ['今天挺凉快的。', '想出去走走吗？', '一起吧']);
      expect(m.chat.turns.single.answer, d.spoken.join());
      expect(m.chat.memory.saved.single.value, '听歌');
      m.end();
    },
  );

  test(
    'interrupt cancels current and queued speech, never commits a partial turn',
    () async {
      final d =
          FakeDevice()
            ..heard.addAll(['我喜欢绿茶', '新一轮'])
            ..playback = Completer<void>();
      final pieces = StreamController<String>();
      final req = FakeRequest(pieces.stream);
      final m =
          Companion(d, newRequest: () => req)
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.automatic);
      final task = m.startCall();
      pieces.add('第一句。第二句。');
      await tick();
      m.interrupt();
      expect(req.cancelled, true);
      d.playback!.complete();
      pieces.add('迟到的第三句。');
      await pieces.close();
      await task;
      expect(d.spoken, ['第一句。']);
      expect(d.stops, 1);
      expect(d.heard, ['新一轮']);
      expect(m.phase, Phase.paused);
      expect(m.chat.turns, isEmpty);
      expect(m.chat.memory.saved, isEmpty);
      m.end();
    },
  );

  test(
    'network failure mid-playback stops TTS and discards the unfinished answer',
    () async {
      final d =
          FakeDevice()
            ..heard.add('我的问题')
            ..playback = Completer<void>();
      final pieces = StreamController<String>();
      final m = Companion(d, newRequest: () => FakeRequest(pieces.stream))
        ..configure(base, 'model', 'test');
      final task = m.startCall();
      pieces.add('一。二。');
      await tick();
      pieces.addError(const ChatError('断开了'));
      await task;
      d.playback!.complete();
      await tick();
      expect(m.phase, Phase.paused);
      expect(m.problem, '断开了');
      expect(d.stops, 1);
      expect(d.spoken, ['一。']);
      expect(m.chat.turns, isEmpty);
      await pieces.close();
      m.end();
    },
  );

  test(
    'speaker failure keeps streaming text, saves it once and pauses',
    () async {
      final d =
          FakeDevice()
            ..heard.add('你好')
            ..playback = Completer<void>();
      final pieces = StreamController<String>();
      final m = Companion(d, newRequest: () => FakeRequest(pieces.stream))
        ..configure(base, 'model', 'test');
      final task = m.startCall();
      pieces.add('收到。');
      await tick();
      d.playback!.completeError(PlatformException(code: 'tts'));
      await tick();
      pieces.add('还有一句。');
      await pieces.close();
      await task;
      expect(m.chat.turns.single.answer, '收到。还有一句。');
      expect(m.problem, contains('文字聊天'));
      expect(d.spoken, ['收到。']);
      expect(m.phase, Phase.paused);
      m.end();
    },
  );

  test(
    'handles decimals, trailing fragments, unicode and punctuation-only chunks',
    () async {
      final spoken = <String>[];
      final q = SpeechQueue((s) async => spoken.add(s), () {});
      q.add('价格是3.');
      q.add('14元！');
      q.add('？？');
      final long = '${'甲' * 71}🌙${'乙' * 73}';
      q.add(long);
      await q.finish();
      expect(spoken.first, '价格是3.14元！');
      expect(spoken.skip(1).join(), long);
      expect(spoken.every((s) => !s.runes.contains(0xfffd)), true);
      expect(spoken.every((s) => s.length <= 72), true);
    },
  );

  testWidgets(
    'only live recognition previews are displayed and none are sent to the model',
    (t) async {
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      final pending = Completer<String?>();
      int? id;
      messenger.setMockMethodCallHandler(AndroidDevice.channel, (call) async {
        if (call.method == 'listen') {
          id = call.arguments as int;
          return pending.future;
        }
        return null;
      });
      Future<void> partial(int generation, String text) async {
        final ByteData data = const StandardMethodCodec().encodeMethodCall(
          MethodCall('partial', {'id': generation, 'text': text}),
        );
        await messenger.handlePlatformMessage(
          AndroidDevice.channel.name,
          data,
          (_) {},
        );
        await t.pump();
      }

      var requests = 0;
      final m = Companion(
        AndroidDevice(),
        newRequest: () {
          requests++;
          return FakeRequest();
        },
      )..configure(base, 'model', 'test');
      final task = m.startCall();
      await t.pump();
      await partial(id!, '我在说');
      expect(m.caption, '我在说');
      await partial(id! - 1, '旧字幕');
      expect(m.caption, '我在说');
      m.interrupt();
      await partial(id!, '迟到的字幕');
      pending.complete('过时的识别结果');
      await t.pump();
      await task;
      expect(m.caption, isEmpty);
      expect(requests, 0);
      expect(m.chat.turns, isEmpty);
      expect(m.phase, Phase.paused);
      m.end();
    },
  );
}
