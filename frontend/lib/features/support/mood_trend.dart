import 'package:flutter/material.dart';

import 'support_api.dart';

class MoodTrend extends StatelessWidget {
  const MoodTrend({required this.observations, super.key});

  final List<MoodObservation> observations;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final chronological = observations.reversed.toList();
    final first = chronological.first.observedAt.toLocal();
    final last = chronological.last.observedAt.toLocal();
    final date = MaterialLocalizations.of(context).formatMediumDate;
    final sameDay = DateUtils.isSameDay(first, last);
    final latestKnown = observations
        .where((item) => !item.isUnknown)
        .firstOrNull;
    final chartHeight = MediaQuery.textScalerOf(context).scale(16) * 6 + 68;

    return Card.outlined(
      margin: EdgeInsets.zero,
      color: colors.surface,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              header: true,
              child: Text(
                'Mood trend',
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            const SizedBox(height: 8),
            if (latestKnown == null)
              const Text('No identified moods to plot.')
            else ...[
              Text(
                'Latest identified mood: ${latestKnown.displayLabel}, '
                'intensity ${latestKnown.intensity} of 5.',
                style: theme.textTheme.titleSmall,
              ),
              const SizedBox(height: 4),
              const Text(
                'The 1–5 scale measures how strong each observation was.',
              ),
              const SizedBox(height: 20),
              Semantics(
                image: true,
                label:
                    'Mood intensity from ${date(first)} to ${date(last)}. '
                    'Individual values are listed in recent observations.',
                child: ExcludeSemantics(
                  child: SizedBox(
                    height: chartHeight,
                    child: Row(
                      children: [
                        Column(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            for (final mark in ['5', '4', '3', '2', '1'])
                              Text(mark, style: theme.textTheme.bodyMedium),
                          ],
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: CustomPaint(
                            size: Size.infinite,
                            painter: _TrendPainter(
                              chronological,
                              lineColor: colors.primary,
                              gridColor: colors.outlineVariant,
                              dotBorder: colors.surface,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                child: Wrap(
                  spacing: 12,
                  runSpacing: 4,
                  alignment: sameDay
                      ? WrapAlignment.center
                      : WrapAlignment.spaceBetween,
                  children: [
                    Text(date(first), style: theme.textTheme.bodyMedium),
                    if (!sameDay)
                      Text(date(last), style: theme.textTheme.bodyMedium),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 12),
            Text(
              chronological.any((item) => item.isUnknown)
                  ? 'Unknown moods are omitted. Observations are non-clinical.'
                  : 'Observations are non-clinical.',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: colors.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TrendPainter extends CustomPainter {
  const _TrendPainter(
    this.observations, {
    required this.lineColor,
    required this.gridColor,
    required this.dotBorder,
  });

  final List<MoodObservation> observations;
  final Color lineColor;
  final Color gridColor;
  final Color dotBorder;

  @override
  void paint(Canvas canvas, Size size) {
    final frame = Rect.fromLTRB(6, 7, size.width - 6, size.height - 7);
    final grid = Paint()..color = gridColor;
    for (var level = 1; level <= 5; level++) {
      final y = frame.bottom - (level - 1) * frame.height / 4;
      canvas.drawLine(Offset(frame.left, y), Offset(frame.right, y), grid);
    }

    final start = observations.first.observedAt;
    final duration = observations.last.observedAt
        .difference(start)
        .inMicroseconds;
    final line = Paint()
      ..color = lineColor
      ..strokeWidth = 2.5
      ..strokeCap = StrokeCap.round;
    final fill = Paint()..color = lineColor;
    final border = Paint()..color = dotBorder;
    final dots = <Offset>[];
    Offset? previous;

    for (final item in observations) {
      if (item.isUnknown) {
        previous = null;
        continue;
      }
      final fraction = duration == 0
          ? 0.5
          : item.observedAt.difference(start).inMicroseconds / duration;
      final dot = Offset(
        frame.left + fraction * frame.width,
        frame.bottom - (item.intensity - 1) * frame.height / 4,
      );
      if (previous != null) canvas.drawLine(previous, dot, line);
      dots.add(dot);
      previous = dot;
    }

    for (final dot in dots) {
      canvas.drawCircle(dot, 5.5, border);
      canvas.drawCircle(dot, 3.5, fill);
    }
  }

  @override
  bool shouldRepaint(_TrendPainter oldDelegate) =>
      oldDelegate.observations != observations ||
      oldDelegate.lineColor != lineColor ||
      oldDelegate.gridColor != gridColor ||
      oldDelegate.dotBorder != dotBorder;
}

class MoodObservationTile extends StatelessWidget {
  const MoodObservationTile({required this.observation, super.key});

  final MoodObservation observation;

  @override
  Widget build(BuildContext context) {
    final locale = MaterialLocalizations.of(context);
    final time = observation.observedAt.toLocal();
    final source = observation.selfReported
        ? 'Self-reported'
        : 'Conversation inference';
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Card.outlined(
      margin: const EdgeInsets.only(bottom: 8),
      color: colors.surface,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: 16,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  observation.displayLabel,
                  style: theme.textTheme.titleMedium,
                ),
                if (!observation.isUnknown)
                  DecoratedBox(
                    decoration: BoxDecoration(
                      color: colors.secondaryContainer,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 10,
                        vertical: 4,
                      ),
                      child: Text(
                        'Intensity ${observation.intensity} of 5',
                        style: theme.textTheme.labelLarge?.copyWith(
                          color: colors.onSecondaryContainer,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 6),
            Text(source),
            Text(
              '${locale.formatMediumDate(time)} · '
              '${locale.formatTimeOfDay(TimeOfDay.fromDateTime(time))}',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: colors.onSurfaceVariant,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
