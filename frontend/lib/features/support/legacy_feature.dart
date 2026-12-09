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
        title: Text(delete ? 'Delete recording?' : 'Seal this message?'),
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
    return Scaffold(
      appBar: AppBar(
        title: const Text('Legacy messages'),
        actions: [
          IconButton(
            tooltip: 'Refresh legacy messages',
            onPressed: _busy ? null : _refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 760),
          child: ListView(
            padding: const EdgeInsets.all(24),
            children: [
              const Text(
                'Record a personal message and choose a trusted contact. This prototype records delivery simulations only.',
              ),
              const SizedBox(height: 16),
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton.icon(
                  onPressed: _busy || _error != null ? null : () => _edit(),
                  icon: const Icon(Icons.mic_none),
                  label: const Text('New recording'),
                ),
              ),
              const SizedBox(height: 16),
              if (_busy) const LinearProgressIndicator(),
              if (_error case final message?)
                Semantics(
                  liveRegion: true,
                  child: Text(
                    message,
                    style: TextStyle(color: theme.colorScheme.error),
                  ),
                ),
              if (!_busy && _error == null && _messages.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 12),
                  child: Text('No legacy messages yet.'),
                ),
              for (final message in _messages) _messageCard(context, message),
            ],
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
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(message.title, style: theme.textTheme.titleLarge),
            const SizedBox(height: 6),
            Text('$status · $duration'),
            Text(
              message.contact == null
                  ? 'No trusted contact selected'
                  : 'Trusted contact: ${message.contact}',
            ),
            if (message.isDraft && message.contact == null)
              const Text('Add a trusted contact to seal this draft.'),
            Wrap(
              spacing: 8,
              children: [
                if (message.isDraft) ...[
                  TextButton(
                    onPressed: _busy ? null : () => _edit(message),
                    child: const Text('Edit draft'),
                  ),
                  TextButton(
                    onPressed: _busy || message.contact == null
                        ? null
                        : () => _confirm(message, delete: false),
                    child: const Text('Seal'),
                  ),
                ],
                TextButton(
                  onPressed: _busy
                      ? null
                      : () => _confirm(message, delete: true),
                  child: Text(
                    'Delete',
                    style: TextStyle(color: theme.colorScheme.error),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
