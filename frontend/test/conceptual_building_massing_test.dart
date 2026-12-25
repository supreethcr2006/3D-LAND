import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:landgen_3d/core/network/land_api_service.dart';

void main() {
  test('planning requests include default conceptual building massing', () {
    const requirements = LandPlanningRequirements();

    expect(
      requirements.toJson()['building_height'],
      conceptualBuildingHeightMeters,
    );
    expect(
      requirements.toMultipartFields()['building_height'],
      conceptualBuildingHeightMeters.toString(),
    );
  });

  test('mixed-layout requests keep conceptual massing enabled', () async {
    final service = LandApiService(
      client: MockClient((request) async {
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['building_height'], conceptualBuildingHeightMeters);
        return http.Response(
          jsonEncode({
            'area': 100,
            'perimeter': 40,
            'local_coordinates': [
              [0, 0],
              [10, 0],
              [10, 10],
              [0, 10],
              [0, 0],
            ],
            'land_id': 'mixed-layout',
            'name': 'Mixed layout',
            'model_download_url': '/api/v1/lands/mixed-layout/model',
            'classification': {'classifications': [], 'features': {}},
            'layout': {'total_plots': 0, 'plots': [], 'common_areas': []},
          }),
          200,
        );
      }),
      baseUri: Uri.parse('http://127.0.0.1:8000'),
    );

    await service.generateMixedLayout(
      coordinates: const [
        [77.1, 12.9],
        [77.2, 12.9],
        [77.2, 13.0],
        [77.1, 13.0],
        [77.1, 12.9],
      ],
      categories: const [
        MixedPlotCategory(
          name: 'Small',
          width: 5,
          length: 5,
          quantity: 2,
        ),
      ],
      roadWidth: 4,
      setbackDistance: 1,
      openSpacePercentage: 10,
    );
  });
}
