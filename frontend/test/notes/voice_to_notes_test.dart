// Owner: Abi (integration). Voice reply -> "Add to doctor notes" -> Janet's editor -> explicit Save.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart' show openNoteDraft;
import 'package:thunai_ai/core/theme.dart';
import 'package:thunai_ai/features/support/support_api.dart';
import 'package:thunai_ai/features/voice/voice_controller.dart';
import 'package:thunai_ai/features/voice/voice_screen.dart';

import 'notes_test.dart' show FakeNotesApi;

const _draft = "I'm not on chemo anymore but I think the tingling is maybe worse.";

class _Talk implements ConversationPort {
  _Talk(this.draft);
  final String? draft;
  @override
  Future<Reply> reply(String text, String language) async =>
      Reply('That sounds hard. I am here with you.', 'en', noteDraft: draft);
}

Future<void> _voiceTurn(WidgetTester t, FakeNotesApi notes, {String? draft = _draft}) async {
  final c = VoiceController(recorder: MockRecorder(), api: MockVoiceApi(), conversation: _Talk(draft));
  await t.pumpWidget(MaterialApp(
    theme: buildThunaiTheme(),
    home: Builder(
      builder: (context) => VoiceScreen(
        controller: c,
        onAddToNotes: (d) => openNoteDraft(context, () => notes, d),
      ),
    ),
  ));
  await t.tap(find.byIcon(Icons.mic));
  await t.pump();
  await t.tap(find.byIcon(Icons.stop));
  await t.pumpAndSettle();
  await t.ensureVisible(find.text('Send message'));
  await t.tap(find.text('Send message'));
  await t.pumpAndSettle();
}

Future<void> _openDraft(WidgetTester t) async {
  await t.ensureVisible(find.byKey(const Key('add-to-notes')));
  await t.tap(find.byKey(const Key('add-to-notes')));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('no draft in the reply -> no Add to doctor notes button', (t) async {
    await _voiceTurn(t, FakeNotesApi(), draft: null);
    expect(find.byKey(const Key('reply')), findsOneWidget);
    expect(find.text('Add to doctor notes'), findsNothing);
  });

  testWidgets('the draft opens the editor prefilled; Cancel stores nothing and keeps the button', (t) async {
    final notes = FakeNotesApi();
    await _voiceTurn(t, notes);
    await _openDraft(t);
    expect(find.text('Add note'), findsOneWidget);
    expect(find.text(_draft), findsOneWidget); // verbatim: negation and uncertainty kept
    expect(find.textContaining('Suggested from your conversation'), findsOneWidget);
    await t.tap(find.text('Cancel'));
    await t.pumpAndSettle();
    expect(notes.createCalls, 0);
    expect(notes.store, isEmpty);
    expect(find.byKey(const Key('add-to-notes')), findsOneWidget);
  });

  testWidgets('edit -> save -> shown in Doctor Notes and its summary; cannot be added twice', (t) async {
    final notes = FakeNotesApi();
    await _voiceTurn(t, notes);
    await _openDraft(t);
    await t.enterText(find.byType(TextField).first, '$_draft Ask about the numbness in my toes.');
    await t.tap(find.text('Save note'));
    await t.pumpAndSettle();
    expect(notes.store.single.text, '$_draft Ask about the numbness in my toes.');
    expect(notes.store.single.timing, isNull); // never inferred
    expect(find.text('Notes for my next appointment'), findsOneWidget);
    expect(find.textContaining('Ask about the numbness'), findsWidgets);
    await t.tap(find.byKey(const Key('notes-summary')));
    await t.pumpAndSettle();
    expect(find.textContaining('Ask about the numbness'), findsWidgets);
    await t.pageBack();
    await t.pumpAndSettle();
    await t.pageBack();
    await t.pumpAndSettle();
    expect(find.byKey(const Key('note-added')), findsOneWidget);
    expect(find.byKey(const Key('add-to-notes')), findsNothing); // no second save from the same reply
    expect(notes.createCalls, 1);
  });

  testWidgets('a failed save then a retry stores exactly one note', (t) async {
    final notes = FakeNotesApi()..failSave = SupportApiError(503, null);
    await _voiceTurn(t, notes);
    await _openDraft(t);
    await t.tap(find.text('Save note'));
    await t.pumpAndSettle();
    expect(notes.store, isEmpty);
    expect(find.text(_draft), findsOneWidget); // text kept for the retry
    notes.failSave = null;
    await t.tap(find.text('Try saving again'));
    await t.pumpAndSettle();
    expect(notes.store, hasLength(1));
    expect(notes.createCalls, 2);
  });
}
