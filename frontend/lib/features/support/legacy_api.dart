import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../../core/api_config.dart';
import 'support_api.dart';

class LegacyMessage {
  const LegacyMessage({
    required this.id,
    required this.title,
    required this.language,
    required this.status,
    required this.contact,
    required this.durationMs,
  });

  factory LegacyMessage.fromJson(Map<String, dynamic> json) => LegacyMessage(
    id: json['id'] as String,
    title: json['title'] as String,
    language: json['language'] as String,
    status: json['status'] as String,
    contact: json['trusted_contact_id'] as String?,
    durationMs: json['duration_ms'] as int,
  );

  final String id;
  final String title;
  final String language;
  final String status;
  final String? contact;
  final int durationMs;

  bool get isDraft => status == 'draft';
}

class LegacyApi {
  LegacyApi(this.token, {http.Client? client})
    : _client = client ?? http.Client();

  final String token;
  final http.Client _client;

  void close() => _client.close();

  Future<List<LegacyMessage>> list() async {
    final json = _json(await _send(_request('GET')));
    return (json['items'] as List)
        .cast<Map<String, dynamic>>()
        .map(LegacyMessage.fromJson)
        .toList();
  }

  Future<LegacyMessage> create({
    required String title,
    required String language,
    required String? contact,
    required Uint8List audio,
  }) async {
    final request = http.MultipartRequest('POST', _uri())
      ..fields.addAll({
        'title': title,
        'language': language,
        'original_recording': 'true',
        'trusted_contact_id': ?contact,
      })
      ..files.add(
        http.MultipartFile.fromBytes('audio', audio, filename: 'legacy.wav'),
      );
    return LegacyMessage.fromJson(_json(await _send(request)));
  }

  Future<LegacyMessage> edit(String id, String title, String? contact) =>
      _update(id, {'title': title, 'trusted_contact_id': ?contact});

  Future<LegacyMessage> seal(String id) => _update(id, {'action': 'seal'});

  Future<void> delete(String id) async {
    await _send(_request('DELETE', id));
  }

  Future<LegacyMessage> _update(String id, Map<String, String> body) async {
    final request = _request('PATCH', id)
      ..headers['Content-Type'] = 'application/json'
      ..body = jsonEncode(body);
    return LegacyMessage.fromJson(_json(await _send(request)));
  }

  Uri _uri([String? id]) {
    final base = ApiConfig.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    return Uri.parse(
      '$base/v1/support/legacy${id == null ? '' : '/${Uri.encodeComponent(id)}'}',
    );
  }

  http.Request _request(String method, [String? id]) =>
      http.Request(method, _uri(id));

  Future<http.Response> _send(http.BaseRequest request) async {
    request.followRedirects = false;
    request.headers.addAll({
      'Authorization': 'Bearer $token',
      'Cache-Control': 'no-store',
    });
    final response = await (() async {
      return http.Response.fromStream(await _client.send(request));
    })().timeout(const Duration(seconds: 30));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw SupportApiError(response.statusCode, null);
    }
    return response;
  }

  Map<String, dynamic> _json(http.Response response) =>
      jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
}

String legacyError(Object error, String fallback) {
  return switch (error) {
    SupportApiError(status: 401) =>
      'Your session ended. Sign in again from Support.',
    SupportApiError(status: 403) =>
      'Patient access is required for legacy messages.',
    SupportApiError(status: 404) =>
      'This legacy message is no longer available. Refresh the list.',
    SupportApiError(status: 409) =>
      'The message has changed. Refresh the list and try again.',
    SupportApiError(status: 413) => 'The recording is too long or too large. Record again for up to 5 minutes.',
    _ => fallback,
  };
}
