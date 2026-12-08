// Owner: Janet. The temporary recording is deleted once read.
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/features/voice/recording_files_io.dart';

void main() {
  test('reading a recording deletes it', () async {
    final path = await newRecordingPath();
    await File(path).writeAsBytes([1, 2, 3]);
    expect(await takeRecording(path), [1, 2, 3]);
    expect(File(path).existsSync(), isFalse);
  });
}
