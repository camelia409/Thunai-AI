import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/theme.dart';
import 'package:thunai_ai/features/notes/notes_api.dart';
import 'package:thunai_ai/features/notes/notes_feature.dart';
import 'package:thunai_ai/features/support/support_api.dart';

class FakeNotesApi extends NotesApi {
  FakeNotesApi() : super('');

  final List<AppointmentNote> store = [];
  int createCalls = 0;
  int updateCalls = 0;
  int _n = 0;
  Object? failList;
  Object? failSave;
  Completer<void>? holdList;

  @override
  Future<List<AppointmentNote>> list() async {
    await holdList?.future;
    if (failList != null) throw failList!;
    return List.of(store);
  }

  @override
  Future<AppointmentNote> create(String text, String? timing) async {
    createCalls++;
    if (failSave != null) throw failSave!;
    final note = AppointmentNote(
      id: 'apn_note${++_n}',
      text: text,
      timing: timing,
      createdAt: DateTime.utc(2026, 12, 13),
      updatedAt: DateTime.utc(2026, 12, 13),
    );
    store.add(note);
    return note;
  }

  @override
  Future<AppointmentNote> update(String id, String text, String? timing) async {
    updateCalls++;
    final i = store.indexWhere((n) => n.id == id);
    store[i] = AppointmentNote(
      id: id,
      text: text,
      timing: timing,
      createdAt: store[i].createdAt,
      updatedAt: DateTime.utc(2026, 12, 14),
    );
    return store[i];
  }

  @override
  Future<void> delete(String id) async => store.removeWhere((n) => n.id == id);

  @override
  Future<NotesSummary> summary() async => NotesSummary(
    text: store.isEmpty
        ? 'You have not saved any notes for your next appointment yet.'
        : 'Notes for my next appointment\n1. ${store.first.text}',
    count: store.length,
  );
}

Widget host(NotesApi api, {String? draft, double scale = 1}) => MaterialApp(
  theme: buildThunaiTheme(),
  builder: (context, child) => MediaQuery(
    data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
    child: child!,
  ),
  home: NotesFeature(api: api, suggestedDraft: draft),
);

