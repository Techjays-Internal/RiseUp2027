// Pulse — a synthetic wellness app used as the target of the Change Request Agent.
// All content is invented. Most UI text lives in lib/l10n/*.arb; a few strings are
// hard-coded on purpose so the agent has to tell the two apart.
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'l10n/app_localizations.dart';

void main() => runApp(const PulseApp());

class PulseApp extends StatelessWidget {
  const PulseApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      onGenerateTitle: (c) => AppLocalizations.of(c)!.appTitle,
      localizationsDelegates: const [
        AppLocalizations.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: AppLocalizations.supportedLocales,
      home: const OnboardingScreen(),
    );
  }
}

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context)!;
    return Scaffold(
      body: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(t.onboardingTitle, style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 8),
            Text(t.onboardingSubtitle),
            const SizedBox(height: 32),
            FilledButton(
              onPressed: () => Navigator.of(context)
                  .push(MaterialPageRoute(builder: (_) => const HomeScreen(name: 'Alex'))),
              child: Text(t.ctaGetStarted),
            ),
            TextButton(onPressed: () {}, child: Text(t.ctaSkip)),
          ],
        ),
      ),
    );
  }
}

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.name});
  final String name;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context)!;
    return Scaffold(
      appBar: AppBar(title: Text(t.homeGreeting(name))),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(t.homeStreak(3)),
          // Hard-coded on purpose (not yet moved to l10n).
          const Text('Your weekly insights are ready'),
          FilledButton(onPressed: () {}, child: Text(t.homeLogMood)),
          // Hard-coded on purpose (not yet moved to l10n).
          const Text('Invite a friend'),
        ],
      ),
    );
  }
}
