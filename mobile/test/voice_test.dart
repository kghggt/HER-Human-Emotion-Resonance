import 'dart:async';
import 'dart:convert';

import 'package:companion/companion.dart';
import 'package:companion/main.dart';
import 'package:companion/voice.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'companion_test.dart' show base, FakeDevice, FakeRequest;

Future<void> drain() => Future<void>.delayed(Duration.zero);

class TestSynth implements Synthesizer {
  int cancellations = 0;
  final requests = <String>[];
  final Completer<Uint8List>? response;
  TestSynth([this.response]);
  @override
  Future<Uint8List> render(String text, Voice voice, String key) async {
    requests.add('${voice.name}|$key|$text');
    return response == null
        ? Uint8List.fromList([1, 2, 3])
        : await response!.future;
  }

  @override
  void cancel() {
    cancellations++;
  }
}

class Ears extends FakeDevice {
  final audio = <Uint8List>[];
  final mic = Completer<String?>();
  ValueChanged<String>? partial;
  int stoppedPlayback = 0;
  bool unplugged = false;
  @override
  Future<void> play(Uint8List mp3) async {
    audio.add(mp3);
  }

  @override
  Future<String?> listen(
    ValueChanged<String> onPartial, {
    bool simultaneous = false,
  }) async {
    if (!simultaneous) return super.listen(onPartial);
    if (unplugged) throw PlatformException(code: 'headphones');
    if (partial != null) return null;
    partial = onPartial;
    return mic.future;
  }

  @override
  Future<void> stopPlayback() async {
    stoppedPlayback++;
    if (playback?.isCompleted == false) playback!.complete();
  }
}

