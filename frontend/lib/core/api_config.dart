// Owner: Abi. Networking configuration. Contract: contracts/openapi.yaml.
class ApiConfig {
  static const baseUrl =
      String.fromEnvironment('THUNAI_API_BASE_URL', defaultValue: 'http://127.0.0.1:8000');
}

/// Which person this launch is for. Chosen by the operator when the app is started
/// (--dart-define=THUNAI_LAUNCH_ROLE=patient|caregiver). It is not a secret and it grants nothing by
/// itself: the server only issues a session for roles the operator enabled for the run.
class LaunchConfig {
  static const role = String.fromEnvironment('THUNAI_LAUNCH_ROLE', defaultValue: 'patient');
}
