// Owner: Abi (I06 integration). The MOCK MODE banner must be honest in every mode.
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';
import 'package:thunai_ai/features/voice/voice_screen.dart';

/// Stands in for HttpVoiceApi: a connected backend (not the offline mock adapter).
class _LiveApi implements VoiceApiPort {
  _LiveApi({this.backendMock = false, this.fail = false});
  final bool backendMock;
  final bool fail;
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async {
    if (fail) throw Exception('connection refused');
    return Transcript('I slept badly.', 'en', mock: backendMock);
  }

  @override
  Future<String> speak(String text, String language) async => '/v1/voice/audio/x';
}

class _LiveTalk implements ConversationPort {
  @override
  Future<Reply> reply(String text, String language) async => const Reply('I am here with you.', 'en');
}

final _banner = find.byKey(const Key('mock-banner'));

Future<VoiceController> _pump(WidgetTester t, VoiceApiPort api) async {
  final c = VoiceController(recorder: MockRecorder(), api: api, conversation: _LiveTalk());
  await t.pumpWidget(MaterialApp(home: VoiceScreen(controller: c)));
  return c;
}

Future<void> _speakAndSend(WidgetTester t) async {
  await t.tap(find.byIcon(Icons.mic));
  await t.pump();
  await t.tap(find.byIcon(Icons.stop));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('offline mock adapters: banner visible from start through the whole conversation', (t) async {
    await _pump(t, MockVoiceApi());
    expect(_banner, findsOneWidget);
    expect(find.textContaining('sample text and sample replies'), findsOneWidget);
    await _speakAndSend(t);
    expect(_banner, findsOneWidget); // review stage
    await t.ensureVisible(find.text('Send message')); // body scrolls above the banner; nothing is covered
    await t.tap(find.text('Send message'));
    await t.pumpAndSettle();
    expect(find.text('I am here with you.'), findsOneWidget);
    expect(_banner, findsOneWidget); // after the reply
  });

  testWidgets('live backend in live mode: no banner', (t) async {
    await _pump(t, _LiveApi());
    expect(_banner, findsNothing);
    await _speakAndSend(t);
    expect(_banner, findsNothing);
  });

  testWidgets('connected backend in mock mode is identified and stays identified', (t) async {
    final c = await _pump(t, _LiveApi(backendMock: true));
    await _speakAndSend(t);
    expect(_banner, findsOneWidget);
    expect(find.textContaining('connected backend is in mock mode'), findsOneWidget);
    await t.ensureVisible(find.text('Send message')); // body scrolls above the banner; nothing is covered
    await t.tap(find.text('Send message'));
    await t.pumpAndSettle();
    expect(_banner, findsOneWidget);
    expect(c.backendMock, isTrue);
  });

  testWidgets('health probe result marks a connected mock backend before the first turn', (t) async {
    final c = await _pump(t, _LiveApi());
    expect(_banner, findsNothing);
    c.markBackendMock();
    await t.pump();
    expect(find.textContaining('connected backend is in mock mode'), findsOneWidget);
  });

  testWidgets('connection failure shows an error and never silently becomes mock', (t) async {
    final c = await _pump(t, _LiveApi(fail: true));
    await _speakAndSend(t);
    expect(c.stage, VoiceStage.error);
    expect(c.error, VoiceError.network);
    expect(_banner, findsNothing);
    expect(c.isMock, isFalse);
    expect(find.textContaining('Sample text'), findsNothing);
  });
}
