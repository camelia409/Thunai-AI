import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart';
import 'package:thunai_ai/features/voice/voice_screen.dart';

import 'fake_session.dart';

void main() {
  testWidgets('shell opens Voice straight into the live screen (no token step, no placeholders)', (tester) async {
    final service = FakeSessionService();
    await tester.pumpWidget(ThunaiApp(service: service, voiceFactory: stubVoice));
    expect(find.text('Thunai AI'), findsOneWidget);
    await tester.tap(find.text('Talk to Thunai'));
    await tester.pumpAndSettle();
    expect(find.byType(VoiceScreen), findsOneWidget);
    expect(find.byKey(const Key('voice-token')), findsNothing);
    expect(find.text('Use mock'), findsNothing);
    expect(find.text('Voice feature: not implemented'), findsNothing);
    expect(service.opened, ['patient']);
  });
}
