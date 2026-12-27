import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import 'companion.dart';
import 'memory.dart';
import 'orb.dart';
import 'voice.dart';

Future<bool> confirm(
  BuildContext context,
  String title,
  String text,
  String ok,
) async {
  return await showDialog<bool>(
        context: context,
        builder:
            (dialog) => AlertDialog(
              scrollable: true,
              title: Text(title),
              content: Text(text),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialog, false),
                  child: const Text('取消'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(dialog, true),
                  child: Text(ok),
                ),
              ],
            ),
      ) ??
      false;
}

Future<T?> sheet<T>(
  BuildContext context,
  Companion m,
  String title,
  Widget Function(BuildContext) content,
) {
  return showModalBottomSheet<T>(
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: Colors.transparent,
    context: context,
    barrierColor: const Color(0x77050307),
    builder:
        (ctx) => BackdropFilter(
          filter: ui.ImageFilter.blur(sigmaX: 10, sigmaY: 10),
          child: ListenableBuilder(
            listenable: m,
            builder: (_, child) {
              final c = looks[m.tone];
              return Padding(
                padding: EdgeInsets.only(
                  bottom: MediaQuery.viewInsetsOf(ctx).bottom,
                ),
                child: Container(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.center,
                      colors: [
                        Color.alphaBlend(
                          c.glow.withValues(alpha: .08),
                          c.panel,
                        ),
                        c.panel,
                      ],
                    ),
                    borderRadius: const BorderRadius.vertical(
                      top: Radius.circular(30),
                    ),
                    border: Border.all(color: Colors.white10),
                  ),
                  child: SafeArea(
                    top: false,
                    child: SingleChildScrollView(
                      padding: const EdgeInsets.fromLTRB(22, 12, 22, 24),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Center(
                            child: Container(
                              height: 4,
                              width: 38,
                              decoration: BoxDecoration(
                                color: Colors.white24,
                                borderRadius: BorderRadius.circular(2),
                              ),
                            ),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  title,
                                  style: const TextStyle(
                                    fontSize: 21,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ),
                              IconButton.filledTonal(
                                tooltip: '关闭',
                                onPressed: () => Navigator.pop(ctx),
                                style: IconButton.styleFrom(
                                  backgroundColor: Colors.white10,
                                  foregroundColor: Colors.white,
                                ),
                                icon: const Icon(Icons.close_rounded, size: 20),
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          content(ctx),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            },
          ),
        ),
  );
}

class _Choice extends StatelessWidget {
  final String title;
  final String? detail;
  final bool chosen;
  final VoidCallback select;
  final Look? sample;
  const _Choice(
    this.title,
    this.chosen,
    this.select, {
    this.detail,
    this.sample,
  });
  @override
  Widget build(BuildContext context) {
    final color = Theme.of(context).colorScheme.primary;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        shape: RoundedRectangleBorder(
          side: BorderSide(
            color: chosen ? color.withValues(alpha: .52) : Colors.white12,
          ),
          borderRadius: BorderRadius.circular(18),
        ),
        color:
            chosen
                ? color.withValues(alpha: .06)
                : Colors.white.withValues(alpha: .018),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: select,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                if (sample != null) ...[
                  Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      gradient: RadialGradient(
                        center: const Alignment(-.27, -.32),
                        radius: .8,
                        colors: [
                          sample!.cream,
                          sample!.glow,
                          sample!.background,
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 14),
                ],
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w500,
                          color: chosen ? color : Colors.white,
                        ),
                      ),
                      if (detail != null) ...[
                        const SizedBox(height: 5),
                        Text(
                          detail!,
                          maxLines: 3,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13,
                            height: 1.6,
                            color: Colors.white70,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(width: 12),
                Icon(
                  chosen ? Icons.check_circle : Icons.circle_outlined,
                  size: 21,
                  color: chosen ? color : Colors.white30,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

Future<void> appearance(BuildContext context, Companion m) => sheet<void>(
  context,
  m,
  '光球外观',
  (ctx) => Column(
    children: [
      for (final (i, c) in looks.indexed)
        _Choice(c.name, m.tone == i, () {
          m.setLook(color: i);
          Navigator.pop(ctx);
        }, sample: c),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: const Text('减少动态效果'),
        value: m.quiet,
        onChanged: (v) => m.setLook(reduced: v),
      ),
    ],
  ),
);

Future<void> personas(BuildContext context, Companion m) async {
  final edit = await sheet<bool>(
    context,
    m,
    '小雪的人格',
    (ctx) => Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text.rich(
          TextSpan(
            children: [
              TextSpan(
                text: '你    ',
                style: TextStyle(color: looks[m.tone].accent),
              ),
              const TextSpan(text: '今天忙了一整天，有点累。'),
            ],
          ),
        ),
        const SizedBox(height: 18),
        for (final (i, p)
            in [...presets, if (m.custom != null) m.custom!].indexed)
          _Choice(p.name, i == m.selected, () {
            if (i != m.selected) m.select(i);
            Navigator.pop(ctx);
          }, detail: p.sample.isEmpty ? p.style : p.sample),
        OutlinedButton.icon(
          style: OutlinedButton.styleFrom(minimumSize: const Size(0, 54)),
          onPressed: () => Navigator.pop(ctx, true),
          icon: Icon(m.custom == null ? Icons.add : Icons.edit_outlined),
          label: Text(m.custom == null ? '自定义人格' : '编辑自定义人格'),
        ),
        if (m.busy || m.call)
          const Padding(
            padding: EdgeInsets.only(top: 12),
            child: Text(
              '切换人格会结束当前回复或通话。',
              style: TextStyle(color: Colors.white60),
            ),
          ),
      ],
    ),
  );
  if (edit == true && context.mounted) {
    await sheet<void>(
      context,
      m,
      '自定义人格',
      (_) => _Editor(m, kind: _Kind.persona),
    );
  }
}

Future<void> settings(BuildContext context, Companion m) =>
    sheet<void>(context, m, '模型设置', (_) => _Editor(m, kind: _Kind.model));
Future<void> voices(BuildContext context, Companion m) async {
  await sheet<void>(context, m, '小雪的声音', (_) => _Voices(m));
  m.stopPreview();
}

Future<void> memory(BuildContext context, Companion m) async {
  await sheet<void>(context, m, '小雪的记忆', (_) => _Editor(m, kind: _Kind.notes));
  m.cancelReview();
}

enum _Kind { model, persona, notes }

class _Editor extends StatefulWidget {
  final Companion m;
  final _Kind kind;
  const _Editor(this.m, {required this.kind});
  @override
  State<_Editor> createState() => _EditorState();
}

class _EditorState extends State<_Editor> {
  Companion get m => widget.m;
  late final List<TextEditingController> fields;
  String? error;
  bool visible = false;
  @override
  void initState() {
    super.initState();
    final p = m.custom;
    fields =
        (switch (widget.kind) {
          _Kind.model => [m.base, m.model, ''],
          _Kind.persona => [
            p?.name ?? '',
            p?.style ?? '',
            p?.hello ?? '',
            p?.sample ?? '',
          ],
          _Kind.notes => [m.chat.notes],
        }).map((s) => TextEditingController(text: s)).toList();
  }

  @override
  void dispose() {
    for (final c in fields) {
      c.dispose();
    }
    super.dispose();
  }

  Widget field(
    int i,
    String label,
    String hint, {
    int lines = 1,
    int? max,
    bool secret = false,
  }) {
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: TextField(
        controller: fields[i],
        autocorrect: false,
        enableSuggestions: !secret,
        enableIMEPersonalizedLearning: !secret,
        obscureText: secret && !visible,
        maxLines: lines,
        maxLength: max,
        keyboardType: widget.kind == _Kind.model ? TextInputType.url : null,
        decoration: InputDecoration(
          labelText: label,
          hintText: hint,
          floatingLabelBehavior: FloatingLabelBehavior.always,
          suffixIcon:
              secret
                  ? IconButton(
                    onPressed: () => setState(() => visible = !visible),
                    tooltip: visible ? '隐藏' : '显示',
                    icon: Icon(
                      visible
                          ? Icons.visibility_off_outlined
                          : Icons.visibility_outlined,
                    ),
                  )
                  : null,
        ),
      ),
    );
  }

  Widget hint(String label) => Text(
    label,
    style: const TextStyle(fontSize: 13, height: 1.55, color: Colors.white70),
  );

  void save() {
    final v = fields.map((c) => c.text.trim()).toList();
    try {
      switch (widget.kind) {
        case _Kind.model:
          m.configure(v[0], v[1], v[2]);
        case _Kind.persona:
          if (v[0].isEmpty || v[1].isEmpty) {
            throw const FormatException('请填写名称和性格。');
          }
          if (presets.any((p) => p.name == v[0])) {
            throw const FormatException('请换一个和预设不同的名称。');
          }
          m.setCustom(
            Persona(v[0], v[1], v[2].isEmpty ? '今天想聊点什么？' : v[2], v[3]),
          );
        case _Kind.notes:
          m.setNotes(v[0]);
      }
      Navigator.pop(context);
    } on FormatException catch (e) {
      setState(() => error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      if (widget.kind == _Kind.model) ...[
        hint(
          '支持 OpenAI 兼容的 Chat Completions 接口。填写服务商提供的 HTTPS 地址，可带 /chat/completions。',
        ),
        field(0, 'API 地址', 'https://…/v1'),
        field(1, '模型名称', '填写服务商列出的完整模型 ID'),
        field(
          2,
          'API Key',
          m.ready ? '已保存，同一地址留空可沿用' : '仅在此手机上配置',
          secret: true,
        ),
        const SizedBox(height: 12),
        hint(
          '服务商会收到当前输入、近期对话、人格和已保存的记忆，可能产生费用。切换地址需重填密钥，历史和记忆按地址隔离。保存将停止本轮回复。',
        ),
      ] else if (widget.kind == _Kind.persona) ...[
        hint('切换风格保留原有聊天记录和记忆。'),
        field(0, '人格名称', '例如，细腻坦率', max: 10),
        field(1, '性格与表达习惯', '先听我把话说完，再给自己的看法。', lines: 4, max: 600),
        field(2, '见面时说（选填）', '今天想聊点什么？', max: 24),
        field(3, '预览台词（选填）', '回应「今天忙了一整天，有点累。」', lines: 2, max: 60),
      ] else ...[
        _Memories(m),
        const SizedBox(height: 18),
        hint('手动备注和已保存的记忆会随对话发送给当前服务商。清空备注并保存可删除备注。'),
        field(0, '手动备注', '例如，我周五要做汇报。', lines: 3, max: 1200),
      ],
      if (error != null)
        Text(
          error!,
          style: TextStyle(color: Theme.of(context).colorScheme.error),
        ),
      const SizedBox(height: 18),
      FilledButton(
        onPressed: save,
        child: Text(widget.kind == _Kind.persona ? '保存并使用' : '保存'),
      ),
      if (widget.kind == _Kind.persona && m.custom != null)
        TextButton(
          onPressed: () async {
            if (await confirm(context, '删除自定义人格？', '现有的对话和记忆会保留。', '删除') &&
                context.mounted) {
              m.setCustom(null);
              Navigator.pop(context);
            }
          },
          child: const Text('删除自定义人格'),
        ),
      if (widget.kind == _Kind.model && m.ready)
        TextButton(
          onPressed: () async {
            if (await confirm(
                  context,
                  '移除密钥？',
                  '保留当前会话。再次使用此服务需要重新填写密钥。',
                  '移除',
                ) &&
                context.mounted) {
              m.forgetKey();
              Navigator.pop(context);
            }
          },
          child: const Text('移除已保存的密钥'),
        ),
      if (widget.kind == _Kind.model)
        TextButton(
          onPressed: () async {
            if (await confirm(
                  context,
                  '清空本机全部数据？',
                  '删除所有接口的聊天记录、记忆、人格设置和密钥。此操作无法撤销。',
                  '全部清除',
                ) &&
                context.mounted) {
              m.resetAll();
              Navigator.pop(context);
            }
          },
          child: const Text(
            '清空本机全部数据',
            style: TextStyle(color: Color(0xffffaba0)),
          ),
        ),
    ],
  );
}

class _Memories extends StatelessWidget {
  const _Memories(this.m);
  final Companion m;

  @override
  Widget build(BuildContext context) {
    final book = m.chat.memory;
    final accent = looks[m.tone].accent;
    Widget section(String text) => Padding(
      padding: const EdgeInsets.only(top: 16, bottom: 6),
      child: Text(
        text,
        style: TextStyle(color: accent, fontWeight: FontWeight.w600),
      ),
    );
    Widget row(Fact fact, {bool review = false}) {
      final old = book.previous(fact);
      return Container(
        padding: const EdgeInsets.only(left: 12, right: 2),
        margin: const EdgeInsets.only(top: 6),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(14),
          color: Colors.white.withValues(alpha: .055),
        ),
        child: Row(
          children: [
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(fact.description),
                    if (review && old != null)
                      Text(
                        '替换「${old.description}」',
                        style: const TextStyle(
                          fontSize: 12,
                          color: Colors.white60,
                        ),
                      ),
                  ],
                ),
              ),
            ),
            if (review)
              IconButton(
                tooltip: '记住',
                onPressed: book.canSave(fact) ? () => m.remember(fact) : null,
                icon: const Icon(Icons.check_rounded),
                color: accent,
              ),
            IconButton(
              tooltip: review ? '忽略' : '删除记忆',
              onPressed: () async {
                if (review ||
                    await confirm(
                      context,
                      '删除这条记忆？',
                      '小雪将不再单独引用「${fact.description}」。聊天记录和手动备注可能仍含有这条信息。',
                      '删除',
                    )) {
                  if (context.mounted) m.forget(fact);
                }
              },
              icon: Icon(
                review ? Icons.close_rounded : Icons.delete_outline_rounded,
                size: 21,
              ),
              color: Colors.white70,
            ),
          ],
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('从新对话中整理称呼和喜好', style: TextStyle(fontSize: 15)),
        const SizedBox(height: 10),
        SegmentedButton<MemoryMode>(
          showSelectedIcon: false,
          style: SegmentedButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 3),
            selectedBackgroundColor: accent,
            selectedForegroundColor: looks[m.tone].background,
          ),
          segments: [
            for (final mode in MemoryMode.values)
              ButtonSegment(
                value: mode,
                label: Text(mode.label, textAlign: TextAlign.center),
              ),
          ],
          selected: {book.mode},
          onSelectionChanged: (values) => m.setMemoryMode(values.single),
        ),
        const SizedBox(height: 10),
        Text(
          switch (book.mode) {
            MemoryMode.off => '关闭后会清空待确认内容。已保存的记忆仍会使用，可逐条删除。',
            MemoryMode.review => '手机会从“叫我小林”“我喜欢咖啡”这类短句里提取建议。点 ✓ 后才作为记忆使用。',
            MemoryMode.automatic =>
              '手机会直接保存识别出的称呼和喜好。新称呼或同一事物的相反偏好会替换旧值，请留意误记。',
          },
          style: const TextStyle(
            fontSize: 13,
            height: 1.55,
            color: Colors.white70,
          ),
        ),
        if (book.mode != MemoryMode.off) ...[
          const SizedBox(height: 10),
          OutlinedButton.icon(
            icon: Icon(
              m.reviewing ? Icons.stop_rounded : Icons.auto_awesome_outlined,
              size: 18,
            ),
            label: Text(m.reviewing ? '停止整理' : 'AI 整理近期对话'),
            onPressed:
                m.reviewing
                    ? m.cancelReview
                    : m.busy ||
                        m.reviewInputs.isEmpty ||
                        book.pending.length >= MemoryBook.limit
                    ? null
                    : () async {
                      final sources = m.reviewInputs;
                      final yes = await confirm(
                        context,
                        '整理近期对话？',
                        '将以下 ${sources.length} 条原话发送至 ${Uri.parse(m.base).host}，额外调用一次当前模型，可能产生费用。结果需要逐条确认。\n\n${sources.join('\n\n')}',
                        '开始整理',
                      );
                      if (yes && context.mounted) await m.reviewMemories();
                    },
          ),
          Text(
            m.reviewMessage.isNotEmpty
                ? m.reviewMessage
                : '从最近 6 轮里挑选习惯、计划和近况。点击后先预览原话，确认才会调用模型。',
            style: const TextStyle(
              fontSize: 12,
              color: Colors.white70,
              height: 1.5,
            ),
          ),
        ],
        if (book.pending.isNotEmpty) ...[
          section('待确认 · ${book.pending.length}'),
          if (book.pending.any((item) => !book.canSave(item)))
            const Text('记忆已满，请先删除一条再添加。'),
          for (final fact in book.pending) row(fact, review: true),
        ],
        if (book.saved.isNotEmpty) ...[
          section('已保存 · ${book.saved.length} / ${MemoryBook.limit}'),
          for (final fact in book.saved) row(fact),
        ],
      ],
    );
  }
}

