import 'package:flutter/material.dart';

import 'legacy_api.dart';
import 'legacy_editor.dart';
import 'legacy_recorder.dart';
import 'support_api.dart';

class LegacyFeature extends StatefulWidget {
  const LegacyFeature({
    required this.api,
    this.createRecorder = LegacyMicRecorder.new,
    super.key,
  });

  final LegacyApi api;
  final LegacyRecorder Function() createRecorder;

  @override
  State<LegacyFeature> createState() => _LegacyFeatureState();
}

class _LegacyFeatureState extends State<LegacyFeature> {
  List<LegacyMessage> _messages = const [];
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void dispose() {
    widget.api.close();
    super.dispose();
  }

  Future<void> _refresh() => _run(() async {
    final messages = await widget.api.list();
    if (mounted) setState(() => _messages = messages);
  }, 'Couldn’t load your legacy messages. Try refreshing.');

  Future<void> _run(Future<void> Function() action, String fallback) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } catch (error) {
      if (mounted) {
        setState(() {
          if (error case SupportApiError(status: 401 || 403)) {
            _messages = const [];
          }
          _error = legacyError(error, fallback);
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _edit([LegacyMessage? draft]) async {
    await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => LegacyEditor(
          api: widget.api,
          createRecorder: widget.createRecorder,
          draft: draft,
        ),
      ),
    );
    if (mounted) await _refresh();
  }

  Future<void> _confirm(LegacyMessage message, {required bool delete}) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        scrollable: true,
        title: Text(delete ? 'Delete recording?' : 'Seal this message?'),
        titleTextStyle: Theme.of(context).textTheme.titleLarge,
        content: Text(
          delete
              ? 'This permanently deletes the recording.'
              : 'Sealing locks the draft. A simulation requires your approval, your check-in, and confirmation by your trusted contact.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(
              minimumSize: const Size(48, 48),
              backgroundColor: delete
                  ? Theme.of(context).colorScheme.error
                  : null,
              foregroundColor: delete
                  ? Theme.of(context).colorScheme.onError
                  : null,
            ),
            child: Text(delete ? 'Delete recording' : 'Seal message'),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    await _run(() async {
      if (delete) {
        await widget.api.delete(message.id);
        if (mounted) {
          setState(
            () => _messages = _messages
                .where((item) => item.id != message.id)
                .toList(),
          );
        }
      } else {
        final sealed = await widget.api.seal(message.id);
        if (mounted) {
          setState(
            () => _messages = [
              for (final item in _messages)
                item.id == message.id ? sealed : item,
            ],
          );
        }
      }
    }, 'Couldn’t confirm the change. Refresh to check the message status.');
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Legacy messages'),
        titleTextStyle: theme.textTheme.titleMedium,
        actions: [
          IconButton(
            tooltip: 'Refresh legacy messages',
            onPressed: _busy ? null : _refresh,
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
                Card.outlined(
                  margin: EdgeInsets.zero,
                  color: colors.primaryContainer,
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          Icons.info_outline,
                          color: colors.onPrimaryContainer,
                        ),
                        const SizedBox(height: 8),
                        Semantics(
                          header: true,
                          child: Text(
                            'Simulation only',
                            style: theme.textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w600,
                              color: colors.onPrimaryContainer,
                            ),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Record a personal message and choose a trusted contact. '
                          'Thunai never sends legacy recordings.',
                          style: TextStyle(color: colors.onPrimaryContainer),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                FilledButton.icon(
                  onPressed: _busy || _error != null ? null : () => _edit(),
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(48, 52),
                  ),
                  icon: const Icon(Icons.mic_none),
                  label: const Text('New recording'),
                ),
                const SizedBox(height: 20),
                if (_busy)
                  const LinearProgressIndicator(
                    semanticsLabel: 'Loading messages',
                  ),
                if (_error case final message?) ...[
                  Semantics(
                    liveRegion: true,
                    child: Text(message, style: TextStyle(color: colors.error)),
                  ),
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: TextButton(
                      onPressed: _busy ? null : _refresh,
                      style: TextButton.styleFrom(
                        minimumSize: const Size(48, 48),
                      ),
                      child: const Text('Try again'),
                    ),
                  ),
                ],
                if (!_busy && _error == null && _messages.isEmpty)
                  Card.outlined(
                    margin: EdgeInsets.zero,
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'No legacy messages yet.',
                            style: theme.textTheme.titleMedium,
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'Choose New recording to save your first draft.',
                          ),
                        ],
                      ),
                    ),
                  ),
                for (final message in _messages) _messageCard(context, message),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _messageCard(BuildContext context, LegacyMessage message) {
    final theme = Theme.of(context);
    final status = switch (message.status) {
      'draft' => 'Draft',
      'sealed' => 'Sealed',
      'revoked' => 'Revoked',
      'released_simulated' => 'Released in simulation',
      _ => message.status,
    };
    final seconds = (message.durationMs / 1000).ceil();
    final duration =
        '${seconds ~/ 60}:${(seconds % 60).toString().padLeft(2, '0')}';
    final colors = theme.colorScheme;
    return Card.outlined(
      margin: const EdgeInsets.only(bottom: 12),
      color: colors.surface,
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(message.title, style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            DecoratedBox(
              decoration: BoxDecoration(
                color: message.isDraft
                    ? colors.secondaryContainer
                    : colors.primaryContainer,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 4,
                ),
                child: Text(
                  '$status · $duration',
                  style: theme.textTheme.labelLarge?.copyWith(
                    color: message.isDraft
                        ? colors.onSecondaryContainer
                        : colors.onPrimaryContainer,
                  ),
                ),
              ),
            ),
            const SizedBox(height: 10),
            Text(
              message.contact == null
                  ? 'No trusted contact selected'
                  : 'Trusted contact: ${message.contact}',
            ),
            if (message.isDraft && message.contact == null)
              const Text('Add a trusted contact to seal this draft.'),
            if (message.status == 'sealed')
              const Text('Sealed messages can only be used in a simulation.'),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                if (message.isDraft) ...[
                  TextButton(
                    onPressed: _busy ? null : () => _edit(message),
                    style: TextButton.styleFrom(
                      minimumSize: const Size(48, 48),
                    ),
                    child: const Text('Edit draft'),
                  ),
                  OutlinedButton(
                    onPressed: _busy || message.contact == null
                        ? null
                        : () => _confirm(message, delete: false),
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(48, 48),
                    ),
                    child: const Text('Seal'),
                  ),
                ],
                TextButton(
                  onPressed: _busy
                      ? null
                      : () => _confirm(message, delete: true),
                  style: TextButton.styleFrom(
                    minimumSize: const Size(48, 48),
                    foregroundColor: colors.error,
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
