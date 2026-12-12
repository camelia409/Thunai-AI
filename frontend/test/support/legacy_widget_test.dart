import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart';
import 'package:http/testing.dart';
import 'package:thunai_ai/features/support/legacy_api.dart';
import 'package:thunai_ai/features/support/legacy_editor.dart';
import 'package:thunai_ai/features/support/legacy_feature.dart';
import 'package:thunai_ai/features/support/legacy_recorder.dart';

void main() {
  testWidgets('legacy list and editor reflow on small screens at 200%', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 650);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = LegacyApi(
      'patient-fixture',
      client: MockClient((_) async => Response('{"items":[]}', 200)),
    );
    await tester.pumpWidget(
      MaterialApp(
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(
            context,
          ).copyWith(textScaler: const TextScaler.linear(2)),
          child: child!,
        ),
        home: LegacyFeature(api: api),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Simulation only'), findsOneWidget);
    final action = find.ancestor(
      of: find.text('New recording'),
      matching: find.byWidgetPredicate((widget) => widget is FilledButton),
    );
    await tester.scrollUntilVisible(
      action.hitTestable(),
      100,
      scrollable: find.byType(Scrollable).first,
    );
    expect(tester.getSize(action).height, greaterThanOrEqualTo(48));
    await tester.tap(action);
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Start recording').hitTestable(),
      140,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Start recording').hitTestable(), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('backgrounding during mic startup stops and discards capture', (
    tester,
  ) async {
    final pendingStart = Completer<bool>();
    final recorder = _Recorder(pendingStart: pendingStart.future);
    final api = LegacyApi(
      'patient-fixture',
      client: MockClient((_) async => Response('', 500)),
    );
    addTearDown(api.close);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpWidget(
      MaterialApp(
        home: LegacyEditor(api: api, createRecorder: () => recorder),
      ),
    );
    await tester.ensureVisible(find.text('Start recording'));
    await tester.tap(find.text('Start recording'));
    await tester.pump();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    pendingStart.complete(true);
    await tester.pump();
    final stopsWhileHidden = recorder.stops;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(stopsWhileHidden, 1);
    expect(find.text('This is my own original recording.'), findsNothing);
    expect(find.text('Start recording'), findsOneWidget);
  });

  testWidgets(
    'patient can retry denied mic access and must attest before upload',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(1000, 900));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final recorder = _Recorder();
      final uploads = <Request>[];
      final messages = <Map<String, Object>>[];
      final client = MockClient((request) async {
        expect(request.url.path, '/v1/support/legacy');
        expect(request.headers['authorization'], 'Bearer patient-fixture');
        if (request.method == 'GET') {
          return Response(jsonEncode({'items': messages}), 200);
        }
        expect(request.method, 'POST');
        uploads.add(request);
        final draft = {
          'id': 'lgm_fixture',
          'title': 'For family',
          'language': 'en',
          'status': 'draft',
          'duration_ms': 1200,
        };
        messages.add(draft);
        return Response(jsonEncode(draft), 201);
      });
      await tester.pumpWidget(
        MaterialApp(
          home: LegacyFeature(
            api: LegacyApi('patient-fixture', client: client),
            createRecorder: () => recorder,
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('New recording'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.widgetWithText(TextFormField, 'Message title'),
        'For family',
      );

      final save = find.widgetWithText(FilledButton, 'Save draft');
      expect(tester.widget<FilledButton>(save).onPressed, isNull);
      await tester.tap(find.text('Start recording'));
      await tester.pumpAndSettle();
      expect(
        find.text('Allow microphone access to record your message.'),
        findsOneWidget,
      );
      expect(uploads, isEmpty);

      recorder.permission = true;
      await tester.tap(find.text('Start recording'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Stop recording'));
      await tester.pumpAndSettle();
      expect(find.text('Recording ready.'), findsOneWidget);
      expect(tester.widget<FilledButton>(save).onPressed, isNull);
      expect(uploads, isEmpty);

      await tester.tap(find.text('This is my own original recording.'));
      await tester.pumpAndSettle();
      await tester.tap(save);
      await tester.pumpAndSettle();
      expect(uploads, hasLength(1));
      expect(uploads.single.body, contains('name="original_recording"'));
      expect(uploads.single.body, contains('true'));
      expect(uploads.single.body, contains('filename="legacy.wav"'));
      expect(find.text('For family'), findsOneWidget);
      expect(find.text('Draft · 0:02'), findsOneWidget);
    },
  );
}

class _Recorder implements LegacyRecorder {
  _Recorder({this.pendingStart});

  final Future<bool>? pendingStart;
  bool permission = false;
  int stops = 0;

  @override
  Future<bool> start() async => await pendingStart ?? permission;

  @override
  Future<Uint8List> stop() async {
    stops++;
    return Uint8List.fromList([1, 2, 3]);
  }

  @override
  Future<void> dispose() async {}
}
