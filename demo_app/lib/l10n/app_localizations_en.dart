// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'Pulse';

  @override
  String get onboardingTitle => 'Start your journey';

  @override
  String get onboardingSubtitle => 'Small daily habits, big changes';

  @override
  String get ctaGetStarted => 'Begin';

  @override
  String get ctaSkip => 'Skip for now';

  @override
  String homeGreeting(String name) {
    return 'Hi $name';
  }

  @override
  String homeStreak(int count) {
    return '$count day streak';
  }

  @override
  String get homeLogMood => 'Log today\'s mood';

  @override
  String get settingsTitle => 'Settings';

  @override
  String get settingsReminders => 'Daily reminders';

  @override
  String get settingsLogout => 'Log out';

  @override
  String get paywallHeadline => 'Unlock Pulse Plus';

  @override
  String get paywallCta => 'Start free trial';

  @override
  String get paywallRestore => 'Restore purchase';
}
