// Owner: Janet. Hands-free listening: speech starts a turn, a pause ends it, nothing is heard while a reply plays.
import 'dart:async';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';

class _MeterRecorder implements LevelRecorder {
  final _levels = StreamController<double>.broadcast();
  int starts = 0, stops = 0;
  @override
  Stream<double> get levels => _levels.stream;
  @override
  Future<void> start() async => starts++;
  @override
  Future<Uint8List> stop() async {
    stops++;
    return Uint8List(10);
  }

  Future<void> feed(Iterable<double> dbs) async {
    for (final d in dbs) {
      _levels.add(d);
      await Future<void>.delayed(Duration.zero);
    }
  }
}

class _Api implements VoiceApiPort {
  _Api({this.text = 'I feel scared'});
  final String text;
  int heard = 0;
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async {
    heard++;
    return Transcript(text, 'en', confidence: 0.9);
  }

  @override
  Future<String> speak(String text, String language) async => 'aud_1';
}

class _Player implements PlayerPort {
  int plays = 0;
  @override
  Future<void> play(String audioRef) async => plays++;
  @override
  Future<void> stop() async {}
}

const quiet = -50.0, loud = -20.0;

void main() {
  test('speech then a pause ends the turn by itself', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    expect(c.stage, VoiceStage.recording);
    await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud)]);
    expect(c.speechHeard, isTrue);
    expect(c.stage, VoiceStage.recording); // still talking
    await rec.feed(List.filled(16, quiet));
    await Future<void>.delayed(Duration.zero);
    expect(c.stage, VoiceStage.review);
    expect(api.heard, 1);
    expect(c.transcript!.text, 'I feel scared');
  });

  test('a meter that starts at a very low reading does not make the room sound loud', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    await rec.feed([-160, -160, -160, -120, ...List.filled(30, -42.0)]);
    expect(c.speechHeard, isFalse);
    expect(api.heard, 0);
  });

  test('a single click or cough is not speech', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    await rec.feed([...List.filled(10, quiet), loud, ...List.filled(30, quiet)]);
    expect(c.speechHeard, isFalse);
    expect(c.stage, VoiceStage.recording);
    expect(api.heard, 0);
  });

  test('a steady loud room is not speech either', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    await rec.feed(List.filled(40, -30.0));
    expect(c.speechHeard, isFalse);
    expect(api.heard, 0);
  });

  test('tapping while nobody has spoken keeps listening and sends nothing', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    await rec.feed(List.filled(10, quiet));
    await c.toggle();
    expect(c.stage, VoiceStage.recording); // still listening: no second tap needed
    expect(api.heard, 0);
    expect(rec.starts, 2);
    await rec.feed([...List.filled(10, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
    await Future<void>.delayed(Duration.zero);
    expect(c.stage, VoiceStage.review); // and it still hears the next sentence
    expect(api.heard, 1);
  });

  test('twelve silent seconds restart the recording instead of sending it', () async {
    final rec = _MeterRecorder();
    final api = _Api();
    final c = VoiceController(recorder: rec, api: api, autoSendDelay: null);
    await c.startListening();
    await rec.feed(List.filled(125, quiet));
    expect(rec.starts, 2);
    expect(rec.stops, 1);
    expect(api.heard, 0);
    expect(c.stage, VoiceStage.recording);
  });

  test('an empty transcript goes back to listening without an error', () async {
    final rec = _MeterRecorder();
    final c = VoiceController(recorder: rec, api: _Api(text: ''), autoSendDelay: null);
    await c.startListening();
    await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
    await Future<void>.delayed(Duration.zero);
    expect(c.stage, VoiceStage.recording);
    expect(c.error, isNull);
    expect(rec.starts, 2);
  });

  test('it listens again only after the reply has finished playing', () async {
    final rec = _MeterRecorder();
    final player = _Player();
    final c = VoiceController(recorder: rec, api: _Api(), player: player, autoSendDelay: null);
    await c.startListening();
    await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
    await Future<void>.delayed(Duration.zero);
    await c.send('I feel scared');
    expect(player.plays, 1);
    expect(c.stage, VoiceStage.recording); // listening again, after the playback returned
    expect(rec.starts, 2);
  });

  test('the mic is closed before a reply is replayed', () async {
    final rec = _MeterRecorder();
    final player = _Player();
    final c = VoiceController(recorder: rec, api: _Api(), player: player, autoSendDelay: null);
    await c.startListening();
    await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
    await Future<void>.delayed(Duration.zero);
    await c.send('I feel scared');
    expect(c.stage, VoiceStage.recording);
    await c.replay();
    expect(rec.stops, greaterThanOrEqualTo(2)); // listening was stopped before the reply played
  });

  test('closing the screen stops the mic', () async {
    final rec = _MeterRecorder();
    final c = VoiceController(recorder: rec, api: _Api(), autoSendDelay: null);
    await c.startListening();
    await c.pauseListening();
    expect(c.stage, VoiceStage.idle);
    expect(rec.stops, 1);
  });

  test('without a loudness meter nothing starts by itself', () async {
    final c = VoiceController(recorder: MockRecorder(), api: MockVoiceApi());
    await c.startListening();
    expect(c.stage, VoiceStage.idle);
    expect(c.handsFree, isFalse);
  });

  group('automatic send', () {
    Future<VoiceController> spoken(_Api api, _Player player, {Duration? delay}) async {
      final rec = _MeterRecorder();
      final c = VoiceController(
          recorder: rec, api: api, player: player, autoSendDelay: delay ?? const Duration(milliseconds: 40));
      await c.startListening();
      await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
      await Future<void>.delayed(Duration.zero);
      return c;
    }

    test('a confident transcript is sent by itself after a short pause', () async {
      final player = _Player();
      final c = await spoken(_Api(), player);
      expect(c.stage, VoiceStage.review);
      expect(c.autoSending, isTrue);
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(c.reply, isNotNull);
      expect(player.plays, 1);
    });

    test('changing the words stops the automatic send', () async {
      final player = _Player();
      final c = await spoken(_Api(), player);
      c.cancelAutoSend();
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(c.stage, VoiceStage.review);
      expect(c.reply, isNull);
      expect(player.plays, 0);
    });

    test('an unsure transcript is never sent by itself', () async {
      final rec = _MeterRecorder();
      final c = VoiceController(
          recorder: rec, api: _UnsureApi(), autoSendDelay: const Duration(milliseconds: 40));
      await c.startListening();
      await rec.feed([...List.filled(9, quiet), ...List.filled(5, loud), ...List.filled(16, quiet)]);
      await Future<void>.delayed(const Duration(milliseconds: 120));
      expect(c.stage, VoiceStage.review);
      expect(c.autoSending, isFalse);
    });
  });
}

class _UnsureApi extends _Api {
  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async =>
      const Transcript('maybe', 'en', confidence: 0.2);
}
