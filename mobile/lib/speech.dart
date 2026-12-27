import 'dart:async';
import 'dart:collection';
import 'package:flutter/foundation.dart';

/// Keep consuming HTTP chunks while Android reads one utterance at a time.
class SpeechQueue {
  SpeechQueue(this.speak, this.stop, {this.prepare});
  final void Function(String)? prepare;
  final _upcoming = Queue<String>();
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
      final limit = prepare == null ? 72 : 24;
      final min = prepare == null ? 18 : 6;
      if ((cut == 0 || cut > (prepare == null ? limit : 12)) &&
          _buffer.length > min) {
        final pause = _pause.firstMatch(_buffer.substring(min));
        if (pause != null &&
            pause.end + min <= limit &&
            (cut == 0 || pause.end + min < cut)) {
          cut = pause.end + min;
        } else if ((cut == 0 || cut > limit) && _buffer.length >= limit) {
          // Avoid splitting a surrogate pair at the length limit.
          cut =
              (_buffer.codeUnitAt(limit - 1) & 0xfc00) == 0xd800
                  ? limit - 1
                  : limit;
        }
      }
      if (cut == 0) break;
      _enqueue(_buffer.substring(0, cut));
      _buffer = _buffer.substring(cut);
    }
  }

  void _enqueue(String text) {
    text = text.trim();
    if (_cancelled || failed || !_audible.hasMatch(text)) return;
    if (prepare != null) {
      _upcoming.add(text);
      if (_upcoming.length <= 2) prepare!(text);
    }
    _tail = _tail.then((_) async {
      if (_cancelled || failed) return;
      try {
        await speak(text).timeout(const Duration(minutes: 1));
        if (!_cancelled && prepare != null) {
          _upcoming.removeFirst();
          if (_upcoming.length >= 2) prepare!(_upcoming.elementAt(1));
        }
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
    _upcoming.clear();
    _cancelled = true;
    _buffer = '';
  }
}
