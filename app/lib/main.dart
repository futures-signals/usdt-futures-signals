import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:google_fonts/google_fonts.dart';
import 'theme/app_theme.dart';
import 'screens/signals_list.dart';
import 'screens/onboarding_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final prefs = await SharedPreferences.getInstance();
  final seenOnboarding = prefs.getBool('seen_onboarding') ?? false;
  runApp(MyApp(seenOnboarding: seenOnboarding));
}

class MyApp extends StatelessWidget {
  final bool seenOnboarding;
  const MyApp({super.key, required this.seenOnboarding});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Crypto Scanner',
      debugShowCheckedModeBanner: false,
      // RTL عربي
      locale: const Locale('ar'),
      supportedLocales: const [Locale('ar'), Locale('en')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      theme: AppTheme.darkTheme,
      // لو أول مرة، اعرض Onboarding، وإلا اعرض القائمة
      home: seenOnboarding ? const SignalsListScreen() : const OnboardingScreen(),
      builder: (context, child) {
        // إجبار الخط Cairo على كل التطبيق
        final theme = Theme.of(context);
        return DefaultTextStyle(
          style: GoogleFonts.cairo(textStyle: theme.textTheme.bodyMedium),
          child: child!,
        );
      },
    );
  }
}
