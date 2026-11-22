class LandPlanningResult {
  final double totalLandArea;
  final double openSpaceArea;
  final double remainingArea;
  final double individualPlotArea;
  final int estimatedPlots;
  final int? targetPlots;
  final bool targetFeasible;
  final double plotAreaUtilization;
  final String feasibilityStatus;
  final List<String> warnings;

  LandPlanningResult({
    required this.totalLandArea,
    required this.openSpaceArea,
    required this.remainingArea,
    required this.individualPlotArea,
    required this.estimatedPlots,
    required this.targetPlots,
    required this.targetFeasible,
    required this.plotAreaUtilization,
    required this.feasibilityStatus,
    required this.warnings,
  });
}

class LandPlanningEngine {
  static LandPlanningResult calculate({
    required double totalLandArea,
    required double plotLength,
    required double plotWidth,
    required double openSpacePercentage,
    int? targetPlots,
  }) {
    final openSpaceArea =
        totalLandArea * openSpacePercentage / 100;

    final remainingArea =
        totalLandArea - openSpaceArea;

    final individualPlotArea =
        plotLength * plotWidth;

    final estimatedPlots =
        individualPlotArea > 0
            ? (remainingArea / individualPlotArea).floor()
            : 0;

    final targetFeasible =
        targetPlots == null || targetPlots <= estimatedPlots;

    final plotAreaUtilization =
        totalLandArea > 0
            ? (estimatedPlots * individualPlotArea / totalLandArea) * 100
            : 0.0;

    final warnings = <String>[];

    warnings.add(
      'This is an area-based estimate only. Roads, land geometry, setbacks, '
      'and regulatory requirements are not included.',
    );

    if (!targetFeasible) {
      warnings.add(
        'The requested target plot count exceeds the estimated available plots.',
      );
    }

    if (openSpacePercentage < 0 || openSpacePercentage > 100) {
      warnings.add(
        'Open space percentage must be between 0 and 100.',
      );
    }

    String feasibilityStatus;

    if (targetPlots == null) {
      feasibilityStatus = 'Estimate Only';
    } else if (targetFeasible) {
      feasibilityStatus = 'Target Feasible';
    } else {
      feasibilityStatus = 'Target Not Feasible';
    }

    return LandPlanningResult(
      totalLandArea: totalLandArea,
      openSpaceArea: openSpaceArea,
      remainingArea: remainingArea,
      individualPlotArea: individualPlotArea,
      estimatedPlots: estimatedPlots,
      targetPlots: targetPlots,
      targetFeasible: targetFeasible,
      plotAreaUtilization: plotAreaUtilization,
      feasibilityStatus: feasibilityStatus,
      warnings: warnings,
    );
  }
}