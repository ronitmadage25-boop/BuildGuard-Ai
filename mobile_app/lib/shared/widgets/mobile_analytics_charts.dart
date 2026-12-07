import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_colors.dart';

class InventoryStatusSlice {
  const InventoryStatusSlice({
    required this.label,
    required this.count,
    required this.color,
  });

  final String label;
  final int count;
  final Color color;
}

class MobileInventoryDonutChart extends StatelessWidget {
  const MobileInventoryDonutChart({
    super.key,
    required this.slices,
    required this.totalUnits,
  });

  final List<InventoryStatusSlice> slices;
  final int totalUnits;

  @override
  Widget build(BuildContext context) {
    final active = slices.where((s) => s.count > 0).toList();
    return Row(
      children: [
        SizedBox(
          width: 112,
          height: 112,
          child: Stack(
            alignment: Alignment.center,
            children: [
              PieChart(
                PieChartData(
                  centerSpaceRadius: 34,
                  sectionsSpace: active.length > 1 ? 2 : 0,
                  sections: active.isEmpty
                      ? [
                          PieChartSectionData(
                            value: 1,
                            color: AppColors.softNavy,
                            radius: 14,
                            showTitle: false,
                          ),
                        ]
                      : active
                          .map(
                            (s) => PieChartSectionData(
                              value: s.count.toDouble(),
                              color: s.color,
                              radius: 16,
                              showTitle: false,
                            ),
                          )
                          .toList(),
                ),
                duration: const Duration(milliseconds: 420),
              ),
              Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '$totalUnits',
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                      color: AppColors.primaryText,
                    ),
                  ),
                  const Text(
                    'Units',
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w500,
                      color: AppColors.secondaryText,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(width: 16),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: slices.map((s) {
              final pct = totalUnits > 0
                  ? ((s.count / totalUnits) * 100).round()
                  : 0;
              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(
                  children: [
                    Container(
                      width: 9,
                      height: 9,
                      decoration: BoxDecoration(
                        color: s.color,
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 7),
                    Expanded(
                      child: Text(
                        s.label,
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w500,
                          color: AppColors.primaryText,
                        ),
                      ),
                    ),
                    Text(
                      '${s.count} ($pct%)',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  ],
                ),
              );
            }).toList(),
          ),
        ),
      ],
    );
  }
}

class MobileLeadFunnelBarChart extends StatelessWidget {
  const MobileLeadFunnelBarChart({
    super.key,
    required this.counts,
  });

  final Map<String, int> counts;

  static const _orderedKeys = [
    ('NEW', 'New', Color(0xFF2563EB)),
    ('CONTACTED', 'Contacted', Color(0xFF3B82F6)),
    ('SITE_VISIT', 'Visit', Color(0xFF8B5CF6)),
    ('NEGOTIATION', 'Negot.', Color(0xFFF59E0B)),
    ('CONVERTED', 'Won', Color(0xFF10B981)),
  ];

  @override
  Widget build(BuildContext context) {
    final maxVal = _orderedKeys
        .map((k) => counts[k.$1] ?? 0)
        .fold<int>(1, (a, b) => a > b ? a : b);

    return SizedBox(
      height: 150,
      child: BarChart(
        BarChartData(
          maxY: (maxVal + 1).toDouble(),
          borderData: FlBorderData(show: false),
          gridData: FlGridData(
            show: true,
            drawVerticalLine: false,
            getDrawingHorizontalLine: (_) => const FlLine(
              color: AppColors.border,
              strokeWidth: 1,
              dashArray: [3, 3],
            ),
          ),
          titlesData: FlTitlesData(
            topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 24,
                interval: 1,
                getTitlesWidget: (val, _) {
                  if (val % 1 != 0) return const SizedBox.shrink();
                  return Text(
                    val.toInt().toString(),
                    style: const TextStyle(
                      fontSize: 10,
                      color: AppColors.secondaryText,
                    ),
                  );
                },
              ),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                getTitlesWidget: (val, _) {
                  final idx = val.toInt();
                  if (idx < 0 || idx >= _orderedKeys.length) {
                    return const SizedBox.shrink();
                  }
                  return Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(
                      _orderedKeys[idx].$2,
                      style: const TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w500,
                        color: AppColors.secondaryText,
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
          barGroups: List.generate(_orderedKeys.length, (i) {
            final item = _orderedKeys[i];
            final val = (counts[item.$1] ?? 0).toDouble();
            return BarChartGroupData(
              x: i,
              barRods: [
                BarChartRodData(
                  toY: val,
                  width: 18,
                  color: item.$3,
                  borderRadius: const BorderRadius.vertical(
                    top: Radius.circular(5),
                  ),
                ),
              ],
            );
          }),
        ),
        duration: const Duration(milliseconds: 420),
      ),
    );
  }
}
