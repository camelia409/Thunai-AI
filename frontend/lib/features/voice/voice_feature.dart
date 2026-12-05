// Owner: Janet. Voice experience (record -> /v1/voice/transcribe ->
// /v1/conversation/reply -> /v1/voice/speak). Placeholder only.
import 'package:flutter/material.dart';

class VoiceFeature extends StatelessWidget {
  const VoiceFeature({super.key});
  static const route = '/voice';

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Voice')),
        body: const Center(child: Text('Voice feature: not implemented')),
      );
}
