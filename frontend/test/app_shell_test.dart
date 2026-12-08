import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart';
import 'package:thunai_ai/features/voice/voice_screen.dart';

void main() {
  testWidgets('shell opens the real voice and support features (no placeholders)', (tester) async {
    await tester.pumpWidget(const ThunaiApp());
    expect(find.text('Thunai AI'), findsOneWidget);

    // Voice: runtime token gate (nothing compiled in), then the real VoiceScreen in mock mode.
    await tester.tap(find.text('Voice'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('voice-token')), findsOneWidget);
    expect(find.text('Voice feature: not implemented'), findsNothing);
    await tester.tap(find.text('Connect')); // empty token: stays on the gate, no network
    await tester.pump();
    expect(find.byKey(const Key('voice-token')), findsOneWidget);
    await tester.tap(find.text('Use mock'));
    await tester.pumpAndSettle();
    expect(find.byType(VoiceScreen), findsOneWidget);
    expect(find.byKey(const Key('voice-token')), findsNothing);

    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Support'));
    await tester.pumpAndSettle();
    expect(find.text('Support feature: not implemented'), findsNothing);
    expect(find.text('Mood dashboard'), findsWidgets);
  });
}
