// Owner: Abi. ONE shared theme for Android, web and every feature screen.
//
// Why this exists: Flutter derives several defaults from the *platform*. On web
// opened on a Windows/Mac laptop the platform is desktop, so a bare ThemeData
// gives compact visual density, shrink-wrapped (< 48 dp) touch targets, desktop
// typography and different page transitions, while the Android phone gets the
// touch defaults. Every value below is pinned so both look and behave the same.
import 'package:flutter/material.dart';

/// Spacing scale (dp). Use these instead of ad-hoc numbers in new UI.
class Space {
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 16.0;
  static const lg = 24.0;
  static const xl = 32.0;

  /// Width at which pages may use more than one column.
  static const wideBreakpoint = 720.0;

  /// Readable single-column content width.
  static const contentMaxWidth = 560.0;

  /// Multi-column page width on wide screens.
  static const pageMaxWidth = 960.0;
}

/// Status styles shared by banners and chips: mock, info, success, warning, error, consent.
enum StatusKind { mock, info, success, warning, error, consent }

@immutable
class StatusColors extends ThemeExtension<StatusColors> {
  const StatusColors(this.background, this.foreground);
  final Map<StatusKind, Color> background;
  final Map<StatusKind, Color> foreground;

  factory StatusColors.from(ColorScheme s) => StatusColors({
        StatusKind.mock: const Color(0xFFFFE08A), // amber: never looks like a real/live state
        StatusKind.info: s.secondaryContainer,
        StatusKind.success: const Color(0xFFCDEFD6),
        StatusKind.warning: const Color(0xFFFFE3C2),
        StatusKind.error: s.errorContainer,
        StatusKind.consent: s.tertiaryContainer,
      }, {
        StatusKind.mock: const Color(0xFF3D2E00),
        StatusKind.info: s.onSecondaryContainer,
        StatusKind.success: const Color(0xFF0B3D1C),
        StatusKind.warning: const Color(0xFF4A2800),
        StatusKind.error: s.onErrorContainer,
        StatusKind.consent: s.onTertiaryContainer,
      });

  @override
  StatusColors copyWith({Map<StatusKind, Color>? background, Map<StatusKind, Color>? foreground}) =>
      StatusColors(background ?? this.background, foreground ?? this.foreground);

  @override
  StatusColors lerp(ThemeExtension<StatusColors>? other, double t) => this;
}

const _seed = Color(0xFF00796B); // teal
const _radius = 14.0;
const _buttonMinSize = Size(64, 52); // >= 48 dp touch target with room for large text

ThemeData buildThunaiTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: _seed);
  // Android typography on every platform: same font family names and metrics.
  final typography = Typography.material2021(platform: TargetPlatform.android, colorScheme: scheme);
  final base = typography.black;
  final text = base.copyWith(
    titleLarge: base.titleLarge?.copyWith(fontSize: 22, fontWeight: FontWeight.w600),
    titleMedium: base.titleMedium?.copyWith(fontSize: 18, fontWeight: FontWeight.w600),
    bodyLarge: base.bodyLarge?.copyWith(fontSize: 18, height: 1.4),
    bodyMedium: base.bodyMedium?.copyWith(fontSize: 16, height: 1.4),
    labelLarge: base.labelLarge?.copyWith(fontSize: 16, fontWeight: FontWeight.w600),
  );
  final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(_radius));
  final buttonText = text.labelLarge;
  const transitions = PageTransitionsTheme(builders: {
    TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
    TargetPlatform.iOS: FadeForwardsPageTransitionsBuilder(),
    TargetPlatform.windows: FadeForwardsPageTransitionsBuilder(),
    TargetPlatform.macOS: FadeForwardsPageTransitionsBuilder(),
    TargetPlatform.linux: FadeForwardsPageTransitionsBuilder(),
    TargetPlatform.fuchsia: FadeForwardsPageTransitionsBuilder(),
  });

  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    typography: typography,
    textTheme: text,
    visualDensity: VisualDensity.standard,
    materialTapTargetSize: MaterialTapTargetSize.padded,
    pageTransitionsTheme: transitions,
    scaffoldBackgroundColor: scheme.surfaceContainerLowest,
    appBarTheme: AppBarTheme(
      backgroundColor: scheme.surfaceContainerLowest,
      foregroundColor: scheme.onSurface,
      surfaceTintColor: Colors.transparent,
      centerTitle: false,
      titleTextStyle: text.titleLarge?.copyWith(color: scheme.onSurface),
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: scheme.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(_radius),
        side: BorderSide(color: scheme.outlineVariant),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(minimumSize: _buttonMinSize, shape: shape, textStyle: buttonText)),
    outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(minimumSize: _buttonMinSize, shape: shape, textStyle: buttonText)),
    textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(minimumSize: const Size(48, 48), shape: shape, textStyle: buttonText)),
    iconButtonTheme: IconButtonThemeData(style: IconButton.styleFrom(minimumSize: const Size(48, 48))),
    inputDecorationTheme: InputDecorationTheme(
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(_radius)),
      filled: true,
      fillColor: scheme.surface,
      contentPadding: const EdgeInsets.symmetric(horizontal: Space.md, vertical: Space.md),
    ),
    chipTheme: ChipThemeData(labelStyle: text.bodyLarge, padding: const EdgeInsets.all(Space.sm)),
    listTileTheme: const ListTileThemeData(minVerticalPadding: 12),
    dividerTheme: DividerThemeData(color: scheme.outlineVariant, space: Space.lg),
    extensions: [StatusColors.from(scheme)],
  );
}
