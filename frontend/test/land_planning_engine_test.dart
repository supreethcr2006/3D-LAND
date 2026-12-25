import 'package:flutter_test/flutter_test.dart';

import '../lib/core/logic/land_planning_engine.dart';

void main() {
  group('LandPlanningEngine Tests', () {
    test('Calculates land planning values correctly', () {
      final result = LandPlanningEngine.calculate(
        totalLandArea: 2000,
        plotLength: 12,
        plotWidth: 10,
        openSpacePercentage: 10,
        targetPlots: 12,
      );

      expect(result.totalLandArea, 2000);
      expect(result.openSpaceArea, 200);
      expect(result.remainingArea, 1800);
      expect(result.individualPlotArea, 120);
      expect(result.estimatedPlots, 15);
      expect(result.targetPlots, 12);
      expect(result.targetFeasible, true);
    });

    test('Detects infeasible target plot count', () {
      final result = LandPlanningEngine.calculate(
        totalLandArea: 2000,
        plotLength: 12,
        plotWidth: 10,
        openSpacePercentage: 10,
        targetPlots: 20,
      );

      expect(result.estimatedPlots, 15);
      expect(result.targetFeasible, false);
    });

    test('Calculates with no target plot count', () {
      final result = LandPlanningEngine.calculate(
        totalLandArea: 2000,
        plotLength: 12,
        plotWidth: 10,
        openSpacePercentage: 10,
      );

      expect(result.estimatedPlots, 15);
      expect(result.targetPlots, null);
    });
  });
}
