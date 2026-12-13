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
        return c.handsFree
            ? 'Tap Speak to start listening'
            : 'Tap Speak and talk';
      case VoiceStage.recording:
        if (c.handsFree) {
          return c.speechHeard
              ? 'Listening... I will stop when you pause'
              : 'I am listening. Just start speaking.';
        }
        return 'Listening... tap Stop when you are done';
      case VoiceStage.transcribing:
        return 'Working on it...';
      case VoiceStage.review:
        if (c.error == VoiceError.network) {
          return 'It did not send. Please try again.';
        }
        if (c.autoSending) {
          return 'Sending in a moment... tap the words to change them';
        }
        return c.transcript!.confidence < lowConfidence
            ? 'I am not sure I heard that. Please correct it or say it again.'
            : 'Is this right? You can correct it before sending.';
      case VoiceStage.replying:
        return 'Thinking...';
      case VoiceStage.done:
        if (c.audio == AudioPhase.preparing) return 'Preparing audio…';
        if (c.audio == AudioPhase.speaking) return 'Speaking';
        return 'Tap Speak to say something else';
      case VoiceStage.error:
        switch (c.error) {
          case VoiceError.permissionDenied:
            return 'The microphone is blocked. Please allow it in settings, then tap Speak again.';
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
      final waiting =
          recording &&
          c.handsFree &&
          !c.speechHeard; // listening, nobody has spoken yet
      final busy =
          c.stage == VoiceStage.transcribing || c.stage == VoiceStage.replying;
      if (c.stage == VoiceStage.review && !identical(_shown, c.transcript)) {
        _shown = c.transcript;
        _words.text = c.transcript!.text;
      }
      final failed = c.stage == VoiceStage.error;
      return Scaffold(
        appBar: AppBar(title: const Text('Talk to Thunai')),
        bottomNavigationBar: SafeArea(
          top: false,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (c.isMock)
                StatusBanner(
                  kind: StatusKind.mock,
                  textKey: const Key('mock-banner'),
                  message: c.backendMock
                      ? 'MOCK MODE: connected backend is in mock mode, sample replies, no real AI or voice'
                      : 'MOCK MODE: sample text and sample replies, no real AI or voice',
                ),
              Container(
                width: double.infinity,
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surface,
                  border: Border(
                    top: BorderSide(
                      color: Theme.of(context).colorScheme.outlineVariant,
                    ),
                  ),
                ),
                padding: const EdgeInsets.symmetric(
                  horizontal: Space.md,
                  vertical: Space.sm,
                ),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 520),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          _hint(),
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ),
                      const SizedBox(width: Space.sm),
                      Semantics(
                        label: recording ? 'Stop recording' : 'Start recording',
                        child: FilledButton.icon(
                          onPressed: busy
                              ? null
                              : failed
                              ? c.retry
                              : waiting
                              ? c.pauseListening
                              : c.toggle,
                          style: FilledButton.styleFrom(
                            minimumSize: const Size(104, 64),
                          ),
                          icon: busy
                              ? const SizedBox(
                                  width: 24,
                                  height: 24,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 3,
                                  ),
                                )
                              : Icon(
                                  recording
                                      ? Icons.stop
                                      : (failed ? Icons.refresh : Icons.mic),
                                ),
                          label: Text(
                            busy
                                ? 'Wait'
                                : recording
                                ? 'Stop'
                                : failed
                                ? 'Retry'
                                : 'Speak',
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
        body: SafeArea(
          child: Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 520),
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(
                  Space.md,
                  Space.md,
                  Space.md,
                  Space.lg,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const PageHeader(
                      title: 'Your conversation',
                      subtitle:
                          'Speak in Tamil, English or Tanglish. Check what Thunai heard before sending.',
                    ),
                    if (c.stage == VoiceStage.review) ...[
                      const SizedBox(height: Space.lg),
                      TextField(
                        key: const Key('words'),
                        controller: _words,
                        onTap: c.cancelAutoSend,
                        onChanged: (_) => c.cancelAutoSend(),
                        maxLines: null,
                        style: Theme.of(context).textTheme.titleLarge,
                        decoration: const InputDecoration(
                          labelText: 'What I heard',
                        ),
                      ),
                      const SizedBox(height: Space.md),
                      Wrap(
                        spacing: Space.sm,
                        runSpacing: Space.sm,
                        children: [
                          FilledButton(
                            onPressed: () => c.send(_words.text),
                            child: const Text('Send message'),
                          ),
                          OutlinedButton(
                            onPressed: c.toggle,
                            child: const Text('Say it again'),
                          ),
                        ],
                      ),
                    ] else if (c.transcript != null) ...[
                      const SizedBox(height: Space.lg),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'What you said',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                          const SizedBox(height: Space.sm),
                          Text(
                            c.transcript!.text,
                            key: const Key('transcript'),
                            style: Theme.of(context).textTheme.bodyLarge,
                          ),
                          if (c.reply != null) ...[
                            const Divider(height: Space.xl),
                            Text(
                              'Thunai replied',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: Space.sm),
                            Text(
                              c.reply!.text,
                              key: const Key('reply'),
                              style: Theme.of(context).textTheme.bodyLarge,
                            ),
                            if (c.player != null && c.audioRef != null)
                              TextButton.icon(
                                onPressed: c.replay,
                                icon: const Icon(Icons.volume_up),
                                label: const Text('Play again'),
                              ),
                            if (c.player != null &&
                                (c.audioRef != null ||
                                    c.audio != AudioPhase.none))
                              TextButton.icon(
                                onPressed: c.stopPlayback,
                                icon: const Icon(Icons.stop),
                                label: const Text('Stop'),
                              ),
                            if (c.playbackFailed)
                              const Text(
                                'I could not play the voice. Please read the reply.',
                              ),
                            if (c.reply!.noteDraft != null &&
                                widget.onAddToNotes != null)
                              c.noteAdded
                                  ? const Padding(
                                      padding: EdgeInsets.only(top: Space.sm),
                                      child: Text(
                                        'Added to your doctor notes.',
                                        key: Key('note-added'),
                                      ),
                                    )
                                  : OutlinedButton.icon(
                                      key: const Key('add-to-notes'),
                                      onPressed: () async {
                                        if (await widget.onAddToNotes!(
                                          c.reply!.noteDraft!,
                                        )) {
                                          c.markNoteAdded();
                                        }
                                      },
                                      icon: const Icon(Icons.edit_note),
                                      label: const Text('Add to doctor notes'),
                                    ),
                          ],
                        ],
                      ),
                    ],
                    if (c.transcript?.mock ?? false)
                      const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Sample text (mock mode)',
                          style: TextStyle(fontStyle: FontStyle.italic),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
    },
  );
}
