import 'dart:async';
import 'package:flutter/foundation.dart';

/// Keep consuming HTTP chunks while Android reads one utterance at a time.
class SpeechQueue {
  SpeechQueue(this.speak, this.stop);
  final Future<void> Function(String) speak;
  final VoidCallback stop;
  String _buffer = '';
  Future<void> _tail = Future.value();
  bool failed = false, _cancelled = false;
  static final _end = RegExp(r'[。！？!?；;\n]+[”’」』]*|[.](?=\s)');
  static final _pause = RegExp(r'[，,、：:]\s*|\s+');
  static final _audible = RegExp(r'[\p{L}\p{N}]', unicode: true);

  void add(String chunk) {
    if (_cancelled || failed) return;
    _buffer += chunk;
    while (_buffer.isNotEmpty) {
      final match = _end.firstMatch(_buffer);
      var cut = match?.end ?? 0;
      if ((cut == 0 || cut > 72) && _buffer.length > 18) {
        final pause = _pause.firstMatch(_buffer.substring(18));
        if (pause != null && pause.end + 18 <= 72) {
          cut = pause.end + 18;
        } else if (_buffer.length >= 72) {
          // Avoid splitting a surrogate pair at the length limit.
          cut = (_buffer.codeUnitAt(71) & 0xfc00) == 0xd800 ? 71 : 72;
        }
      }
      if (cut == 0) break;
      _enqueue(_buffer.substring(0, cut));
      _buffer = _buffer.substring(cut);
    }
  }

  void _enqueue(String text) {
    text = text.trim();
    if (!_audible.hasMatch(text)) return;
    _tail = _tail.then((_) async {
      if (_cancelled || failed) return;
      try {
        await speak(text).timeout(const Duration(minutes: 1));
      } catch (_) {
        if (_cancelled) return;
        failed = true;
        stop();
      }
    });
  }

  Future<void> finish() {
    _enqueue(_buffer);
    _buffer = '';
    return _tail;
  }

  void cancel() {
    _cancelled = true;
    _buffer = '';
  }
}
