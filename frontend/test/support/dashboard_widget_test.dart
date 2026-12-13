import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/support/support_feature.dart';

void main() {
  testWidgets(
    'small patient layout keeps privacy and deletion usable at 200%',
    (tester) async {
      final server = _DashboardServer()..moodSharing = true;
      await _openDashboard(
        tester,
        server,
        role: 'patient',
        size: const Size(320, 650),
        textScale: 2,
      );

      final sharing = find.widgetWithText(
        SwitchListTile,
        'Share mood with caregiver',
      );
      final memory = find.widgetWithText(
        SwitchListTile,
        'Remember conversation details',
      );
      final scrollable = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(sharing, 100, scrollable: scrollable);
      expect(find.text('Mood sharing is ON.'), findsOneWidget);
      await tester.scrollUntilVisible(memory, 100, scrollable: scrollable);
      expect(find.text('Memory is OFF.'), findsOneWidget);
      expect(tester.getSize(memory).width, tester.getSize(sharing).width);
      expect(tester.getSize(memory).height, greaterThanOrEqualTo(48));

      final deletion = find.ancestor(
        of: find.text('Delete My Memories'),
        matching: find.byWidgetPredicate((widget) => widget is OutlinedButton),
      );
      await tester.scrollUntilVisible(
        deletion.hitTestable(),
        100,
        scrollable: scrollable,
      );
      expect(tester.getSize(deletion).height, greaterThanOrEqualTo(48));
      await _openDeletion(tester);
      expect(find.text('Delete memories').hitTestable(), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('caregiver trend has a readable, bounded layout', (tester) async {
    final server = _DashboardServer()..moodSharing = true;
    await _openDashboard(tester, server, size: const Size(1440, 900));
    final trend = find.ancestor(
      of: find.text('Mood Observation Intensity'),
      matching: find.byType(Card),
    );
    expect(tester.getSize(trend).width, lessThanOrEqualTo(960));
    expect(
      find.text('Latest identified mood: Calm, intensity 2 of 5.'),
      findsOneWidget,
    );
    expect(
      find.text(
        'Higher means stronger, not better. Observations are non-clinical.',
      ),
      findsOneWidget,
    );

    await _openDashboard(
      tester,
      server,
      size: const Size(320, 650),
      textScale: 2,
    );
    await tester.scrollUntilVisible(
      find.text('Intensity 2 of 5').hitTestable(),
      150,
      scrollable: find.byType(Scrollable).first,
    );
    expect(tester.takeException(), isNull);
  });

  testWidgets('patient confirms deletion before memory is turned off', (
    tester,
  ) async {
    final server = _DashboardServer()..memoryGranted = true;
    await _openDashboard(tester, server, role: 'patient');
    await _openDeletion(tester);
    expect(server.deletions, 0);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(server.deletions, 0);
    expect(_memorySwitch(tester).value, isTrue);

    await _openDeletion(tester);
    await _confirmDeletion(tester);
    expect(server.deletions, 1);
    expect(_memorySwitch(tester).value, isFalse);
    expect(
      find.text('Your memories were deleted. Memory is now off.'),
      findsOneWidget,
    );
    expect(server.consentReads, 2);
  });

  testWidgets('unconfirmed deletion refreshes consent and offers retry', (
    tester,
  ) async {
    final server = _DashboardServer()
      ..memoryGranted = true
      ..deletionResponse = (503, '{"code":"STORAGE_UNAVAILABLE"}');
    await _openDashboard(tester, server, role: 'patient');
    await _openDeletion(tester);
    await _confirmDeletion(tester);
    expect(find.textContaining('Your memories were deleted'), findsNothing);
    expect(
      find.text(
        'We couldn’t confirm deletion. Check your connection and try again.',
      ),
      findsOneWidget,
    );
    expect(_memorySwitch(tester).value, isFalse);
    expect(server.consentReads, 2);

    server.deletionResponse = null;
    await tester.tap(find.text('Try again'));
    await tester.pumpAndSettle();
    expect(server.deletions, 1);
    await _confirmDeletion(tester);
    expect(server.deletions, 2);
    expect(
      find.text('Your memories were deleted. Memory is now off.'),
      findsOneWidget,
    );
    expect(find.text('Try again'), findsNothing);
  });

  testWidgets('unverified success payload never shows deletion success', (
    tester,
  ) async {
    final server = _DashboardServer()
      ..deletionResponse = (200, '{"remaining_count":1}');
    await _openDashboard(tester, server, role: 'patient');
    await _openDeletion(tester);
    await _confirmDeletion(tester);
    expect(find.textContaining('Your memories were deleted'), findsNothing);
    expect(find.text('Try again'), findsOneWidget);
  });

  testWidgets('expired token during deletion returns to sign-in', (
    tester,
  ) async {
    final server = _DashboardServer()
      ..deletionResponse = (401, '{"code":"UNAUTHENTICATED"}');
    await _openDashboard(tester, server, role: 'patient');
    await _openDeletion(tester);
    await _confirmDeletion(tester);
    expect(find.text('Open dashboard'), findsOneWidget);
    expect(find.textContaining('Your memories were deleted'), findsNothing);
    expect(find.text('Delete My Memories'), findsNothing);
  });

  for (final role in ['caregiver', 'trusted_contact']) {
    testWidgets('$role has no memory deletion control', (tester) async {
      final server = _DashboardServer();
      await _openDashboard(tester, server, role: role);
      expect(find.text('Delete My Memories'), findsNothing);
      expect(server.deletions, 0);
      expect(
        find.text(role == 'caregiver' ? 'Caregiver view' : 'Open dashboard'),
        findsOneWidget,
      );
    });
  }
  testWidgets('caregiver access follows grant and revocation on refresh', (
    tester,
  ) async {
    final server = _DashboardServer();
    await _openDashboard(tester, server);
    _expectAccessOff();
    expect(server.moodRequests, 0);

    server.moodSharing = true;
    await _poll(tester);
    _expectMoodVisible();

    server.moodSharing = false;
    await _poll(tester);
    _expectAccessOff();
    expect(server.moodRequests, 1);
  });

  testWidgets(
    'caregiver loses the chart when mood access is denied mid-refresh',
    (tester) async {
      final server = _DashboardServer()..moodSharing = true;
      await _openDashboard(tester, server);
      _expectMoodVisible();

      // Consent was granted when read, but revoked by the time mood is requested.
      server.moodResponse = (403, '{"code":"CONSENT_REQUIRED"}');
      await _poll(tester);

      _expectAccessOff();
      expect(find.text('Sign out'), findsOneWidget);
      expect(server.moodRequests, 2);
    },
  );

  testWidgets('failed refresh hides previously loaded mood and allows retry', (
    tester,
  ) async {
    final server = _DashboardServer()..moodSharing = true;
    await _openDashboard(tester, server);
    _expectMoodVisible();

    server.consentTimeout = true;
    await _poll(tester);
    _expectMoodHidden();
    expect(
      find.text(
        'Couldn’t load the dashboard. Check your connection and refresh.',
      ),
      findsOneWidget,
    );

    server.consentTimeout = false;
    await _refresh(tester);
    _expectMoodVisible();
    expect(find.text('Dashboard unavailable'), findsNothing);
  });

  testWidgets('expired session clears mood and returns to the token form', (
    tester,
  ) async {
    final server = _DashboardServer()..moodSharing = true;
    await _openDashboard(tester, server);
    _expectMoodVisible();

    server.moodResponse = (401, '{"code":"UNAUTHENTICATED"}');
    await _poll(tester);
    _expectMoodHidden();
    expect(find.byType(TextField), findsOneWidget);
    expect(find.text('Your session ended. Please try again.'), findsOneWidget);
  });

  testWidgets(
    'failed memory consent write leaves sharing intact and can reload',
    (tester) async {
      final server = _DashboardServer()..moodSharing = true;
      await _openDashboard(tester, server, role: 'patient');
      final memory = find.widgetWithText(
        SwitchListTile,
        'Remember conversation details',
      );
      expect(tester.widget<SwitchListTile>(memory).value, isFalse);

      await tester.tap(memory);
      await tester.pumpAndSettle();
      expect(server.consentWrite, {'scope': 'memory', 'granted': true});
      expect(
        find.text(
          'Couldn’t confirm the change. Refresh to check your settings.',
        ),
        findsOneWidget,
      );
      expect(tester.widget<SwitchListTile>(memory).onChanged, isNull);
      expect(find.text('Mood sharing is ON.'), findsOneWidget);

      await _refresh(tester);
      final restored = tester.widget<SwitchListTile>(memory);
      expect(restored.value, isFalse);
      expect(restored.onChanged, isNotNull);
    },
  );
}

SwitchListTile _memorySwitch(WidgetTester tester) =>
    tester.widget<SwitchListTile>(
      find.widgetWithText(SwitchListTile, 'Remember conversation details'),
    );

Future<void> _openDeletion(WidgetTester tester) async {
  await tester.tap(find.text('Delete My Memories'));
  await tester.pumpAndSettle();
  expect(find.byType(AlertDialog), findsOneWidget);
}

Future<void> _confirmDeletion(WidgetTester tester) async {
  await tester.tap(
    find.descendant(
      of: find.byType(AlertDialog),
      matching: find.text('Delete memories'),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _openDashboard(
  WidgetTester tester,
  _DashboardServer server, {
  String role = 'caregiver',
  Size size = const Size(1100, 1000),
  double textScale = 1,
}) async {
  await tester.pumpWidget(const SizedBox.shrink());
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(
    MaterialApp(
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: TextScaler.linear(textScale)),
        child: child!,
      ),
      home: SupportFeature(sendRequest: server.send),
    ),
  );
  final payload = base64Url.encode(utf8.encode(jsonEncode({'role': role})));
  await tester.enterText(find.byType(TextField), 'demo.$payload.signature');
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Open dashboard'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Open dashboard'));
  await tester.pumpAndSettle();
}

Future<void> _poll(WidgetTester tester) async {
  await tester.pump(const Duration(seconds: 5));
  await tester.pumpAndSettle();
}

Future<void> _refresh(WidgetTester tester) async {
  await tester.tap(find.byTooltip('Refresh dashboard'));
  await tester.pumpAndSettle();
}

void _expectMoodVisible() {
  expect(find.text('Mood Observation Intensity'), findsOneWidget);
  expect(find.text('Latest observation'), findsOneWidget);
  expect(find.text('Calm'), findsOneWidget);
}

void _expectMoodHidden() {
  expect(find.text('Mood Observation Intensity'), findsNothing);
  expect(find.text('Recent observations'), findsNothing);
  expect(find.text('Calm'), findsNothing);
}

void _expectAccessOff() {
  expect(find.text("The patient hasn't enabled mood sharing."), findsOneWidget);
  _expectMoodHidden();
}

class _DashboardServer {
  bool moodSharing = false;
  bool memoryGranted = false;
  int deletions = 0;
  int consentReads = 0;
  (int, String)? deletionResponse;
  int moodRequests = 0;
  bool consentTimeout = false;
  (int, String)? moodResponse;
  Object? consentWrite;

  Future<(int, String)> send(
    Uri uri,
    String method,
    String token,
    String? body,
  ) async {
    switch ((method, uri.path)) {
      case ('GET', '/v1/support/consent'):
        consentReads++;
        if (consentTimeout) {
          throw TimeoutException('Consent endpoint timed out');
        }
        return (
          200,
          jsonEncode({
            'items': [
              {'scope': 'mood_sharing', 'granted': moodSharing},
              {'scope': 'memory', 'granted': memoryGranted},
            ],
          }),
        );
      case ('GET', '/v1/support/mood'):
        moodRequests++;
        if (moodResponse case final response?) return response;
        return (
          200,
          jsonEncode({
            'items': [
              {
                'label': 'calm',
                'intensity': 2,
                'observed_at': '2026-12-05T09:00:00Z',
                'source': 'self_report',
              },
            ],
          }),
        );
      case ('PUT', '/v1/support/consent'):
        consentWrite = jsonDecode(body!);
        return (503, '{}');
      case ('DELETE', '/v1/conversation/memory'):
        expect(uri.queryParameters, {'confirm': 'delete-my-memories'});
        expect(body, isNull);
        deletions++;
        memoryGranted = false;
        if (deletionResponse case final response?) return response;
        return (
          200,
          '{"deleted_count":3,"remaining_count":0,'
              '"memory_consent_granted":false,"completed_at":"2026-12-09T12:00:00Z"}',
        );
      default:
        throw StateError('Unexpected request: $method ${uri.path}');
    }
  }
}
