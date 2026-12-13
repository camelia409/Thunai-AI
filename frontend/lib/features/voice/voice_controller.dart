// Owner: Janet. Voice screen state + the two ports it depends on.
// Mock-first: MockRecorder / MockVoiceApi need no packages, mic or backend.
// Real adapters (mic recording, HTTP to /v1/voice/*) implement the same ports later.
import 'dart:async';
import 'package:flutter/foundation.dart';

enum VoiceStage { idle, recording, transcribing, review, replying, done, error }

/// Where the spoken reply is: being made and downloaded, or playing. Independent of the written reply.
enum AudioPhase { none, preparing, speaking }

enum VoiceError { permissionDenied, silence, network, unknown }

/// Below this the patient is asked to check the words carefully.
const lowConfidence = 0.5;

class Transcript {
  const Transcript(this.text, this.language, {this.mock = false, this.confidence = 1});
  final String text;
  final String language; // ta | en | mixed
  final bool mock;
  final double confidence;
}

class Reply {
  const Reply(this.text, this.language, {this.noteDraft});
  final String text;
  final String language;

  /// Unsaved doctor-notes suggestion from the server (the patient's own words), or null.
  final String? noteDraft;
}

class MicPermissionDenied implements Exception {}

class SilenceDetected implements Exception {}

/// Records audio. Throws [MicPermissionDenied] if the mic is blocked.
abstract class RecorderPort {
  Future<void> start();
  Future<Uint8List> stop();
}

/// A recorder that also reports how loud it is (dB, about -60 quiet to 0 loud), one value per
/// [levelInterval] while recording. With one, the app listens by itself and stops when the patient pauses.
abstract class LevelRecorder implements RecorderPort {
  Stream<double> get levels;
}

const levelInterval = Duration(milliseconds: 100);
const _calibrationSamples = 8; // the first 0.8 s only teaches the room-noise level
const _invalidDb = -80.0; // readings below this are the meter warming up, not sound
const _speechSamples = 3; // 0.3 s clearly above the room noise counts as speech
const _endSilenceSamples = 10; // 1.0 s of quiet after speech ends the turn
const _noSpeechSamples = 120; // 12 s of nothing: throw the recording away and keep listening
const _speechRise = 10.0; // dB above the room noise
const _quietRise = 6.0; // within this many dB of the room noise counts as quiet
const _minSpeechDb = -45.0;

/// Talks to POST /v1/voice/transcribe and /v1/voice/speak.
abstract class VoiceApiPort {
  Future<Transcript> transcribe(Uint8List audio, String language);

  /// Returns a short-lived audio reference (never raw patient audio).
  Future<String> speak(String text, String language);
}

/// Talks to POST /v1/conversation/reply. Only ever receives text the patient confirmed.
abstract class ConversationPort {
  Future<Reply> reply(String text, String language);
}

/// Plays a reply from its audio reference.
abstract class PlayerPort {
  Future<void> play(String audioRef);
  Future<void> stop();
}

/// A player that reports the moment sound actually starts (so the screen can say "Speaking").
abstract class StartNotifier {
  set onStarted(void Function()? callback);
}

/// Sarvam's short-audio limit is 30 s, so recording stops itself just before.
const maxRecording = Duration(seconds: 28);

class MockConversation implements ConversationPort {
  /// Sample mode has no safety layer. For words that suggest the person may be in danger it must not give a
  /// cheerful sample reply: it says so plainly and points to the helplines. Deliberately broad, never a
  /// substitute for the live safety check.
  static final _distress = RegExp(
      r"(suicid|kill myself|end my life|end it all|want to die|wanna die|don'?t want to live|do not want to live|"
      r"not worth living|better off without me|never wake up|saag|saav|sethu|uyir vendam|thookku|"
      r"சாக|சாவ|செத்|உயிர|தற்கொலை|வாழ பிடிக்க|வாழ விருப்பம்)",
      caseSensitive: false);

