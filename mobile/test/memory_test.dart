import 'dart:async';
import 'dart:convert';

import 'package:companion/companion.dart';
import 'package:companion/main.dart';
import 'package:companion/memory.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'companion_test.dart' show FakeDevice, FakeRequest, base;

void main() {
  test(
    'recognize short self-descriptions, reject questions, quotations and secrets',
    () {
      expect(extractFacts('我叫小林，我喜欢喝咖啡。').map((f) => f.description), [
        '称呼 · 小林',
        '喜欢 · 喝咖啡',
      ]);
      expect(extractFacts('以后叫我小羽就好！').single.value, '小羽');
      expect(extractFacts('我不再喜欢香菜了。').single.description, '不喜欢 · 香菜');
      for (final sentence in [
        '我喜欢咖啡吗',
        '我叫了车',
        '如果我喜欢咖啡，会怎么样',
        '她说我喜欢海边',
        '“我叫琳琳”',
        '不要记住，我喜欢蓝色',
        '我叫他起床',
        '我喜欢你刚刚说的话',
        '我喜欢香菜？',
        '我喜欢蓝色，密码是ABC',
        '我的名字是张三 13800138000',
        '举个例子，我喜欢香蕉',
        '翻译，我喜欢咖啡',
        '我以前喜欢爵士乐',
      ]) {
        expect(extractFacts(sentence), isEmpty, reason: sentence);
      }
    },
  );

  test(
    'reviewed memories persist per endpoint and are not injected until approved',
    () async {
      final d = FakeDevice();
      final m = Companion(d, newRequest: FakeRequest.new)
        ..configure(base, 'model', 'test');
      await m.send('我叫阿浩');
      expect(m.chat.memory.saved, isEmpty);
      expect(m.chat.memory.pending, isEmpty);
      m.setMemoryMode(MemoryMode.review);
      await m.send('我叫小林，我喜欢爵士乐。');
      expect(m.chat.memory.pending.length, 2);
      String system(Companion model) =>
          model.contextFor('再聊聊').first['content']!;
      expect(system(m), isNot(contains('小林')));
      m.remember(m.chat.memory.pending.first);
      expect(system(m), contains('小林'));
      expect(system(m), isNot(contains('爵士乐')));
      await m.saved;
      final r = Companion(d, newRequest: FakeRequest.new);
      await r.load();
      expect(r.chat.memory.mode, MemoryMode.review);
      expect(r.chat.memory.pending.single.value, '爵士乐');
      expect(system(r), contains('小林'));
      r.configure('https://other.example/v1', 'model', 'new');
      expect(r.chat.memory.mode, MemoryMode.off);
      expect(system(r), isNot(contains('小林')));
      r.configure(base, 'model', 'test');
      r.clearChat();
      expect(r.chat.memory.pending, isEmpty);
      expect(system(r), contains('小林'));
      r.forget(r.chat.memory.saved.single);
      await r.saved;
      expect(system(r), isNot(contains('小林')));
      expect(d.snapshot, isNot(contains('小林')));
    },
  );

  test(
    'automatic memories survive chat window, correct conflicts and respect the limit',
    () async {
      final d = FakeDevice();
      int calls = 0;
      final m =
          Companion(
              d,
              newRequest: () {
                calls++;
                return FakeRequest();
              },
            )
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.automatic);
      await m.send('我叫小林，我喜欢咖啡');
      await m.send('我喜欢咖啡');
      await m.send('叫我小江，我不喜欢咖啡了。');
      expect(m.chat.memory.saved.map((f) => f.description), [
        '称呼 · 小江',
        '不喜欢 · 咖啡',
      ]);
      for (int i = 0; i < 12; i++) {
        await m.send('继续');
      }
      expect(calls, 15);
      expect(m.contextFor('你好').first['content'], contains('小江'));
      for (final item in ['牛奶', '阅读', '听歌', '散步', '游泳', '露营', '看海']) {
        await m.send('我喜欢$item');
      }
      expect(m.chat.memory.saved.length, MemoryBook.limit);
      expect(m.chat.memory.pending.single.value, '看海');
      m.remember(m.chat.memory.pending.single);
      expect(m.chat.memory.pending, isNotEmpty);
      m.forget(m.chat.memory.saved.last);
      m.remember(m.chat.memory.pending.single);
      expect(m.chat.memory.saved.last.value, '看海');
      m.setMemoryMode(MemoryMode.off);
      await m.send('我叫大江');
      expect(m.chat.memory.saved.first.value, '小江');
      m.resetAll();
      await m.saved;
      expect(d.snapshot, isNot(contains('小江')));
    },
  );

  test('legacy snapshots load without mining existing messages', () async {
    final d = FakeDevice();
    final m =
        Companion(d, newRequest: FakeRequest.new)
          ..configure(base, 'model', 'test')
          ..setNotes('手动备注');
    await m.send('我喜欢咖啡');
    await m.saved;
    final legacy = jsonDecode(d.snapshot!);
    legacy['sessions'][m.base].remove('memory');
    d.snapshot = jsonEncode(legacy);
    final restored = Companion(d);
    await restored.load();
    expect(restored.readError, false);
    expect(restored.ready, true);
    expect(restored.chat.notes, '手动备注');
    expect(restored.chat.turns.single.question, '我喜欢咖啡');
    restored.setMemoryMode(MemoryMode.automatic);
    expect(restored.chat.memory.saved, isEmpty);
    await restored.saved;
    expect(
      jsonDecode(d.snapshot!)['sessions'][m.base]['memory']['mode'],
      'automatic',
    );
  });

  test(
    'no learning from the assistant, failed turns or changed consent',
    () async {
      final stream = StreamController<String>();
      final m = Companion(
        FakeDevice(),
        newRequest: () => FakeRequest(stream.stream),
      )..configure(base, 'model', 'test');
      final result = m.send('我喜欢猫');
      m.setMemoryMode(MemoryMode.automatic);
      stream.add('我叫小雪。');
      await stream.close();
      await result;
      expect(m.chat.memory.saved, isEmpty);
      final m2 =
          Companion(
              FakeDevice(),
              newRequest: () => FakeRequest(Stream.value('我喜欢菠萝。')),
            )
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.automatic);
      await m2.send('你好');
      expect(m2.chat.memory.saved, isEmpty);
      final m3 =
          Companion(
              FakeDevice(),
              newRequest: () => FakeRequest(Stream.error(Exception())),
            )
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.automatic);
      await m3.send('我喜欢辣椒');
      expect(m3.chat.memory.saved, isEmpty);
    },
  );

  testWidgets(
    'bookmark allows review, approval, and deletion on a small screen',
    (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = const Size(320, 568);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.view.resetPhysicalSize);
      final m =
          Companion(FakeDevice(), newRequest: FakeRequest.new)
            ..configure(base, 'model', 'test')
            ..setLook(reduced: true);
      await t.pumpWidget(HerApp(m));
      Future<void> tap(Finder finder) async {
        await t.ensureVisible(finder);
        await t.tap(finder);
        await t.pumpAndSettle();
      }

      await tap(find.text('文字聊天'));
      await tap(find.byTooltip('记忆'));
      await tap(find.text('先确认'));
      await tap(find.byTooltip('关闭'));
      await m.send('我叫小羽');
      await t.pumpAndSettle();
      await tap(find.byTooltip('记忆'));
      expect(find.text('称呼 · 小羽'), findsOneWidget);
      await tap(find.byTooltip('记住'));
      expect(m.chat.memory.saved.single.value, '小羽');
      await tap(find.byTooltip('删除记忆'));
      await tap(find.text('删除'));
      expect(m.chat.memory.saved, isEmpty);
      expect(t.takeException(), isNull);
    },
  );
}
