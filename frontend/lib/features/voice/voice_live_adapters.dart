// Owner: Janet. Real adapters: microphone (record), authenticated HTTP (http), playback (audioplayers).
import 'dart:async';
import 'dart:convert';
import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/foundation.dart' show Uint8List;
import 'package:http/http.dart' as http;
import 'package:record/record.dart';
import 'recording_files_web.dart' if (dart.library.io) 'recording_files_io.dart';
import 'voice_api_client.dart';
import 'voice_controller.dart';

const _timeout = Duration(seconds: 30);

class HttpTransport implements ApiTransport {
  HttpTransport(this.baseUrl, this.token, {http.Client? client})
      : _client = client ?? http.Client();
  final String baseUrl;
  final String token;
  final http.Client _client;

  Map<String, String> get _auth => {'Authorization': 'Bearer $token'};
  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  http.Response _check(http.Response r) {
    // Status only: never put patient text or the token in an error.
    if (r.statusCode < 200 || r.statusCode >= 300) {
      throw ApiStatusError(r.statusCode);
    }
    return r;
  }

  Map<String, dynamic> _json(http.Response r) =>
      jsonDecode(utf8.decode(_check(r).bodyBytes)) as Map<String, dynamic>;

  @override
  Future<Map<String, dynamic>> postJson(String path, Map<String, dynamic> body) async =>
      _json(await _client
          .post(_uri(path),
              headers: {..._auth, 'Content-Type': 'application/json'}, body: jsonEncode(body))
          .timeout(_timeout));

  @override
  Future<Map<String, dynamic>> postAudio(
      String path, Uint8List audio, String filename, Map<String, String> fields) async {
    final request = http.MultipartRequest('POST', _uri(path))
      ..headers.addAll(_auth)
      ..fields.addAll(fields)
      ..files.add(http.MultipartFile.fromBytes('audio', audio, filename: filename));
    final streamed = await _client.send(request).timeout(_timeout);
    return _json(await http.Response.fromStream(streamed).timeout(_timeout));
  }

  @override
  Future<Uint8List> getBytes(String path) async =>
      _check(await _client.get(_uri(path), headers: _auth).timeout(_timeout)).bodyBytes;
}

/// Browser and Android. On a phone the audio passes through a temporary file that is deleted once read.
class MicRecorder implements LevelRecorder {
  final _recorder = AudioRecorder();

  @override
  Stream<double> get levels => _recorder.onAmplitudeChanged(levelInterval).map((a) => a.current);

  @override
  Future<void> start() async {
    if (!await _recorder.hasPermission()) throw MicPermissionDenied();
    await _recorder.start(
        const RecordConfig(encoder: AudioEncoder.wav, sampleRate: 16000, numChannels: 1),
        path: await newRecordingPath());
  }

  @override
  Future<Uint8List> stop() async {
    final url = await _recorder.stop();
    if (url == null) throw SilenceDetected();
    return takeRecording(url);
  }
}

/// Downloads the reply audio with the patient's token, then plays it from memory.
class ReplyPlayer implements PlayerPort, StartNotifier {
  ReplyPlayer(this.transport);
  final ApiTransport transport;
  final _player = AudioPlayer();

  Completer<void>? _playing;

  @override
  void Function()? onStarted;

  /// Returns when the reply has finished or was stopped, so the app can listen again afterwards.
  @override
  Future<void> play(String audioRef) async {
    final bytes = await transport.getBytes(audioRef);
    final finished = _playing = Completer<void>();
    var started = false;
    final sub = _player.onPlayerStateChanged.listen((s) {
      if (s == PlayerState.playing && !started) {
        started = true;
        onStarted?.call(); // sound has begun
      }
      if (started && (s == PlayerState.completed || s == PlayerState.stopped) && !finished.isCompleted) {
        finished.complete();
      }
    });
    try {
      await _player.play(BytesSource(bytes, mimeType: 'audio/mpeg'));
      await finished.future.timeout(const Duration(seconds: 90));
    } on TimeoutException {
      // Give up waiting; the text is still on screen.
    } finally {
      await sub.cancel();
      _playing = null;
    }
  }

  @override
  Future<void> stop() async {
    final pending = _playing;
    if (pending != null && !pending.isCompleted) pending.complete();
    await _player.stop();
  }
}
