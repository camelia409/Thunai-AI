// Owner: Janet. Widget tests for the voice mic screen (mock recorder + mock API).
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';
import 'package:thunai_ai/features/voice/voice_screen.dart';

class _EmptyApi extends MockVoiceApi {
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async => const Transcript('  ', 'en');
}

class _SpyConversation implements ConversationPort {
  _SpyConversation({this.fail = false});
  bool fail;
  final sent = <String>[];
  final languages = <String>[];
  @override
  Future<Reply> reply(String text, String language) async {
    if (fail) throw Exception('offline');
    sent.add(text);
    languages.add(language);
    return const Reply('I am here.', 'en');
  }
}

class _UnsureApi extends MockVoiceApi {
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async =>
      const Transcript('kimchi', 'en', confidence: 0.2);
}

class _FailingApi extends MockVoiceApi {
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async => throw Exception('offline');
}

class _SpyPlayer implements PlayerPort {
  _SpyPlayer({this.fail = false});
  final bool fail;
  final played = <String>[];
  @override
  Future<void> play(String audioRef) async {
    if (fail) throw Exception('no audio');
    played.add(audioRef);
  }

  int stops = 0;
  @override
  Future<void> stop() async => stops++;
}

Future<void> _speak(WidgetTester t) async {
  await t.tap(find.byIcon(Icons.mic));
  await t.pump();
  await t.tap(find.byIcon(Icons.stop));
  await t.pumpAndSettle();
}

Future<VoiceController> _pump(WidgetTester t,
    {RecorderPort? rec, VoiceApiPort? api, ConversationPort? talk}) async {
  final c = VoiceController(
      recorder: rec ?? MockRecorder(), api: api ?? MockVoiceApi(), conversation: talk);
  await t.pumpWidget(MaterialApp(home: VoiceScreen(controller: c)));
  return c;
}

