// Owner: Janet. Voice screen state + the two ports it depends on.
// Mock-first: MockRecorder / MockVoiceApi need no packages, mic or backend.
// Real adapters (mic recording, HTTP to /v1/voice/*) implement the same ports later.
import 'dart:async';
import 'package:flutter/foundation.dart';

enum VoiceStage { idle, recording, transcribing, review, replying, done, error }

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
  const Reply(this.text, this.language);
  final String text;
  final String language;
}

class MicPermissionDenied implements Exception {}

class SilenceDetected implements Exception {}

/// Records audio. Throws [MicPermissionDenied] if the mic is blocked.
abstract class RecorderPort {
  Future<void> start();
  Future<Uint8List> stop();
}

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

/// Sarvam's short-audio limit is 30 s, so recording stops itself just before.
const maxRecording = Duration(seconds: 28);

class MockConversation implements ConversationPort {
  @override
  Future<Reply> reply(String text, String language) async =>
      Reply("Thank you for telling me. I'm here with you.", 'en');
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
  VoiceController({required this.recorder, required this.api, ConversationPort? conversation, this.player})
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
  String? audioRef;
  final PlayerPort? player;
  bool playbackFailed = false;
  Timer? _limit;

  VoiceStage stage = VoiceStage.idle;
  VoiceError? error;
  Transcript? transcript;
  String language = 'auto'; // auto | ta | en | mixed

  void setLanguage(String value) {
    language = value;
    notifyListeners();
  }

  void _set(VoiceStage s, {VoiceError? err}) {
    stage = s;
    error = err;
    notifyListeners();
  }

  /// One tap starts, the next tap stops and transcribes.
  Future<void> toggle() async {
    if (stage == VoiceStage.recording) return _finish();
    if (stage == VoiceStage.transcribing || stage == VoiceStage.replying) return;
    transcript = null;
    reply = null;
    audioRef = null;
    try {
      await _stopPlayback();
      await recorder.start();
      _limit = Timer(maxRecording, () {
        if (stage == VoiceStage.recording) _finish();
      });
      _set(VoiceStage.recording);
    } on MicPermissionDenied {
      _set(VoiceStage.error, err: VoiceError.permissionDenied);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.unknown);
    }
  }

  Future<void> _finish() async {
    _limit?.cancel();
    _set(VoiceStage.transcribing);
    try {
      final audio = await recorder.stop();
      final result = await api.transcribe(audio, language);
      if (result.mock && api is! MockVoiceApi) backendMock = true; // connected, but backend is in mock mode
      if (result.text.trim().isEmpty) throw SilenceDetected();
      transcript = result;
      _set(VoiceStage.review); // nothing is sent until the patient confirms
    } on SilenceDetected {
      _set(VoiceStage.error, err: VoiceError.silence);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.network);
    }
  }

  /// The patient confirmed (and possibly corrected) the words: only now are they sent.
  Future<void> send(String text) async {
    final words = text.trim();
    if (stage != VoiceStage.review || words.isEmpty) return;
    transcript = Transcript(words, transcript!.language,
        mock: transcript!.mock, confidence: transcript!.confidence);
    _set(VoiceStage.replying);
    try {
      reply = await conversation.reply(words, transcript!.language);
    } catch (_) {
      _set(VoiceStage.review, err: VoiceError.network); // keep the words so they can resend
      return;
    }
    try {
      audioRef = await api.speak(reply!.text, reply!.language);
    } catch (_) {
      audioRef = null; // the written reply is still shown
    }
    _set(VoiceStage.done);
    await replay();
  }

  /// Play (or replay) the spoken reply. The written reply stays visible if this fails.
  Future<void> replay() async {
    if (player == null || audioRef == null) return;
    playbackFailed = false;
    try {
      await player!.play(audioRef!);
    } catch (_) {
      playbackFailed = true;
    }
    notifyListeners();
  }

  /// Silence the spoken reply; the written reply stays.
  Future<void> stopPlayback() => _stopPlayback();

  Future<void> _stopPlayback() async {
    try {
      await player?.stop();
    } catch (_) {}
  }

  /// Text fallback: the patient typed the words, so they go straight out.
  Future<void> sendTyped(String text) async {
    final words = text.trim();
    if (words.isEmpty ||
        stage == VoiceStage.recording ||
        stage == VoiceStage.transcribing ||
        stage == VoiceStage.replying) {
      return;
    }
    // In Auto the backend detects the language: Latin letters can be English or Tanglish.
    transcript = Transcript(words, language);
    reply = null;
    audioRef = null;
    _set(VoiceStage.review);
    await send(words);
  }

  /// Clear an error and go back to the start so the person can try again.
  void retry() => _set(VoiceStage.idle);
}
