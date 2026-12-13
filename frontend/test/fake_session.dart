// Test double for the shared session service.
import 'package:thunai_ai/core/session.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';

class FakeSessionService implements SessionService {
  FakeSessionService({this.problems = const [], this.token = 'a.b.c'});
  final List<SessionProblem> problems; // consumed one per open(); empty = success
  final String token;
  final opened = <String>[];
  final forgotten = <String>[];
  int _i = 0;

  @override
  String get baseUrl => 'http://127.0.0.1:8010';

  @override
  void forget(String role) => forgotten.add(role);

  @override
  Future<AuthSession> open(String role) async {
    opened.add(role);
    if (_i < problems.length) throw SessionException(problems[_i++]);
    return AuthSession(token, role, DateTime.now().add(const Duration(hours: 1)));
  }
}

/// A voice controller with no microphone or speaker plugins, for widget tests.
VoiceController stubVoice(String baseUrl, AuthSession session) =>
    VoiceController(recorder: MockRecorder(), api: MockVoiceApi());
