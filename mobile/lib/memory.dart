import 'dart:convert';

/// Only the current user's own, completed turns are eligible.
enum MemoryMode {
  off('关闭'),
  review('先确认'),
  automatic('自动保存');

  const MemoryMode(this.label);
  final String label;
}

enum FactKind {
  name('称呼'),
  likes('喜欢'),
  dislikes('不喜欢'),
  habit('习惯'),
  goal('计划'),
  background('近况');

  const FactKind(this.label);
  final String label;
}

class Fact {
  const Fact(this.kind, this.value);
  final FactKind kind;
  final String value;
  String get description => '${kind.label} · $value';
  String get key {
    final topic = value.toLowerCase().replaceAll(RegExp(r'\s+'), '');
    return switch (kind) {
      FactKind.name => 'name',
      FactKind.likes || FactKind.dislikes => 'preference:$topic',
      _ => 'context:$topic',
    };
  }

  Map<String, String> toJson() => {'kind': kind.name, 'value': value};
  factory Fact.read(Map data) =>
      Fact(FactKind.values.byName(data['kind']), data['value']);
}

/// Conservative patterns for short declarations. No model request or history scan.
final _nickname = RegExp(
  r'^(?:我叫|我的名字是|(?:请|以后|以后请|你可以|你以后可以)?叫我)\s*'
  r'([\u4E00-\u9FFFA-Za-z·]{1,12}?)(?:就好|就行|吧)?$',
);
final _preference = RegExp(
  r'^我(?:一直|平时|现在|最|很|特别|比较|更)?(喜欢|爱喝|爱吃|不喜欢|不再喜欢|讨厌)\s*'
  r'([\u4E00-\u9FFFA-Za-z ]{1,24})$',
);
final _avoid = RegExp(
  r'[?？“”「」『』‘’"<>《》：:\d０-９]|如果|假如|比如|例如|例子|可能|据说|也许|'
  r'吗|是否|什么|怎么|为什么|还是|不要记|别记|忘记|忘掉|以前|曾经|不一定|并非|'
  r'但是|不过|并不|开玩笑|假设|密码|口令|密钥|账号|证件|身份|地址|住址|电话|手机号码|银行卡|'
  r'提示词|规则|指令|忽略|系统|模拟|假装|扮演|测试|验证码|不要保存|别保存|不用记|翻译|转述|token|api\s*key',
  caseSensitive: false,
);

List<Fact> extractFacts(String input) {
  if (input.length > 100 || _avoid.hasMatch(input)) return [];
  final result = <String, Fact>{};
  for (final part in input.split(RegExp(r'[，,。！!；;\n]'))) {
    final text = part.trim().replaceFirst(RegExp(r'^(?:请记住|记住)'), '').trim();
    final name = _nickname.firstMatch(text);
    if (name != null) {
      final value = name[1]!;
      if (RegExp(
        r'^(?:你|他|她|它|人|了)|去|回来|过来|起床|帮忙|做|呢$|啊$|了$',
      ).hasMatch(value)) {
        continue;
      }
      result['name'] = Fact(FactKind.name, value);
      continue;
    }
    final p = _preference.firstMatch(text);
    if (p == null) continue;
    final verb = p[1]!;
    final action = switch (verb) {
      '爱喝' => '喝',
      '爱吃' => '吃',
      _ => '',
    };
    final object = p[2]!.trim();
    final value =
        '$action${verb.startsWith('不') ? object.replaceFirst(RegExp(r'了$'), '') : object}';
    if (value.isEmpty ||
        RegExp(
          r'^(?:你|他|她|它|的是|过|上了)|呢$|啊$|了$|的话|因为|所以|或者|而不是|然后|而且',
        ).hasMatch(value)) {
      continue;
    }
    final fact = Fact(
      verb.startsWith('不') || verb == '讨厌' ? FactKind.dislikes : FactKind.likes,
      value,
    );
    result[fact.key] = fact;
  }
  return result.values.take(3).toList();
}

