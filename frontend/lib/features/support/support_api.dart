import 'dart:convert';

import '../../core/api_config.dart';
import 'support_transport_io.dart'
    if (dart.library.js_interop) 'support_transport_web.dart';

typedef SupportRequest =
    Future<(int, String)> Function(
      Uri uri,
      String method,
      String token,
      String? body,
    );

final class SupportApiError implements Exception {
  const SupportApiError(this.status, this.code);

  final int status;
  final String? code;

  bool get consentRequired => status == 403 && code == 'CONSENT_REQUIRED';
}

enum SupportRole {
  patient,
  caregiver;

  // The role only controls presentation. The server verifies the entire
  // token, including role and patient scope, on every request.
  static SupportRole fromToken(String token) {
    final parts = token.split('.');
    if (parts.length == 3) {
      final payload = jsonDecode(
        utf8.decode(base64Url.decode(base64Url.normalize(parts[1]))),
      );
      if (payload is Map<String, dynamic>) {
        switch (payload['role']) {
          case 'patient':
            return patient;
          case 'caregiver':
            return caregiver;
        }
      }
    }
    throw const FormatException('Expected a patient or caregiver token.');
  }
}

enum SupportConsent {
  moodSharing('mood_sharing'),
  memory('memory');

  const SupportConsent(this.scope);

  final String scope;
}

final class MoodObservation {
  const MoodObservation({
    required this.label,
    required this.intensity,
    required this.observedAt,
    required this.selfReported,
  });

  factory MoodObservation.fromJson(Map<String, dynamic> json) {
    return MoodObservation(
      label: json['label'] as String,
      intensity: json['intensity'] as int,
      observedAt: DateTime.parse(json['observed_at'] as String),
      selfReported: json['source'] == 'self_report',
    );
  }

  final String label;
  final int intensity;
  final DateTime observedAt;
  final bool selfReported;

  bool get isUnknown => label == 'unknown';
  String get displayLabel => isUnknown
      ? 'Unknown mood'
      : '${label[0].toUpperCase()}${label.substring(1)}';
}

final class SupportApi {
  const SupportApi(this.token, {SupportRequest? sendRequest})
    : _sendRequest = sendRequest ?? sendSupportRequest;

  final String token;
  final SupportRequest _sendRequest;

  Future<Map<SupportConsent, bool>> consent() async {
    final json = await _request('GET', '/v1/support/consent');
    final items = (json['items'] as List).cast<Map<String, dynamic>>();
    final states = {
      for (final item in items)
        item['scope'] as String: item['granted'] as bool,
    };
    return {
      for (final option in SupportConsent.values) option: ?states[option.scope],
    };
  }

  Future<bool> setConsent(SupportConsent option, bool granted) async {
    final json = await _request(
      'PUT',
      '/v1/support/consent',
      body: {'scope': option.scope, 'granted': granted},
    );
    return json['granted'] as bool;
  }

  Future<List<MoodObservation>> mood() async {
    final json = await _request('GET', '/v1/support/mood?limit=50');
    return (json['items'] as List)
        .cast<Map<String, dynamic>>()
        .map(MoodObservation.fromJson)
        .toList();
  }

  Future<void> deleteMemories() async {
    final result = await _request(
      'DELETE',
      '/v1/conversation/memory?confirm=delete-my-memories',
    );
    if (result case {
      'deleted_count': int count,
      'remaining_count': 0,
      'memory_consent_granted': false,
      'completed_at': String completedAt,
    } when count >= 0 && DateTime.tryParse(completedAt) != null) {
      return;
    }
    throw const FormatException('Memory deletion was not verified.');
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    final base = ApiConfig.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    final (status, content) = await _sendRequest(
      Uri.parse('$base$path'),
      method,
      token,
      body == null ? null : jsonEncode(body),
    );
    if (status != 200) {
      String? code;
      if (status == 403) {
        try {
          final error = jsonDecode(content);
          if (error is Map && error['code'] is String) {
            code = error['code'] as String;
          }
        } on FormatException {
          // An intermediary may respond with a non-JSON error page.
        }
      }
      throw SupportApiError(status, code);
    }
    return jsonDecode(content) as Map<String, dynamic>;
  }
}
