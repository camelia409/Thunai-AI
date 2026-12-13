import 'package:flutter/material.dart';

import 'notes_api.dart';

/// Add or edit one note. Nothing is stored until the patient taps Save.
class NoteEditor extends StatefulWidget {
  const NoteEditor({
    required this.api,
    this.note,
    this.suggestedDraft,
    super.key,
  });

  final NotesApi api;
  final AppointmentNote? note;

  /// Text proposed from a conversation. Shown as editable text; never saved on its own.
  final String? suggestedDraft;

  @override
  State<NoteEditor> createState() => _NoteEditorState();
}

class _NoteEditorState extends State<NoteEditor> {
  late final TextEditingController _text = TextEditingController(
    text: widget.note?.text ?? widget.suggestedDraft ?? '',
  );
  late final TextEditingController _timing = TextEditingController(
    text: widget.note?.timing ?? '',
  );
  late final String _startText;
  late final String _startTiming;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _startText = _text.text; // captured now, before the patient types anything
    _startTiming = _timing.text;
  }

  bool get _dirty => _text.text != _startText || _timing.text != _startTiming;
  bool get _canSave => !_saving && _text.text.trim().isNotEmpty;

  @override
  void dispose() {
    _text.dispose();
    _timing.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final timing = _timing.text.trim().isEmpty ? null : _timing.text.trim();
    try {
      if (widget.note == null) {
        await widget.api.create(_text.text.trim(), timing);
      } else {
        await widget.api.update(widget.note!.id, _text.text.trim(), timing);
      }
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = notesError(
            error,
            'Couldn’t save your note. Check your connection and tap Save again.',
          );
        });
      }
    }
  }

  Future<void> _leave() async {
    if (!_dirty || _saving) {
      Navigator.pop(context, false);
      return;
    }
    final discard = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        scrollable: true,
        title: const Text('Discard this note?'),
        content: const Text('What you wrote has not been saved.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Keep editing'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(minimumSize: const Size(48, 48)),
            child: const Text('Discard'),
          ),
        ],
      ),
    );
    if (discard == true && mounted) Navigator.pop(context, false);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final editing = widget.note != null;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _leave();
      },
      child: Scaffold(
        appBar: AppBar(
          leading: IconButton(
            tooltip: 'Back',
            onPressed: _leave,
            icon: const Icon(Icons.arrow_back),
          ),
          title: Text(editing ? 'Edit note' : 'Add note'),
          titleTextStyle: theme.textTheme.titleMedium,
          actions: [
            TextButton(
              key: const Key('note-cancel'),
              onPressed: _saving ? null : _leave,
              style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
              child: const Text('Cancel'),
            ),
          ],
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
            child: FilledButton(
              key: const Key('note-save'),
              onPressed: _canSave ? _save : null,
              style: FilledButton.styleFrom(minimumSize: const Size(48, 52)),
              child: Text(
                _saving
                    ? 'Saving…'
                    : (_error != null ? 'Try saving again' : 'Save note'),
              ),
            ),
          ),
        ),
        body: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 736),
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
                children: [
                  if (widget.suggestedDraft != null && !editing) ...[
                    Card.outlined(
                      margin: EdgeInsets.zero,
                      color: colors.primaryContainer,
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Text(
                          'Suggested from your conversation. Read it, change anything, and tap Save. '
                          'Nothing is saved until you do.',
                          style: TextStyle(color: colors.onPrimaryContainer),
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                  ],
                  Text(
                    'Describe what you feel in your own words.',
                    style: theme.textTheme.titleMedium,
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('note-text'),
                    controller: _text,
                    enabled: !_saving,
                    maxLines: 6,
                    minLines: 4,
                    maxLength: 1000,
                    textCapitalization: TextCapitalization.sentences,
                    onChanged: (_) => setState(() {}),
                    decoration: const InputDecoration(
                      labelText: 'Note',
                      alignLabelWithHint: true,
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('note-timing'),
                    controller: _timing,
                    enabled: !_saving,
                    maxLength: 120,
                    onChanged: (_) => setState(() {}),
                    decoration: const InputDecoration(
                      labelText: 'When did it happen? (optional)',
                      helperText: 'For example: since last week, mostly at night',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  if (_error != null) ...[
                    const SizedBox(height: 8),
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        _error!,
                        style: TextStyle(color: colors.error),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
