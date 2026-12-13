import '../notes/notes_api.dart';
import '../notes/notes_feature.dart';
import 'dart:async';

import 'package:flutter/material.dart';

import 'legacy_api.dart';
import 'legacy_feature.dart';
import 'mood_trend.dart';
import 'support_api.dart';

enum _MemoryDeletion { deleted, unconfirmed }

class SupportFeature extends StatefulWidget {
  const SupportFeature({super.key, this.sendRequest, this.initialToken, this.onSessionEnded});
  static const route = '/support';

  final SupportRequest? sendRequest;

  /// Live app: the shared session's token. The dashboard opens at once and no token is asked for.
  final String? initialToken;

  /// Live app: called when the session ended (expired or refused) so the app can ask for a new one.
  final VoidCallback? onSessionEnded;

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
    final token = widget.initialToken;
    if (token != null) WidgetsBinding.instance.addPostFrameCallback((_) => _connectWith(token));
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

  void _connect() => _connectWith(_tokenInput.text.trim());

  void _connectWith(String token) {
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
      setState(() => _error = 'Enter a valid patient or caregiver access token.');
    }
  }

  void _disconnect([String? error]) {
    final ended = widget.onSessionEnded;
    if (ended != null && error != null) {
      ended(); // live app: the shared session is renewed (or Retry is shown) outside this screen
      return;
    }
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
          'Your session ended. Please try again.',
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
          'Your session ended. Please try again.',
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
        scrollable: true,
        title: const Text('Delete your memories?'),
        titleTextStyle: Theme.of(context).textTheme.titleLarge,
        content: const Text(
          'This permanently deletes your saved conversation memories and turns '
          'memory off. You can turn it on later to save new details.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
              foregroundColor: Theme.of(context).colorScheme.onError,
              minimumSize: const Size(48, 48),
            ),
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
          'Your session ended. Please try again.',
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
          'Your session ended. Please try again.',
        );
      }
      // Keep the verified deletion result, or leave memory unavailable after a failure.
    } finally {
      if (_isCurrent(request)) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final compactActions =
        MediaQuery.sizeOf(context).width < 420 &&
        MediaQuery.textScalerOf(context).scale(16) > 24;
    // Background, app bar and title styles come from the shared theme (core/theme.dart).
    return Scaffold(
      appBar: AppBar(
        title: const Text('Support'),
        actions: [
          if (_api != null) ...[
            IconButton(
              tooltip: 'Refresh dashboard',
              onPressed: _busy ? null : () => _refresh(clear: true),
              icon: const Icon(Icons.refresh),
            ),
            if (widget.initialToken != null)
              const SizedBox.shrink() // live app: there is no manual sign-in, so nothing to sign out of
            else if (compactActions)
              IconButton(
                tooltip: 'Sign out',
                onPressed: () => _disconnect(),
                icon: const Icon(Icons.logout),
              )
            else
              TextButton(
                onPressed: () => _disconnect(),
                style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
                child: const Text('Sign out'),
              ),
            const SizedBox(width: 12),
          ],
        ],
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 960),
            child: _api == null ? _signIn(context) : _dashboard(context),
          ),
        ),
      ),
    );
  }

  Widget _signIn(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 32, 16, 32),
      children: [
        Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Mood dashboard', style: theme.textTheme.titleLarge),
                const SizedBox(height: 8),
                const Text(
                  'Use a patient or caregiver access token to view mood observations.',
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
                    labelText: 'Access token',
                    border: OutlineInputBorder(),
                    prefixIcon: Icon(Icons.lock_outline),
                  ),
                ),
                if (_error case final message?) ...[
                  const SizedBox(height: 12),
                  _errorText(context, message),
                ],
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _connect,
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(48, 52),
                    ),
                    child: const Text('Open dashboard'),
                  ),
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
    final hasMood = canView && _observations.isNotEmpty;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 40),
      children: [
        _card(
          context,
          color: colors.primaryContainer,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _isCaregiver ? 'Caregiver view' : 'Patient view',
                style: theme.textTheme.labelLarge?.copyWith(
                  color: colors.onPrimaryContainer,
                ),
              ),
              const SizedBox(height: 6),
              Semantics(
                header: true,
                child: Text(
                  'Mood dashboard',
                  style: theme.textTheme.titleLarge?.copyWith(
                    color: colors.onPrimaryContainer,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Text(
                _isCaregiver
                    ? 'Review the mood observations your patient has shared.'
                    : 'Review your mood and choose what Thunai saves or shares.',
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: colors.onPrimaryContainer,
                ),
              ),
            ],
          ),
        ),
        if (_error case final message?) ...[
          const SizedBox(height: 16),
          _errorText(context, message),
        ],
        if (!_isCaregiver) ...[
          const SizedBox(height: 24),
          _heading(context, 'Your privacy settings'),
          const SizedBox(height: 12),
          LayoutBuilder(
            builder: (context, size) {
              final sharingCard = _sharingPanel(context, sharing);
              final memoryCard = _memoryPanel(context);
              final largeText = MediaQuery.textScalerOf(context).scale(16) > 22;
              if (size.maxWidth >= 760 && !largeText) {
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: sharingCard),
                    const SizedBox(width: 16),
                    Expanded(child: memoryCard),
                  ],
                );
              }
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [sharingCard, const SizedBox(height: 12), memoryCard],
              );
            },
          ),
        ],
        if (_patientSessionVerified) ...[
          const SizedBox(height: 16),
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
              style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48)),
              icon: const Icon(Icons.mic_none),
              label: const Text('Legacy messages'),
            ),
          ),
          const SizedBox(height: 8),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: OutlinedButton.icon(
              key: const Key('open-notes'),
              onPressed: () => Navigator.push<void>(
                context,
                MaterialPageRoute(
                  builder: (_) => NotesFeature(api: NotesApi(_api!.token)),
                ),
              ),
              style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48)),
              icon: const Icon(Icons.edit_note),
              label: const Text('Notes for my next appointment'),
            ),
          ),
        ],
        const SizedBox(height: 24),
        if (hasMood)
          MoodTrend(observations: _observations)
        else
          _messagePanel(context),
        if (hasMood) ...[
          const SizedBox(height: 24),
          _heading(context, 'Recent observations'),
          const SizedBox(height: 12),
          for (final observation in _observations)
            MoodObservationTile(observation: observation),
        ],
      ],
    );
  }

  Widget _heading(BuildContext context, String title) => Semantics(
    header: true,
    child: Text(
      title,
      style: Theme.of(
        context,
      ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
    ),
  );

  Widget _card(BuildContext context, {required Widget child, Color? color}) {
    final colors = Theme.of(context).colorScheme;
    return Card.outlined(
      margin: EdgeInsets.zero,
      color: color ?? colors.surface,
      child: Padding(padding: const EdgeInsets.all(16), child: child),
    );
  }

  Widget _sharingPanel(BuildContext context, bool? sharing) {
    return _card(
      context,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Share mood with caregiver'),
            subtitle: Text(switch (sharing) {
              true => 'Mood sharing is on.',
              false => 'Mood sharing is off.',
              null => 'Sharing status unavailable.',
            }),
            value: sharing ?? false,
            onChanged: sharing == null || _busy
                ? null
                : (granted) =>
                      _changeConsent(SupportConsent.moodSharing, granted),
          ),
          const SizedBox(height: 8),
          const Text('You can change what your caregiver sees at any time.'),
        ],
      ),
    );
  }

  Widget _memoryPanel(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    const option = SupportConsent.memory;
    final granted = _consent[option];
    return _card(
      context,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _heading(context, 'Conversation memory'),
          const SizedBox(height: 4),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Remember conversation details'),
            subtitle: Text(switch (granted) {
              true => 'Memory is on.',
              false => 'Memory is off.',
              null => 'Memory status unavailable.',
            }),
            value: granted ?? false,
            onChanged: granted == null || _busy
                ? null
                : (enabled) => _changeConsent(option, enabled),
          ),
          if (_patientSessionVerified) ...[
            const Divider(),
            OutlinedButton.icon(
              onPressed: _busy ? null : _confirmMemoryDeletion,
              style: OutlinedButton.styleFrom(
                minimumSize: const Size(48, 48),
                foregroundColor: colors.error,
              ),
              icon: const Icon(Icons.delete_outline),
              label: const Text('Delete My Memories'),
            ),
            if (_memoryDeletion == _MemoryDeletion.deleted) ...[
              const SizedBox(height: 12),
              Semantics(
                liveRegion: true,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: colors.primaryContainer,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(
                      granted == true
                          ? 'Your memories were deleted.'
                          : 'Your memories were deleted. Memory is now off.',
                      style: TextStyle(color: colors.onPrimaryContainer),
                    ),
                  ),
                ),
              ),
            ],
            if (_memoryDeletion == _MemoryDeletion.unconfirmed) ...[
              const SizedBox(height: 12),
              _errorText(
                context,
                'We couldn’t confirm deletion. Check your connection and try again.',
              ),
              TextButton(
                onPressed: _busy ? null : _confirmMemoryDeletion,
                style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
                child: const Text('Try again'),
              ),
            ],
          ],
        ],
      ),
    );
  }

  Widget _messagePanel(BuildContext context) {
    final theme = Theme.of(context);
    final (title, detail) = switch ((_isCaregiver, _sharing, _busy, _error)) {
      (true, false, _, _) => (
        'Mood access is off',
        "The patient hasn't enabled mood sharing.",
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
    return _card(
      context,
      color: theme.colorScheme.surfaceContainerLow,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(
            _isCaregiver && _sharing == false
                ? Icons.lock_outline
                : Icons.insights_outlined,
          ),
          const SizedBox(height: 12),
          _heading(context, title),
          const SizedBox(height: 8),
          Text(detail),
        ],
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
