import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'notes_api.dart';

/// A readable list of the patient's own saved notes, to bring to the consultation.
class NotesSummaryScreen extends StatefulWidget {
  const NotesSummaryScreen({required this.api, super.key});

  final NotesApi api;

  @override
  State<NotesSummaryScreen> createState() => _NotesSummaryScreenState();
}

class _NotesSummaryScreenState extends State<NotesSummaryScreen> {
  NotesSummary? _summary;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _summary = null;
      _error = null;
    });
    try {
      final summary = await widget.api.summary();
      if (mounted) setState(() => _summary = summary);
    } catch (error) {
      if (mounted) {
        setState(
          () => _error = notesError(
            error,
            'Couldn’t load your summary. Check your connection and try again.',
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final summary = _summary;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Summary for my appointment'),
        titleTextStyle: theme.textTheme.titleMedium,
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 736),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
              children: [
                Text(
                  'This repeats only what you wrote. Thunai has not added or guessed anything.',
                  style: theme.textTheme.bodyMedium,
                ),
                const SizedBox(height: 16),
                if (_error != null) ...[
                  Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
                  const SizedBox(height: 12),
                  FilledButton(
                    key: const Key('summary-retry'),
                    onPressed: _load,
                    style: FilledButton.styleFrom(minimumSize: const Size(48, 52)),
                    child: const Text('Retry'),
                  ),
                ] else if (summary == null)
                  const Center(child: CircularProgressIndicator())
                else ...[
                  Card.outlined(
                    margin: EdgeInsets.zero,
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: SelectableText(
                        summary.text,
                        key: const Key('summary-text'),
                        style: theme.textTheme.bodyLarge?.copyWith(height: 1.5),
                      ),
                    ),
                  ),
                  if (summary.count > 0) ...[
                    const SizedBox(height: 16),
                    OutlinedButton.icon(
                      key: const Key('summary-copy'),
                      onPressed: () async {
                        await Clipboard.setData(ClipboardData(text: summary.text));
                        if (context.mounted) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('Summary copied.')),
                          );
                        }
                      },
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(48, 48),
                      ),
                      icon: const Icon(Icons.copy),
                      label: const Text('Copy summary'),
                    ),
                  ],
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
