// Owner: Janet. Preview entry point for the voice screen.
// Mock:  flutter run -d chrome -t lib/features/voice/voice_dev_main.dart  (add --dart-define=DENY_MIC=true)
// Live:  add --dart-define=THUNAI_API_BASE_URL=... --dart-define=THUNAI_TOKEN=... (synthetic demo user only)
import 'package:flutter/material.dart';
import 'voice_api_client.dart';
import 'voice_controller.dart';
import 'voice_live_adapters.dart';
import 'voice_screen.dart';

const _base = String.fromEnvironment('THUNAI_API_BASE_URL');
const _token = String.fromEnvironment('THUNAI_TOKEN');

VoiceController _controller() {
  if (_base.isEmpty || _token.isEmpty) {
    return VoiceController(
      recorder: MockRecorder(denied: const bool.fromEnvironment('DENY_MIC')),
      api: MockVoiceApi(),
    );
  }
  final transport = HttpTransport(_base, _token);
  final api = HttpVoiceApi(transport);
  return VoiceController(
      recorder: MicRecorder(), api: api, conversation: api, player: ReplyPlayer(transport));
}

void main() {
  // Recorder and player use platform channels, so Flutter must be ready before they are created.
  WidgetsFlutterBinding.ensureInitialized();
  runApp(MaterialApp(
    title: 'Thunai voice preview',
    theme: ThemeData(colorSchemeSeed: Colors.teal, useMaterial3: true),
    home: VoiceScreen(controller: _controller()),
  ));
}
