// Owner: Janet. Large-button mic screen: tap to speak, tap to stop, transcript shown.
import 'package:flutter/material.dart';
import '../../core/theme.dart';
import '../../shared/widgets.dart';
import 'voice_controller.dart';

class VoiceScreen extends StatefulWidget {
  const VoiceScreen({super.key, required this.controller, this.onAddToNotes});
  final VoiceController controller;

  /// Opens the doctor-notes editor prefilled with [draft]; resolves true only if the patient saved it.
  final Future<bool> Function(String draft)? onAddToNotes;

  @override
  State<VoiceScreen> createState() => _VoiceScreenState();
}

class _VoiceScreenState extends State<VoiceScreen> with WidgetsBindingObserver {
  VoiceController get c => widget.controller;
  final _words = TextEditingController();
  Transcript? _shown;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // With a loudness meter the app listens by itself as soon as the screen is open.
    WidgetsBinding.instance.addPostFrameCallback((_) => c.startListening());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      c.startListening();
    } else {
      c.pauseListening(); // never keep the mic open in the background
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    c.pauseListening();
    _words.dispose();
    super.dispose();
  }

  String _hint() {
    switch (c.stage) {
      case VoiceStage.idle:
        return c.handsFree ? 'Tap the circle to start listening' : 'Tap the circle and speak';
      case VoiceStage.recording:
        if (c.handsFree) {
          return c.speechHeard
              ? 'Listening... I will stop when you pause'
              : 'I am listening. Just start speaking.';
        }
        return 'Listening... tap again when you are done';
      case VoiceStage.transcribing:
        return 'Working on it...';
      case VoiceStage.review:
        if (c.error == VoiceError.network) return 'It did not send. Please try again.';
        if (c.autoSending) return 'Sending in a moment... tap the words to change them';
        return c.transcript!.confidence < lowConfidence
            ? 'I am not sure I heard that. Please correct it or say it again.'
            : 'Is this right? You can correct it before sending.';
      case VoiceStage.replying:
        return 'Thinking...';
      case VoiceStage.done:
        if (c.audio == AudioPhase.preparing) return 'Preparing audio…';
        if (c.audio == AudioPhase.speaking) return 'Speaking';
        return 'Tap the circle to say something else';
      case VoiceStage.error:
        switch (c.error) {
          case VoiceError.permissionDenied:
            return 'The microphone is blocked. Please allow it in settings, then tap the circle again.';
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
          final waiting = recording && c.handsFree && !c.speechHeard; // listening, nobody has spoken yet
          final busy = c.stage == VoiceStage.transcribing || c.stage == VoiceStage.replying;
          if (c.stage == VoiceStage.review && !identical(_shown, c.transcript)) {
            _shown = c.transcript;
            _words.text = c.transcript!.text;
          }
          final failed = c.stage == VoiceStage.error;
          return Scaffold(
            appBar: AppBar(title: const Text('Voice')),
            bottomNavigationBar: c.isMock
                ? SafeArea(
                    child: StatusBanner(
                        kind: StatusKind.mock,
                        textKey: const Key('mock-banner'),
                        message: c.backendMock
                            ? 'MOCK MODE: connected backend is in mock mode, sample replies, no real AI or voice'
                            : 'MOCK MODE: sample text and sample replies, no real AI or voice'))
                : null,
            body: SafeArea(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 520),
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(Space.lg),
                    child: Column(mainAxisSize: MainAxisSize.min, children: [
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
                              color: recording && !waiting
                                  ? Theme.of(context).colorScheme.error
                                  : Theme.of(context).colorScheme.primary,
                            ),
                            child: busy
                                ? Center(
                                    child: CircularProgressIndicator(
                                        color: Theme.of(context).colorScheme.onPrimary))
                                : Icon(recording && !waiting ? Icons.stop : (failed ? Icons.refresh : Icons.mic),
                                    size: 72,
                                    color: recording && !waiting
                                        ? Theme.of(context).colorScheme.onError
                                        : Theme.of(context).colorScheme.onPrimary),
                          ),
                        ),
                      ),
                      const SizedBox(height: 24),
                      Text(_hint(),
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.titleMedium),
                      if (c.stage == VoiceStage.review) ...[
                        const SizedBox(height: 24),
                        TextField(
                          key: const Key('words'),
                          controller: _words,
                          onTap: c.cancelAutoSend,
                          onChanged: (_) => c.cancelAutoSend(),
                          maxLines: null,
                          style: Theme.of(context).textTheme.titleLarge,
                          decoration: const InputDecoration(labelText: 'What I heard'),
                        ),
                        const SizedBox(height: 12),
                        Wrap(spacing: 12, children: [
                          FilledButton(onPressed: () => c.send(_words.text), child: const Text('Send')),
                          OutlinedButton(onPressed: c.toggle, child: const Text('Say it again')),
                        ]),
                      ] else if (c.transcript != null) ...[
                        const SizedBox(height: 24),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(16),
                            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              Text(c.transcript!.text,
                                  key: const Key('transcript'),
                                  style: Theme.of(context).textTheme.titleLarge),
                              if (c.reply != null) ...[
                                const Divider(height: 24),
                                Text(c.reply!.text, key: const Key('reply')),
                                if (c.player != null && c.audioRef != null)
                                  TextButton.icon(
                                      onPressed: c.replay,
                                      icon: const Icon(Icons.volume_up),
                                      label: const Text('Play again')),
                                if (c.player != null && (c.audioRef != null || c.audio != AudioPhase.none))
                                  TextButton.icon(
                                      onPressed: c.stopPlayback,
                                      icon: const Icon(Icons.stop),
                                      label: const Text('Stop')),
                                if (c.playbackFailed)
                                  const Text('I could not play the voice. Please read the reply.'),
                                if (c.reply!.noteDraft != null && widget.onAddToNotes != null)
                                  c.noteAdded
                                      ? const Padding(
                                          padding: EdgeInsets.only(top: 8),
                                          child: Text('Added to your doctor notes.', key: Key('note-added')))
                                      : OutlinedButton.icon(
                                          key: const Key('add-to-notes'),
                                          onPressed: () async {
                                            if (await widget.onAddToNotes!(c.reply!.noteDraft!)) c.markNoteAdded();
                                          },
                                          icon: const Icon(Icons.edit_note),
                                          label: const Text('Add to doctor notes')),
                              ],
                            ]),
                          ),
                        ),
                      ],
                      if (c.transcript?.mock ?? false)
                        const Padding(
                          padding: EdgeInsets.only(top: 8),
                          child: Text('Sample text (mock mode)',
                              style: TextStyle(fontStyle: FontStyle.italic)),
                        ),
                    ]),
                  ),
                ),
              ),
            ),
          );
        },
      );
}
