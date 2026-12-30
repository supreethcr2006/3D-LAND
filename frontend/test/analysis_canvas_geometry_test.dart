import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/screens/results/land_results_screen.dart';

void main() {
  const canvasSize = Size(360, 320);

  test('fits rectangular, triangular, irregular, and concave rings', () {
    final boundaries = <String, List<List<double>>>{
      'rectangle': [
        [0, 0],
        [120, 0],
        [120, 60],
        [0, 60],
        [0, 0],
      ],
      'triangle': [
        [0, 0],
        [90, 0],
        [35, 75],
        [0, 0],
      ],
      'irregular': [
        [-12, 4],
        [83, -7],
        [104, 35],
        [48, 92],
        [-9, 61],
        [-12, 4],
      ],
      'concave': [
        [0, 0],
        [100, 0],
        [100, 35],
        [45, 35],
        [45, 85],
        [0, 85],
        [0, 0],
      ],
    };

    for (final entry in boundaries.entries) {
      final geometry = AnalysisCanvasGeometry.fit(
        entry.value,
        canvasSize,
        padding: 28,
      );
      expect(
        geometry.screenPoints.length,
        greaterThanOrEqualTo(3),
        reason: entry.key,
      );
      final bounds = _bounds(geometry.screenPoints);
      expect(bounds.center.dx, closeTo(canvasSize.width / 2, 1e-6));
      expect(bounds.center.dy, closeTo(canvasSize.height / 2, 1e-6));
      expect(bounds.left, greaterThanOrEqualTo(28));
      expect(bounds.top, greaterThanOrEqualTo(28));
      expect(bounds.right, lessThanOrEqualTo(canvasSize.width - 28));
      expect(bounds.bottom, lessThanOrEqualTo(canvasSize.height - 28));
    }

    final rectangle = AnalysisCanvasGeometry.fit(
      boundaries['rectangle']!,
      canvasSize,
      padding: 28,
    );
    final rectangleBounds = _bounds(rectangle.screenPoints);
    expect(rectangleBounds.width / rectangleBounds.height, closeTo(2, 1e-6));
  });

  test('projects geographic longitude and latitude into local meters', () {
    final geometry = AnalysisCanvasGeometry.fit(
      const [
        [77, 60],
        [77.001, 60],
        [77.001, 60.001],
        [77, 60.001],
        [77, 60],
      ],
      canvasSize,
      padding: 28,
      geographicCoordinates: true,
    );

    expect(geometry.metricPoints.length, 4);
    expect(geometry.pixelsPerMeter, greaterThan(0));
    final metricBounds = _bounds(geometry.metricPoints);
    expect(metricBounds.width / metricBounds.height, closeTo(0.5, 0.01));
    final screenBounds = _bounds(geometry.screenPoints);
    expect(screenBounds.center.dx, closeTo(canvasSize.width / 2, 1e-6));
    expect(screenBounds.center.dy, closeTo(canvasSize.height / 2, 1e-6));
  });
}

Rect _bounds(List<Offset> points) {
  final left = points.map((point) => point.dx).reduce((a, b) => a < b ? a : b);
  final top = points.map((point) => point.dy).reduce((a, b) => a < b ? a : b);
  final right = points.map((point) => point.dx).reduce((a, b) => a > b ? a : b);
  final bottom = points
      .map((point) => point.dy)
      .reduce((a, b) => a > b ? a : b);
  return Rect.fromLTRB(left, top, right, bottom);
}
