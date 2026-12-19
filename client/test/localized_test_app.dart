import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:gleaner/l10n/app_localizations.dart';

/// Supply the same translation delegates as the app to isolated widget tests.
class LocalizedTestApp extends StatelessWidget {
  const LocalizedTestApp({super.key, required this.home, this.locale = const Locale('zh')});

  final Widget home;
  final Locale locale;

  @override
  Widget build(BuildContext context) => MaterialApp(
    locale: locale,
    localizationsDelegates: AppLocalizations.localizationsDelegates,
    supportedLocales: AppLocalizations.supportedLocales,
    home: home,
  );
}

Future<BuildContext> pumpLocalizedContext(WidgetTester tester) async {
  await tester.pumpWidget(const LocalizedTestApp(home: Scaffold()));
  await tester.pumpAndSettle();
  return tester.element(find.byType(Scaffold));
}
