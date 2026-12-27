import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';

import 'companion.dart';

class Look {
  final String name;
  final Color background, bottom, glow, accent, cream, panel, muted;
  const Look(
    this.name,
    this.background,
    this.bottom,
    this.glow,
    this.accent,
    this.cream,
    this.panel,
    this.muted,
  );
}

const looks = [
  Look(
    '暮霞',
    Color(0xff1c1116),
    Color(0xff110f14),
    Color(0xffe85833),
    Color(0xffffc29f),
    Color(0xffffdbc1),
    Color(0xff211b20),
    Color(0xffb8a8a8),
  ),
  Look(
    '鸢尾',
    Color(0xff1a172a),
    Color(0xff101019),
    Color(0xff7c66f4),
    Color(0xffc6bdff),
    Color(0xffe3dcff),
    Color(0xff211e30),
    Color(0xffb4afc7),
  ),
  Look(
    '潮汐',
    Color(0xff0d2127),
    Color(0xff0c1319),
    Color(0xff1ca7aa),
    Color(0xff91e5db),
    Color(0xffccfff3),
    Color(0xff14252a),
    Color(0xffa0b9ba),
  ),
];

class Orb extends StatefulWidget {
  final Phase phase;
  final int tone;
  final bool quiet;
  const Orb({
    super.key,
    required this.phase,
    required this.tone,
    required this.quiet,
  });
  @override
  State<Orb> createState() => _OrbState();
}

class _OrbState extends State<Orb> with SingleTickerProviderStateMixin {
  late final Ticker ticker;
  final clock = ValueNotifier<double>(1.3);
  Duration last = Duration.zero;
  ui.FragmentShader? shader;

  @override
  void initState() {
    super.initState();
    ticker = createTicker((elapsed) {
      final dt = elapsed - last;
      if (dt.inMilliseconds < (widget.phase == Phase.idle ? 42 : 30)) return;
      last = elapsed;
      final speed = switch (widget.phase) {
        Phase.waiting => 2.4,
        Phase.speaking || Phase.replying => 1.2,
        _ => .72,
      };
      clock.value += dt.inMilliseconds.clamp(0, 80) * speed / 1000;
    });
    load();
    syncAnimation();
  }

  Future<void> load() async {
    try {
      final program = await ui.FragmentProgram.fromAsset('shaders/orb.frag');
      if (mounted) setState(() => shader = program.fragmentShader());
    } catch (_) {
      // A radial fallback is also usable on devices without runtime shaders.
    }
  }

  void syncAnimation() {
    if (widget.quiet) {
      ticker.stop();
      last = Duration.zero;
    } else if (!ticker.isActive) {
      ticker.start();
    }
  }

  @override
  void didUpdateWidget(Orb oldWidget) {
    super.didUpdateWidget(oldWidget);
    syncAnimation();
  }

  @override
  void dispose() {
    ticker.dispose();
    shader?.dispose();
    clock.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => RepaintBoundary(
    child: CustomPaint(
      painter: _Light(shader, clock, widget.tone, widget.phase, widget.quiet),
      child: const SizedBox.expand(),
    ),
  );
}

class _Light extends CustomPainter {
  _Light(this.shader, this.time, this.tone, this.phase, this.quiet)
    : super(repaint: time);
  final ui.FragmentShader? shader;
  final ValueNotifier<double> time;
  final int tone;
  final Phase phase;
  final bool quiet;
  @override
  void paint(Canvas canvas, Size size) {
    final full = Offset.zero & size;
    final center = full.center;
    final d = size.shortestSide;
    final c = looks[tone];
    final t = time.value;
    final amplitude =
        quiet
            ? 0.0
            : switch (phase) {
              Phase.speaking || Phase.replying =>
                .55 + .23 * math.sin(t * 9) + .17 * math.sin(t * 14),
              Phase.listening => .32 + .14 * math.sin(t * 7),
              _ => 0.0,
            };
    final paint = Paint();
    final rng = math.Random(47);
    for (int i = 0; i < 95; i++) {
      final a = 2 * math.pi * rng.nextDouble();
      final radius = (.326 + .20 * rng.nextDouble()) * d;
      final point =
          center +
          Offset(
            math.cos(a) * radius,
            math.sin(a) * radius + 4 * math.sin(t + i),
          );
      paint.color = c.cream.withValues(alpha: .22 + .18 * math.sin(.8 * t + i));
      canvas.drawCircle(point, .3 + rng.nextDouble() * .72, paint);
    }
    paint.color = Colors.white;
    final s = shader;
    if (s != null) {
      s
        ..setFloat(0, size.width)
        ..setFloat(1, size.height)
        ..setFloat(2, t)
        ..setFloat(3, amplitude)
        ..setFloat(4, phase == Phase.waiting && !quiet ? 1 : 0)
        ..setFloat(5, tone.toDouble());
      canvas.drawRect(full, paint..shader = s);
    } else {
      final r = d * (.32 + .01 * math.sin(t) + .018 * amplitude);
      final bounds = Rect.fromCircle(center: center, radius: r);
      paint.shader = RadialGradient(
        center: const Alignment(-.45, -.45),
        radius: .82,
        colors: [c.cream, c.accent, c.glow, c.background],
      ).createShader(bounds);
      canvas.drawCircle(center, r, paint);
    }
  }

  @override
  bool shouldRepaint(_Light old) =>
      phase != old.phase ||
      tone != old.tone ||
      shader != old.shader ||
      quiet != old.quiet;
}

class HerMark extends StatelessWidget {
  const HerMark({super.key});
  @override
  Widget build(BuildContext context) => Semantics(
    label: 'HER',
    child: CustomPaint(size: const Size(72, 22), painter: _Wordmark()),
  );
}

class _Wordmark extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final p =
        Path()
          ..moveTo(2, 1)
          ..lineTo(2, 21)
          ..moveTo(17, 1)
          ..lineTo(17, 21)
          ..moveTo(2, 11)
          ..lineTo(17, 11)
          ..moveTo(44, 2)
          ..lineTo(29, 2)
          ..lineTo(29, 20)
          ..lineTo(44, 20)
          ..moveTo(29, 11)
          ..lineTo(42, 11)
          ..moveTo(55, 21)
          ..lineTo(55, 2)
          ..lineTo(63.6, 2)
          ..cubicTo(71.6, 2, 71.6, 12.7, 63.6, 12.7)
          ..lineTo(55, 12.7)
          ..moveTo(63, 12.7)
          ..lineTo(70.5, 21);
    canvas.drawPath(
      p,
      Paint()
        ..color = const Color(0xfffff2e8)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.1,
    );
  }

  @override
  bool shouldRepaint(_Wordmark old) => false;
}
