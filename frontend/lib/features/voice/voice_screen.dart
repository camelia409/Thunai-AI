// Owner: Janet. Large-button mic screen: tap to speak, tap to stop, transcript shown.
import 'package:flutter/material.dart';
import 'voice_controller.dart';

class VoiceScreen extends StatefulWidget {
  const VoiceScreen({super.key, required this.controller});
  final VoiceController controller;

  @override
  State<VoiceScreen> createState() => _VoiceScreenState();
}

class _VoiceScreenState extends State<VoiceScreen> {
  VoiceController get c => widget.controller;

  static const langs = {'auto': 'Auto', 'ta': 'தமிழ்', 'en': 'English', 'mixed': 'Tanglish'};

  String _hint() {
    switch (c.stage) {
      case VoiceStage.idle:
        return 'Tap the circle and speak';
      case VoiceStage.recording:
        return 'Listening... tap again when you are done';
      case VoiceStage.transcribing:
        return 'Working on it...';
      case VoiceStage.done:
        return 'Here is what I heard';
      case VoiceStage.error:
        switch (c.error) {
          case VoiceError.permissionDenied:
            return 'The microphone is blocked. Please allow it in settings, or choose a recording instead.';
          case VoiceError.silence:
            return 'I could not hear anything. Please try again.';
          case VoiceError.network:
            return 'Something went wrong. Please check the connection and try again.';
          default:
            return 'Something went wrong. Please try again.';
        }
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: c,
        builder: (context, _) {
          final recording = c.stage == VoiceStage.recording;
          final busy = c.stage == VoiceStage.transcribing;
          final failed = c.stage == VoiceStage.error;
          return Scaffold(
            appBar: AppBar(title: const Text('Voice')),
            body: SafeArea(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 520),
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(24),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Wrap(spacing: 8, children: [
                        for (final e in langs.entries)
                          ChoiceChip(
                            label: Text(e.value),
                            selected: c.language == e.key,
                            onSelected: recording || busy ? null : (_) => c.setLanguage(e.key),
                          ),
                      ]),
                      const SizedBox(height: 32),
                      Semantics(
                        button: true,
                        label: recording ? 'Stop recording' : 'Start recording',
                        child: GestureDetector(
                          onTap: busy ? null : (failed ? c.retry : c.toggle),
                          child: AnimatedContainer(
                            duration: const Duration(milliseconds: 200),
                            width: 160,
                            height: 160,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: recording
                                  ? Colors.red.shade600
                                  : Theme.of(context).colorScheme.primary,
                            ),
                            child: busy
                                ? const Center(child: CircularProgressIndicator(color: Colors.white))
                                : Icon(recording ? Icons.stop : (failed ? Icons.refresh : Icons.mic),
                                    size: 72, color: Colors.white),
                          ),
                        ),
                      ),
                      const SizedBox(height: 24),
                      Text(_hint(),
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.titleMedium),
                      if (c.transcript != null) ...[
                        const SizedBox(height: 24),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text(c.transcript!.text,
                                  key: const Key('transcript'),
                                  style: Theme.of(context).textTheme.titleLarge),
                              if (c.transcript!.mock)
                                const Padding(
                                  padding: EdgeInsets.only(top: 8),
                                  child: Text('Sample text (mock mode)',
                                      style: TextStyle(fontStyle: FontStyle.italic)),
                                ),
                            ]),
                          ),
                        ),
                      ],
                    ]),
                  ),
                ),
              ),
            ),
          );
        },
      );
}
