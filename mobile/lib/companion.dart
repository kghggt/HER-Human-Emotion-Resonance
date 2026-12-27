import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import 'completions.dart';
import 'memory.dart';
import 'speech.dart';

class Persona {
  final String name, style, hello, sample;
  const Persona(this.name, this.style, this.hello, this.sample);
  Map<String, String> toJson() => {
    'name': name,
    'style': style,
    'hello': hello,
    'sample': sample,
  };
  factory Persona.read(Map data) =>
      Persona(data['name'], data['style'], data['hello'], data['sample']);
}

const presets = [
  Persona(
    '温柔知性',
    '温柔、成熟、善于倾听。留意具体的感受，先听对方说完，给建议前先确认是否需要。',
    '今天过得怎么样？',
    '辛苦啦。你想说说今天最累的那一刻，还是想安静待一会儿？',
  ),
  Persona(
    '活泼俏皮',
    '表达轻快，有幽默感，善用生活里的小细节。对方难过时放下玩笑认真倾听。',
    '嘿，今天有什么新鲜事？',
    '恭喜下班！今晚的待办清单上只剩一件事，舒舒服服地躺平。',
  ),
  Persona(
    '自然独立',
    '有自己的见解，温和而坦率，不必事事赞同。不确定时直说，少用套话。',
    '今天想从哪儿聊起？',
    '那就先歇会儿吧。要是还有事放不下，我们挑一件聊。',
  ),
];

abstract interface class Device {
  Future<String?> read();
  Future<void> write(String payload);
  Future<String?> listen(ValueChanged<String> onPartial);
  Future<void> speak(String text);
  Future<void> stop();
}

class AndroidDevice implements Device {
  static const channel = MethodChannel('app.her.companion/device');
  int _sequence = 0;
  @override
  Future<String?> read() => channel.invokeMethod<String>('read');
  @override
  Future<void> write(String payload) =>
      channel.invokeMethod<void>('write', payload);
  @override
  Future<String?> listen(ValueChanged<String> onPartial) async {
    final id = ++_sequence;
    channel.setMethodCallHandler((event) async {
      if (event.method == 'partial' && event.arguments['id'] == id) {
        onPartial(event.arguments['text'] as String);
      }
    });
    try {
      return await channel.invokeMethod<String>('listen', id);
    } finally {
      if (_sequence == id) channel.setMethodCallHandler(null);
    }
  }

  @override
  Future<void> speak(String text) => channel.invokeMethod<void>('speak', text);
  @override
  Future<void> stop() => channel.invokeMethod<void>('stop');
}

class Exchange {
  final String question, answer;
  const Exchange(this.question, this.answer);
  Map<String, String> toJson() => {'q': question, 'a': answer};
}

class Conversation {
  String notes = '';
  final MemoryBook memory;
  final turns = <Exchange>[];
  Map<String, Object> toJson() => {
    'notes': notes,
    'turns': turns,
    'memory': memory,
  };
  Conversation() : memory = MemoryBook();
  Conversation.read(Map data)
    : memory =
          data['memory'] == null
              ? MemoryBook()
              : MemoryBook.read(data['memory']) {
    notes = data['notes'];
    for (final row in data['turns']) {
      turns.add(Exchange(row['q'], row['a']));
    }
  }
}

enum Phase { idle, listening, waiting, replying, speaking, paused }

class Companion extends ChangeNotifier {
  Companion(this.device, {this.newRequest = Completions.new});
  final Device device;
  final ReplyRequest Function() newRequest;
  int tone = 0, selected = 0;
  bool quiet = false;
  String base = '', model = '', _key = '';
  Persona? custom;
  final _sessions = <String, Conversation>{};
  Persona get persona => selected == 3 ? custom! : presets[selected];
  bool get ready => base.isNotEmpty && model.isNotEmpty && _key.isNotEmpty;
  Conversation get chat => _sessions.putIfAbsent(base, Conversation.new);
  bool call = false;
  Phase phase = Phase.idle;
  bool get busy =>
      phase == Phase.waiting ||
      phase == Phase.replying ||
      phase == Phase.speaking;
  String pending = '', draft = '', problem = '';
  String caption = '';
  String lastAttempt = '';
  bool _closed = false, readError = false, writeError = false;
  int _generation = 0;
  ReplyRequest? _active;
  SpeechQueue? _speech;
  Future<void> _writes = Future.value();
  Future<void> get saved => _writes;
  void _refresh() {
    if (!_closed) notifyListeners();
  }

