// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Spanish Castilian (`es`).
class AppLocalizationsEs extends AppLocalizations {
  AppLocalizationsEs([String locale = 'es']) : super(locale);

  @override
  String get appTitle => 'Pulse';

  @override
  String get onboardingTitle => 'Comienza tu camino';

  @override
  String get onboardingSubtitle => 'Pequeños hábitos diarios, grandes cambios';

  @override
  String get ctaGetStarted => 'Empezar';

  @override
  String get ctaSkip => 'Omitir por ahora';

  @override
  String homeGreeting(String name) {
    return 'Hola $name';
  }

  @override
  String homeStreak(int count) {
    return 'Racha de $count días';
  }

  @override
  String get homeLogMood => 'Registra tu ánimo de hoy';

  @override
  String get settingsTitle => 'Ajustes';

  @override
  String get settingsReminders => 'Recordatorios diarios';

  @override
  String get settingsLogout => 'Cerrar sesión';

  @override
  String get paywallHeadline => 'Desbloquea Pulse Plus';

  @override
  String get paywallCta => 'Prueba gratis';

  @override
  String get paywallRestore => 'Restaurar compra';
}
