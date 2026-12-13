// Owner: Abi. One theme, one layout system for Android and web.
import 'package:flutter/foundation.dart' show TargetPlatform, debugDefaultTargetPlatformOverride;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart';
import 'package:thunai_ai/core/theme.dart';

Future<Size> _buttonSize(WidgetTester tester, TargetPlatform platform) async {
  debugDefaultTargetPlatformOverride = platform;
  await tester.pumpWidget(MaterialApp(
    theme: buildThunaiTheme(),
    home: Scaffold(body: Center(child: FilledButton(onPressed: () {}, child: const Text('Send')))),
  ));
  final size = tester.getSize(find.byType(FilledButton));
  debugDefaultTargetPlatformOverride = null;
  return size;
}

void _setView(WidgetTester tester, Size logical) {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = logical;
  addTearDown(tester.view.reset);
}

void main() {
  test('theme pins platform-dependent defaults', () {
    final t = buildThunaiTheme();
    expect(t.visualDensity, VisualDensity.standard);
    expect(t.materialTapTargetSize, MaterialTapTargetSize.padded);
    expect(t.extension<StatusColors>(), isNotNull);
    expect(t.textTheme.bodyLarge!.fontSize, 18);
  });

  testWidgets('buttons render the same size on Android and desktop web platforms', (tester) async {
    final android = await _buttonSize(tester, TargetPlatform.android);
    final windows = await _buttonSize(tester, TargetPlatform.windows);
    final mac = await _buttonSize(tester, TargetPlatform.macOS);
    expect(windows, android);
    expect(mac, android);
    expect(android.height, greaterThanOrEqualTo(48));
  });

  testWidgets('home is a single column on a phone', (tester) async {
    _setView(tester, const Size(360, 720));
    await tester.pumpWidget(const ThunaiApp());
    final voice = tester.getTopLeft(find.text('Voice'));
    final support = tester.getTopLeft(find.text('Support'));
    expect(support.dx, voice.dx);
    expect(support.dy, greaterThan(voice.dy));
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
  });

  testWidgets('home uses two columns on a wide web window', (tester) async {
    _setView(tester, const Size(1280, 900));
    await tester.pumpWidget(const ThunaiApp());
    final voice = tester.getTopLeft(find.text('Voice'));
    final support = tester.getTopLeft(find.text('Support'));
    expect(support.dy, voice.dy);
    expect(support.dx, greaterThan(voice.dx));
  });

  testWidgets('home stays single column with large system text', (tester) async {
    _setView(tester, const Size(1280, 900));
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(const ThunaiApp());
    expect(tester.getTopLeft(find.text('Support')).dx, tester.getTopLeft(find.text('Voice')).dx);
  });

  testWidgets('voice entry: clear mock note, large targets, same actions', (tester) async {
    _setView(tester, const Size(360, 720));
    await tester.pumpWidget(const ThunaiApp());
    await tester.tap(find.text('Voice'));
    await tester.pumpAndSettle();
    expect(find.text('Connect'), findsOneWidget);
    expect(find.text('Use mock'), findsOneWidget);
    expect(find.textContaining('No real AI or voice'), findsOneWidget);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
    await tester.tap(find.text('Use mock'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('mock-banner')), findsOneWidget);
  });

  testWidgets('support sign-in uses the shared app bar style', (tester) async {
    _setView(tester, const Size(360, 720));
    await tester.pumpWidget(const ThunaiApp());
    await tester.tap(find.text('Support'));
    await tester.pumpAndSettle();
    final bar = tester.widget<AppBar>(find.byType(AppBar));
    expect(bar.backgroundColor, isNull); // comes from the theme, not a per-screen override
    expect(find.text('Open dashboard'), findsOneWidget);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
  });

}
