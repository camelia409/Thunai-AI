import 'dart:async';

import 'package:flutter/material.dart';

import 'legacy_api.dart';
import 'legacy_feature.dart';
import 'mood_trend.dart';
import 'support_api.dart';

enum _MemoryDeletion { deleted, unconfirmed }

class SupportFeature extends StatefulWidget {
  const SupportFeature({super.key, this.sendRequest});
  static const route = '/support';

  final SupportRequest? sendRequest;

  @override
  State<SupportFeature> createState() => _SupportFeatureState();
}

class _SupportFeatureState extends State<SupportFeature> {
  final _tokenInput = TextEditingController();
  late final AppLifecycleListener _lifecycle;
  late final Timer _caregiverRefresh;

  SupportApi? _api;
  SupportRole? _role;
  Map<SupportConsent, bool> _consent = {};
  List<MoodObservation> _observations = const [];
  String? _error;
  _MemoryDeletion? _memoryDeletion;
  bool _busy = false;
  bool _visible = true;
  bool _patientSessionVerified = false;
  int _requestId = 0;

  bool get _isCaregiver => _role == SupportRole.caregiver;
  bool? get _sharing => _consent[SupportConsent.moodSharing];

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onStateChange: _visibilityChanged);
    _caregiverRefresh = Timer.periodic(const Duration(seconds: 5), (_) {
      if (_isCaregiver && _visible) {
        _refresh();
      }
    });
  }

  @override
  void dispose() {
    _caregiverRefresh.cancel();
    _lifecycle.dispose();
    _tokenInput.dispose();
    super.dispose();
  }

  void _visibilityChanged(AppLifecycleState state) {
    final visible = state == AppLifecycleState.resumed;
    if (visible == _visible) return;
    _visible = visible;
    if (!_isCaregiver) return;
    if (visible) {
      _refresh();
    } else {
      ++_requestId;
      setState(() {
        _busy = false;
        _consent.clear();
        _observations = const [];
        _error = null;
      });
    }
  }

  bool _isCurrent(int request) => mounted && request == _requestId;

  void _connect() {
    final token = _tokenInput.text.trim();
    try {
      final role = SupportRole.fromToken(token);
      _tokenInput.clear();
      FocusManager.instance.primaryFocus?.unfocus();
      setState(() {
        _api = SupportApi(token, sendRequest: widget.sendRequest);
        _role = role;
        _error = null;
      });
      _refresh();
    } on FormatException {
      setState(() => _error = 'Enter a valid patient or caregiver demo token.');
    }
  }

  void _disconnect([String? error]) {
    ++_requestId;
    setState(() {
      _api = null;
      _role = null;
      _patientSessionVerified = false;
      _consent.clear();
      _observations = const [];
      _error = error;
      _memoryDeletion = null;
      _busy = false;
    });
  }

  Future<void> _refresh({bool clear = false}) async {
    final api = _api;
    if (api == null || _busy || (_isCaregiver && !_visible)) return;

    final request = ++_requestId;
    final caregiver = _isCaregiver;
    setState(() {
      _busy = true;
      if (clear) {
        _error = null;
        if (caregiver) {
          _consent.clear();
          _observations = const [];
        }
      }
    });

    try {
      final consent = await api.consent();
      if (!_isCurrent(request)) return;
      if (!caregiver && !_patientSessionVerified) {
        setState(() => _patientSessionVerified = true);
      }
      final observations =
          caregiver && consent[SupportConsent.moodSharing] != true
          ? const <MoodObservation>[]
          : await api.mood();
      if (!_isCurrent(request)) return;
      setState(() {
        _consent = consent;
        _observations = observations;
        _error = null;
      });
    } on SupportApiError catch (error) {
      if (!_isCurrent(request)) return;
      if (error.consentRequired && caregiver) {
        setState(() {
          _consent[SupportConsent.moodSharing] = false;
          _observations = const [];
          _error = null;
        });
      } else if (error.status == 401 || error.status == 403) {
        _disconnect(
          'Access was denied. Enter a valid demo token and try again.',
        );
      } else {
        _refreshFailed();
      }
    } catch (_) {
      if (_isCurrent(request)) _refreshFailed();
    } finally {
      if (_isCurrent(request)) setState(() => _busy = false);
    }
  }

  void _refreshFailed() {
    setState(() {
      _consent.clear();
      _observations = const [];
      _error =
          'Couldn’t load the dashboard. Check your connection and refresh.';
    });
  }

  Future<void> _changeConsent(SupportConsent option, bool granted) async {
    final api = _api;
    if (api == null || _role != SupportRole.patient || _busy) return;

    final request = ++_requestId;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final confirmed = await api.setConsent(option, granted);
      if (_isCurrent(request)) {
        setState(() {
          _consent[option] = confirmed;
          if (option == SupportConsent.memory) _memoryDeletion = null;
        });
      }
    } on SupportApiError catch (error) {
      if (!_isCurrent(request)) return;
      if (error.status == 401 || error.status == 403) {
        _disconnect(
          'Access was denied. Enter a valid demo token and try again.',
        );
      } else {
        _consentChangeFailed(option);
      }
    } catch (_) {
      if (_isCurrent(request)) _consentChangeFailed(option);
    } finally {
      if (_isCurrent(request)) setState(() => _busy = false);
    }
  }

  void _consentChangeFailed(SupportConsent option) {
    setState(() {
      _consent.remove(option);
      _error = 'Couldn’t confirm the change. Refresh to check your settings.';
    });
  }

  Future<void> _confirmMemoryDeletion() async {
    final api = _api;
    if (api == null || !_patientSessionVerified || _busy) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete your memories?'),
        content: const Text(
          'This removes your saved conversation memories and turns off '
          'conversation memory. You can turn it on again later.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete memories'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted || _api != api || _busy) return;

    final request = ++_requestId;
    setState(() {
      _busy = true;
      _memoryDeletion = null;
    });
    try {
      await api.deleteMemories();
      if (!_isCurrent(request)) return;
      setState(() {
        _consent[SupportConsent.memory] = false;
        _memoryDeletion = _MemoryDeletion.deleted;
      });
    } catch (error) {
      if (!_isCurrent(request)) return;
      if (error case SupportApiError(status: 401 || 403)) {
        _disconnect(
          'Access was denied. Enter a valid demo token and try again.',
        );
        return;
      }
      setState(() {
        _consent.remove(SupportConsent.memory);
        _memoryDeletion = _MemoryDeletion.unconfirmed;
      });
    }

    try {
      final consent = await api.consent();
      if (_isCurrent(request)) setState(() => _consent = consent);
    } catch (error) {
      if (_isCurrent(request) &&
          error is SupportApiError &&
          (error.status == 401 || error.status == 403)) {
        _disconnect(
          'Access was denied. Enter a valid demo token and try again.',
        );
      }
      // Keep the verified deletion result, or leave memory unavailable after a failure.
    } finally {
      if (_isCurrent(request)) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Scaffold(
      backgroundColor: colors.surfaceContainerLowest,
      appBar: AppBar(
        title: const Text('Support'),
        backgroundColor: colors.surfaceContainerLowest,
        actions: [
          if (_api != null) ...[
            IconButton(
              tooltip: 'Refresh dashboard',
              onPressed: _busy ? null : () => _refresh(clear: true),
              icon: const Icon(Icons.refresh),
            ),
            TextButton(
              onPressed: () => _disconnect(),
              child: const Text('Sign out'),
            ),
            const SizedBox(width: 12),
          ],
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1060),
          child: _api == null ? _signIn(context) : _dashboard(context),
        ),
      ),
    );
  }

  Widget _signIn(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 36, 24, 36),
      children: [
        Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Mood dashboard', style: theme.textTheme.headlineMedium),
                const SizedBox(height: 8),
                const Text(
                  'Use a patient or caregiver demo token to view mood observations.',
                ),
                const SizedBox(height: 24),
                TextField(
                  controller: _tokenInput,
                  obscureText: true,
                  enableSuggestions: false,
                  autocorrect: false,
                  textInputAction: TextInputAction.go,
                  onSubmitted: (_) => _connect(),
                  decoration: const InputDecoration(
                    labelText: 'Demo access token',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.lock_outline),
                  ),
                ),
                if (_error case final message?) ...[
                  const SizedBox(height: 12),
                  _errorText(context, message),
                ],
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _connect,
                  child: const Text('Open dashboard'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _dashboard(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final sharing = _sharing;
    final canView = !_isCaregiver || sharing == true;
    final panel = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _sharingPanel(context, sharing),
        if (_role == SupportRole.patient) ...[
          const SizedBox(height: 12),
          _memoryPanel(context),
        ],
      ],
    );
    final main = canView && _observations.isNotEmpty
        ? MoodTrend(observations: _observations)
        : _messagePanel(context);
    return ListView(
      padding: const EdgeInsets.fromLTRB(24, 18, 24, 40),
      children: [
        Text('Mood dashboard', style: theme.textTheme.headlineMedium),
        const SizedBox(height: 6),
        Text(
          _isCaregiver ? 'Caregiver view' : 'Patient view',
          style: theme.textTheme.titleSmall?.copyWith(color: colors.primary),
        ),
        if (_patientSessionVerified) ...[
          const SizedBox(height: 12),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: OutlinedButton.icon(
              onPressed: () {
                final api = LegacyApi(_api!.token);
                Navigator.push<void>(
                  context,
                  MaterialPageRoute(builder: (_) => LegacyFeature(api: api)),
                );
              },
              icon: const Icon(Icons.mic_none),
              label: const Text('Legacy messages'),
            ),
          ),
        ],
        const SizedBox(height: 20),
        if (_error case final message?) ...[
          _errorText(context, message),
          const SizedBox(height: 14),
        ],
        LayoutBuilder(
          builder: (context, size) => size.maxWidth >= 740
              ? Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: main),
                    const SizedBox(width: 20),
                    SizedBox(width: 290, child: panel),
                  ],
                )
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [panel, const SizedBox(height: 16), main],
                ),
        ),
        if (canView && _observations.isNotEmpty) ...[
          const SizedBox(height: 24),
          Text('Recent observations', style: theme.textTheme.titleLarge),
          const SizedBox(height: 8),
          for (final observation in _observations)
            MoodObservationTile(observation: observation),
        ],
      ],
    );
  }

  Widget _sharingPanel(BuildContext context, bool? sharing) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Card(
      margin: EdgeInsets.zero,
      color: colors.secondaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.shield_outlined, color: colors.onSecondaryContainer),
            const SizedBox(height: 12),
            Text('Caregiver sharing', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(switch (sharing) {
              true => 'Mood sharing is on.',
              false => 'Mood sharing is off.',
              null => 'Sharing status unavailable.',
            }),
            if (_role == SupportRole.patient) ...[
              const SizedBox(height: 12),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Share mood with caregiver'),
                value: sharing ?? false,
                onChanged: sharing == null || _busy
                    ? null
                    : (granted) =>
                          _changeConsent(SupportConsent.moodSharing, granted),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _memoryPanel(BuildContext context) {
    final theme = Theme.of(context);
    const option = SupportConsent.memory;
    final granted = _consent[option];
    return Card(
      margin: EdgeInsets.zero,
      color: theme.colorScheme.surfaceContainerLow,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Conversation memory', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            const Text(
              'Allow Thunai to save and recall details from your conversations.',
            ),
            const SizedBox(height: 12),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Remember conversation details'),
              value: granted ?? false,
              onChanged: granted == null || _busy
                  ? null
                  : (enabled) => _changeConsent(option, enabled),
            ),
            if (_patientSessionVerified) ...[
              const SizedBox(height: 8),
              TextButton(
                onPressed: _busy ? null : _confirmMemoryDeletion,
                style: TextButton.styleFrom(
                  foregroundColor: theme.colorScheme.error,
                ),
                child: const Text('Delete My Memories'),
              ),
              if (_memoryDeletion == _MemoryDeletion.deleted)
                Semantics(
                  liveRegion: true,
                  child: Text(
                    granted == true
                        ? 'Your memories were deleted.'
                        : 'Your memories were deleted. Memory is now off.',
                  ),
                ),
              if (_memoryDeletion == _MemoryDeletion.unconfirmed) ...[
                _errorText(
                  context,
                  'Deletion couldn’t be confirmed. Please try again.',
                ),
                TextButton(
                  onPressed: _busy ? null : _confirmMemoryDeletion,
                  child: const Text('Try again'),
                ),
              ],
            ],
          ],
        ),
      ),
    );
  }

  Widget _messagePanel(BuildContext context) {
    final theme = Theme.of(context);
    final (title, detail) = switch ((_isCaregiver, _sharing, _busy, _error)) {
      (true, false, _, _) => (
        'Mood access is off',
        'Your patient must enable mood sharing before you can view observations.',
      ),
      (_, null, true, _) => (
        'Checking dashboard access',
        'Loading current sharing settings.',
      ),
      (_, _, _, String _) => (
        'Dashboard unavailable',
        'Refresh to check for observations.',
      ),
      _ => ('No mood observations yet', 'New observations will appear here.'),
    };
    return Card(
      margin: EdgeInsets.zero,
      color: theme.colorScheme.surfaceContainerLow,
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: theme.textTheme.titleLarge),
            const SizedBox(height: 8),
            Text(detail),
          ],
        ),
      ),
    );
  }

  Widget _errorText(BuildContext context, String message) {
    return Semantics(
      liveRegion: true,
      child: Text(
        message,
        style: TextStyle(color: Theme.of(context).colorScheme.error),
      ),
    );
  }
}
