// Owner: Janet. Phones: record to a temporary file, read it, and delete it straight away.
import 'dart:io';
import 'dart:typed_data';

Future<String> newRecordingPath() async =>
    '${Directory.systemTemp.path}/thunai_${DateTime.now().microsecondsSinceEpoch}.wav';

Future<Uint8List> takeRecording(String path) async {
  final file = File(path);
  try {
    return await file.readAsBytes();
  } finally {
    if (await file.exists()) await file.delete(); // patient audio is never kept
  }
}