class _Voices extends StatefulWidget {
  const _Voices(this.model);
  final Companion model;

  @override
  State<_Voices> createState() => _VoicesState();
}

class _VoicesState extends State<_Voices> {
  Companion get m => widget.model;
  late Voice selected = m.voice;
  late bool headset = m.headsetMode;
  final keyInput = TextEditingController();
  String? error;

  @override
  void dispose() {
    keyInput.dispose();
    super.dispose();
  }

  Future<void> preview() async {
    if (m.previewing) {
      m.stopPreview();
      return;
    }
    setState(() => error = null);
    try {
      await m.preview(selected, keyInput.text);
    } catch (e) {
      if (mounted) {
        setState(
          () =>
              error = switch (e) {
                FormatException e => e.message,
                VoiceError e => e.message,
                _ => '试听失败，请检查中文语音服务或网络。',
              },
        );
      }
    }
  }

  void save() {
    try {
      m.configureVoice(selected, keyInput.text, headset);
      Navigator.pop(context);
    } on FormatException catch (e) {
      setState(() => error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cloud = selected != Voice.system;
    const small = TextStyle(color: Colors.white70, height: 1.55, fontSize: 13);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text('朗读音色', style: TextStyle(fontWeight: FontWeight.w600)),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            for (final voice in Voice.values)
              ChoiceChip(
                showCheckmark: false,
                label: Text(voice.label),
                selected: selected == voice,
                onSelected:
                    m.previewing
                        ? null
                        : (_) => setState(() {
                          selected = voice;
                          error = null;
                        }),
              ),
          ],
        ),
        const SizedBox(height: 14),
        if (cloud) ...[
          const Text(
            '硅基流动 · CosyVoice2',
            style: TextStyle(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 6),
          const Text(
            '试听和通话会将待朗读的文字发送到 api.siliconflow.cn，可能产生费用。请单独填写语音密钥。合成失败时通话会切回系统朗读。',
            style: small,
          ),
          const SizedBox(height: 12),
          TextField(
            controller: keyInput,
            enabled: !m.previewing,
            obscureText: true,
            autocorrect: false,
            enableSuggestions: false,
            enableIMEPersonalizedLearning: false,
            decoration: InputDecoration(
              labelText: '硅基流动 API Key',
              hintText: m.hasVoiceKey ? '已保存，留空沿用' : '仅用于语音合成',
              floatingLabelBehavior: FloatingLabelBehavior.always,
            ),
          ),
        ] else
          const Text('使用手机的中文语音服务，部分系统引擎可能联网。', style: small),
        const SizedBox(height: 8),
        if (m.hasVoiceKey)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed:
                  m.previewing
                      ? null
                      : () async {
                        if (await confirm(
                              context,
                              '移除语音密钥？',
                              '通话将切回系统朗读，聊天模型的密钥保持不变。',
                              '移除',
                            ) &&
                            mounted) {
                          m.forgetVoiceKey();
                          setState(() {
                            keyInput.clear();
                            selected = Voice.system;
                            error = null;
                          });
                        }
                      },
              child: const Text('移除语音密钥'),
            ),
          ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          value: headset,
          onChanged: (value) => setState(() => headset = value),
          title: const Text('耳机接话 · 实验功能', style: TextStyle(fontSize: 16)),
          subtitle: const Text(
            '连接耳机后，朗读时也使用麦克风。识别到你说话就停止回复。仅在佩戴耳机时开启，避免外放回声。',
            style: small,
          ),
        ),
        const SizedBox(height: 12),
        if (error != null)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: Text(
              error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
        Row(
          children: [
            Expanded(
              child: OutlinedButton.icon(
                style: OutlinedButton.styleFrom(minimumSize: const Size(0, 52)),
                icon: Icon(
                  m.previewing ? Icons.stop_rounded : Icons.play_arrow_rounded,
                ),
                onPressed: preview,
                label: Text(m.previewing ? '停止' : '试听'),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: FilledButton(onPressed: save, child: const Text('保存声音')),
            ),
          ],
        ),
      ],
    );
  }
}
