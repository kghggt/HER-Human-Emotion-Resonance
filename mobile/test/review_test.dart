import 'dart:async';
import 'dart:convert';
import 'package:companion/companion.dart';
import 'package:companion/completions.dart';
import 'package:companion/main.dart';
import 'package:companion/memory.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'companion_test.dart' show FakeDevice, FakeRequest, base;

const plan = '我想在明年春天跑完半马';
const habit = '我每周三都去游泳';
const result =
    '{"items":[{"category":"计划","quote":"$plan"},{"category":"习惯","quote":"$habit"}]}';

class Review extends FakeRequest {
  Review([super.chunks]);
  List<Message>? sent;
  @override
  Stream<String> stream(
    Uri endpoint,
    String apiKey,
    String model,
    List<Message> messages,
  ) {
    sent = messages;
    return chunks ??
        Stream.fromIterable([result.substring(0, 7), result.substring(7)]);
  }
}

void main() {
  test(
    'only complete statements with allowed categories qualify; no negation reversal',
    () {
      const candidates = [
        '我并不喜欢咖啡',
        '我在北京上大学。$habit。',
        '如果我去巴黎',
        '我的密码是你好',
        '我有一些计划吗？',
      ];
      final data = jsonEncode({
        'items': [
          for (final text in [
            '我喜欢咖啡',
            '喜欢咖啡',
            '我在北京上大学',
            habit,
            '如果我去巴黎',
            '我的密码是你好',
            '我有一些计划吗？',
            '我想辞职',
          ])
            {'category': '近况', 'quote': text},
          {'category': '注入', 'quote': habit},
          {'category': '称呼', 'quote': '我在北京上大学'},
        ],
      });
      expect(reviewedFacts(data, candidates).map((f) => f.value), [
        '我在北京上大学',
        habit,
      ]);
    },
  );
  test(
    'review sends only eligible recent user text and requires approval even on auto',
    () async {
      final req = Review();
      final d = FakeDevice();
      final m =
          Companion(d, newRequest: () => req)
            ..configure(base, 'model', 'secret')
            ..setNotes('备注内容');
      for (final text in [
        '很久以前的记录',
        '我输入了secret',
        '我的验证码是123456',
        '我的地址是https://app.example',
        plan,
        habit,
        '我的密码是你好',
      ]) {
        m.chat.turns.add(Exchange(text, '模型的内容'));
      }
      await m.reviewMemories();
      expect(req.sent, isNull);
      m.setMemoryMode(MemoryMode.automatic);
      expect(m.reviewInputs, [plan, habit]);
      await m.reviewMemories();
      expect(req.sent!.length, 2);
      expect(jsonDecode(req.sent!.last['content']!), [plan, habit]);
      expect(m.chat.memory.saved, isEmpty);
      expect(m.chat.memory.pending.map((f) => f.value), [plan, habit]);
      m.remember(m.chat.memory.pending.first);
      await m.reviewMemories();
      expect(m.chat.memory.pending.single.value, habit);
      m.clearChat();
      await m.saved;
      final restored = Companion(d);
      await restored.load();
      expect(restored.chat.memory.saved.single.kind, FactKind.goal);
      expect(restored.contextFor('我的计划').first['content'], contains(plan));
      expect(
        restored.contextFor('我的计划').first['content'],
        isNot(contains(habit)),
      );
    },
  );
  test(
    'changing providers or clearing data while a review is in flight discards late results',
    () async {
      for (final action in ['switch', 'reset', 'off', 'cancel', 'clear']) {
        final c = StreamController<String>();
        final req = Review(c.stream);
        final m =
            Companion(FakeDevice(), newRequest: () => req)
              ..configure(base, 'model', 'test')
              ..setMemoryMode(MemoryMode.review);
        m.chat.turns.add(const Exchange(plan, 'ok'));
        final old = m.chat;
        final f = m.reviewMemories();
        expect(m.reviewing, true);
        switch (action) {
          case 'switch':
            m.configure('https://b.example', 'new', 'other');
          case 'reset':
            m.resetAll();
          case 'off':
            m.setMemoryMode(MemoryMode.off);
          case 'cancel':
            m.cancelReview();
          case 'clear':
            m.clearChat();
        }
        c.add(result);
        await c.close();
        await f;
        expect(req.cancelled, true);
        expect(m.reviewing, false);
        expect(old.memory.pending, isEmpty);
        expect(m.chat.memory.pending, isEmpty);
      }
    },
  );
  test('malformed output cannot replace existing notes or facts', () async {
    final m =
        Companion(
            FakeDevice(),
            newRequest: () => Review(Stream.value('bad json')),
          )
          ..configure(base, 'model', 'test')
          ..setMemoryMode(MemoryMode.review)
          ..setNotes('我的备注');
    m.chat.turns.add(const Exchange(plan, 'ok'));
    await m.reviewMemories();
    expect(m.reviewMessage, contains('无法解析'));
    expect(m.chat.notes, '我的备注');
    expect(m.chat.memory.pending, isEmpty);
  });
  testWidgets(
    'review requires explicit confirmation and shows only matched quotes',
    (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = const Size(360, 700);
      addTearDown(t.view.resetDevicePixelRatio);
      addTearDown(t.view.resetPhysicalSize);
      final req = Review();
      final m =
          Companion(FakeDevice(), newRequest: () => req)
            ..configure(base, 'model', 'test')
            ..setMemoryMode(MemoryMode.review)
            ..setLook(reduced: true);
      m.chat.turns.add(const Exchange(plan, '好呀'));
      await t.pumpWidget(HerApp(m));
      Future<void> tap(Finder f) async {
        await t.ensureVisible(f);
        await t.pumpAndSettle();
        await t.tap(f);
        await t.pumpAndSettle();
      }

      await tap(find.text('文字聊天'));
      await tap(find.byTooltip('记忆'));
      await tap(find.text('AI 整理近期对话'));
      expect(req.sent, isNull);
      expect(find.textContaining('额外调用一次'), findsOneWidget);
      await tap(find.text('取消'));
      expect(req.sent, isNull);
      await tap(find.text('AI 整理近期对话'));
      await tap(find.text('开始整理'));
      expect(req.sent, isNotNull);
      expect(find.text('计划 · $plan'), findsOneWidget);
      expect(find.text('习惯 · $habit'), findsNothing);
      expect(m.chat.memory.saved, isEmpty);
      await tap(find.byTooltip('记住'));
      expect(m.chat.memory.saved.single.value, plan);
      expect(t.takeException(), isNull);
    },
  );
}
