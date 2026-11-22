import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

import '../../core/theme/app_theme.dart';

class MapSelectionScreen extends StatefulWidget {
  const MapSelectionScreen({super.key});

  @override
  State<MapSelectionScreen> createState() =>
      _MapSelectionScreenState();
}

class _MapSelectionScreenState
    extends State<MapSelectionScreen> {
  final TextEditingController _searchController =
      TextEditingController();

  final MapController _mapController = MapController();

  final List<LatLng> _boundaryPoints = [];

  bool _isSearching = false;

  LatLng _currentCenter = const LatLng(
    12.9716,
    77.5946,
  );

  double _currentZoom = 15;

  // ============================================================
  // ADD BOUNDARY POINT
  // ============================================================

  void _addBoundaryPoint(LatLng point) {
    setState(() {
      _boundaryPoints.add(point);
    });
  }

  // ============================================================
  // CLEAR BOUNDARY
  // ============================================================

  void _clearBoundary() {
    setState(() {
      _boundaryPoints.clear();
    });

    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Boundary cleared successfully'),
      ),
    );
  }

  // ============================================================
  // SEARCH LOCATION
  // ============================================================

  Future<void> _searchLocation() async {
    final location = _searchController.text.trim();

    if (location.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please enter a location'),
        ),
      );

      return;
    }

    setState(() {
      _isSearching = true;
    });

    try {
      final url = Uri.parse(
        'https://nominatim.openstreetmap.org/search'
        '?q=${Uri.encodeComponent(location)}'
        '&format=json'
        '&limit=1',
      );

      final response = await http.get(
        url,
        headers: {
          'User-Agent': 'LandGen3D/1.0',
        },
      );

      if (response.statusCode == 200) {
        final results =
            jsonDecode(response.body) as List;

        if (results.isEmpty) {
          if (!mounted) return;

          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text(
                'Location not found. Try another search.',
              ),
            ),
          );

          return;
        }

        final result = results.first;

        final latitude = double.parse(
          result['lat'].toString(),
        );

        final longitude = double.parse(
          result['lon'].toString(),
        );

        final newLocation = LatLng(
          latitude,
          longitude,
        );

        setState(() {
          _currentCenter = newLocation;
          _currentZoom = 17;
          _boundaryPoints.clear();
        });

        _mapController.move(
          newLocation,
          17,
        );

        if (!mounted) return;

        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Location found: ${result['display_name']}',
            ),
            duration: const Duration(seconds: 3),
          ),
        );
      } else {
        if (!mounted) return;

        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Unable to search location. Please try again.',
            ),
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;

      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Search failed. Check your internet connection.',
          ),
        ),
      );
    } finally {
      if (mounted) {
        setState(() {
          _isSearching = false;
        });
      }
    }
  }

  // ============================================================
  // ZOOM IN
  // ============================================================

  void _zoomIn() {
    final zoom = _mapController.camera.zoom + 1;

    setState(() {
      _currentZoom = zoom;
    });

    _mapController.move(
      _mapController.camera.center,
      zoom,
    );
  }

  // ============================================================
  // ZOOM OUT
  // ============================================================

  void _zoomOut() {
    final zoom = _mapController.camera.zoom - 1;

    setState(() {
      _currentZoom = zoom;
    });

    _mapController.move(
      _mapController.camera.center,
      zoom,
    );
  }

  // ============================================================
  // RESET MAP
  // ============================================================

  void _resetMap() {
    _mapController.move(
      _currentCenter,
      _currentZoom,
    );
  }

  // ============================================================
  // CALCULATE PERIMETER
  // ============================================================

  double _calculatePerimeter() {
    if (_boundaryPoints.length < 2) {
      return 0;
    }

    final distanceCalculator = Distance();

    double perimeter = 0;

    for (int i = 0;
        i < _boundaryPoints.length;
        i++) {
      final current = _boundaryPoints[i];

      final next = _boundaryPoints[
        (i + 1) % _boundaryPoints.length
      ];

      perimeter += distanceCalculator.as(
        LengthUnit.Meter,
        current,
        next,
      );
    }

    return perimeter;
  }

  // ============================================================
  // CALCULATE AREA
  // ============================================================

  double _calculateArea() {
    if (_boundaryPoints.length < 3) {
      return 0;
    }

    const earthRadius = 6371000.0;

    final referenceLatitude =
        _boundaryPoints.first.latitude *
        (math.pi / 180);

    final List<Offset> projectedPoints = [];

    for (final point in _boundaryPoints) {
      final x =
          earthRadius *
          point.longitude *
          (math.pi / 180) *
          math.cos(referenceLatitude);

      final y =
          earthRadius *
          point.latitude *
          (math.pi / 180);

      projectedPoints.add(
        Offset(x, y),
      );
    }

    double area = 0;

    for (int i = 0;
        i < projectedPoints.length;
        i++) {
      final current = projectedPoints[i];

      final next = projectedPoints[
        (i + 1) % projectedPoints.length
      ];

      area +=
          current.dx * next.dy -
          next.dx * current.dy;
    }

    return area.abs() / 2;
  }

  // ============================================================
  // CONFIRM LAND SELECTION
  // ============================================================

  void _confirmSelection() {
    if (_boundaryPoints.length < 3) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Please select at least 3 boundary points.',
          ),
        ),
      );

      return;
    }

    final area = _calculateArea();

    final perimeter = _calculatePerimeter();

    showDialog(
      context: context,
      builder: (context) {
        return AlertDialog(
          backgroundColor: AppTheme.surfaceColor,

          title: const Text(
            'Land Selected Successfully!',
            style: TextStyle(
              color: AppTheme.textColor,
              fontWeight: FontWeight.bold,
            ),
          ),

          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Your land boundary has been selected.',
                style: TextStyle(
                  color: AppTheme.secondaryColor,
                ),
              ),

              const SizedBox(height: 20),

              _informationRow(
                'Boundary Points',
                '${_boundaryPoints.length}',
              ),

              const SizedBox(height: 12),

              _informationRow(
                'Approximate Area',
                '${area.toStringAsFixed(2)} m²',
              ),

              const SizedBox(height: 12),

              _informationRow(
                'Approximate Perimeter',
                '${perimeter.toStringAsFixed(2)} m',
              ),

              const SizedBox(height: 16),

              const Text(
                'Note: Area and perimeter are approximate '
                'and should be verified using official '
                'survey measurements.',
                style: TextStyle(
                  fontSize: 11,
                  color: AppTheme.secondaryColor,
                ),
              ),
            ],
          ),

          actions: [
            TextButton(
              onPressed: () {
                Navigator.pop(context);
              },
              child: const Text(
                'OK',
                style: TextStyle(
                  color: AppTheme.primaryColor,
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  // ============================================================
  // INFORMATION ROW
  // ============================================================

  Widget _informationRow(
    String label,
    String value,
  ) {
    return Row(
      children: [
        Expanded(
          child: Text(
            label,
            style: const TextStyle(
              color: AppTheme.secondaryColor,
              fontSize: 13,
            ),
          ),
        ),

        Text(
          value,
          style: const TextStyle(
            color: AppTheme.textColor,
            fontWeight: FontWeight.bold,
          ),
        ),
      ],
    );
  }

  // ============================================================
  // MAP CONTROL BUTTON
  // ============================================================

  Widget _mapControlButton({
    required IconData icon,
    required VoidCallback onPressed,
  }) {
    return Container(
      margin: const EdgeInsets.only(
        bottom: 10,
      ),
      decoration: BoxDecoration(
        color: AppTheme.surfaceColor,
        borderRadius: BorderRadius.circular(12),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(
              alpha: 0.15,
            ),
            blurRadius: 8,
          ),
        ],
      ),
      child: IconButton(
        onPressed: onPressed,
        icon: Icon(
          icon,
          color: AppTheme.textColor,
        ),
      ),
    );
  }

  // ============================================================
  // MAIN UI
  // ============================================================

  @override
  Widget build(BuildContext context) {
    final area = _calculateArea();

    final perimeter = _calculatePerimeter();

    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Map Selection',
          style: TextStyle(
            fontWeight: FontWeight.bold,
          ),
        ),
      ),

      body: SafeArea(
        child: Column(
          children: [
            // ==================================================
            // HEADER
            // ==================================================

            Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment:
                    CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Select Your Land',
                    style: TextStyle(
                      fontSize: 24,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textColor,
                    ),
                  ),

                  const SizedBox(height: 8),

                  const Text(
                    'Search for a location and mark the '
                    'boundary points of your land.',
                    style: TextStyle(
                      fontSize: 13,
                      color: AppTheme.secondaryColor,
                      height: 1.5,
                    ),
                  ),

                  const SizedBox(height: 18),

                  // LOCATION SEARCH

                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _searchController,

                          style: const TextStyle(
                            color: AppTheme.textColor,
                          ),

                          decoration: InputDecoration(
                            hintText:
                                'Search location...',

                            prefixIcon:
                                const Icon(
                              Icons.search,
                              color:
                                  AppTheme.secondaryColor,
                            ),

                            filled: true,

                            fillColor:
                                AppTheme.surfaceColor,

                            border:
                                OutlineInputBorder(
                              borderRadius:
                                  BorderRadius.circular(
                                14,
                              ),
                              borderSide:
                                  BorderSide.none,
                            ),
                          ),

                          onSubmitted: (_) =>
                              _searchLocation(),
                        ),
                      ),

                      const SizedBox(width: 10),

                      Container(
                        height: 52,
                        width: 52,

                        decoration: BoxDecoration(
                          color: AppTheme.primaryColor,
                          borderRadius:
                              BorderRadius.circular(14),
                        ),

                        child: IconButton(
                          onPressed: _isSearching
                              ? null
                              : _searchLocation,

                          icon: _isSearching
                              ? const SizedBox(
                                  width: 20,
                                  height: 20,
                                  child:
                                      CircularProgressIndicator(
                                    color: Colors.white,
                                    strokeWidth: 2,
                                  ),
                                )
                              : const Icon(
                                  Icons.search,
                                  color: Colors.white,
                                ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),

            // ==================================================
            // MAP
            // ==================================================

            Expanded(
              child: Padding(
                padding:
                    const EdgeInsets.symmetric(
                  horizontal: 20,
                ),

                child: ClipRRect(
                  borderRadius:
                      BorderRadius.circular(20),

                  child: Stack(
                    children: [
                      // CARTO DARK MAP

                      FlutterMap(
                        mapController:
                            _mapController,

                        options: MapOptions(
                          initialCenter:
                              _currentCenter,

                          initialZoom:
                              _currentZoom,

                          minZoom: 3,

                          maxZoom: 19,

                          onTap: (
                            tapPosition,
                            point,
                          ) {
                            _addBoundaryPoint(
                              point,
                            );
                          },
                        ),

                        children: [
                          // MAP TILES

                          TileLayer(
                            urlTemplate:
                                'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',

                            subdomains: const [
                              'a',
                              'b',
                              'c',
                              'd',
                            ],

                            userAgentPackageName:
                                'com.landgen3d.app',
                          ),

                          // LAND POLYGON

                          if (_boundaryPoints.length >= 3)
                            PolygonLayer(
                              polygons: [
                                Polygon(
                                  points:
                                      _boundaryPoints,

                                  color: const Color(
                                    0x5520B486,
                                  ),

                                  borderColor:
                                      AppTheme.primaryColor,

                                  borderStrokeWidth: 3,
                                ),
                              ],
                            ),

                          // BOUNDARY LINES

                          if (_boundaryPoints.length >= 2)
                            PolylineLayer(
                              polylines: [
                                Polyline(
                                  points:
                                      _boundaryPoints,

                                  color:
                                      AppTheme.primaryColor,

                                  strokeWidth: 3,
                                ),
                              ],
                            ),

                          // BOUNDARY MARKERS

                          MarkerLayer(
                            markers: List.generate(
                              _boundaryPoints.length,
                              (index) {
                                final point =
                                    _boundaryPoints[
                                  index
                                ];

                                return Marker(
                                  point: point,

                                  width: 36,

                                  height: 36,

                                  child: Container(
                                    decoration:
                                        BoxDecoration(
                                      shape:
                                          BoxShape.circle,

                                      color:
                                          AppTheme.primaryColor,

                                      border:
                                          Border.all(
                                        color:
                                            Colors.white,
                                        width: 3,
                                      ),

                                      boxShadow: [
                                        BoxShadow(
                                          color:
                                              Colors.black
                                                  .withValues(
                                            alpha: 0.2,
                                          ),
                                          blurRadius: 5,
                                        ),
                                      ],
                                    ),

                                    child: Center(
                                      child: Text(
                                        '${index + 1}',

                                        style:
                                            const TextStyle(
                                          color:
                                              Colors.white,

                                          fontWeight:
                                              FontWeight.bold,

                                          fontSize: 12,
                                        ),
                                      ),
                                    ),
                                  ),
                                );
                              },
                            ),
                          ),
                        ],
                      ),

                      // ==================================================
                      // MAP LABEL
                      // ==================================================

                      Positioned(
                        top: 16,
                        left: 16,

                        child: Container(
                          padding:
                              const EdgeInsets.symmetric(
                            horizontal: 12,
                            vertical: 8,
                          ),

                          decoration:
                              BoxDecoration(
                            color:
                                Colors.black.withValues(
                              alpha: 0.75,
                            ),

                            borderRadius:
                                BorderRadius.circular(
                              10,
                            ),
                          ),

                          child: const Row(
                            children: [
                              Icon(
                                Icons.map,
                                color: Colors.white,
                                size: 16,
                              ),

                              SizedBox(width: 8),

                              Text(
                                'CARTO Maps',

                                style: TextStyle(
                                  color: Colors.white,
                                  fontSize: 12,
                                  fontWeight:
                                      FontWeight.w600,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),

                      // ==================================================
                      // MAP CONTROLS
                      // ==================================================

                      Positioned(
                        top: 16,
                        right: 16,

                        child: Column(
                          children: [
                            _mapControlButton(
                              icon: Icons.add,
                              onPressed: _zoomIn,
                            ),

                            _mapControlButton(
                              icon: Icons.remove,
                              onPressed: _zoomOut,
                            ),

                            _mapControlButton(
                              icon: Icons.my_location,
                              onPressed: _resetMap,
                            ),
                          ],
                        ),
                      ),

                      // ==================================================
                      // POINT COUNT
                      // ==================================================

                      Positioned(
                        bottom: 16,
                        left: 16,

                        child: Container(
                          padding:
                              const EdgeInsets.symmetric(
                            horizontal: 14,
                            vertical: 10,
                          ),

                          decoration:
                              BoxDecoration(
                            color:
                                AppTheme.surfaceColor,

                            borderRadius:
                                BorderRadius.circular(
                              12,
                            ),
                          ),

                          child: Row(
                            children: [
                              const Icon(
                                Icons.location_on,
                                color:
                                    AppTheme.primaryColor,
                                size: 18,
                              ),

                              const SizedBox(width: 8),

                              Text(
                                'Boundary Points: '
                                '${_boundaryPoints.length}',

                                style:
                                    const TextStyle(
                                  color:
                                      AppTheme.textColor,

                                  fontWeight:
                                      FontWeight.bold,

                                  fontSize: 12,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),

                      // ==================================================
                      // CLEAR BUTTON
                      // ==================================================

                      Positioned(
                        bottom: 16,
                        right: 16,

                        child: ElevatedButton.icon(
                          onPressed:
                              _boundaryPoints.isEmpty
                                  ? null
                                  : _clearBoundary,

                          icon: const Icon(
                            Icons.refresh,
                            size: 16,
                          ),

                          label: const Text(
                            'Clear',
                          ),

                          style:
                              ElevatedButton.styleFrom(
                            backgroundColor:
                                AppTheme.surfaceColor,

                            foregroundColor:
                                AppTheme.textColor,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),

            // ==================================================
            // BOUNDARY INFORMATION
            // ==================================================

            Container(
              width: double.infinity,

              padding: const EdgeInsets.all(20),

              child: Column(
                crossAxisAlignment:
                    CrossAxisAlignment.start,

                children: [
                  const Text(
                    'Boundary Selection',

                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.bold,
                      color: AppTheme.textColor,
                    ),
                  ),

                  const SizedBox(height: 10),

                  // INSTRUCTIONS

                  Container(
                    padding:
                        const EdgeInsets.all(14),

                    decoration: BoxDecoration(
                      color:
                          AppTheme.surfaceColor,

                      borderRadius:
                          BorderRadius.circular(14),
                    ),

                    child: Row(
                      children: [
                        const Icon(
                          Icons.info_outline,
                          color:
                              AppTheme.primaryColor,
                        ),

                        const SizedBox(width: 12),

                        Expanded(
                          child: Text(
                            _boundaryPoints.length < 3
                                ? 'Tap on the map to add '
                                    'boundary points. At least '
                                    '3 points are required.'
                                : 'Boundary selected! '
                                    'Your land polygon is '
                                    'displayed on the map.',

                            style: const TextStyle(
                              color:
                                  AppTheme.secondaryColor,

                              fontSize: 12,

                              height: 1.5,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),

                  // AREA AND PERIMETER

                  if (_boundaryPoints.length >= 3) ...[
                    const SizedBox(height: 12),

                    Container(
                      padding:
                          const EdgeInsets.all(14),

                      decoration: BoxDecoration(
                        color:
                            AppTheme.surfaceColor,

                        borderRadius:
                            BorderRadius.circular(14),
                      ),

                      child: Column(
                        children: [
                          _informationRow(
                            'Approximate Area',

                            '${area.toStringAsFixed(2)} m²',
                          ),

                          const SizedBox(height: 10),

                          _informationRow(
                            'Approximate Perimeter',

                            '${perimeter.toStringAsFixed(2)} m',
                          ),
                        ],
                      ),
                    ),
                  ],

                  const SizedBox(height: 16),

                  // CONFIRM BUTTON

                  SizedBox(
                    width: double.infinity,

                    height: 54,

                    child: ElevatedButton.icon(
                      onPressed:
                          _confirmSelection,

                      icon: const Icon(
                        Icons.check_circle_outline,
                      ),

                      label: const Text(
                        'Confirm Land Selection',

                        style: TextStyle(
                          fontWeight:
                              FontWeight.bold,

                          fontSize: 15,
                        ),
                      ),

                      style:
                          ElevatedButton.styleFrom(
                        backgroundColor:
                            AppTheme.primaryColor,

                        foregroundColor:
                            Colors.white,

                        shape:
                            RoundedRectangleBorder(
                          borderRadius:
                              BorderRadius.circular(
                            14,
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ============================================================
  // DISPOSE
  // ============================================================

  @override
  void dispose() {
    _searchController.dispose();

    super.dispose();
  }
}