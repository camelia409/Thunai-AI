// Owner: Janet. The client sends and reads the frozen contract shapes.
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/voice_api_client.dart';

class _Fake implements ApiTransport {
  final calls = <String, Map<String, dynamic>>{};
  @override
  Future<Map<String, dynamic>> postJson(String path, Map<String, dynamic> body) async {
    calls[path] = body;
    return path.endsWith('speak')
        ? {'audio_url': '/v1/voice/audio/aud_1'}
        : {'session_id': 'ses_1', 'reply_text': 'I am here.', 'language': 'en'};
  }

  @override
  Future<Uint8List> getBytes(String path) async => Uint8List(3);

  @override
  Future<Map<String, dynamic>> postAudio(
      String path, Uint8List audio, String filename, Map<String, String> fields) async {
    calls[path] = fields;
    return {'transcript': 'hello', 'language': 'en', 'confidence': 0.7, 'mock': false};
  }
}

void main() {
  test('transcribe, reply and speak follow the contract', () async {
    final fake = _Fake();
    final api = HttpVoiceApi(fake);
    final t = await api.transcribe(Uint8List(4), 'auto');
    expect([t.text, t.confidence, t.mock], ['hello', 0.7, false]);

    await api.reply('hello', 'en');
    expect(fake.calls['/v1/conversation/reply']!.containsKey('session_id'), isFalse);
    await api.reply('again', 'en');
    expect(fake.calls['/v1/conversation/reply']!['session_id'], 'ses_1');
    expect(fake.calls['/v1/conversation/reply']!['input_mode'], 'voice');

    expect(await api.speak('x' * 1500, 'en'), '/v1/voice/audio/aud_1');
    expect((fake.calls['/v1/voice/speak']!['text'] as String).length, 1000);
  });
}