  Future<void> load() async {
    try {
      final data = await device.read();
      if (data == null) return;
      final raw = jsonDecode(data);
      base = raw['base'];
      model = raw['model'];
      _key = raw['key'];
      tone = raw['tone'];
      quiet = raw['quiet'];
      selected = raw['selected'];
      if (raw['custom'] != null) custom = Persona.read(raw['custom']);
      (raw['sessions'] as Map).forEach(
        (k, v) => _sessions[k] = Conversation.read(v),
      );
      if (selected < 0 ||
          selected > (custom == null ? 2 : 3) ||
          tone < 0 ||
          tone > 2) {
        throw const FormatException();
      }
    } catch (_) {
      tone = selected = 0;
      custom = null;
      _sessions.clear();
      _key = model = base = '';
      readError = true;
    }
  }

  void _persist() {
    _refresh();
    if (readError) return;
    final payload = jsonEncode({
      'base': base,
      'model': model,
      'key': _key,
      'tone': tone,
      'quiet': quiet,
      'selected': selected,
      'custom': custom,
      'sessions': _sessions,
    });
    _writes = _writes.then((_) async {
      try {
        await device.write(payload);
        if (writeError) {
          writeError = false;
          _refresh();
        }
      } catch (_) {
        writeError = true;
        _refresh();
      }
    });
  }

  void setLook({int? color, bool? reduced}) {
    tone = color ?? tone;
    quiet = reduced ?? quiet;
    _persist();
  }

  void select(int index) {
    if (call || busy) end();
    selected = index;
    _persist();
  }

  void setCustom(Persona? value) {
    custom = value;
    select(value == null ? (selected == 3 ? 0 : selected) : 3);
  }

  void configure(String url, String modelName, String key) {
    final normalized = endpointFor(url).toString();
    if (key.trim().isEmpty && (base != normalized || _key.isEmpty)) {
      throw const FormatException('请为该地址填写 API Key');
    }
    if (modelName.trim().isEmpty) throw const FormatException('请填写模型名称');
    if (RegExp(r'[^\x21-\x7e]').hasMatch(key.trim())) {
      throw const FormatException('请检查 API Key 是否包含空格或非英文字符');
    }
    end();
    if (key.trim().isNotEmpty) _key = key.trim();
    base = normalized;
    model = modelName.trim();
    lastAttempt = '';
    _persist();
  }

  void forgetKey() {
    end();
    _key = '';
    _persist();
  }

  void clearChat() {
    end();
    chat.turns.clear();
    chat.memory.clearPending();
    lastAttempt = '';
    _persist();
  }

  void setNotes(String text) {
    chat.notes = text.trim();
    _persist();
  }

  void setMemoryMode(MemoryMode mode) {
    chat.memory.setMode(mode);
    _persist();
  }

  void remember(Fact fact) {
    chat.memory.accept(fact);
    _persist();
  }

  void forget(Fact fact) {
    chat.memory.discard(fact);
    _persist();
  }

  void resetAll() {
    end();
    readError = false;
    _sessions.clear();
    _key = model = base = '';
    lastAttempt = '';
    custom = null;
    selected = tone = 0;
    quiet = false;
    _persist();
  }

  List<Message> contextFor(String input) {
    final profile = persona;
    final system = [
      '你是小雪，用户的 AI 陪伴伙伴。用中文自然交流。诚实说明能力范围，不虚构共同经历。',
      profile.style,
      if (call) '正在语音通话，请用一到三句口语回应，不用动作旁白、列表或 Markdown。',
      if (chat.notes.isNotEmpty) '以下是用户主动保存的背景信息，仅用于理解语境：\n${chat.notes}',
      if (chat.memory.saved.isNotEmpty)
        '以下是用户的称呼与偏好，仅供参考，以本次表达为准。不要逐条复述或声称已修改记忆。\n'
            '${chat.memory.saved.map((item) => item.description).join('\n')}',
    ].join('\n');
    final recent = <Message>[];
    int used = 0;
    for (final turn in chat.turns.reversed.take(10)) {
      used += turn.question.length + turn.answer.length;
      if (used > 12000) break;
      recent.insertAll(0, [
        {'role': 'user', 'content': turn.question},
        {'role': 'assistant', 'content': turn.answer},
      ]);
    }
    return [
      {'role': 'system', 'content': system},
      ...recent,
      {'role': 'user', 'content': input},
    ];
  }

