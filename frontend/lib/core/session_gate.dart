// Opens the shared session, then shows the feature. Setup problems show a short message and a Retry
// button; nothing ever falls back to sample (mock) mode on its own.
import 'package:flutter/material.dart';

import 'theme.dart';
import '../shared/widgets.dart';
import 'session.dart';

typedef SessionBuilder = Widget Function(BuildContext context, AuthSession session, VoidCallback sessionEnded);

class SessionGate extends StatefulWidget {
  const SessionGate({super.key, required this.service, required this.role, required this.title, required this.builder});
  final SessionService service;
  final String role;
  final String title;
  final SessionBuilder builder;

  @override
  State<SessionGate> createState() => _SessionGateState();
}

class _SessionGateState extends State<SessionGate> {
  AuthSession? _session;
  SessionProblem? _problem;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _open();
  }

  Future<void> _open() async {
    setState(() {
      _loading = true;
      _problem = null;
      _session = null;
    });
    try {
      final s = await widget.service.open(widget.role);
      if (!mounted) return;
      setState(() {
        _session = s;
        _loading = false;
      });
    } on SessionException catch (e) {
      if (!mounted) return;
      setState(() {
        _problem = e.problem;
        _loading = false;
      });
    }
  }

  /// The session ended (expired or was refused) while a feature was open: ask again, show Retry on failure.
  void _ended() {
    widget.service.forget(widget.role);
    _open();
  }

  String _message(SessionProblem p) {
    switch (p) {
      case SessionProblem.unreachable:
        return 'Could not reach Thunai. Check the connection and try again.';
      case SessionProblem.sampleMode:
        return 'Thunai is running in sample mode, not live. Ask the operator to start the live backend.';
      case SessionProblem.notAvailable:
        return 'This part is not available for this launch.';
      case SessionProblem.failed:
        return 'Thunai could not start. Please try again.';
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = _session;
    if (s != null) return widget.builder(context, s, _ended);
    final problem = _problem;
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: PageBody(maxWidth: 440, children: [
        if (_loading) ...[
          const SizedBox(height: 80),
          const Center(child: CircularProgressIndicator()),
          const SizedBox(height: 16),
          const Center(child: Text('Getting ready...')),
        ] else if (problem != null) ...[
          const SizedBox(height: 40),
          StatusBanner(
              kind: problem == SessionProblem.sampleMode ? StatusKind.mock : StatusKind.error,
              message: _message(problem)),
          const SizedBox(height: 16),
          FilledButton(key: const Key('session-retry'), onPressed: _open, child: const Text('Retry')),
        ],
      ]),
    );
  }
}
