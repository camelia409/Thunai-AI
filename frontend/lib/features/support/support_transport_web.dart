import 'dart:js_interop';

@JS('fetch')
external JSPromise<_Response> _fetch(String url, _RequestOptions options);

@JS('Headers')
extension type _Headers._(JSObject _) implements JSObject {
  external factory _Headers();
  external void set(String name, String value);
}

extension type _RequestOptions._(JSObject _) implements JSObject {
  external factory _RequestOptions({
    String method,
    _Headers headers,
    String? body,
    String cache,
    String redirect,
  });
}

extension type _Response._(JSObject _) implements JSObject {
  external int get status;
  external JSPromise<JSString> text();
}

Future<(int, String)> sendSupportRequest(
  Uri uri,
  String method,
  String token,
  String? body,
) async {
  final headers = _Headers()..set('Authorization', 'Bearer $token');
  if (body != null) {
    headers.set('Content-Type', 'application/json');
  }
  final options = _RequestOptions(
    method: method,
    headers: headers,
    body: body,
    cache: 'no-store',
    redirect: 'error',
  );
  return (() async {
    final response = await _fetch(uri.toString(), options).toDart;
    return (response.status, (await response.text().toDart).toDart);
  })().timeout(const Duration(seconds: 8));
}
