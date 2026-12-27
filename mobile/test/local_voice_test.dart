import 'dart:async';
import 'package:companion/companion.dart';
import 'package:companion/main.dart';
import 'package:companion/voice.dart';
import 'package:companion/speech.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'companion_test.dart' show FakeRequest, base;
import 'voice_test.dart' show Ears, TestSynth, drain;

class _Local extends LocalVoice {
  final inputs = <String>[];
  final rendered = <Completer<Uint8List>>[];
  int cancellations = 0, releases = 0, warmups = 0;

  @override
  Future<Uint8List> render(String input) {
    inputs.add(input);
    final pending = Completer<Uint8List>();
    rendered.add(pending);
    return pending.future;
  }

  @override
  void cancel() => cancellations++;
  @override
  void release() => releases++;
  @override
  void warm() => warmups++;
}

class _Speaker extends Ears {
  final first = Completer<void>();
  @override
  Future<void> play(Uint8List bytes) async {
    audio.add(bytes);
    if (audio.length == 1) await first.future;
  }
}

void main() {
  test(
    'local pipeline prefetches just one phrase, drains in order and never asks for an API key',
    () async {
      final d = _Speaker()..heard.add('开始');
      final local = _Local();
      final m =
          Companion(
              d,
              local: local,
              newSynth: () => throw StateError('paid API'),
              newRequest: () => FakeRequest(Stream.value('第一句。第二句。第三句。')),
            )
            ..configure(base, 'chat', 'secret')
            ..configureVoice(Voice.local, '', false);
      final call = m.startCall();
      await drain();
      expect(local.warmups, 1);
      expect(local.inputs, ['第一句。', '第二句。']);
      local.rendered[0].complete(Uint8List.fromList([1]));
      local.rendered[1].complete(Uint8List.fromList([2]));
      await drain();
      expect(local.inputs.length, 2);
      expect(d.audio.length, 1);
      d.first.complete();
      await drain();
      expect(local.inputs.last, '第三句。');
      local.rendered[2].complete(Uint8List.fromList([3]));
      await call;
      expect(d.audio.map((a) => a.first), [1, 2, 3]);
      expect(d.spoken, isEmpty);
      await m.saved;
      final restored = Companion(d);
      await restored.load();
      expect(restored.voice, Voice.local);
      expect(restored.hasVoiceKey, false);
      m.end();
      expect(local.releases, 1);
    },
  );

  test(
    'interrupt discards both buffered results, including a late native error',
    () async {
      final d = Ears()..heard.add('开始');
      final local = _Local();
      final m =
          Companion(
              d,
              local: local,
              newRequest: () => FakeRequest(Stream.value('第一句。第二句。第三句。')),
            )
            ..configure(base, 'chat', 'secret')
            ..configureVoice(Voice.local, '', false);
      final call = m.startCall();
      await drain();
      m.interrupt();
      expect(local.cancellations, 1);
      local.rendered[0].complete(Uint8List(1));
      local.rendered[1].completeError(const VoiceError('取消'));
      await call;
      expect(d.audio, isEmpty);
      expect(d.spoken, isEmpty);
      expect(local.inputs.length, 2);
      expect(m.chat.turns, isEmpty);
      m.end();
    },
  );

  test(
    'offline failure falls back to the system for the rest of this call',
    () async {
      final local = _Local();
      final d = Ears()..heard.add('开场');
      final m =
          Companion(
              d,
              local: local,
              newSynth: () => throw StateError('unexpected paid speech'),
              newRequest: () => FakeRequest(Stream.value('第一句。第二句。第三句。')),
            )
            ..configure(base, 'chat', 'secret')
            ..configureVoice(Voice.claire, 'tts', false)
            ..configureVoice(Voice.local, '', false);
      final call = m.startCall();
      await drain();
      local.rendered[0].completeError(const VoiceError('内存不足'));
      local.rendered[1].complete(Uint8List(8));
      await call;
      expect(m.voiceNotice, contains('本机'));
      expect(d.spoken, ['第一句。', '第二句。', '第三句。']);
      expect(local.inputs.length, 2);
      expect(d.audio, isEmpty);
      expect(m.hasVoiceKey, true);
      m.end();
    },
  );

  test(
    'Mandarin starts on a short pause, caps work and preserves the full reply',
    () async {
      final spoken = <String>[], queued = <String>[];
      final q = SpeechQueue(
        (s) async => spoken.add(s),
        () {},
        prepare: queued.add,
      );
      q.add('如果你愿意的话，');
      await drain();
      expect(spoken, ['如果你愿意的话，']);
      final long = '${'啊' * 23}🌙${'好' * 51}。';
      q.add(long);
      await q.finish();
      expect(queued, spoken);
      expect(spoken.skip(1).join(), long);
      expect(
        spoken.every((s) => s.length <= 24 && !s.runes.contains(0xfffd)),
        true,
      );
    },
  );

  test(
    'custom speech keys are scoped to the exact HTTPS endpoint and isolated from chat and CosyVoice',
    () async {
      const provider = SpeechService(
        'https://tts.example/v1/',
        'model-A',
        'speaker-A',
      );
      expect(
        provider.endpoint.toString(),
        'https://tts.example/v1/audio/speech',
      );
      for (final url in [
        'http://tts.example/v1',
        'https://other@tts.example',
        'https://tts.example/?key=s',
        'https://tts.example/#test',
      ]) {
        expect(
          () => SpeechService(url, 'm', 's').endpoint,
          throwsFormatException,
        );
      }
      final d = Ears();
      final m =
          Companion(d)
            ..configure(base, 'chat', 'chat-secret')
            ..configureVoice(Voice.claire, 'cosy-secret', false);
      expect(
        () => m.configureVoice(Voice.custom, '', false, provider: provider),
        throwsFormatException,
      );
      m.configureVoice(Voice.custom, 'tts-secret', false, provider: provider);
      await m.saved;
      final synth = TestSynth();
      final restored = Companion(
        d,
        newCompatible: (config) {
          expect(config.endpoint, provider.endpoint);
          return synth;
        },
      );
      await restored.load();
      expect(restored.voice, Voice.custom);
      await restored.preview(Voice.custom, '', provider: restored.service);
      expect(synth.requests.single, startsWith('custom|tts-secret|'));
      for (final url in ['https://tts.example/v2', 'https://new.example/v1']) {
        expect(
          () => restored.configureVoice(
            Voice.custom,
            '',
            false,
            provider: SpeechService(url, 'm', 'v'),
          ),
          throwsFormatException,
        );
      }
      restored.forgetService();
      await restored.saved;
      expect(restored.voice, Voice.system);
      expect(d.snapshot, isNot(contains('tts-secret')));
      expect(restored.hasVoiceKey, true);
      expect(restored.ready, true);
    },
  );

  testWidgets(
    'import, benchmark, preview and save on a compact screen without a chat provider',
    (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = const Size(320, 568);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.view.resetPhysicalSize);
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(LocalVoice.channel, (call) async {
        return switch (call.method) {
          'status' => false,
          'install' => true,
          'benchmark' => {
            'device': 'Test',
            'ram': 11.4,
            'load': 1560,
            'first': 900,
            'time': 3400,
            'audio': 8000,
            'pss': 820,
          },
          'render' => Uint8List.fromList([1]),
          _ => null,
        };
      });
      final d = Ears();
      final m = Companion(d)..setLook(reduced: true);
      await t.pumpWidget(HerApp(m));
      Future<void> tap(Finder f) async {
        await t.ensureVisible(f);
        await t.pumpAndSettle();
        await t.tap(f);
        await t.pumpAndSettle();
      }

      await tap(find.byTooltip('声音设置'));
      await tap(find.text('原版 · 小雪'));
      expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '保存声音'))
            .onPressed,
        isNull,
      );
      await tap(find.text('导入 ZIP'));
      await tap(find.text('本机测速'));
      expect(find.textContaining('实时率 RTF 0.42'), findsOneWidget);
      await tap(find.text('试听'));
      expect(d.audio.length, 1);
      await tap(find.text('保存声音'));
      expect(m.voice, Voice.local);
      expect(t.takeException(), isNull);
    },
  );
}
