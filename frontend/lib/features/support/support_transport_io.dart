import 'dart:convert';
import 'dart:io';

Future<(int, String)> sendSupportRequest(
  Uri uri,
  String method,
  String token,
  String? body,
) async {
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 8);
  try {
    return await (() async {
      final request = await client.openUrl(method, uri);
      request.followRedirects = false;
      request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
      request.headers.set(HttpHeaders.cacheControlHeader, 'no-store');
      if (body != null) {
        request.headers.contentType = ContentType.json;
        request.add(utf8.encode(body));
      }
      final response = await request.close();
      return (response.statusCode, await utf8.decoder.bind(response).join());
    })().timeout(const Duration(seconds: 8));
  } finally {
    client.close(force: true);
  }
}
