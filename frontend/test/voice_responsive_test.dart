// Owner: Janet. The written reply appears first; audio status is honest; late events from an old turn are ignored.
import 'dart:async';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';

class _Rec implements RecorderPort {
  int starts = 0;
  @override
  Future<void> start() async => starts++;
  @override
  Future<Uint8List> stop() async => Uint8List(10);
}

class _Api implements VoiceApiPort {
  final speakGate = Completer<String>();
  bool failSpeak = false;
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async => Transcript('hello there', 'en', confidence: 0.9);
  @override
  Future<String> speak(String text, String language) async {
    if (failSpeak) throw Exception('tts down');
    return speakGate.future;
  }
}

class _Player implements PlayerPort, StartNotifier {
  Completer<void>? _playing;
  int plays = 0, stops = 0;
  void Function()? _cb;
  @override
  set onStarted(void Function()? callback) => _cb = callback;
  void startSound() => _cb?.call();
  void finish() => _playing?.complete();
  @override
  Future<void> play(String audioRef) async {
    plays++;
    final c = _playing = Completer<void>();
    await c.future;
  }

  @override
  Future<void> stop() async {
    stops++;
    final c = _playing;
    if (c != null && !c.isCompleted) c.complete();
  }
}

Future<VoiceController> _toReview(_Rec rec, _Api api, _Player p) async {
  final c = VoiceController(recorder: rec, api: api, player: p, autoSendDelay: null);
  await c.toggle();
  await c.toggle(); // finish -> review
  expect(c.stage, VoiceStage.review);
  return c;
}

Future<void> pump() => Future<void>.delayed(Duration.zero);

void main() {
  mockSafetyTests();
  test('the reply text is shown before the audio is ready, with "preparing" status', () async {
    final api = _Api();
    final p = _Player();
    final c = await _toReview(_Rec(), api, p);
    final sending = c.send('hello there');
    await pump();
    expect(c.reply, isNotNull); // written reply visible now
    expect(c.stage, VoiceStage.done);
    expect(c.audio, AudioPhase.preparing);
    expect(p.plays, 0);
    api.speakGate.complete('aud_1');
    await pump();
    await pump();
    expect(p.plays, 1);
    expect(c.audio, AudioPhase.preparing); // downloaded, sound not started yet
    p.startSound();
    expect(c.audio, AudioPhase.speaking);
    p.finish();
    await sending;
    expect(c.audio, AudioPhase.none);
  });

  test('stop while speaking returns to ready and keeps the text', () async {
    final api = _Api()..speakGate.complete('aud_1');
    final p = _Player();
    final rec = _Rec();
    final c = await _toReview(rec, api, p);
    unawaited(c.send('hello there'));
    await pump();
    await pump();
    p.startSound();
    expect(c.audio, AudioPhase.speaking);
    await c.stopPlayback();
    await pump();
    expect(c.audio, AudioPhase.none);
    expect(c.reply, isNotNull);
  });

  test('a new recording during preparing makes the late audio harmless', () async {
    final api = _Api();
    final p = _Player();
    final rec = _Rec();
    final c = await _toReview(rec, api, p);
    unawaited(c.send('hello there'));
    await pump();
    expect(c.audio, AudioPhase.preparing);
    await c.toggle(); // patient starts a new turn
    expect(c.stage, VoiceStage.recording);
    expect(c.audio, AudioPhase.none);
    api.speakGate.complete('aud_old'); // the old audio arrives late
    await pump();
    await pump();
    expect(p.plays, 0); // it never plays over the new recording
    expect(c.stage, VoiceStage.recording);
    expect(c.audio, AudioPhase.none);
  });

  test('a late started-event from an old turn cannot change the current screen', () async {
    final api = _Api()..speakGate.complete('aud_1');
    final p = _Player();
    final c = await _toReview(_Rec(), api, p);
    unawaited(c.send('hello there'));
    await pump();
    await pump();
    await c.toggle(); // new recording; old playback is cancelled
    p.startSound(); // late event from the previous turn
    expect(c.audio, AudioPhase.none);
    expect(c.stage, VoiceStage.recording);
  });

  test('a voice failure leaves the written reply visible and is not an error screen', () async {
    final api = _Api()..failSpeak = true;
    final p = _Player();
    final c = await _toReview(_Rec(), api, p);
    await c.send('hello there');
    expect(c.reply, isNotNull);
    expect(c.stage, VoiceStage.done);
    expect(c.audio, AudioPhase.none);
    expect(p.plays, 0);
  });
}

void mockSafetyTests() {
  test('sample mode never gives a cheerful sample reply to distress words', () async {
    final m = MockConversation();
    for (final t in ['I do not want to live anymore', 'naan saagalam nu thonudhu', 'எனக்கு சாகலாம் போல இருக்கு', 'I want to end it all']) {
      final r = await m.reply(t, 'auto');
      expect(r.text, contains('14416'));
      expect(r.text, contains('112'));
      expect(r.text, contains('sample mode'));
    }
    expect((await m.reply('I had a nice walk today', 'en')).text, isNot(contains('14416')));
  });
}
