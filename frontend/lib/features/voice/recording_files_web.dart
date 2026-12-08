// Owner: Janet. Browser: the recorder returns a blob URL held in memory.
import 'dart:typed_data';
import 'package:http/http.dart' as http;

Future<String> newRecordingPath() async => '';

Future<Uint8List> takeRecording(String url) async => (await http.get(Uri.parse(url))).bodyBytes;