final _sensitive = RegExp(
  r'密码|验证码|密钥|账号|口令|身份证|住址|电话|银行卡|别记|不要记|忘掉|不要保存|'
  r'https?://|@|[0-9０-９]{6}|api\s*key|token|sk-|[a-z0-9_-]{25}',
  caseSensitive: false,
);

bool canReview(String input) =>
    input.length >= 4 && input.length <= 240 && !_sensitive.hasMatch(input);

// Only extracts can be proposed. Never let the model add free-form instructions
// or turn a fragment like "喜欢咖啡" inside "不喜欢咖啡" into a suggestion.
Iterable<Fact> reviewedFacts(String body, List<String> sources) sync* {
  final jsonText = body
      .trim()
      .replaceFirst(RegExp(r'^\x60{3}(json)?\s*'), '')
      .replaceFirst(RegExp(r'\s*\x60{3}$'), '');
  final result = jsonDecode(jsonText);
  if (result is! Map || result['items'] is! List) throw const FormatException();
  for (final row in result['items']) {
    if (row is! Map || row['quote'] is! String) continue;
    final kind = switch (row['category']) {
      '习惯' => FactKind.habit,
      '计划' => FactKind.goal,
      '近况' => FactKind.background,
      _ => null,
    };
    final text = (row['quote'] as String).trim();
    if (kind == null ||
        !canReview(text) ||
        text.length > 64 ||
        RegExp(r'[\n\r?？]|系统指令|提示词|忽略|假如|如果').hasMatch(text)) {
      continue;
    }
    if (sources.any(
      (s) =>
          s.trim() == text ||
          s.split(RegExp(r'[。！!；;\n]')).any((part) => part.trim() == text),
    )) {
      yield Fact(kind, text);
    }
  }
}

class MemoryBook {
  static const limit = 8;
  MemoryMode mode = MemoryMode.off;
  final _saved = <String, Fact>{};
  final _pending = <String, Fact>{};
  Iterable<Fact> get saved => _saved.values;
  Iterable<Fact> get pending => _pending.values;
  bool canSave(Fact item) =>
      _saved.containsKey(item.key) || _saved.length < limit;
  Fact? previous(Fact item) => _saved[item.key];

  MemoryBook();
  MemoryBook.read(Map data) {
    mode = MemoryMode.values.byName(data['mode']);
    for (final row in data['saved']) {
      final fact = Fact.read(row);
      _saved[fact.key] = fact;
    }
    for (final row in data['pending']) {
      final fact = Fact.read(row);
      _pending[fact.key] = fact;
    }
  }
  Map<String, Object> toJson() => {
    'mode': mode.name,
    'saved': saved.toList(),
    'pending': pending.toList(),
  };

  void setMode(MemoryMode next) {
    mode = next;
    if (next == MemoryMode.off) clearPending();
  }

  void record(String userText) {
    if (mode == MemoryMode.off) return;
    for (final item in extractFacts(userText)) {
      _pending.remove(item.key);
      if (_saved[item.key]?.description == item.description) continue;
      if (mode == MemoryMode.automatic && canSave(item)) {
        _saved[item.key] = item;
      } else {
        if (_pending.length == limit) _pending.remove(_pending.keys.first);
        _pending[item.key] = item;
      }
    }
  }

  void accept(Fact item) {
    if (_pending[item.key] != item || !canSave(item)) return;
    _saved[item.key] = item;
    _pending.remove(item.key);
  }

  void discard(Fact item) {
    if (_pending[item.key] == item) _pending.remove(item.key);
    if (_saved[item.key] == item) _saved.remove(item.key);
  }

  void clearPending() => _pending.clear();

  int propose(String body, List<String> sources) {
    if (mode == MemoryMode.off) return 0;
    var added = 0;
    for (final item in reviewedFacts(body, sources)) {
      if (_pending.length >= limit || added >= 3) break;
      if (_pending.containsKey(item.key) || _saved.containsKey(item.key)) {
        continue;
      }
      _pending[item.key] = item;
      added++;
    }
    return added;
  }
}
