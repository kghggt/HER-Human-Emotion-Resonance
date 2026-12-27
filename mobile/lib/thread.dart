import 'package:flutter/material.dart';
import 'companion.dart';
import 'orb.dart';
import 'panels.dart';

class ThreadPage extends StatefulWidget {
  final Companion model;
  const ThreadPage(this.model, {super.key});
  @override
  State<ThreadPage> createState() => _ThreadPageState();
}

class _ThreadPageState extends State<ThreadPage> {
  final input = TextEditingController();
  final scroll = ScrollController();
  Companion get m => widget.model;
  @override
  void dispose() {
    input.dispose();
    scroll.dispose();
    super.dispose();
  }

  Future<void> configure() async {
    final prior = m.base;
    await settings(context, m);
    if (mounted && prior.isNotEmpty && prior != m.base) input.clear();
  }

  Future<void> submit() async {
    if (m.busy) return;
    if (!m.ready) {
      await configure();
      return;
    }
    final text = input.text.trim();
    if (text.isEmpty) return;
    input.clear();
    if (scroll.hasClients) scroll.jumpTo(0);
    await m.send(text);
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: m,
    builder: (context, _) {
      final c = looks[m.tone];
      final count = m.chat.turns.length;
      Widget bubble(String text, {bool user = false}) => Align(
        alignment: user ? Alignment.centerRight : Alignment.centerLeft,
        child: Container(
          constraints: BoxConstraints(
            maxWidth: MediaQuery.sizeOf(context).width * .79,
          ),
          decoration: BoxDecoration(
            color: user ? c.cream : c.panel,
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(21),
              topRight: const Radius.circular(21),
              bottomLeft: Radius.circular(user ? 21 : 5),
              bottomRight: Radius.circular(user ? 5 : 21),
            ),
          ),
          margin: const EdgeInsets.only(bottom: 14),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          child: SelectableText(
            text,
            style: TextStyle(
              fontSize: 16,
              height: 1.55,
              color: user ? c.background : Colors.white,
            ),
          ),
        ),
      );
      return Scaffold(
        appBar: AppBar(
          title: InkWell(
            onTap: () => personas(context, m),
            child: Column(
              children: [
                const Text('小雪', style: TextStyle(fontSize: 17)),
                Text(
                  m.persona.name,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: c.accent, fontSize: 12),
                ),
              ],
            ),
          ),
          actions: [
            IconButton(
              onPressed: m.ready ? () => memory(context, m) : configure,
              tooltip: '记忆',
              icon: Badge(
                isLabelVisible: m.chat.memory.pending.isNotEmpty,
                backgroundColor: c.accent,
                child: const Icon(Icons.bookmark_border_rounded),
              ),
            ),
            IconButton(
              onPressed: configure,
              tooltip: '模型设置',
              icon: const Icon(Icons.tune_rounded),
            ),
            PopupMenuButton<String>(
              onSelected: (_) async {
                if (await confirm(
                  context,
                  '清除当前对话？',
                  '删除这个 API 地址的聊天记录和待确认内容。已保存的记忆会保留。',
                  '清除',
                )) {
                  m.clearChat();
                  if (mounted) input.clear();
                }
              },
              itemBuilder:
                  (_) => [
                    const PopupMenuItem(value: 'clear', child: Text('清除当前对话')),
                  ],
            ),
          ],
        ),
        body: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 720),
              child: Column(
                children: [
                  if (!m.ready)
                    ListTile(
                      onTap: configure,
                      leading: Icon(Icons.key_outlined, color: c.accent),
                      title: const Text('配置模型后开始对话'),
                      subtitle: const Text('填写服务地址、模型名称和 API Key'),
                      trailing: const Icon(Icons.chevron_right),
                    ),
                  Expanded(
                    child:
                        count == 0 && !m.busy
                            ? Center(
                              child: SingleChildScrollView(
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    SizedBox.square(
                                      dimension: 120,
                                      child: Orb(
                                        phase: Phase.idle,
                                        tone: m.tone,
                                        quiet: true,
                                      ),
                                    ),
                                    Padding(
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 24,
                                      ),
                                      child: Text(
                                        m.persona.hello,
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(fontSize: 20),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            )
                            : ListView.builder(
                              controller: scroll,
                              reverse: true,
                              padding: const EdgeInsets.fromLTRB(16, 16, 16, 2),
                              itemCount: count + (m.busy ? 1 : 0),
                              itemBuilder: (ctx, i) {
                                final inProgress = m.busy && i == 0;
                                final turn =
                                    inProgress
                                        ? Exchange(
                                          m.pending,
                                          m.draft.isEmpty ? '正在想…' : m.draft,
                                        )
                                        : m.chat.turns[count -
                                            1 -
                                            i +
                                            (m.busy ? 1 : 0)];
                                return Column(
                                  children: [
                                    bubble(turn.question, user: true),
                                    bubble(turn.answer),
                                  ],
                                );
                              },
                            ),
                  ),
                  if (m.problem.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(left: 18, right: 8),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              m.problem,
                              style: const TextStyle(color: Color(0xffffb6ab)),
                            ),
                          ),
                          if (m.lastAttempt.isNotEmpty)
                            TextButton(
                              onPressed: () => m.send(m.lastAttempt),
                              child: const Text('重试'),
                            ),
                          IconButton(
                            onPressed: m.dismissError,
                            icon: const Icon(Icons.close_rounded),
                          ),
                        ],
                      ),
                    ),
                  if (m.writeError || m.readError)
                    const Text(
                      '本地存储异常，请回到首页处理。',
                      style: TextStyle(color: Color(0xffffaaa0)),
                    ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(14, 10, 14, 14),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Expanded(
                          child: TextField(
                            controller: input,
                            minLines: 1,
                            maxLines: 3,
                            maxLength: 4000,
                            keyboardType: TextInputType.multiline,
                            textInputAction: TextInputAction.send,
                            onSubmitted: (_) => submit(),
                            decoration: InputDecoration(
                              counterText: '',
                              hintText: '和小雪说点什么…',
                              filled: true,
                              fillColor: c.panel,
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        IconButton.filled(
                          tooltip: m.busy ? '停止回复' : '发送',
                          style: IconButton.styleFrom(
                            minimumSize: const Size.square(52),
                          ),
                          onPressed: m.busy ? m.interrupt : submit,
                          icon: Icon(
                            m.busy
                                ? Icons.stop_rounded
                                : Icons.arrow_upward_rounded,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    },
  );
}
