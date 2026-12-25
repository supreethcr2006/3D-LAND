import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart';
import 'package:landgen_3d/screens/results/model_viewer.dart';
import 'package:landgen_3d/screens/results/land_results_screen.dart';

void main() {
  test('maps local metre coordinates to the GLB Y-up coordinate system', () {
    expect(localMetresToGltfCoordinates(12, 34, 2), [12, 2, -34]);
  });

  test('blueprint labels stay contained and do not overlap', () {
    final occupied = <Rect>[];
    expect(
      blueprintLabelFits(
        polygonBounds: const Rect.fromLTWH(10, 10, 60, 40),
        label: const Rect.fromLTWH(25, 20, 20, 10),
        occupied: occupied,
      ),
      isTrue,
    );
    occupied.add(const Rect.fromLTWH(25, 20, 20, 10));
    expect(
      blueprintLabelFits(
        polygonBounds: const Rect.fromLTWH(10, 10, 60, 40),
        label: const Rect.fromLTWH(26, 21, 18, 8),
        occupied: occupied,
      ),
      isFalse,
    );
  });

  test('blueprint labels stay inside irregular plot boundaries', () {
    final triangle = [
      const Offset(0, 0),
      const Offset(100, 0),
      const Offset(0, 100),
    ];
    expect(
      blueprintLabelFits(
        polygonBounds: const Rect.fromLTWH(0, 0, 100, 100),
        label: const Rect.fromLTWH(10, 10, 20, 20),
        occupied: [],
        polygon: triangle,
      ),
      isTrue,
    );
    expect(
      blueprintLabelFits(
        polygonBounds: const Rect.fromLTWH(0, 0, 100, 100),
        label: const Rect.fromLTWH(70, 70, 20, 20),
        occupied: [],
        polygon: triangle,
      ),
      isFalse,
    );
  });

  test('model camera fit accounts for viewport and building height', () {
    final wideDistance = modelCameraFitDistance(
      width: 130,
      height: 4,
      depth: 110,
      aspectRatio: 3.4,
    );
    final portraitDistance = modelCameraFitDistance(
      width: 130,
      height: 4,
      depth: 110,
      aspectRatio: 0.75,
    );
    final tallBuildingDistance = modelCameraFitDistance(
      width: 130,
      height: 20,
      depth: 110,
      aspectRatio: 3.4,
    );

    expect(wideDistance.isFinite && wideDistance > 0, isTrue);
    expect(portraitDistance, greaterThan(wideDistance));
    expect(tallBuildingDistance, greaterThan(wideDistance));
  });
}
