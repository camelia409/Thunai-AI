// Owner: Janet. Preview only: flutter run -d chrome -t lib/features/voice/voice_dev_main.dart
// Add --dart-define=DENY_MIC=true to see the blocked-microphone state.
import 'package:flutter/material.dart';
import 'voice_controller.dart';
import 'voice_screen.dart';

void main() => runApp(MaterialApp(
      title: 'Thunai voice preview',
      theme: ThemeData(colorSchemeSeed: Colors.teal, useMaterial3: true),
      home: VoiceScreen(
        controller: VoiceController(
          recorder: MockRecorder(denied: const bool.fromEnvironment('DENY_MIC')),
          api: MockVoiceApi(),
        ),
      ),
    ));