Future<void> addNote(WidgetTester t, String text, {String? timing}) async {
  await t.tap(find.byKey(const Key('notes-add')));
  await t.pumpAndSettle();
  await t.enterText(find.byKey(const Key('note-text')), text);
  if (timing != null) await t.enterText(find.byKey(const Key('note-timing')), timing);
  await t.pump();
  await t.tap(find.byKey(const Key('note-save')));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('empty state, then add -> save -> reopened list shows the note', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('notes-empty')), findsOneWidget);
    await addNote(t, 'Knee pain on stairs', timing: 'since last week');
    expect(find.text('Note saved.'), findsOneWidget);
    expect(find.text('Knee pain on stairs'), findsOneWidget);
    expect(find.text('When: since last week'), findsOneWidget);
    expect(find.byKey(const Key('notes-empty')), findsNothing);
    // Reopen the feature: the saved note is loaded again from the server.
    await t.pumpWidget(const SizedBox());
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    expect(find.text('Knee pain on stairs'), findsOneWidget);
  });

  testWidgets('loading state is shown while the list is fetched', (t) async {
    final api = FakeNotesApi()..holdList = Completer<void>();
    await t.pumpWidget(host(api));
    await t.pump();
    expect(find.byKey(const Key('notes-loading')), findsOneWidget);
    api.holdList!.complete();
    await t.pumpAndSettle();
    expect(find.byKey(const Key('notes-loading')), findsNothing);
  });

  testWidgets('load failure shows a message and Retry recovers', (t) async {
    final api = FakeNotesApi()..failList = Exception('offline');
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    expect(find.textContaining('Couldn’t load your notes'), findsOneWidget);
    api.failList = null;
    await t.tap(find.byKey(const Key('notes-retry')));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('notes-empty')), findsOneWidget);
  });

  testWidgets('edit and delete a saved note', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    await addNote(t, 'Headache in the morning');
    await t.tap(find.text('Edit note'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('note-text')), 'Headache in the morning, not every day');
    await t.pump();
    await t.tap(find.byKey(const Key('note-save')));
    await t.pumpAndSettle();
    expect(find.text('Note updated.'), findsOneWidget);
    expect(find.text('Headache in the morning, not every day'), findsOneWidget);
    await t.tap(find.text('Delete'));
    await t.pumpAndSettle();
    await t.tap(find.text('Delete note'));
    await t.pumpAndSettle();
    expect(find.text('Note deleted.'), findsOneWidget);
    expect(api.store, isEmpty);
  });

  testWidgets('cancelling an edit asks first and stores nothing', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('notes-add')));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('note-text')), 'Half-written note');
    await t.pump();
    await t.tap(find.byKey(const Key('note-cancel')));
    await t.pumpAndSettle();
    expect(find.text('Discard this note?'), findsOneWidget);
    await t.tap(find.text('Keep editing'));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('note-text')), findsOneWidget);
    await t.tap(find.byKey(const Key('note-cancel')));
    await t.pumpAndSettle();
    await t.tap(find.text('Discard'));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('notes-empty')), findsOneWidget);
    expect(api.createCalls, 0);
  });

  testWidgets('Save is disabled until there is text', (t) async {
    await t.pumpWidget(host(FakeNotesApi()));
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('notes-add')));
    await t.pumpAndSettle();
    expect(t.widget<FilledButton>(find.byKey(const Key('note-save'))).onPressed, isNull);
    await t.enterText(find.byKey(const Key('note-text')), '   ');
    await t.pump();
    expect(t.widget<FilledButton>(find.byKey(const Key('note-save'))).onPressed, isNull);
  });

  testWidgets('a failed save keeps the text and offers to try again', (t) async {
    final api = FakeNotesApi()..failSave = Exception('offline');
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    await addNote(t, 'Dizzy when I stand up');
    expect(find.textContaining('Couldn’t save your note'), findsOneWidget);
    expect(find.text('Try saving again'), findsOneWidget);
    expect(find.text('Dizzy when I stand up'), findsOneWidget); // still in the field
    api.failSave = null;
    await t.tap(find.byKey(const Key('note-save')));
    await t.pumpAndSettle();
    expect(find.text('Note saved.'), findsOneWidget);
    expect(api.store, hasLength(1));
  });

  testWidgets('suggested draft is editable, preserves wording, and is not stored until Save', (t) async {
    final api = FakeNotesApi();
    const draft = 'I might have had a fever, but I did not cough.';
    await t.pumpWidget(host(api, draft: draft));
    await t.pumpAndSettle();
    expect(find.textContaining('Suggested from your conversation'), findsOneWidget);
    expect(find.text(draft), findsOneWidget);
    expect(api.createCalls, 0);
    expect(api.store, isEmpty);
    await t.tap(find.byKey(const Key('note-cancel'))); // untouched draft: nothing to lose, no prompt
    await t.pumpAndSettle();
    expect(find.byKey(const Key('notes-empty')), findsOneWidget);
    expect(api.createCalls, 0); // leaving without Save stores nothing
    expect(api.store, isEmpty);
  });

  testWidgets('saving an edited suggested draft stores exactly the edited text', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api, draft: 'Maybe a fever, no cough.'));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('note-text')), 'Maybe a fever, no cough, since Monday.');
    await t.pump();
    await t.tap(find.byKey(const Key('note-save')));
    await t.pumpAndSettle();
    expect(api.createCalls, 1);
    expect(api.store.single.text, 'Maybe a fever, no cough, since Monday.');
    expect(api.store.single.timing, isNull);
  });

  testWidgets('an ended session explains itself and blocks adding', (t) async {
    final api = FakeNotesApi()..failList = const SupportApiError(401, null);
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    expect(find.textContaining('Your session ended'), findsOneWidget);
    expect(t.widget<FilledButton>(find.byKey(const Key('notes-add'))).onPressed, isNull);
  });

  testWidgets('summary screen shows the saved notes and the plain-language promise', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api));
    await t.pumpAndSettle();
    await addNote(t, 'Knee pain on stairs');
    await t.tap(find.byKey(const Key('notes-summary')));
    await t.pumpAndSettle();
    expect(find.textContaining('repeats only what you wrote'), findsOneWidget);
    expect(find.textContaining('1. Knee pain on stairs'), findsOneWidget);
    expect(find.byKey(const Key('summary-copy')), findsOneWidget);
  });

  testWidgets('large text does not overflow the list or the editor', (t) async {
    final api = FakeNotesApi();
    await t.pumpWidget(host(api, scale: 2));
    await t.pumpAndSettle();
    await addNote(t, 'A long note about feeling tired most afternoons and short of breath on stairs');
    expect(tester(t), isNull);
    await t.tap(find.byKey(const Key('notes-add')));
    await t.pumpAndSettle();
    expect(tester(t), isNull);
  });
}

Object? tester(WidgetTester t) => t.takeException();
