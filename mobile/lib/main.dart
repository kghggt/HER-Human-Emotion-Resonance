import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'companion.dart';
import 'orb.dart';
import 'panels.dart';
import 'thread.dart';
import 'voice.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final companion = Companion(AndroidDevice());
  await companion.load();
  runApp(HerApp(companion));
}

class HerApp extends StatelessWidget {
  final Companion model;
  const HerApp(this.model, {super.key});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: model,
    builder: (context, _) {
      final c = looks[model.tone];
      return MaterialApp(
        title: 'HER',
        debugShowCheckedModeBanner: false,
        locale: const Locale('zh', 'CN'),
        supportedLocales: const [Locale('zh', 'CN')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        theme: ThemeData(
          brightness: Brightness.dark,
          useMaterial3: true,
          colorScheme: ColorScheme.fromSeed(
            seedColor: c.glow,
            brightness: Brightness.dark,
          ).copyWith(
            surface: c.panel,
            primary: c.accent,
            onPrimary: c.background,
            primaryContainer: c.glow.withValues(alpha: .19),
          ),
          scaffoldBackgroundColor: c.bottom,
          appBarTheme: AppBarTheme(
            backgroundColor: c.bottom,
            scrolledUnderElevation: 0,
            centerTitle: true,
          ),
          inputDecorationTheme: InputDecorationTheme(
            filled: true,
            fillColor: Colors.black12,
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(16),
              borderSide: const BorderSide(color: Colors.white24),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(16),
              borderSide: const BorderSide(color: Colors.white24),
            ),
          ),
          filledButtonTheme: FilledButtonThemeData(
            style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
          ),
        ),
        home: Home(model),
      );
    },
  );
}

