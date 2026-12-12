import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import 'legacy_api.dart';
import 'legacy_recorder.dart';

class LegacyEditor extends StatefulWidget {
  const LegacyEditor({
    required this.api,
    required this.createRecorder,
    this.draft,
    super.key,
  });

  final LegacyApi api;
  final LegacyRecorder Function() createRecorder;
  final LegacyMessage? draft;

  @override
  State<LegacyEditor> createState() => _LegacyEditorState();
}

class _LegacyEditorState extends State<LegacyEditor> {
  final _form = GlobalKey<FormState>();
  late final _title = TextEditingController(text: widget.draft?.title);
  late final _contact = TextEditingController(text: widget.draft?.contact);
  late final AppLifecycleListener _lifecycle;
  LegacyRecorder? _recorder;
  Timer? _limit;
  Uint8List? _audio;
  String _language = 'en';
  String? _error;
  bool _recording = false;
  bool _attested = false;
  bool _busy = false;
  bool _startingCapture = false;
  bool _discardPendingCapture = false;

  bool get _editing => widget.draft != null;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(
      onHide: _wentToBackground,
      onPause: _wentToBackground,
    );
  }

  void _wentToBackground() {
    _discardPendingCapture = true;
    unawaited(_stopRecording());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _limit?.cancel();
    _title.dispose();
    _contact.dispose();
    final recorder = _recorder;
    // A pending start owns cleanup until the platform call has resolved.
    if (recorder != null && !_startingCapture) {
      unawaited(_disposeRecorder(recorder));
    }
    super.dispose();
  }

  Future<void> _disposeRecorder(LegacyRecorder recorder) async {
    try {
      await recorder.dispose();
    } catch (_) {
      // Screen is gone and the unsaved recording has no other reference.
    }
  }

  Future<void> _startRecording() async {
    _startingCapture = true;
    _discardPendingCapture = false;
    setState(() {
      _busy = true;
      _audio = null;
      _attested = false;
      _error = null;
    });
    try {
      final recorder = _recorder ??= widget.createRecorder();
      final granted = await recorder.start();
      if (!mounted) return;
      if (granted) {
        if (_discardPendingCapture) {
          await recorder.stop();
        } else {
          _limit = Timer(LegacyMicRecorder.limit, _stopRecording);
          setState(() => _recording = true);
        }
      } else {
        setState(
          () => _error = 'Allow microphone access to record your message.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error =
              'Couldn’t start recording. Check your microphone and try again.',
        );
      }
    } finally {
      _startingCapture = false;
      if (mounted) {
        setState(() => _busy = false);
      } else if (_recorder case final recorder?) {
        await _disposeRecorder(recorder);
      }
    }
  }

  Future<void> _stopRecording() async {
    if (!_recording || _busy) return;
    _limit?.cancel();
    setState(() => _busy = true);
    try {
      final audio = await _recorder!.stop();
      if (mounted) setState(() => _audio = audio);
    } catch (_) {
      if (mounted) {
        setState(
          () =>
              _error = 'Couldn’t save this recording. Try a shorter recording.',
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _recording = false;
          _busy = false;
        });
      }
    }
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final contact = _contact.text.trim();
    final title = _title.text.trim();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final draft = widget.draft;
      if (draft == null) {
        await widget.api.create(
          title: title,
          language: _language,
          contact: contact.isEmpty ? null : contact,
          audio: _audio!,
        );
      } else {
        await widget.api.edit(
          draft.id,
          title,
          contact.isEmpty ? null : contact,
        );
      }
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        setState(
          () => _error = legacyError(
            error,
            'Couldn’t confirm the save. Check the trusted contact ID or refresh the list before trying again.',
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final enabled = !_busy && !_recording;
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(
          title: Text(_editing ? 'Edit draft' : 'New recording'),
          titleTextStyle: Theme.of(context).textTheme.titleMedium,
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: Form(
              key: _form,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
                children: [
                  Text(
                    _editing
                        ? 'Update your draft'
                        : 'Record a personal message',
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 8),
                  const Text('Legacy messages are used for simulations only.'),
                  const SizedBox(height: 18),
                  TextFormField(
                    controller: _title,
                    enabled: enabled,
                    maxLength: 120,
                    decoration: const InputDecoration(
                      labelText: 'Message title',
                      border: OutlineInputBorder(),
                    ),
                    validator: (title) => title == null || title.trim().isEmpty
                        ? 'Enter a title.'
                        : null,
                  ),
                  if (!_editing) ...[
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: _language,
                      isExpanded: true,
                      itemHeight: null,
                      decoration: const InputDecoration(
                        labelText: 'Language',
                        border: OutlineInputBorder(),
                      ),
                      items: const [
                        DropdownMenuItem(value: 'en', child: Text('English')),
                        DropdownMenuItem(value: 'ta', child: Text('Tamil')),
                        DropdownMenuItem(
                          value: 'mixed',
                          child: Text('Tamil and English'),
                        ),
                      ],
                      onChanged: enabled
                          ? (value) => setState(() => _language = value!)
                          : null,
                    ),
                  ],
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _contact,
                    enabled: enabled,
                    autocorrect: false,
                    decoration: const InputDecoration(
                      labelText: 'Trusted contact ID',
                      border: OutlineInputBorder(),
                    ),
                    validator: (value) {
                      final id = value?.trim() ?? '';
                      if (id.isEmpty && widget.draft?.contact == null) {
                        return null;
                      }
                      return RegExp(r'^tct_[A-Za-z0-9_]{4,40}$').hasMatch(id)
                          ? null
                          : 'Enter the assigned trusted contact ID.';
                    },
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Trigger: confirmation by your trusted contact. Add their ID before sealing.',
                  ),
                  if (!_editing) ...[
                    const SizedBox(height: 24),
                    OutlinedButton.icon(
                      onPressed: _busy
                          ? null
                          : (_recording ? _stopRecording : _startRecording),
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(48, 52),
                      ),
                      icon: Icon(_recording ? Icons.stop : Icons.mic_none),
                      label: Text(
                        _recording
                            ? 'Stop recording'
                            : (_audio == null
                                  ? 'Start recording'
                                  : 'Record again'),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      _recording
                          ? 'Recording… Up to 5 minutes.'
                          : (_audio == null
                                ? 'Record up to 5 minutes.'
                                : 'Recording ready.'),
                    ),
                    if (_audio != null)
                      CheckboxListTile(
                        contentPadding: EdgeInsets.zero,
                        value: _attested,
                        title: const Text('This is my own original recording.'),
                        onChanged: enabled
                            ? (value) =>
                                  setState(() => _attested = value ?? false)
                            : null,
                      ),
                  ],
                  if (_error case final message?) ...[
                    const SizedBox(height: 16),
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        message,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                  FilledButton(
                    onPressed:
                        enabled && (_editing || (_audio != null && _attested))
                        ? _save
                        : null,
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(48, 52),
                    ),
                    child: Text(_editing ? 'Save changes' : 'Save draft'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
