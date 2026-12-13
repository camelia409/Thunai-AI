import 'package:flutter/material.dart';

import 'note_editor.dart';
import 'notes_api.dart';
import 'notes_summary.dart';

/// Notes for my next appointment (patient only). Route name: NotesFeature.
class NotesFeature extends StatefulWidget {
  const NotesFeature({required this.api, this.suggestedDraft, super.key});

  final NotesApi api;

  /// Optional text proposed from a conversation; opens the editor with it, unsaved.
  final String? suggestedDraft;

  @override
  State<NotesFeature> createState() => _NotesFeatureState();
}

class _NotesFeatureState extends State<NotesFeature> {
  List<AppointmentNote> _notes = const [];
  bool _loading = true;
  bool _ended = false;
  String? _error;
  String? _success;

  @override
  void initState() {
    super.initState();
    _refresh();
    if (widget.suggestedDraft != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _edit(draft: widget.suggestedDraft);
      });
    }
  }

  @override
  void dispose() {
    widget.api.close();
    super.dispose();
  }

  Future<void> _refresh() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final notes = await widget.api.list();
      if (mounted) setState(() => _notes = notes);
    } catch (error) {
      if (mounted) {
        setState(() {
          _ended = notesSessionEnded(error);
          _error = notesError(
            error,
            'Couldn’t load your notes. Check your connection and tap Retry.',
          );
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _edit({AppointmentNote? note, String? draft}) async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            NoteEditor(api: widget.api, note: note, suggestedDraft: draft),
      ),
    );
    if (!mounted) return;
    if (saved == true) _success = note == null ? 'Note saved.' : 'Note updated.';
    await _refresh();
  }

  Future<void> _delete(AppointmentNote note) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        scrollable: true,
        title: const Text('Delete this note?'),
        content: const Text('This permanently deletes the note.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(
              minimumSize: const Size(48, 48),
              backgroundColor: Theme.of(context).colorScheme.error,
              foregroundColor: Theme.of(context).colorScheme.onError,
            ),
            child: const Text('Delete note'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await widget.api.delete(note.id);
      if (mounted) {
        setState(() {
          _notes = _notes.where((n) => n.id != note.id).toList();
          _success = 'Note deleted.';
          _error = null;
        });
      }
    } catch (error) {
      if (mounted) {
        setState(() {
          _success = null;
          _error = notesError(
            error,
            'Couldn’t delete the note. Refresh to check the list.',
          );
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notes for my next appointment'),
        titleTextStyle: theme.textTheme.titleMedium,
        actions: [
          IconButton(
            tooltip: 'Refresh notes',
            onPressed: _loading ? null : _refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 736),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
              children: [
                Text(
                  'Write down what you feel, in your own words, and bring it to your next visit. '
                  'Only you can see these notes.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  key: const Key('notes-add'),
                  onPressed: _loading || _ended ? null : () => _edit(),
                  style: FilledButton.styleFrom(minimumSize: const Size(48, 52)),
                  icon: const Icon(Icons.add),
                  label: const Text('Add note'),
                ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  key: const Key('notes-summary'),
                  onPressed: _loading || _ended
                      ? null
                      : () => Navigator.push<void>(
                          context,
                          MaterialPageRoute(
                            builder: (_) => NotesSummaryScreen(api: widget.api),
                          ),
                        ),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(48, 52),
                  ),
                  icon: const Icon(Icons.description_outlined),
                  label: const Text('Summary for my appointment'),
                ),
                const SizedBox(height: 16),
                if (_success != null)
                  Semantics(
                    liveRegion: true,
                    child: Card.outlined(
                      margin: const EdgeInsets.only(bottom: 12),
                      color: colors.primaryContainer,
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Text(
                          _success!,
                          key: const Key('notes-success'),
                          style: TextStyle(color: colors.onPrimaryContainer),
                        ),
                      ),
                    ),
                  ),
                if (_error != null) ...[
                  Semantics(
                    liveRegion: true,
                    child: Text(_error!, style: TextStyle(color: colors.error)),
                  ),
                  const SizedBox(height: 8),
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: FilledButton(
                      key: const Key('notes-retry'),
                      onPressed: _loading ? null : _refresh,
                      style: FilledButton.styleFrom(
                        minimumSize: const Size(48, 48),
                      ),
                      child: const Text('Retry'),
                    ),
                  ),
                ] else if (_loading && _notes.isEmpty)
                  const Center(
                    key: Key('notes-loading'),
                    child: Padding(
                      padding: EdgeInsets.all(24),
                      child: CircularProgressIndicator(),
                    ),
                  )
                else if (_notes.isEmpty)
                  Card.outlined(
                    key: const Key('notes-empty'),
                    margin: EdgeInsets.zero,
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'No notes yet.',
                            style: theme.textTheme.titleMedium,
                          ),
                          const SizedBox(height: 4),
                          const Text('Choose Add note to write your first one.'),
                        ],
                      ),
                    ),
                  )
                else
                  for (final note in _notes) ...[
                    _NoteCard(
                      note: note,
                      onEdit: () => _edit(note: note),
                      onDelete: () => _delete(note),
                    ),
                    const SizedBox(height: 12),
                  ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NoteCard extends StatelessWidget {
  const _NoteCard({
    required this.note,
    required this.onEdit,
    required this.onDelete,
  });

  final AppointmentNote note;
  final VoidCallback onEdit;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card.outlined(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(note.text, style: theme.textTheme.bodyLarge),
            if (note.timing != null) ...[
              const SizedBox(height: 6),
              Text('When: ${note.timing}', style: theme.textTheme.bodyMedium),
            ],
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                TextButton(
                  onPressed: onEdit,
                  style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
                  child: const Text('Edit note'),
                ),
                TextButton(
                  onPressed: onDelete,
                  style: TextButton.styleFrom(
                    minimumSize: const Size(48, 48),
                    foregroundColor: theme.colorScheme.error,
                  ),
                  child: const Text('Delete'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
