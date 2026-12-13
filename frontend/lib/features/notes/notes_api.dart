import 'dart:convert';

import 'package:http/http.dart' as http;

import '../../core/api_config.dart';
import '../support/support_api.dart';

/// One note the patient wrote. Text and timing are exactly what they entered.
class AppointmentNote {
  const AppointmentNote({
    required this.id,
    required this.text,
    required this.timing,
    required this.createdAt,
    required this.updatedAt,
  });

  factory AppointmentNote.fromJson(Map<String, dynamic> json) =>
      AppointmentNote(
        id: json['id'] as String,
        text: json['text'] as String,
        timing: json['timing'] as String?,
        createdAt: DateTime.parse(json['created_at'] as String),
        updatedAt: DateTime.parse(json['updated_at'] as String),
      );

  final String id;
  final String text;
  final String? timing;
  final DateTime createdAt;
  final DateTime updatedAt;
}

class NotesSummary {
  const NotesSummary({required this.text, required this.count});

  final String text;
  final int count;
}

class NotesApi {
  NotesApi(this.token, {http.Client? client})
    : _client = client ?? http.Client();

  final String token;
  final http.Client _client;

  void close() => _client.close();

  Future<List<AppointmentNote>> list() async {
    final json = _json(await _send(_request('GET')));
    return (json['items'] as List)
        .cast<Map<String, dynamic>>()
        .map(AppointmentNote.fromJson)
        .toList();
  }

  Future<AppointmentNote> create(String text, String? timing) async =>
      AppointmentNote.fromJson(
        _json(await _send(_body(_request('POST'), text, timing))),
      );

  Future<AppointmentNote> update(String id, String text, String? timing) async =>
      AppointmentNote.fromJson(
        _json(await _send(_body(_request('PUT', id), text, timing))),
      );

  Future<void> delete(String id) async {
    await _send(_request('DELETE', id));
  }

  Future<NotesSummary> summary() async {
    final json = _json(await _send(_request('GET', 'summary')));
    return NotesSummary(
      text: json['text'] as String,
      count: json['count'] as int,
    );
  }

  http.Request _body(http.Request request, String text, String? timing) {
    request.headers['Content-Type'] = 'application/json';
    request.body = jsonEncode({'text': text, 'timing': timing});
    return request;
  }

  Uri _uri([String? tail]) {
    final base = ApiConfig.baseUrl.replaceFirst(RegExp(r'/+$'), '');
    return Uri.parse(
      '$base/v1/support/appointment-notes${tail == null ? '' : '/${Uri.encodeComponent(tail)}'}',
    );
  }

  http.Request _request(String method, [String? tail]) =>
      http.Request(method, _uri(tail));

  Future<http.Response> _send(http.Request request) async {
    request.followRedirects = false;
    request.headers.addAll({
      'Authorization': 'Bearer $token',
      'Cache-Control': 'no-store',
    });
    final response = await (() async {
      return http.Response.fromStream(await _client.send(request));
    })().timeout(const Duration(seconds: 20));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw SupportApiError(response.statusCode, null);
    }
    return response;
  }

  Map<String, dynamic> _json(http.Response response) =>
      jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
}

/// Plain-language message for a failed request.
String notesError(Object error, String fallback) {
  return switch (error) {
    SupportApiError(status: 401) =>
      'Your session ended. Go back and open Notes again.',
    SupportApiError(status: 403) => 'Notes are only available to the patient.',
    SupportApiError(status: 404) =>
      'This note is no longer available. Refresh the list.',
    SupportApiError(status: 400) =>
      'This note could not be saved. Check the text and try again.',
    SupportApiError(status: 409) => 'You have reached the limit of 200 notes.',
    _ => fallback,
  };
}

bool notesSessionEnded(Object error) =>
    error is SupportApiError && (error.status == 401 || error.status == 403);
