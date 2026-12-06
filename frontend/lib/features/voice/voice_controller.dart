// Owner: Janet. Voice screen state + the two ports it depends on.
// Mock-first: MockRecorder / MockVoiceApi need no packages, mic or backend.
// Real adapters (mic recording, HTTP to /v1/voice/*) implement the same ports later.
import 'package:flutter/foundation.dart';

enum VoiceStage { idle, recording, transcribing, done, error }

enum VoiceError { permissionDenied, silence, network, unknown }

class Transcript {
  const Transcript(this.text, this.language, {this.mock = false});
  final String text;
  final String language; // ta | en | mixed
  final bool mock;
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
  VoiceController({required this.recorder, required this.api});
  final RecorderPort recorder;
  final VoiceApiPort api;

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
    if (stage == VoiceStage.transcribing) return;
    transcript = null;
    try {
      await recorder.start();
      _set(VoiceStage.recording);
    } on MicPermissionDenied {
      _set(VoiceStage.error, err: VoiceError.permissionDenied);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.unknown);
    }
  }

  Future<void> _finish() async {
    _set(VoiceStage.transcribing);
    try {
      final audio = await recorder.stop();
      final result = await api.transcribe(audio, language);
      if (result.text.trim().isEmpty) throw SilenceDetected();
      transcript = result;
      _set(VoiceStage.done);
    } on SilenceDetected {
      _set(VoiceStage.error, err: VoiceError.silence);
    } catch (_) {
      _set(VoiceStage.error, err: VoiceError.network);
    }
  }

  /// Clear an error and go back to the start so the person can try again.
  void retry() => _set(VoiceStage.idle);
}
