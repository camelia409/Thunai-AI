// Owner: Abi. One theme, one layout system for Android and web.
import 'package:flutter/foundation.dart' show TargetPlatform, debugDefaultTargetPlatformOverride;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart';
import 'package:thunai_ai/core/theme.dart';
import 'package:thunai_ai/features/support/support_feature.dart';
import 'fake_session.dart';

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
    final voice = tester.getTopLeft(find.text('Home'));
    final support = tester.getTopLeft(find.text('Support'));
    expect(support.dx, voice.dx);
    expect(support.dy, greaterThan(voice.dy));
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
  });

  testWidgets('home keeps a readable single column on a wide web window', (tester) async {
    _setView(tester, const Size(1280, 900));
    await tester.pumpWidget(const ThunaiApp());
    final voice = tester.getTopLeft(find.text('Home'));
    final support = tester.getTopLeft(find.text('Support'));
    expect(support.dy, greaterThan(voice.dy));
    expect(support.dx, voice.dx);
    expect(tester.getSize(find.byType(FilledButton).first).width, lessThanOrEqualTo(Space.contentMaxWidth));
  });

  testWidgets('home stays single column with large system text', (tester) async {
    _setView(tester, const Size(1280, 900));
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(const ThunaiApp());
    expect(tester.getTopLeft(find.text('Support')).dx, tester.getTopLeft(find.text('Home')).dx);
  });

  testWidgets('appointment action appears only when Abi supplies the route callback', (tester) async {
    await tester.pumpWidget(const ThunaiApp());
    expect(find.text('Prepare for appointment'), findsNothing);

    var opened = 0;
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpWidget(ThunaiApp(onPrepareAppointment: () => opened++));
    expect(find.text('Prepare for appointment'), findsOneWidget);
    await tester.tap(find.text('Prepare for appointment'));
    expect(opened, 1);
  });

  testWidgets('voice opens straight in: no token field, no mock button, large targets', (tester) async {
    _setView(tester, const Size(360, 720));
    await tester.pumpWidget(ThunaiApp(service: FakeSessionService(), voiceFactory: stubVoice));
    await tester.tap(find.text('Talk to Thunai'));
    await tester.pumpAndSettle();
    expect(find.text('Connect'), findsNothing);
    expect(find.text('Use mock'), findsNothing);
    expect(find.byType(TextField), findsNothing);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
    await expectLater(tester, meetsGuideline(textContrastGuideline));
  });

  testWidgets('support sign-in form (tests only) uses the shared app bar style', (tester) async {
    _setView(tester, const Size(360, 720));
    await tester.pumpWidget(MaterialApp(theme: buildThunaiTheme(), home: const SupportFeature()));
    final bar = tester.widget<AppBar>(find.byType(AppBar));
    expect(bar.backgroundColor, isNull); // comes from the theme, not a per-screen override
    expect(find.text('Open dashboard'), findsOneWidget);
    await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
  });

}
