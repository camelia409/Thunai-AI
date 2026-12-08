import 'dart:async';
import 'dart:typed_data';

import 'package:record/record.dart';

abstract interface class LegacyRecorder {
  Future<bool> start();
  Future<Uint8List> stop();
  Future<void> dispose();
}

class LegacyMicRecorder implements LegacyRecorder {
  static const limit = Duration(minutes: 5);
  static const _sampleRate = 16000;
  static const _maxPcmBytes = _sampleRate * 2 * 300;

  final _recorder = AudioRecorder();
  final _samples = BytesBuilder(copy: false);
  StreamSubscription<Uint8List>? _subscription;
  bool _failed = false;

  @override
  Future<bool> start() async {
    _samples.clear();
    _failed = false;
    if (!await _recorder.hasPermission()) return false;
    final stream = await _recorder.startStream(
      const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: _sampleRate,
        numChannels: 1,
      ),
    );
    _subscription = stream.listen((chunk) {
      if (_samples.length + chunk.length > _maxPcmBytes) {
        _failed = true;
      }
      if (!_failed) _samples.add(chunk);
    }, onError: (Object _) => _failed = true);
    return true;
  }

  @override
  Future<Uint8List> stop() async {
    try {
      await _recorder.stop();
      if (_failed || _samples.length < 2 || _samples.length.isOdd) {
        throw const FormatException(
          'Incomplete recording or recording limit exceeded.',
        );
      }
      final pcm = _samples.takeBytes();
      return _wav(pcm);
    } finally {
      await _subscription?.cancel();
      _subscription = null;
      _samples.clear();
    }
  }

  @override
  Future<void> dispose() async {
    await _subscription?.cancel();
    _samples.clear();
    await _recorder.dispose();
  }

  Uint8List _wav(Uint8List pcm) {
    final header = ByteData(44)
      ..setUint32(0, 0x52494646)
      ..setUint32(4, 36 + pcm.length, Endian.little)
      ..setUint32(8, 0x57415645)
      ..setUint32(12, 0x666d7420)
      ..setUint32(16, 16, Endian.little)
      ..setUint16(20, 1, Endian.little)
      ..setUint16(22, 1, Endian.little)
      ..setUint32(24, _sampleRate, Endian.little)
      ..setUint32(28, _sampleRate * 2, Endian.little)
      ..setUint16(32, 2, Endian.little)
      ..setUint16(34, 16, Endian.little)
      ..setUint32(36, 0x64617461)
      ..setUint32(40, pcm.length, Endian.little);
    return Uint8List(44 + pcm.length)
      ..setRange(0, 44, header.buffer.asUint8List())
      ..setRange(44, 44 + pcm.length, pcm);
  }
}
