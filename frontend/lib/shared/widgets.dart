// Owner: Abi. Small shared building blocks used by Home, Voice and Support.
import 'package:flutter/material.dart';

import '../core/theme.dart';

/// Centred, width-limited, padded page body: identical on phone and web.
class PageBody extends StatelessWidget {
  const PageBody({super.key, required this.children, this.maxWidth = Space.contentMaxWidth});
  final List<Widget> children;
  final double maxWidth;

  @override
  Widget build(BuildContext context) => SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: maxWidth),
            child: ListView(padding: const EdgeInsets.all(Space.md), children: children),
          ),
        ),
      );
}

/// Coloured status strip for mock / info / success / warning / error / consent states.
class StatusBanner extends StatelessWidget {
  const StatusBanner({super.key, required this.kind, required this.message, this.icon, this.textKey});
  final StatusKind kind;
  final String message;
  final IconData? icon;
  final Key? textKey;

  static const _icons = {
    StatusKind.mock: Icons.science_outlined,
    StatusKind.info: Icons.info_outline,
    StatusKind.success: Icons.check_circle_outline,
    StatusKind.warning: Icons.warning_amber_outlined,
    StatusKind.error: Icons.error_outline,
    StatusKind.consent: Icons.verified_user_outlined,
  };

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final s = theme.extension<StatusColors>() ?? StatusColors.from(theme.colorScheme);
    final fg = s.foreground[kind]!;
    return Semantics(
      liveRegion: kind == StatusKind.error,
      child: Container(
        width: double.infinity,
        color: s.background[kind],
        padding: const EdgeInsets.symmetric(horizontal: Space.md, vertical: Space.sm + 2),
        child: Row(children: [
          Icon(icon ?? _icons[kind], color: fg),
          const SizedBox(width: Space.sm),
          Expanded(
            child: Text(message,
                key: textKey,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: fg, fontWeight: FontWeight.w600)),
          ),
        ]),
      ),
    );
  }
}

/// Page heading with an optional supporting sentence.
class PageHeader extends StatelessWidget {
  const PageHeader({super.key, required this.title, this.subtitle});
  final String title;
  final String? subtitle;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Semantics(header: true, child: Text(title, style: t.headlineSmall?.copyWith(fontWeight: FontWeight.w700))),
      if (subtitle != null) ...[
        const SizedBox(height: Space.sm),
        Text(subtitle!, style: t.bodyLarge),
      ],
    ]);
  }
}