class Home extends StatefulWidget {
  final Companion model;
  const Home(this.model, {super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> with WidgetsBindingObserver {
  Companion get m => widget.model;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      if (m.call) m.end();
      m.stopPreview();
    }
  }

  void thread() {
    if (m.call) m.end();
    Navigator.of(
      context,
    ).push(MaterialPageRoute<void>(builder: (_) => ThreadPage(m)));
  }

  Future<void> start() async {
    if (m.call) {
      m.end();
      return;
    }
    if (m.busy) {
      thread();
      return;
    }
    if (!m.ready) {
      await settings(context, m);
      if (!mounted || !m.ready) return;
    }
    if (!mounted) return;
    final yes = await confirm(
      context,
      '和小雪通话',
      [
        '系统语音服务可能联网处理声音和朗读文本。识别文字和上下文会发送到 ${Uri.parse(m.base).host}。',
        if (m.voice.silicon) '回复会送至硅基流动合成语音，可能产生费用。失败时改用系统朗读。',
        if (m.voice == Voice.custom)
          '回复会送至 ${m.service?.endpoint.host} 合成语音，可能产生费用。失败时改用系统朗读。',
        if (m.voice == Voice.local) '小雪的声音由手机离线合成，失败时改用系统朗读。',
        if (m.headsetMode) '已开启耳机接话。连接耳机后，小雪说话时也会使用麦克风和系统识别服务。',
        '小雪回复时轻触光球即可接话。',
      ].join('\n\n'),
      '开始通话',
    );
    if (yes && mounted) unawaited(m.startCall());
  }

  void tapOrb() {
    if (!m.call) {
      start();
      return;
    }
    if (m.phase == Phase.paused) {
      m.startCall();
    } else if (m.busy) {
      m.takeTurn();
    } else {
      m.interrupt();
    }
  }

  Widget header(Look c) => Row(
    mainAxisAlignment: MainAxisAlignment.spaceBetween,
    children: [
      const HerMark(),
      const Spacer(),
      IconButton(
        tooltip: '声音设置',
        icon: Icon(Icons.graphic_eq_rounded, color: c.accent),
        onPressed: m.call || m.busy ? null : () => voices(context, m),
      ),
      const SizedBox(width: 4),
      OutlinedButton(
        style: OutlinedButton.styleFrom(
          backgroundColor: Colors.white.withValues(alpha: .03),
          side: const BorderSide(color: Colors.white12),
          foregroundColor: const Color(0xfffff2e8),
          padding: const EdgeInsets.symmetric(horizontal: 14),
          minimumSize: const Size(0, 42),
        ),
        onPressed: () => personas(context, m),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            DecoratedBox(
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: c.accent,
                boxShadow: [BoxShadow(color: c.glow, blurRadius: 8)],
              ),
              child: const SizedBox.square(dimension: 7),
            ),
            const SizedBox(width: 9),
            ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: MediaQuery.sizeOf(context).width * .39,
              ),
              child: Text(
                m.persona.name,
                overflow: TextOverflow.ellipsis,
                maxLines: 1,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w400,
                ),
              ),
            ),
            const SizedBox(width: 6),
            const Icon(Icons.expand_more_rounded, size: 16),
          ],
        ),
      ),
    ],
  );

  Widget sphere(double d) => Center(
    child: Semantics(
      button: true,
      label: m.call ? '打断或继续' : '语音通话',
      child: GestureDetector(
        onTap: tapOrb,
        behavior: HitTestBehavior.opaque,
        child: SizedBox.square(
          dimension: d,
          child: Orb(
            tone: m.tone,
            phase: m.phase,
            quiet: m.quiet || MediaQuery.disableAnimationsOf(context),
          ),
        ),
      ),
    ),
  );

  Widget caption(Look c) {
    final label = switch (m.phase) {
      Phase.idle => '小雪',
      Phase.paused => '已暂停',
      Phase.waiting => '小雪在想',
      Phase.listening => '正在听你说',
      Phase.replying => m.call ? '正在准备回复' : '正在回复',
      Phase.speaking => '小雪在说',
    };
    final copy = switch (m.phase) {
      Phase.idle => m.persona.hello,
      Phase.waiting => m.pending,
      Phase.listening => m.caption.isEmpty ? '我在听。' : m.caption,
      Phase.replying => m.draft,
      Phase.speaking => m.caption,
      Phase.paused => m.problem.isEmpty ? '轻触光球，继续说。' : m.problem,
    };
    return SingleChildScrollView(
      padding: const EdgeInsets.symmetric(horizontal: 12),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.graphic_eq_rounded, color: c.accent, size: 23),
              const SizedBox(width: 7),
              Text(
                label,
                style: TextStyle(
                  color: c.accent,
                  letterSpacing: 1.5,
                  fontSize: 14,
                ),
              ),
            ],
          ),
          const SizedBox(height: 11),
          Text(
            copy,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: copy.length > 14 ? 18 : 22,
              letterSpacing: .6,
              height: 1.55,
              fontWeight: FontWeight.w400,
            ),
          ),
          if (m.call && m.phase != Phase.paused) ...[
            const SizedBox(height: 10),
            Text(
              m.phase == Phase.listening
                  ? '轻触光球暂停'
                  : m.monitoring
                  ? '耳机接话中 · 可以直接说话'
                  : '轻触光球接话',
              style: TextStyle(color: c.muted, fontSize: 13),
            ),
          ],
          if (m.voiceNotice.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              m.voiceNotice,
              textAlign: TextAlign.center,
              style: TextStyle(color: c.accent, fontSize: 12),
            ),
          ],
        ],
      ),
    );
  }

  Widget controls(Look c, bool small) {
    Widget action(
      IconData icon,
      String label,
      VoidCallback callback, {
      bool primary = false,
    }) {
      final endCall = primary && m.call;
      final size = primary ? (small ? 60.0 : 76.0) : (small ? 46.0 : 54.0);
      return Semantics(
        button: true,
        child: InkWell(
          borderRadius: BorderRadius.circular(40),
          onTap: callback,
          child: SizedBox(
            width: primary ? 92 : 76,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                AnimatedContainer(
                  duration:
                      m.quiet
                          ? Duration.zero
                          : const Duration(milliseconds: 200),
                  width: size,
                  height: size,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color:
                        endCall
                            ? const Color(0xffee655d)
                            : primary
                            ? null
                            : Colors.white.withValues(alpha: .04),
                    gradient:
                        primary && !m.call
                            ? LinearGradient(
                              colors: [c.cream, c.accent],
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                            )
                            : null,
                    border: Border.all(color: Colors.white12),
                    boxShadow:
                        primary
                            ? [
                              BoxShadow(
                                color: c.glow.withValues(alpha: .15),
                                spreadRadius: 6,
                              ),
                              BoxShadow(
                                color: c.glow.withValues(alpha: .13),
                                blurRadius: 35,
                              ),
                            ]
                            : null,
                  ),
                  child: Icon(
                    icon,
                    size: primary ? 30 : 23,
                    color: primary && !m.call ? c.background : Colors.white,
                  ),
                ),
                SizedBox(height: small ? 7 : 12),
                FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(
                    label,
                    style: TextStyle(
                      fontSize: 13,
                      letterSpacing: .5,
                      color: primary ? c.cream : c.muted,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            action(Icons.chat_bubble_outline_rounded, '文字聊天', thread),
            action(
              m.call ? Icons.call_end_rounded : Icons.call_rounded,
              m.call
                  ? '结束通话'
                  : m.busy
                  ? '查看回复'
                  : '语音通话',
              start,
              primary: true,
            ),
            action(
              Icons.blur_circular_rounded,
              '光球外观',
              () => appearance(context, m),
            ),
          ],
        ),
        SizedBox(height: small ? 4 : 14),
        TextButton.icon(
          onPressed: () async {
            if (m.readError || m.writeError) {
              if (await confirm(
                context,
                '本地数据无法读写',
                '可先尝试重启应用。重置会清除本机所有会话、记忆、人格和密钥。',
                '重置本机数据',
              )) {
                m.resetAll();
              }
            } else {
              await settings(context, m);
            }
          },
          icon: Icon(
            m.readError || m.writeError
                ? Icons.error_outline
                : Icons.tune_rounded,
            size: 16,
          ),
          label: Text(
            m.readError || m.writeError
                ? '本地保存异常，点此处理'
                : m.ready
                ? '模型设置'
                : '配置模型后开始对话',
            style: const TextStyle(fontSize: 12, letterSpacing: .4),
          ),
          style: TextButton.styleFrom(foregroundColor: c.muted),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = looks[m.tone];
    return PopScope(
      canPop: !m.call,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && m.call) m.end();
      },
      child: AnnotatedRegion<SystemUiOverlayStyle>(
        value: SystemUiOverlayStyle.light.copyWith(
          statusBarColor: Colors.transparent,
          systemNavigationBarColor: c.bottom,
        ),
        child: Scaffold(
          resizeToAvoidBottomInset: false,
          body: DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [c.background, c.bottom],
              ),
            ),
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: RadialGradient(
                  center: const Alignment(0, -.32),
                  radius: .86,
                  colors: [
                    c.glow.withValues(alpha: .43),
                    c.glow.withValues(alpha: .1),
                    c.glow.withValues(alpha: 0),
                  ],
                  stops: const [0, .5, 1],
                ),
              ),
              child: SafeArea(
                child: LayoutBuilder(
                  builder: (context, box) {
                    final width = math.min(box.maxWidth, 540.0),
                        h = box.maxHeight;
                    final wide = box.maxWidth > box.maxHeight * 1.35;
                    final small = h < 670;
                    final pad = small ? 12.0 : 24.0;
                    final buttons = ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 330),
                      child: controls(c, small),
                    );
                    if (wide) {
                      return Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 24),
                        child: Row(
                          children: [
                            Expanded(
                              child: sphere(math.min(box.maxWidth * .44, h)),
                            ),
                            Expanded(
                              child: Column(
                                children: [
                                  header(c),
                                  Expanded(child: Center(child: caption(c))),
                                  buttons,
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    }
                    return Center(
                      child: SizedBox(
                        width: width,
                        child: Padding(
                          padding: EdgeInsets.fromLTRB(
                            pad,
                            small ? 2 : 10,
                            pad,
                            small ? 0 : 10,
                          ),
                          child: Column(
                            children: [
                              header(c),
                              Expanded(
                                child: LayoutBuilder(
                                  builder: (_, b) {
                                    final d = math.min(
                                      width * .88,
                                      b.maxHeight * .68,
                                    );
                                    return Column(
                                      mainAxisAlignment:
                                          MainAxisAlignment.center,
                                      children: [
                                        sphere(d),
                                        SizedBox(
                                          height: b.maxHeight * .26,
                                          child: caption(c),
                                        ),
                                      ],
                                    );
                                  },
                                ),
                              ),
                              buttons,
                            ],
                          ),
                        ),
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
