// Owner: Abi. Networking configuration. Contract: contracts/openapi.yaml.
class ApiConfig {
  static const baseUrl =
      String.fromEnvironment('THUNAI_API_BASE_URL', defaultValue: 'http://127.0.0.1:8000');
}
