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

    return Card(
      margin: EdgeInsets.zero,
      color: colors.surfaceContainerLow,
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Mood trend', style: theme.textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(
              'Observation intensity · 1 to 5',
              style: theme.textTheme.bodyMedium?.copyWith(
                color: colors.onSurfaceVariant,
              ),
            ),
            const SizedBox(height: 20),
            if (chronological.every((item) => item.isUnknown))
              const Text('No identified moods to plot.')
            else ...[
              Semantics(
                image: true,
                label:
                    'Mood intensity from ${date(first)} to ${date(last)}. '
                    'Individual values are listed in recent observations.',
                child: ExcludeSemantics(
                  child: SizedBox(
                    height: 164,
                    child: Row(
                      children: [
                        Column(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            for (final mark in ['5', '4', '3', '2', '1'])
                              Text(mark, style: theme.textTheme.labelSmall),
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
                              dotBorder: colors.surfaceContainerLow,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: sameDay
                    ? MainAxisAlignment.center
                    : MainAxisAlignment.spaceBetween,
                children: [
                  Text(date(first), style: theme.textTheme.labelSmall),
                  if (!sameDay)
                    Text(date(last), style: theme.textTheme.labelSmall),
                ],
              ),
            ],
            if (chronological.any((item) => item.isUnknown)) ...[
              const SizedBox(height: 14),
              const Text(
                'Unknown mood observations are omitted from the chart. '
                'These observations are nonclinical.',
              ),
            ],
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
    final qualifier = observation.isUnknown ? 'Nonclinical · ' : '';
    final subtitle =
        '$qualifier$source\n${locale.formatMediumDate(time)} · '
        '${locale.formatTimeOfDay(TimeOfDay.fromDateTime(time))}';
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        title: Text(observation.displayLabel),
        subtitle: Text(subtitle),
        isThreeLine: true,
        trailing: observation.isUnknown
            ? null
            : Semantics(
                label: 'Intensity ${observation.intensity} out of 5',
                excludeSemantics: true,
                child: Text('${observation.intensity} / 5'),
              ),
      ),
    );
  }
}