void main() {
  test(
    'matching feedback is ignored and disables monitoring for this call',
    () async {
      final d =
          Ears()
            ..heard.add('开始')
            ..playback = Completer();
      final m =
          Companion(d, newRequest: () => FakeRequest(Stream.value('今天过得怎么样？')))
            ..configure(base, 'model', 'test')
            ..configureVoice(Voice.system, '', true);
      final first = m.startCall();
      await drain();
      d.partial!('今天过');
      expect(m.phase, Phase.speaking);
      d.mic.complete('今天过得怎么样');
      await drain();
      expect(m.voiceNotice, contains('回声'));
      expect(d.stoppedPlayback, 0);
      d.playback!.complete();
      await first;
      await drain();
      expect(m.chat.turns.single.question, '开始');
      expect(m.monitoring, false);
      m.end();
    },
  );
  test(
    'CosyVoice targets one origin, requests MP3 and rejects invalid audio',
    () async {
      expect(
        CosyVoice.endpoint.toString(),
        'https://api.siliconflow.cn/v1/audio/speech',
      );
      expect(CosyVoice.body('你好', Voice.claire), {
        'model': 'FunAudioLLM/CosyVoice2-0.5B',
        'voice': 'FunAudioLLM/CosyVoice2-0.5B:claire',
        'input': '你好',
        'response_format': 'mp3',
      });
      for (final blob in [
        utf8.encode('{"error":"invalid"}'),
        [1, 2],
        List.filled(2097153, 0),
      ]) {
        await expectLater(
          CosyVoice.readMp3(Stream.value(blob)),
          throwsA(isA<VoiceError>()),
        );
      }
      final audio = await CosyVoice.readMp3(
        Stream.fromIterable([
          [0x49, 0x44],
          [0x33, 0x04, 0],
        ]),
      );
      expect(audio, [0x49, 0x44, 0x33, 0x04, 0]);
    },
  );
  test(
    'alpha.2 config defaults to system with no cloud key; credential stores are independent',
    () async {
      final d = Ears();
      final first = Companion(d)..configure(base, 'model', 'chat-secret');
      await first.saved;
      final raw = jsonDecode(d.snapshot!) as Map;
      raw.remove('voice');
      raw.remove('voiceKey');
      raw.remove('headsetMode');
      d.snapshot = jsonEncode(raw);
      final tts = TestSynth();
      final m = Companion(d, newSynth: () => tts);
      await m.load();
      expect(m.voice, Voice.system);
      expect(m.hasVoiceKey, false);
      expect(m.headsetMode, false);
      expect(
        () => m.configureVoice(Voice.claire, '', true),
        throwsFormatException,
      );
      m.configureVoice(Voice.claire, 'tts-secret', true);
      await m.saved;
      final restored = Companion(d, newSynth: () => tts);
      await restored.load();
      expect(restored.voice, Voice.claire);
      expect(restored.headsetMode, true);
      await restored.preview(Voice.anna, '');
      expect(tts.requests.single, startsWith('anna|tts-secret|'));
      expect(d.audio.single, [1, 2, 3]);
      expect(restored.chat.turns, isEmpty);
      restored.forgetVoiceKey();
      await restored.saved;
      expect(restored.ready, true);
      expect(d.snapshot, isNot(contains('tts-secret')));
      expect(restored.voice, Voice.system);
      restored.configureVoice(Voice.alex, 'voice-only', true);
      restored.resetAll();
      await restored.saved;
      expect(restored.hasVoiceKey, false);
      expect(restored.headsetMode, false);
      expect(d.snapshot, isNot(contains('voice-only')));
    },
  );
  test(
    'cancel preview stops rendering; a late result does not play or save the key',
    () async {
      final d = Ears();
      final tts = TestSynth(Completer<Uint8List>());
      final m = Companion(d, newSynth: () => tts);
      final task = m.preview(Voice.diana, 'temporary');
      m.stopPreview();
      tts.response!.complete(Uint8List(10));
      await task;
      expect(d.audio, isEmpty);
      expect(m.previewing, false);
      expect(m.hasVoiceKey, false);
      expect(tts.cancellations, 1);
      expect(d.stops, 1);
    },
  );
  test('a cloud failure falls back to system just once per call', () async {
    final d = Ears()..heard.add('你好');
    final tts = TestSynth(Completer<Uint8List>());
    final m =
        Companion(
            d,
            newSynth: () => tts,
            newRequest: () => FakeRequest(Stream.value('一。二。')),
          )
          ..configure(base, 'model', 'chat-secret')
          ..configureVoice(Voice.claire, 'tts', false);
    final task = m.startCall();
    await drain();
    tts.response!.completeError(const VoiceError('语音服务余额不足'));
    await task;
    await drain();
    expect(tts.requests, ['claire|tts|一。']);
    expect(d.spoken, ['一。', '二。']);
    expect(m.voiceNotice, contains('系统朗读'));
    expect(m.chat.turns.single.answer, '一。二。');
    m.end();
    expect(m.voiceNotice, isEmpty);
  });
  test(
    'tap during pending synthesis reopens mic and ignores late audio',
    () async {
      final d = Ears()..heard.add('问题');
      final tts = TestSynth(Completer<Uint8List>());
      final m =
          Companion(d, newSynth: () => tts, newRequest: FakeRequest.new)
            ..configure(base, 'model', 'test')
            ..configureVoice(Voice.anna, 'tts', false);
      final task = m.startCall();
      await drain();
      m.takeTurn();
      tts.response!.complete(Uint8List(10));
      await task;
      expect(d.audio, isEmpty);
      expect(d.spoken, isEmpty);
      expect(m.chat.turns, isEmpty);
      expect(tts.cancellations, 1);
      expect(m.phase, Phase.paused);
      m.end();
    },
  );
  test(
    'headset partial interrupts playback and the same recognition supplies next turn',
    () async {
      final d =
          Ears()
            ..heard.add('最初的问题')
            ..playback = Completer();
      final m =
          Companion(d, newRequest: FakeRequest.new)
            ..configure(base, 'model', 'test')
            ..configureVoice(Voice.system, '', true);
      final first = m.startCall();
      await drain();
      expect(m.monitoring, true);
      d.partial!('我想');
      expect(m.caption, '我想');
      expect(m.phase, Phase.listening);
      expect(d.stoppedPlayback, 1);
      expect(d.stops, 0);
      d.mic.complete('我想换个话题');
      await first;
      await drain();
      expect(m.chat.turns.single.question, '我想换个话题');
      expect(d.spoken, ['你好', '你好']);
      expect(m.phase, Phase.paused);
      m.end();
    },
  );
  test(
    'headset final without partial interrupts too, but never after hangup',
    () async {
      for (final hangup in [false, true]) {
        final d =
            Ears()
              ..heard.add('开始')
              ..playback = Completer();
        final m =
            Companion(d, newRequest: FakeRequest.new)
              ..configure(base, 'model', 'test')
              ..configureVoice(Voice.system, '', true);
        final task = m.startCall();
        await drain();
        if (hangup) {
          m.end();
          d.playback!.complete();
        }
        d.mic.complete('再听我说');
        await task;
        await drain();
        if (hangup) {
          expect(m.chat.turns, isEmpty);
          expect(m.phase, Phase.idle);
        } else {
          expect(m.chat.turns.single.question, '再听我说');
          expect(d.stoppedPlayback, 1);
        }
        m.end();
      }
    },
  );
  test(
    'no headset falls back to ordinary listening, no duplicate messages',
    () async {
      final d =
          Ears()
            ..heard.add('我说')
            ..unplugged = true;
      final m =
          Companion(d, newRequest: FakeRequest.new)
            ..configure(base, 'model', 'test')
            ..configureVoice(Voice.system, '', true);
      await m.startCall();
      await drain();
      expect(d.spoken, ['你好']);
      expect(m.chat.turns.single.answer, '你好');
      expect(m.phase, Phase.paused);
      m.end();
    },
  );
  test('recognizer remains useful across the end of a spoken reply', () async {
    final d = Ears()..heard.add('开始');
    final m =
        Companion(d, newRequest: FakeRequest.new)
          ..configure(base, 'model', 'test')
          ..configureVoice(Voice.system, '', true);
    await m.startCall();
    expect(m.phase, Phase.listening);
    d.partial!('接着');
    d.mic.complete('接着说吧');
    await drain();
    expect(m.chat.turns.map((t) => t.question), ['开始', '接着说吧']);
    expect(d.stoppedPlayback, 0);
    m.end();
  });
  testWidgets(
    'voice settings preview, validation and save on a compact screen',
    (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = const Size(320, 568);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.view.resetPhysicalSize);
      final d = Ears();
      final tts = TestSynth();
      final m = Companion(d, newSynth: () => tts)..setLook(reduced: true);
      await t.pumpWidget(HerApp(m));
      Future<void> tap(Finder f) async {
        await t.ensureVisible(f);
        await t.pumpAndSettle();
        await t.tap(f);
        await t.pumpAndSettle();
      }

      await tap(find.byTooltip('声音设置'));
      await tap(find.text('温柔 · Claire'));
      await tap(find.text('保存声音'));
      expect(find.textContaining('请填写有效'), findsOneWidget);
      await t.enterText(find.byType(TextField), 'voice-test');
      await tap(find.text('试听'));
      expect(d.audio.length, 1);
      await tap(find.text('耳机接话 · 实验功能'));
      await tap(find.text('保存声音'));
      expect(m.voice, Voice.claire);
      expect(m.headsetMode, true);
      expect(t.takeException(), isNull);
    },
  );
}