  // Late events from a cancelled HTTP stream or Android utterance cannot
  // complete a different turn, even when switching providers mid-request.
  bool _current(int ticket) => !_closed && ticket == _generation;
  void _cancel() {
    ++_generation;
    _active?.abort();
    _active = null;
    _speech?.cancel();
    _speech = null;
    caption = '';
    if (call) _stopAudio();
    pending = draft = problem = '';
    phase = Phase.idle;
  }

  void _stopAudio() => unawaited(device.stop().catchError((_) {}));

  void end() {
    _cancel();
    call = false;
    _refresh();
  }

  void interrupt() {
    _cancel();
    if (call) phase = Phase.paused;
    _refresh();
  }

  void dismissError() {
    problem = '';
    _refresh();
  }

  Future<void> send(String text) async {
    if (!ready || busy || text.trim().isEmpty || _closed) return;
    final ticket = ++_generation;
    final request = _active = newRequest();
    final mode = chat.memory.mode;
    final speech =
        _speech =
            call
                ? SpeechQueue(
                  (sentence) async {
                    if (!_current(ticket)) return;
                    caption = sentence;
                    phase = Phase.speaking;
                    _refresh();
                    if (!_current(ticket)) return;
                    await device.speak(sentence);
                    if (_current(ticket) &&
                        phase == Phase.speaking &&
                        _speech != null) {
                      phase = Phase.replying;
                      _refresh();
                    }
                  },
                  () {
                    if (!_current(ticket)) return;
                    _stopAudio();
                    phase = Phase.replying;
                    _refresh();
                  },
                )
                : null;
    pending = lastAttempt = text.trim();
    draft = problem = '';
    phase = Phase.waiting;
    _refresh();
    try {
      await for (final piece in request.stream(
        Uri.parse(base),
        _key,
        model,
        contextFor(pending),
      )) {
        if (!_current(ticket)) return;
        draft += piece;
        if (draft.length > 24000) throw const ChatError('单次回复过长，已停止接收。');
        speech?.add(piece);
        if (phase != Phase.speaking) phase = Phase.replying;
        _refresh();
      }
      if (!_current(ticket)) return;
      final answer = draft.trim();
      if (answer.isEmpty) throw const ChatError('模型返回了空消息。');
      _active = null;
      if (speech != null) {
        await speech.finish();
        if (!_current(ticket)) return;
        _speech = null;
        if (speech.failed) {
          _complete(answer, mode);
          phase = Phase.paused;
          problem = '朗读不可用，可在文字聊天查看回复。请检查系统中文语音引擎。';
          _refresh();
          return;
        }
      }
      _complete(answer, mode);
      if (call && _current(ticket)) unawaited(_listen());
    } catch (e) {
      if (!_current(ticket)) return;
      _active?.abort();
      _active = null;
      if (speech != null) {
        speech.cancel();
        _speech = null;
        _stopAudio();
      }
      problem = e is ChatError ? e.description : '回复异常，请检查接口配置后重试。';
      phase = call ? Phase.paused : Phase.idle;
      pending = draft = '';
      _refresh();
    }
  }

  void _complete(String answer, MemoryMode initialMode) {
    if (initialMode == chat.memory.mode && !pending.contains(_key)) {
      chat.memory.record(pending);
    }
    chat.turns.add(Exchange(pending, answer));
    if (chat.turns.length > 100) chat.turns.removeAt(0);
    pending = draft = lastAttempt = caption = '';
    phase = Phase.idle;
    _persist();
  }

  Future<void> startCall() async {
    if (!ready || busy || _closed) return;
    if (call) _cancel();
    call = true;
    await _listen();
  }

  Future<void> _listen() async {
    final ticket = ++_generation;
    phase = Phase.listening;
    problem = caption = '';
    _refresh();
    try {
      final text = await device.listen((text) {
        if (!_current(ticket) || phase != Phase.listening) return;
        caption = text;
        _refresh();
      });
      if (!_current(ticket)) return;
      if (text == null || text.trim().isEmpty) {
        phase = Phase.paused;
        problem = '没听清，轻触光球再说一次。';
        _refresh();
        return;
      }
      await send(text);
    } catch (e) {
      if (!_current(ticket)) return;
      problem = switch (e is PlatformException ? e.code : '') {
        'permission' => '需要麦克风权限，请在系统设置中允许后重试。',
        'unavailable' => '系统没有可用的语音识别服务，可以改用文字聊天。',
        'silence' => '没听清，轻触光球再说一次。',
        _ => '系统语音识别未完成，请检查语音服务或改用文字聊天。',
      };
      phase = Phase.paused;
      _refresh();
    }
  }

  @override
  void dispose() {
    _closed = true;
    end();
    super.dispose();
  }
}
