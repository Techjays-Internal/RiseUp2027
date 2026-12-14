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
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: const Color(0xFF2E7D6B), useMaterial3: true),
      home: const OnboardingScreen(),
    );
  }
}

/// Centres a screen's content in a phone-width column, so it also looks right in a wide browser.
class PhoneColumn extends StatelessWidget {
  const PhoneColumn({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) => Center(
        child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 420), child: child),
      );
}

class OnboardingScreen extends StatelessWidget {
  const OnboardingScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context)!;
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: PhoneColumn(
          child: Padding(
            padding: const EdgeInsets.all(32),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                CircleAvatar(
                  radius: 44,
                  backgroundColor: theme.colorScheme.primaryContainer,
                  child: Icon(Icons.favorite, size: 44, color: theme.colorScheme.primary),
                ),
                const SizedBox(height: 32),
                Text(
                  t.onboardingTitle,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 12),
                Text(
                  t.onboardingSubtitle,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                ),
                const SizedBox(height: 40),
                FilledButton(
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                  onPressed: () => Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => const HomeScreen(name: 'Alex'))),
                  child: Text(t.ctaGetStarted),
                ),
                const SizedBox(height: 8),
                TextButton(onPressed: () {}, child: Text(t.ctaSkip)),
              ],
            ),
          ),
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
      appBar: AppBar(title: Text(t.homeGreeting(name)), centerTitle: true),
      body: PhoneColumn(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            Card(
              child: ListTile(
                leading: const Icon(Icons.local_fire_department),
                title: Text(t.homeStreak(3)),
              ),
            ),
            const Card(
              child: ListTile(
                leading: Icon(Icons.insights),
                // Hard-coded on purpose (not yet moved to l10n).
                title: Text('Your weekly insights are ready'),
              ),
            ),
            const SizedBox(height: 16),
            FilledButton(
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              onPressed: () {},
              child: Text(t.homeLogMood),
            ),
            const SizedBox(height: 8),
            // Hard-coded on purpose (not yet moved to l10n).
            TextButton(onPressed: () {}, child: const Text('Invite a friend')),
          ],
        ),
      ),
    );
  }
}