  @override
  Future<Reply> reply(String text, String language) async {
    if (_distress.hasMatch(text)) {
      return const Reply(
          'This is sample mode, not a live reply. If you are thinking of ending your life, please call '
          'Tele-MANAS on 14416 (free, any hour) or 112 now, and tell someone you trust.',
          'en');
    }
    return Reply("Thank you for telling me. I'm here with you.", 'en');
  }
}

class MockRecorder implements RecorderPort {
  MockRecorder({this.denied = false});
  final bool denied;
  @override
  Future<void> start() async {
    if (denied) throw MicPermissionDenied();
  }

  @override
  Future<Uint8List> stop() async => Uint8List.fromList(List.filled(32000, 0));
}

class MockVoiceApi implements VoiceApiPort {
  static const samples = {
    'en': "I feel scared about tomorrow's scan.",
    'ta': 'நாளைக்கு ஸ்கேன் இருக்கு, எனக்கு பயமா இருக்கு.',
    'mixed': 'Naalaikku scan irukku, romba bayama irukku.',
  };

  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async {
    final lang = samples.containsKey(language) ? language : 'en';
    return Transcript(samples[lang]!, lang, mock: true);
  }

  @override
  Future<String> speak(String text, String language) async => 'mock-audio-ref';
}

class VoiceController extends ChangeNotifier {
  VoiceController(
      {required this.recorder,
      required this.api,
      ConversationPort? conversation,
      this.player,
      this.autoSendDelay = const Duration(milliseconds: 1500)})
      : conversation = conversation ?? MockConversation();
  final RecorderPort recorder;
  final VoiceApiPort api;
  final ConversationPort conversation;
  /// True when no backend is connected: the screen must say so clearly.
  bool get isMock => api is MockVoiceApi || backendMock;

  /// I06: a real backend is connected but reports mock mode (from /health or a mock transcript).
  /// Latches on: once a mock backend is seen, the banner stays for the whole conversation.
  bool backendMock = false;
  void markBackendMock() {
    if (backendMock) return;
    backendMock = true;
    notifyListeners();
  }
  Reply? reply;

  /// True once the current reply's note suggestion was saved, so it cannot be added twice.
  bool noteAdded = false;
  void markNoteAdded() {
    noteAdded = true;
    notifyListeners();
  }
  String? audioRef;
  final PlayerPort? player;

  /// Hands-free only: a confident transcript is sent by itself after this pause, so the patient has a
  /// moment to change it. Null turns this off (the patient then always taps Send).
  final Duration? autoSendDelay;
  Timer? _autoSend;
  bool get autoSending => _autoSend?.isActive ?? false;
  bool playbackFailed = false;
  AudioPhase audio = AudioPhase.none;
  /// Bumped for every new turn, replay or recording; late events from an earlier one are ignored.
  int _turn = 0;
  Timer? _limit;
  StreamSubscription<double>? _levels;
  bool speechHeard = false;
  double? _floor;
  final _calib = <double>[];
  int _samples = 0, _loud = 0, _quiet = 0;
  bool _restarting = false;

  /// True when the recorder reports loudness: the app listens without a tap.
  bool get handsFree => recorder is LevelRecorder;

  VoiceStage stage = VoiceStage.idle;
  VoiceError? error;
  Transcript? transcript;
  /// The patient never picks a language: the backend detects it (Tamil, English or Tanglish).
  final String language = 'auto';

  void _set(VoiceStage s, {VoiceError? err}) {
    stage = s;
    error = err;
    notifyListeners();
  }

  /// Tap while listening and nothing was said: start a fresh listen (it never stays off). Tap after speech: finish now.
  /// Tap when idle: start. Without a loudness meter one tap starts and the next stops.
  Future<void> toggle() async {
    if (stage == VoiceStage.recording) {
      if (handsFree && !speechHeard) return _restart(); // nobody spoke yet: keep listening, never switch off
      return _finish();
    }
    if (stage == VoiceStage.transcribing || stage == VoiceStage.replying) return;
    _autoSend?.cancel();
    await _begin(clear: true);
  }

