import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:gleaner/features/sources/reading_source.dart';
import 'package:gleaner/features/sources/reading_source_card.dart';
import 'package:gleaner/features/sources/resident_source_group.dart';

import 'localized_test_app.dart';

ReadingSource fixture({
  String result = 'not_executed',
  bool online = true,
  bool verified = false,
  bool paused = false,
  String mode = 'periodic',
  String execution = 'idle',
}) => ReadingSource.fromJson({
  'id': 1,
  'revision': 1,
  'interval_s': 1800,
  'match_count': 2,
  'mode': mode,
  'last_result': result,
  'capability': verified ? 'ready' : 'unverified',
  'pending': '',
  'execution_state': execution,
  'paused': paused,
  'verified': verified,
  'device_online': online,
  'last_success_at': null,
  'last_attempt_at': null,
  'next_at': null,
  'recipe': {
    'source': 'moodle',
    'url': 'https://moodle.example.test/my/',
    'query': '网络编程的作业',
    'match_scope': 'content',
    'binding': {'account_key': 'salted-account'},
  },
  'items': <Map<String, dynamic>>[],
});
void main() {
  testWidgets('expired execution is never shown as an active browser check', (tester) async {
    final context = await pumpLocalizedContext(tester);
    final s = fixture(result: 'starting', execution: 'expired');
    expect(s.active, isFalse);
    expect(s.statusLabel(context), contains('超时'));
    expect(s.statusLabel(context), isNot(contains('检查中')));
  });
  testWidgets(
    'saved document and rejected monitoring are independent visible states',
    (tester) async {
      final s = fixture(result: 'result_rejected', paused: true);
      s.items.add({'id': 63});
      await tester.pumpWidget(
        LocalizedTestApp(
          locale: const Locale('en'),
          home: Scaffold(
            body: ReadingSourceCard(
              source: s,
              onCheck: () {},
              onSettings: () {},
              onDetails: () {},
              onLogs: () {},
              onPause: () {},
              onOpen: () {},
            ),
          ),
        ),
      );
      expect(find.text('Docs saved'), findsOneWidget);
      expect(find.textContaining('Check result rejected'), findsOneWidget);
      expect(find.text('Checking in browser'), findsNothing);
      expect(find.text('Enable auto-monitor'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'save, verification, no-match and login have distinct honest states',
    (tester) async {
      final context = await pumpLocalizedContext(tester);
      expect(fixture().statusLabel(context), '待首次检查');
      expect(
        fixture(result: 'verified', verified: true).statusLabel(context),
        contains('待检查'),
      );
      expect(fixture(result: 'no_match').statusLabel(context), contains('保留旧资料'));
      expect(fixture(result: 'need_login').statusLabel(context), contains('重新登录'));
      expect(fixture(verified: true, paused: true).periodic, isFalse);
    },
  );
  testWidgets(
    'unverified card gates background checking and preserves query at narrow width',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(320, 900));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      await tester.pumpWidget(
        LocalizedTestApp(
          locale: const Locale('en'),
          home: Scaffold(
            body: SingleChildScrollView(
              child: ReadingSourceCard(
                source: fixture(),
                onCheck: () {},
                onSettings: () {},
                onDetails: () {},
                onLogs: () {},
                onPause: () {},
                onOpen: () {},
              ),
            ),
          ),
        ),
      );
      expect(find.text('网络编程的作业'), findsOneWidget);
      expect(find.text('Enable auto-monitor'), findsOneWidget);
      expect(find.text('Check now'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'resident page groups rules, shows real cadence and binds before checking',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(360, 900));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final a = fixture(result: 'starting'), b = fixture(result: 'starting');
      for (final s in [a, b]) {
        s.recipe['resident'] = {'page_id': 'same-page'};
      }
      int settings = 0;
      await tester.pumpWidget(
        LocalizedTestApp(
          locale: const Locale('en'),
          home: Scaffold(
            body: SingleChildScrollView(
              child: ResidentSourceGroup(
                rules: [a, b],
                ruleCard: (s) => Text(s.query),
                onSettings: () => settings++,
                onCheck: () {},
                onPause: () {},
              ),
            ),
          ),
        ),
      );
      expect(find.textContaining('2 rules · every 30 min'), findsOneWidget);
      expect(find.text('Check all rules now'), findsNothing);
      await tester.tap(find.text('Start / rebind'));
      expect(settings, 1);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'manual resident page never claims periodic monitoring is running',
    (tester) async {
      final s = fixture(result: 'unchanged', verified: true, mode: 'manual');
      s.recipe['resident'] = {'page_id': 'same-page'};
      await tester.pumpWidget(
        LocalizedTestApp(
          locale: const Locale('en'),
          home: Scaffold(
            body: SingleChildScrollView(
              child: ResidentSourceGroup(
                rules: [s],
                ruleCard: (s) => Text(s.query),
                onSettings: () {},
                onCheck: () {},
                onPause: () {},
              ),
            ),
          ),
        ),
      );
      expect(find.text('Periodic monitoring on'), findsNothing);
      expect(find.text('Manual check only'), findsOneWidget);
      expect(find.text('Pause periodic'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets('paused periodic source keeps manual check and explicit resume', (
    tester,
  ) async {
    await tester.pumpWidget(
      LocalizedTestApp(
        locale: const Locale('en'),
        home: Scaffold(
          body: ReadingSourceCard(
            source: fixture(verified: true, paused: true, result: 'unchanged'),
            onCheck: () {},
            onSettings: () {},
            onDetails: () {},
            onLogs: () {},
            onPause: () {},
            onOpen: () {},
          ),
        ),
      ),
    );
    expect(find.text('Check now'), findsOneWidget);
    expect(find.text('Resume periodic'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
