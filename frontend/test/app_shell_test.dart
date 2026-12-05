import 'package:flutter_test/flutter_test.dart';
import 'package:thunai_ai/core/app.dart';

void main() {
  testWidgets('shell shows title and navigates to both features', (tester) async {
    await tester.pumpWidget(const ThunaiApp());
    expect(find.text('Thunai AI'), findsOneWidget);
    await tester.tap(find.text('Voice'));
    await tester.pumpAndSettle();
    expect(find.text('Voice feature: not implemented'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Support'));
    await tester.pumpAndSettle();
    expect(find.text('Support feature: not implemented'), findsOneWidget);
  });
}
