import 'dart:async';
import 'dart:convert';
import 'dart:io';

/// Accept either a base URL or the full chat-completions endpoint.
Uri endpointFor(String address) {
  final u = Uri.tryParse(address.trim());
  if (u == null ||
      !u.isScheme('https') ||
      u.host.isEmpty ||
      u.hasQuery ||
      u.hasFragment ||
      u.userInfo.isNotEmpty ||
      u.host.contains('{') ||
      address.contains(RegExp(r'\s|[{}]'))) {
    throw const FormatException('请填写有效的 HTTPS API 地址');
  }
  final path = u.path.replaceAll(RegExp('/+\$'), '');
  return u.replace(
    path: path.endsWith('/chat/completions') ? path : '$path/chat/completions',
  );
}

typedef Message = Map<String, String>;

class ChatError implements Exception {
  final String description;
  const ChatError(this.description);
  @override
  String toString() => description;
}

/// SSE is framed by blank lines, not TCP packets. Decode UTF-8 before splitting.
Stream<String> decodeReply(
  Stream<List<int>> bytes, {
  bool jsonBody = false,
}) async* {
  final text = bytes.transform(utf8.decoder);
  if (jsonBody) {
    final data = jsonDecode(await text.join());
    final answer = data['choices']?[0]?['message']?['content'];
    if (answer is! String || answer.trim().isEmpty) {
      throw const ChatError('接口没有返回可显示的文字。');
    }
    yield answer;
    return;
  }
  final lines = text.transform(const LineSplitter());
  var complete = false, received = false;
  final fields = <String>[];
  await for (final line in lines.followedByEmptyLine()) {
    if (line.startsWith('data:')) {
      fields.add(line.substring(5).trimLeft());
    }
    if (line.isNotEmpty || fields.isEmpty) continue;
    final data = fields.join('\n').trim();
    fields.clear();
    if (data.isEmpty) continue;
    if (data == '[DONE]') {
      complete = true;
      break;
    }
    final obj = jsonDecode(data);
    if (obj['error'] != null) throw const ChatError('模型服务返回错误，请检查模型和账户额度。');
    final choices = obj['choices'];
    if (choices is! List || choices.isEmpty) continue;
    final c = choices.first;
    final content = c['delta']?['content'];
    if (content is String && content.isNotEmpty) {
      received = true;
      yield content;
    }
    if (c['finish_reason'] != null) complete = true;
  }
  if (!received) throw const ChatError('没有收到文字，请检查模型是否支持流式对话。');
  if (!complete) throw const ChatError('连接提前断开，回复可能不完整。');
}

extension on Stream<String> {
  Stream<String> followedByEmptyLine() async* {
    yield* this;
    yield '';
  }
}

abstract interface class ReplyRequest {
  Stream<String> stream(
    Uri endpoint,
    String apiKey,
    String model,
    List<Message> messages,
  );
  void abort();
}

class Completions implements ReplyRequest {
  final HttpClient _client =
      HttpClient()..connectionTimeout = const Duration(seconds: 12);
  @override
  void abort() => _client.close(force: true);

  @override
  Stream<String> stream(
    Uri endpoint,
    String apiKey,
    String model,
    List<Message> messages,
  ) async* {
    try {
      if (!endpoint.isScheme('https')) throw const ChatError('接口必须使用 HTTPS。');
      final req = await _client
          .postUrl(endpoint)
          .timeout(const Duration(seconds: 15));
      req.followRedirects = false;
      req.headers
        ..contentType = ContentType.json
        ..set('Authorization', 'Bearer $apiKey')
        ..set('Accept', 'text/event-stream');
      req.add(
        utf8.encode(
          jsonEncode({
            'model': model,
            'messages': messages,
            'stream': true,
            'max_tokens': 700,
          }),
        ),
      );
      final response = await req.close().timeout(const Duration(seconds: 40));
      if (response.statusCode != 200) {
        final hint = switch (response.statusCode) {
          401 || 403 => '请核对 API Key、地域与访问权限。',
          402 => '账户余额不足。',
          429 => '服务繁忙或额度不足，请稍后重试。',
          400 || 404 || 422 => '请检查 API 地址、模型名称和接口兼容性。',
          _ => '服务暂时不可用，请稍后重试。',
        };
        throw ChatError('HTTP ${response.statusCode} · $hint');
      }
      yield* decodeReply(
        response.timeout(const Duration(seconds: 40)),
        jsonBody: response.headers.contentType?.mimeType == 'application/json',
      );
    } on TimeoutException {
      throw const ChatError('等待回复超时，请检查网络后重试。');
    } on IOException {
      throw const ChatError('无法安全连接模型服务，请检查网络与 API 地址。');
    } on FormatException {
      throw const ChatError('无法解析回复，请使用兼容 Chat Completions 的接口。');
    } finally {
      abort();
    }
  }
}
