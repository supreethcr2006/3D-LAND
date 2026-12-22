import 'package:flutter_test/flutter_test.dart';
import 'package:landgen_3d/screens/results/model_viewer.dart';

void main() {
  test('maps local metre coordinates to the GLB Y-up coordinate system', () {
    expect(localMetresToGltfCoordinates(12, 34, 2), [12, 2, -34]);
  });
}
