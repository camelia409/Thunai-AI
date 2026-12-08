import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/support/support_feature.dart';

void main() {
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
    expect(
      find.text('Access was denied. Enter a valid demo token and try again.'),
      findsOneWidget,
    );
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
      expect(find.text('Mood sharing is on.'), findsOneWidget);

      await _refresh(tester);
      final restored = tester.widget<SwitchListTile>(memory);
      expect(restored.value, isFalse);
      expect(restored.onChanged, isNotNull);
    },
  );
}

Future<void> _openDashboard(
  WidgetTester tester,
  _DashboardServer server, {
  String role = 'caregiver',
}) async {
  await tester.binding.setSurfaceSize(const Size(1100, 1000));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(
    MaterialApp(home: SupportFeature(sendRequest: server.send)),
  );
  final payload = base64Url.encode(utf8.encode(jsonEncode({'role': role})));
  await tester.enterText(find.byType(TextField), 'demo.$payload.signature');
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
  expect(find.text('Mood trend'), findsOneWidget);
  expect(find.text('Recent observations'), findsOneWidget);
  expect(find.text('Calm'), findsOneWidget);
}

void _expectMoodHidden() {
  expect(find.text('Mood trend'), findsNothing);
  expect(find.text('Recent observations'), findsNothing);
  expect(find.text('Calm'), findsNothing);
}

void _expectAccessOff() {
  expect(find.text('Mood access is off'), findsOneWidget);
  _expectMoodHidden();
}

class _DashboardServer {
  bool moodSharing = false;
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
        if (consentTimeout) {
          throw TimeoutException('Consent endpoint timed out');
        }
        return (
          200,
          jsonEncode({
            'items': [
              {'scope': 'mood_sharing', 'granted': moodSharing},
              {'scope': 'memory', 'granted': false},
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
      default:
        throw StateError('Unexpected request: $method ${uri.path}');
    }
  }
}
