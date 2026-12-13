// Owner: Janet. Contract adapter for /v1/voice/* and /v1/conversation/reply.
// The actual network calls are behind ApiTransport, because the app has no HTTP package yet
// (pubspec.yaml is Abi's). Implementing ApiTransport is the only step left to go live.
import 'dart:typed_data';
import 'voice_controller.dart';

/// A non-2xx answer. Carries the status only: never patient text or the token.
class ApiStatusError implements Exception {
  ApiStatusError(this.status);
  final int status;
  @override
  String toString() => 'request failed with status $status';
}

abstract class ApiTransport {
  /// Both must send the bearer token and throw on any non-2xx status or timeout.
  Future<Map<String, dynamic>> postJson(String path, Map<String, dynamic> body);
  Future<Map<String, dynamic>> postAudio(
      String path, Uint8List audio, String filename, Map<String, String> fields);
  Future<Uint8List> getBytes(String path);
}

class HttpVoiceApi implements VoiceApiPort, ConversationPort {
  HttpVoiceApi(this.transport);
  final ApiTransport transport;
  String? _session;

  @override
  Future<Transcript> transcribe(Uint8List audio, String language) async {
    final j = await transport.postAudio(
        '/v1/voice/transcribe', audio, 'speech.wav', {'language': language});
    return Transcript(j['transcript'] as String, j['language'] as String,
        mock: j['mock'] as bool, confidence: (j['confidence'] as num).toDouble());
  }

  @override
  Future<Reply> reply(String text, String language) async {
    Future<Map<String, dynamic>> send() => transport.postJson('/v1/conversation/reply', {
          'text': text,
          'language': language,
          'input_mode': 'voice',
          if (_session != null) 'session_id': _session,
        });
    Map<String, dynamic> j;
    try {
      j = await send();
    } on ApiStatusError catch (e) {
      // The server forgot our conversation (for example after a restart): start a new one, once.
      if (e.status != 404 || _session == null) rethrow;
      _session = null;
      j = await send();
    }
    _session = j['session_id'] as String;
    final draft = j['suggested_note'];
    return Reply(j['reply_text'] as String, j['language'] as String,
        noteDraft: draft is Map<String, dynamic> ? draft['text'] as String? : null);
  }

  @override
  Future<String> speak(String text, String language) async {
    // The speak contract accepts at most 1000 characters.
    final clipped = text.length > 1000 ? text.substring(0, 1000) : text;
    final j = await transport
        .postJson('/v1/voice/speak', {'text': clipped, 'language': language});
    return j['audio_url'] as String;
  }
}
