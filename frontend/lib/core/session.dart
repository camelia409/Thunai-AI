// Shared authenticated session for the whole app (Voice and Support). The app never asks the person for a
// token: it opens a short-lived session from the local backend that the operator launched.
import 'dart:convert';

import 'package:http/http.dart' as http;

class AuthSession {
  const AuthSession(this.token, this.role, this.expiresAt);
  final String token;
  final String role;
  final DateTime expiresAt;
  bool get nearlyExpired => DateTime.now().isAfter(expiresAt.subtract(const Duration(minutes: 2)));
}

enum SessionProblem {
  /// The backend cannot be reached.
  unreachable,
  /// The backend is running in sample (mock) mode: the live flow must not start.
  sampleMode,
  /// The operator did not enable this role for this run.
  notAvailable,
  /// Anything else (the backend refused or answered badly).
  failed,
}

class SessionException implements Exception {
  const SessionException(this.problem);
  final SessionProblem problem;
}

abstract class SessionService {
  /// A usable session for [role], reusing the current one until it is nearly expired.
  Future<AuthSession> open(String role);

  /// Forget a role's session (it expired or was refused) so the next [open] asks again.
  void forget(String role);

  String get baseUrl;
}

class LocalSessionService implements SessionService {
  LocalSessionService(String baseUrl, {http.Client? client})
      : baseUrl = baseUrl.replaceFirst(RegExp(r'/+$'), ''),
        _client = client ?? http.Client();

  @override
  final String baseUrl;
  final http.Client _client;
  final _sessions = <String, AuthSession>{}; // one separate session per role

  static const _timeout = Duration(seconds: 8);

  @override
  void forget(String role) => _sessions.remove(role);

  @override
  Future<AuthSession> open(String role) async {
    final cached = _sessions[role];
    if (cached != null && !cached.nearlyExpired) return cached;
    await _requireLiveBackend();
    try {
      final r = await _client
          .post(Uri.parse('$baseUrl/v1/local/session'),
              headers: {'Content-Type': 'application/json', 'X-Thunai-Launch': '1'},
              body: jsonEncode({'role': role}))
          .timeout(_timeout);
      if (r.statusCode == 403) throw const SessionException(SessionProblem.notAvailable);
      if (r.statusCode != 200) throw const SessionException(SessionProblem.failed);
      final body = jsonDecode(utf8.decode(r.bodyBytes)) as Map<String, dynamic>;
      final token = body['access_token'];
      final seconds = body['expires_in'];
      if (token is! String || token.isEmpty || seconds is! int) {
        throw const SessionException(SessionProblem.failed);
      }
      return _sessions[role] =
          AuthSession(token, role, DateTime.now().add(Duration(seconds: seconds)));
    } on SessionException {
      rethrow;
    } catch (_) {
      throw const SessionException(SessionProblem.unreachable);
    }
  }

  /// A backend that reports mock mode must stop the live flow with an explicit status.
  Future<void> _requireLiveBackend() async {
    try {
      final r = await _client.get(Uri.parse('$baseUrl/health')).timeout(_timeout);
      final health = jsonDecode(utf8.decode(r.bodyBytes));
      if (health is Map && health['mock_mode'] == true) {
        throw const SessionException(SessionProblem.sampleMode);
      }
    } on SessionException {
      rethrow;
    } catch (_) {
      throw const SessionException(SessionProblem.unreachable);
    }
  }
}