void main() {
  testWidgets('tap, tap shows the transcript', (t) async {
    await _pump(t);
    await t.tap(find.byIcon(Icons.mic));
    await t.pump();
    expect(find.text('Listening... tap again when you are done'), findsOneWidget);
    await t.tap(find.byIcon(Icons.stop));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('words')), findsOneWidget);
    expect(find.text("I feel scared about tomorrow's scan."), findsOneWidget);
    expect(find.text('Sample text (mock mode)'), findsOneWidget);
    expect(find.textContaining('MOCK MODE'), findsOneWidget);
  });

  testWidgets('nothing is sent until confirmed, and the correction is what gets sent', (t) async {
    final talk = _SpyConversation();
    await _pump(t, talk: talk);
    await _speak(t);
    expect(talk.sent, isEmpty);
    await t.enterText(find.byKey(const Key('words')), 'I feel scared about my chemo.');
    await t.ensureVisible(find.text('Send'));
    await t.tap(find.text('Send'));
    await t.pumpAndSettle();
    expect(talk.sent, ['I feel scared about my chemo.']);
    expect(find.byKey(const Key('reply')), findsOneWidget);
  });

  testWidgets('an unsure transcript asks the patient to check it', (t) async {
    final talk = _SpyConversation();
    await _pump(t, api: _UnsureApi(), talk: talk);
    await _speak(t);
    expect(find.textContaining('not sure I heard'), findsOneWidget);
    expect(talk.sent, isEmpty);
  });

  testWidgets('a failed send keeps the words for another try', (t) async {
    final talk = _SpyConversation(fail: true);
    await _pump(t, talk: talk);
    await _speak(t);
    await t.ensureVisible(find.text('Send'));
    await t.tap(find.text('Send'));
    await t.pumpAndSettle();
    expect(find.textContaining('did not send'), findsOneWidget);
    expect(find.byKey(const Key('words')), findsOneWidget);
  });

  testWidgets('typing works when the microphone is blocked', (t) async {
    final talk = _SpyConversation();
    await _pump(t, rec: MockRecorder(denied: true), talk: talk);
    await t.tap(find.byIcon(Icons.mic));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('typed')), 'எனக்கு பயமா இருக்கு');
    await t.ensureVisible(find.byIcon(Icons.send));
    await t.tap(find.byIcon(Icons.send));
    await t.pumpAndSettle();
    expect(talk.sent, ['எனக்கு பயமா இருக்கு']);
    expect(find.byKey(const Key('reply')), findsOneWidget);
  });

  testWidgets('typed Tanglish is not labelled as English', (t) async {
    final talk = _SpyConversation();
    await _pump(t, talk: talk);
    await t.enterText(find.byKey(const Key('typed')), 'enakku romba bayama irukku');
    await t.ensureVisible(find.byIcon(Icons.send));
    await t.tap(find.byIcon(Icons.send));
    await t.pumpAndSettle();
    expect(talk.languages, ['auto']);
  });

  testWidgets('an empty typed message is not sent', (t) async {
    final talk = _SpyConversation();
    await _pump(t, talk: talk);
    await t.enterText(find.byKey(const Key('typed')), '   ');
    await t.ensureVisible(find.byIcon(Icons.send));
    await t.tap(find.byIcon(Icons.send));
    await t.pumpAndSettle();
    expect(talk.sent, isEmpty);
  });

  for (final fail in [false, true]) {
    testWidgets('reply audio ${fail ? 'failure keeps the text' : 'plays after sending'}', (t) async {
      final player = _SpyPlayer(fail: fail);
      final c = VoiceController(recorder: MockRecorder(), api: MockVoiceApi(), player: player);
      await t.pumpWidget(MaterialApp(home: VoiceScreen(controller: c)));
      await _speak(t);
      await t.ensureVisible(find.text('Send'));
      await t.tap(find.text('Send'));
      await t.pumpAndSettle();
      expect(find.byKey(const Key('reply')), findsOneWidget);
      expect(player.played, fail ? isEmpty : ['mock-audio-ref']);
      expect(find.textContaining('could not play'), fail ? findsOneWidget : findsNothing);
    });
  }

  testWidgets('Stop silences the reply and keeps the text', (t) async {
    final player = _SpyPlayer();
    final c = VoiceController(recorder: MockRecorder(), api: MockVoiceApi(), player: player);
    await t.pumpWidget(MaterialApp(home: VoiceScreen(controller: c)));
    await _speak(t);
    await t.ensureVisible(find.text('Send'));
    await t.tap(find.text('Send'));
    await t.pumpAndSettle();
    final before = player.stops;
    await t.ensureVisible(find.text('Stop'));
    await t.tap(find.text('Stop'));
    await t.pumpAndSettle();
    expect(player.stops, before + 1);
    expect(find.byKey(const Key('reply')), findsOneWidget);
  });

  testWidgets('recording stops by itself at the time limit', (t) async {
    final c = await _pump(t);
    await t.tap(find.byIcon(Icons.mic));
    await t.pump();
    await t.pump(maxRecording + const Duration(seconds: 1));
    await t.pumpAndSettle();
    expect(c.stage, VoiceStage.review);
  });

  testWidgets('language choice reaches the transcript', (t) async {
    await _pump(t);
    await t.tap(find.text('தமிழ்'));
    await t.pump();
    await t.tap(find.byIcon(Icons.mic));
    await t.pump();
    await t.tap(find.byIcon(Icons.stop));
    await t.pumpAndSettle();
    expect(find.text('நாளைக்கு ஸ்கேன் இருக்கு, எனக்கு பயமா இருக்கு.'), findsOneWidget);
  });

  testWidgets('denied microphone shows a clear message and a retry', (t) async {
    await _pump(t, rec: MockRecorder(denied: true));
    await t.tap(find.byIcon(Icons.mic));
    await t.pumpAndSettle();
    expect(find.textContaining('microphone is blocked'), findsOneWidget);
    await t.tap(find.byIcon(Icons.refresh));
    await t.pump();
    expect(find.text('Tap the circle and speak'), findsOneWidget);
  });

  testWidgets('silence does not crash and offers a retry', (t) async {
    await _pump(t, api: _EmptyApi());
    await t.tap(find.byIcon(Icons.mic));
    await t.pump();
    await t.tap(find.byIcon(Icons.stop));
    await t.pumpAndSettle();
    expect(find.textContaining('could not hear anything'), findsOneWidget);
    expect(find.byIcon(Icons.refresh), findsOneWidget);
  });

  testWidgets('a failed request shows a retry message', (t) async {
    await _pump(t, api: _FailingApi());
    await t.tap(find.byIcon(Icons.mic));
    await t.pump();
    await t.tap(find.byIcon(Icons.stop));
    await t.pumpAndSettle();
    expect(find.textContaining('Something went wrong'), findsOneWidget);
  });
}