  /// Start listening without a tap (only when the recorder has a loudness meter).
  Future<void> startListening() async {
    if (!handsFree) return;
    if (stage != VoiceStage.idle && stage != VoiceStage.done) return;
    await _begin(clear: false);
  }

  /// Stop listening and drop the recording (screen closed or app in the background).
  Future<void> pauseListening() async {
    if (stage == VoiceStage.recording) await _stopListening();
  }

  Future<void> _begin({required bool clear}) async {
    if (clear) {
      transcript = null;
      reply = null;
      audioRef = null;
    }
    _turn++; // a new recording ends the previous turn's audio
    audio = AudioPhase.none;
    try {
      await _stopPlayback();
      await recorder.start();
      _armLimit();
      speechHeard = false;
      _floor = null;
      _calib.clear();
      _samples = _loud = _quiet = 0;
      if (recorder is LevelRecorder) {
        await _levels?.cancel();
        _levels = (recorder as LevelRecorder).levels.listen(_onLevel);
      }
      _set(VoiceStage.recording);
    } on MicPermissionDenied {
      _set(VoiceStage.error, err: VoiceError.permissionDenied);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.unknown);
    }
  }

  void _armLimit() {
    _limit?.cancel();
    _limit = Timer(maxRecording, () {
      if (stage == VoiceStage.recording) _finish();
    });
  }

  void _onLevel(double db) {
    if (stage != VoiceStage.recording || _restarting) return;
    _samples++;
    if (_samples <= _calibrationSamples) {
      if (db > _invalidDb) _calib.add(db); // learn how loud the room is
      return;
    }
    if (_floor == null) {
      if (_calib.isEmpty) return; // the meter is still warming up
      final sorted = [..._calib]..sort();
      _floor = sorted[sorted.length ~/ 2];
    }
    if (!speechHeard) {
      final f = _floor!;
      // The floor follows quieter moments down and rises only slowly.
      final floor = _floor = db < f ? f + (db - f) * 0.1 : f + (db - f) * 0.02;
      if (_samples > _calibrationSamples && db > floor + _speechRise && db > _minSpeechDb) {
        if (++_loud >= _speechSamples) {
          speechHeard = true;
          _quiet = 0;
          transcript = null; // a new turn: the last one leaves the screen
          reply = null;
          audioRef = null;
          notifyListeners();
        }
      } else {
        _loud = 0;
      }
      if (_samples >= _noSpeechSamples) _restart();
    } else if (db < _floor! + _quietRise) {
      if (++_quiet >= _endSilenceSamples) _finish();
    } else {
      _quiet = 0;
    }
  }

  /// Nobody spoke for a while: drop the recording and start a fresh one.
  Future<void> _restart() async {
    _restarting = true;
    try {
      await recorder.stop();
      await recorder.start();
      _armLimit();
      _floor = null;
      _calib.clear();
      _samples = _loud = 0;
    } catch (_) {
      await _levels?.cancel();
      _set(VoiceStage.error, err: VoiceError.unknown);
    } finally {
      _restarting = false;
    }
  }

  Future<void> _stopListening() async {
    _limit?.cancel();
    await _levels?.cancel();
    _levels = null;
    try {
      await recorder.stop();
    } catch (_) {}
    _set(VoiceStage.idle);
  }

  Future<void> _finish() async {
    _limit?.cancel();
    await _levels?.cancel();
    _levels = null;
    _set(VoiceStage.transcribing);
    try {
      final audio = await recorder.stop();
      final result = await api.transcribe(audio, language);
      if (result.mock && api is! MockVoiceApi) backendMock = true; // connected, but backend is in mock mode
      if (result.text.trim().isEmpty) throw SilenceDetected();
      transcript = result;
      _set(VoiceStage.review); // sent only after the patient confirms, or after a pause if confident
      _maybeAutoSend(result);
    } on SilenceDetected {
      if (handsFree) {
        _set(VoiceStage.idle); // heard nothing useful: just keep listening
        await startListening();
        return;
      }
      _set(VoiceStage.error, err: VoiceError.silence);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.network);
    }
  }

  void _maybeAutoSend(Transcript t) {
    final delay = autoSendDelay;
    if (!handsFree || delay == null || t.confidence < lowConfidence) return; // unsure: the patient checks it
    _autoSend?.cancel();
    _autoSend = Timer(delay, () {
      if (stage == VoiceStage.review) send(transcript!.text);
    });
  }

  /// The patient is changing the words or wants to say it again: do not send by itself.
  void cancelAutoSend() {
    if (!autoSending) return;
    _autoSend?.cancel();
    notifyListeners();
  }

  /// The patient confirmed (and possibly corrected) the words: only now are they sent.
  Future<void> send(String text) async {
    _autoSend?.cancel();
    final words = text.trim();
    if (stage != VoiceStage.review || words.isEmpty) return;
    transcript = Transcript(words, transcript!.language,
        mock: transcript!.mock, confidence: transcript!.confidence);
    final turn = ++_turn;
    _set(VoiceStage.replying);
    try {
      reply = await conversation.reply(words, transcript!.language);
      noteAdded = false;
    } catch (_) {
      _set(VoiceStage.review, err: VoiceError.network); // keep the words so they can resend
      return;
    }
    // The written reply is shown now; the voice follows when it is ready.
    audioRef = null;
    playbackFailed = false;
    audio = AudioPhase.preparing;
    _set(VoiceStage.done);
    try {
      audioRef = await api.speak(reply!.text, reply!.language);
    } catch (_) {
      audioRef = null; // the written reply is still shown
    }
    if (turn != _turn) return; // the patient moved on while the voice was being made
    await _playReply(turn);
    // The reply has finished playing (or was stopped): listen again, never while it plays.
    if (turn == _turn && stage == VoiceStage.done) await startListening();
  }

  /// Play (or replay) the spoken reply. The written reply stays visible if this fails.
  Future<void> replay() async {
    if (player == null || audioRef == null) return;
    if (stage == VoiceStage.recording) await _stopListening(); // the mic must not hear the reply
    await _playReply(++_turn);
  }

  Future<void> _playReply(int turn) async {
    final p = player;
    if (p == null || audioRef == null) {
      if (turn == _turn) {
        audio = AudioPhase.none;
        notifyListeners();
      }
      return;
    }
    playbackFailed = false;
    audio = AudioPhase.preparing; // downloading the audio
    notifyListeners();
    if (p is StartNotifier) {
      (p as StartNotifier).onStarted = () {
        if (turn != _turn || audio != AudioPhase.preparing) return;
        audio = AudioPhase.speaking;
        notifyListeners();
      };
    } else {
      audio = AudioPhase.speaking; // this player cannot tell us when sound starts
      notifyListeners();
    }
    try {
      await p.play(audioRef!);
    } catch (_) {
      if (turn == _turn) playbackFailed = true;
    }
    if (p is StartNotifier) (p as StartNotifier).onStarted = null;
    if (turn == _turn) {
      audio = AudioPhase.none;
      notifyListeners();
    }
  }

  /// Silence the spoken reply; the written reply stays.
  Future<void> stopPlayback() async {
    _turn++; // anything still pending for this reply is dropped
    await _stopPlayback();
    if (stage == VoiceStage.done) await startListening(); // ready for the next turn
  }

  Future<void> _stopPlayback() async {
    if (audio != AudioPhase.none) {
      audio = AudioPhase.none;
      notifyListeners();
    }
    try {
      await player?.stop();
    } catch (_) {}
  }

  /// Clear an error and go back to the start so the person can try again.
  void retry() {
    _set(VoiceStage.idle);
    startListening();
  }
}
