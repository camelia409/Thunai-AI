// Owner: Janet. One shared session for Voice and Support; no token typing; clear recovery when setup fails.
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:thunai_ai/core/app.dart';
import 'package:thunai_ai/core/session.dart';
import 'package:thunai_ai/core/session_gate.dart';

import 'fake_session.dart';

MockClient _backend({bool mock = false, int status = 200, List<String>? roles, int expires = 3600}) =>
    MockClient((req) async {
      if (req.url.path == '/health') {
        return http.Response(jsonEncode({'status': 'ok', 'mock_mode': mock}), 200);
      }
      final role = jsonDecode(req.body)['role'] as String;
      roles?.add(role);
      expect(req.headers['X-Thunai-Launch'], '1');
      if (status != 200) return http.Response('{}', status);
      return http.Response(jsonEncode({'access_token': 'tok.$role.x', 'role': role, 'expires_in': expires}), 200);
    });

void main() {
  group('LocalSessionService', () {
    test('keeps a separate session for each role and reuses it', () async {
      final asked = <String>[];
      final s = LocalSessionService('http://127.0.0.1:8010/', client: _backend(roles: asked));
      final p = await s.open('patient');
      final c = await s.open('caregiver');
      expect(p.token, isNot(c.token));
      expect((await s.open('patient')).token, p.token);
      expect(asked, ['patient', 'caregiver']); // the patient session was reused, not requested again
    });

    test('a nearly expired session is replaced', () async {
      final asked = <String>[];
      final s = LocalSessionService('http://127.0.0.1:8010', client: _backend(roles: asked, expires: 60));
      await s.open('patient');
      await s.open('patient');
      expect(asked.length, 2);
    });

    test('forget makes the next open ask again', () async {
      final asked = <String>[];
      final s = LocalSessionService('http://127.0.0.1:8010', client: _backend(roles: asked));
      await s.open('patient');
      s.forget('patient');
      await s.open('patient');
      expect(asked.length, 2);
    });

    test('a backend in mock mode stops the live flow', () async {
      final s = LocalSessionService('http://127.0.0.1:8010', client: _backend(mock: true));
      expect(() => s.open('patient'),
          throwsA(isA<SessionException>().having((e) => e.problem, 'problem', SessionProblem.sampleMode)));
    });

    test('a role the operator did not enable is reported, not retried as another role', () async {
      final s = LocalSessionService('http://127.0.0.1:8010', client: _backend(status: 403));
      expect(() => s.open('patient'),
          throwsA(isA<SessionException>().having((e) => e.problem, 'problem', SessionProblem.notAvailable)));
    });

    test('an unreachable backend is reported', () async {
      final s = LocalSessionService('http://127.0.0.1:8010', client: MockClient((_) async => throw Exception('down')));
      expect(() => s.open('patient'),
          throwsA(isA<SessionException>().having((e) => e.problem, 'problem', SessionProblem.unreachable)));
    });
  });

  group('startup screen', () {
    Future<void> pumpGate(WidgetTester t, FakeSessionService svc) => t.pumpWidget(MaterialApp(
        home: SessionGate(
            service: svc, role: 'patient', title: 'Voice', builder: (_, s, _) => Text('OPEN ${s.role}'))));

    testWidgets('opens the feature without asking for anything', (t) async {
      await pumpGate(t, FakeSessionService());
      await t.pumpAndSettle();
      expect(find.text('OPEN patient'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
    });

    testWidgets('a failed start shows a short message and Retry, and Retry recovers', (t) async {
      final svc = FakeSessionService(problems: [SessionProblem.unreachable]);
      await pumpGate(t, svc);
      await t.pumpAndSettle();
      expect(find.textContaining('Could not reach Thunai'), findsOneWidget);
      expect(find.text('OPEN patient'), findsNothing);
      await t.tap(find.byKey(const Key('session-retry')));
      await t.pumpAndSettle();
      expect(find.text('OPEN patient'), findsOneWidget);
      expect(svc.opened.length, 2);
    });

    testWidgets('sample mode is named and the live screen never opens', (t) async {
      await pumpGate(t, FakeSessionService(problems: [SessionProblem.sampleMode, SessionProblem.sampleMode]));
      await t.pumpAndSettle();
      expect(find.textContaining('sample mode'), findsOneWidget);
      expect(find.text('OPEN patient'), findsNothing);
      await t.tap(find.byKey(const Key('session-retry')));
      await t.pumpAndSettle();
      expect(find.text('OPEN patient'), findsNothing); // still stopped: no silent switch to mock
    });
  });

  group('Support', () {
    Future<(int, String)> server(Uri uri, String method, String token, String? body) async {
      if (uri.path == '/v1/support/consent') {
        return (200, jsonEncode({'items': [{'scope': 'mood_sharing', 'granted': true}, {'scope': 'memory', 'granted': false}]}));
      }
      return (200, jsonEncode({'items': []}));
    }

    testWidgets('opens the dashboard with no token field, using the launch role', (t) async {
      final svc = FakeSessionService(token: _jwt('patient'));
      await t.pumpWidget(MaterialApp(home: SupportEntry(service: svc, role: 'patient', sendRequest: server)));
      await t.pumpAndSettle();
      expect(svc.opened, ['patient']);
      expect(find.byType(TextField), findsNothing);
      expect(find.text('Open dashboard'), findsNothing);
      expect(find.text('Sign out'), findsNothing);
      expect(find.text('Mood sharing is ON.'), findsWidgets);
    });

    testWidgets('a caregiver launch opens as the caregiver', (t) async {
      final svc = FakeSessionService(token: _jwt('caregiver'));
      await t.pumpWidget(MaterialApp(home: SupportEntry(service: svc, role: 'caregiver', sendRequest: server)));
      await t.pumpAndSettle();
      expect(svc.opened, ['caregiver']);
      expect(find.byType(TextField), findsNothing);
    });

    testWidgets('an expired session asks for a new one instead of showing a token form', (t) async {
      final svc = FakeSessionService(token: _jwt('patient'));
      Future<(int, String)> denied(Uri u, String m, String tok, String? b) async => (401, '{"code":"UNAUTHENTICATED"}');
      await t.pumpWidget(MaterialApp(home: SupportEntry(service: svc, role: 'patient', sendRequest: denied)));
      await t.pump();
      await t.pump(const Duration(milliseconds: 200));
      expect(svc.forgotten, contains('patient'));
      expect(find.byType(TextField), findsNothing);
    });
  });
}

String _jwt(String role) {
  String enc(Map<String, dynamic> m) => base64Url.encode(utf8.encode(jsonEncode(m))).replaceAll('=', '');
  return '${enc({'alg': 'HS256'})}.${enc({'role': role})}.sig';
}
