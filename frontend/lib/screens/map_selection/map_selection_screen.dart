
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_map_dragmarker/flutter_map_dragmarker.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

import '../../core/theme/app_theme.dart';

class MapSelectionScreen extends StatefulWidget {
  const MapSelectionScreen({super.key});

  @override
  State<MapSelectionScreen> createState() =>
      _MapSelectionScreenState();
}

class _MapSelectionScreenState extends State<MapSelectionScreen> {
  final MapController _mapController = MapController();
  final TextEditingController _searchController =
      TextEditingController();

  final List<LatLng> _boundaryPoints = [];

  LatLng _currentCenter = const LatLng(12.9716, 77.5946);
  double _currentZoom = 15;

  bool _isSearching = false;
  bool _mapReady = false;
  bool _isSatellite = false;

  static const Color green = Color(0xFF20B486);
  static const Color surface = Color(0xFF182421);

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  // ADD A NEW BOUNDARY POINT
  void _addBoundaryPoint(LatLng point) {
    setState(() {
      _boundaryPoints.add(point);
    });

    debugPrint('TOTAL POINTS: ${_boundaryPoints.length}');
  }

  // UPDATE A DRAGGED BOUNDARY POINT
  void _moveBoundaryPoint(int index, LatLng newPoint) {
    if (index < 0 || index >= _boundaryPoints.length) return;

    setState(() {
      _boundaryPoints[index] = newPoint;
    });

    debugPrint('POINT ${index + 1} MOVED TO: $newPoint');
  }

  // UNDO LAST POINT
  void _undoPoint() {
    if (_boundaryPoints.isEmpty) return;

    setState(() {
      _boundaryPoints.removeLast();
    });
  }

  // CLEAR ALL POINTS
  void _clearBoundary() {
    setState(() {
      _boundaryPoints.clear();
    });
  }

  // CHANGE MAP STYLE
  void _changeMapStyle(bool satellite) {
    setState(() {
      _isSatellite = satellite;
    });
  }

  // SEARCH LOCATION
  Future<void> _searchLocation() async {
    final query = _searchController.text.trim();

    if (query.isEmpty || _isSearching) {
      _showMessage('Enter a location first.');
      return;
    }

    FocusScope.of(context).unfocus();

    setState(() {
      _isSearching = true;
    });

    try {
      final uri = Uri.https(
        'nominatim.openstreetmap.org',
        '/search',
        {
          'q': query,
          'format': 'jsonv2',
          'limit': '1',
        },
      );

      final response = await http.get(
        uri,
        headers: {
          'User-Agent': 'LandGen3D/1.0',
        },
      );

      if (!mounted) return;

      if (response.statusCode != 200) {
        _showMessage('Location search failed. Try again.');
        return;
      }

      final results = jsonDecode(response.body) as List;

      if (results.isEmpty) {
        _showMessage('Location not found.');
        return;
      }

      final result = results.first;

      final location = LatLng(
        double.parse(result['lat'].toString()),
        double.parse(result['lon'].toString()),
      );

      setState(() {
        _currentCenter = location;
        _currentZoom = 17;
        _boundaryPoints.clear();
      });

      if (_mapReady) {
        _mapController.move(location, 17);
      }

      _showMessage('Location found successfully.');
    } catch (_) {
      if (mounted) {
        _showMessage('Search failed. Check your internet connection.');
      }
    } finally {
      if (mounted) {
        setState(() {
          _isSearching = false;
        });
      }
    }
  }

  // ZOOM IN
  void _zoomIn() {
    if (!_mapReady) return;

    final zoom =
        (_mapController.camera.zoom + 1).clamp(3.0, 19.0);

    _mapController.move(
      _mapController.camera.center,
      zoom,
    );
  }

  // ZOOM OUT
  void _zoomOut() {
    if (!_mapReady) return;

    final zoom =
        (_mapController.camera.zoom - 1).clamp(3.0, 19.0);

    _mapController.move(
      _mapController.camera.center,
      zoom,
    );
  }

  // RESET MAP
  void _resetMap() {
    if (!_mapReady) return;

    _mapController.move(
      _currentCenter,
      _currentZoom,
    );
  }

  // CALCULATE AREA
  double _calculateArea() {
    if (_boundaryPoints.length < 3) return 0;

    const earthRadius = 6371000.0;

    final latitude =
        _boundaryPoints.first.latitude * math.pi / 180;

    final projectedPoints = _boundaryPoints.map((point) {
      final x = earthRadius *
          point.longitude *
          math.pi /
          180 *
          math.cos(latitude);

      final y =
          earthRadius * point.latitude * math.pi / 180;

      return Offset(x, y);
    }).toList();

    double area = 0;

    for (int i = 0; i < projectedPoints.length; i++) {
      final current = projectedPoints[i];
      final next =
          projectedPoints[(i + 1) % projectedPoints.length];

      area += current.dx * next.dy - next.dx * current.dy;
    }

    return area.abs() / 2;
  }

  // CALCULATE PERIMETER
  double _calculatePerimeter() {
    if (_boundaryPoints.length < 2) return 0;

    final distance = Distance();
    double perimeter = 0;

    for (int i = 0; i < _boundaryPoints.length; i++) {
      final current = _boundaryPoints[i];
      final next =
          _boundaryPoints[(i + 1) % _boundaryPoints.length];

      perimeter += distance.as(
        LengthUnit.Meter,
        current,
        next,
      );
    }

    return perimeter;
  }

  // CONFIRM LAND SELECTION
  void _confirmSelection() {
    if (_boundaryPoints.length < 3) {
      _showMessage('Please add at least 3 boundary points.');
      return;
    }

    showDialog(
      context: context,
      builder: (dialogContext) {
        return AlertDialog(
          backgroundColor: surface,
          title: const Text(
            'Land Selected Successfully!',
            style: TextStyle(color: Colors.white),
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              _infoRow(
                'Boundary Points',
                '${_boundaryPoints.length}',
              ),
              const SizedBox(height: 14),
              _infoRow(
                'Approximate Area',
                '${_calculateArea().toStringAsFixed(2)} m²',
              ),
              const SizedBox(height: 14),
              _infoRow(
                'Approximate Perimeter',
                '${_calculatePerimeter().toStringAsFixed(2)} m',
              ),
              const SizedBox(height: 16),
              const Text(
                'These are preliminary estimates. Verify them '
                'using official survey measurements.',
                style: TextStyle(
                  color: Colors.white60,
                  fontSize: 11,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text(
                'OK',
                style: TextStyle(color: green),
              ),
            ),
          ],
        );
      },
    );
  }

  void _showMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(message),
          behavior: SnackBarBehavior.floating,
        ),
      );
  }

  // MAP CONTROL BUTTON
  Widget _mapButton({
    required IconData icon,
    required VoidCallback onPressed,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 9),
      child: Material(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        elevation: 3,
        child: IconButton(
          onPressed: onPressed,
          icon: Icon(icon, color: Colors.white),
        ),
      ),
    );
  }

  // MAP STYLE SELECTOR
  Widget _mapStyleSelector() {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        boxShadow: const [
          BoxShadow(
            color: Colors.black26,
            blurRadius: 5,
          ),
        ],
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          _styleOption(
            label: 'Standard',
            icon: Icons.map_outlined,
            selected: !_isSatellite,
            onTap: () => _changeMapStyle(false),
          ),
          const SizedBox(width: 4),
          _styleOption(
            label: 'Satellite',
            icon: Icons.satellite_alt,
            selected: _isSatellite,
            onTap: () => _changeMapStyle(true),
          ),
        ],
      ),
    );
  }

  Widget _styleOption({
    required String label,
    required IconData icon,
    required bool selected,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(9),
      child: Container(
        padding: const EdgeInsets.symmetric(
          horizontal: 10,
          vertical: 9,
        ),
        decoration: BoxDecoration(
          color: selected ? green : Colors.transparent,
          borderRadius: BorderRadius.circular(9),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 15, color: Colors.white),
            const SizedBox(width: 5),
            Text(
              label,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 11,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }

  // INFORMATION ROW
  Widget _infoRow(String label, String value) {
    return Row(
      children: [
        Expanded(
          child: Text(
            label,
            style: const TextStyle(color: Colors.white60),
          ),
        ),
        Text(
          value,
          style: const TextStyle(
            color: Colors.white,
            fontWeight: FontWeight.bold,
          ),
        ),
      ],
    );
  }

  // BUILD DRAGGABLE BOUNDARY MARKERS
  List<DragMarker> _buildBoundaryMarkers() {
    return List.generate(_boundaryPoints.length, (index) {
      return DragMarker(
        key: GlobalKey<DragMarkerWidgetState>(),
        point: _boundaryPoints[index],
        size: const Size.square(42),
        useLongPress: false,
        scrollMapNearEdge: true,
        builder: (context, position, isDragging) {
          return AnimatedContainer(
            duration: const Duration(milliseconds: 120),
            decoration: BoxDecoration(
              color: isDragging
                  ? const Color(0xFF087F61)
                  : green,
              shape: BoxShape.circle,
              border: Border.all(
                color: Colors.white,
                width: isDragging ? 4 : 2.5,
              ),
              boxShadow: const [
                BoxShadow(
                  color: Colors.black38,
                  blurRadius: 6,
                ),
              ],
            ),
            alignment: Alignment.center,
            child: Text(
              '${index + 1}',
              style: const TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.bold,
                fontSize: 13,
              ),
            ),
          );
        },
        onDragEnd: (details, newPoint) {
          _moveBoundaryPoint(index, newPoint);
        },
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    final area = _calculateArea();
    final perimeter = _calculatePerimeter();

    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Map Selection',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
      ),
      body: SafeArea(
        child: Column(
          children: [
            // SEARCH HEADER
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Select Your Land',
                    style: TextStyle(
                      color: AppTheme.textColor,
                      fontSize: 23,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    'Search for your land and mark its boundary.',
                    style: TextStyle(
                      color: AppTheme.secondaryColor,
                      fontSize: 12,
                    ),
                  ),
                  const SizedBox(height: 13),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _searchController,
                          style: const TextStyle(color: Colors.white),
                          textInputAction: TextInputAction.search,
                          onSubmitted: (_) => _searchLocation(),
                          decoration: InputDecoration(
                            hintText: 'Search area or landmark...',
                            prefixIcon: const Icon(Icons.search),
                            filled: true,
                            fillColor: surface,
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(13),
                              borderSide: BorderSide.none,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 9),
                      SizedBox(
                        height: 52,
                        width: 52,
                        child: ElevatedButton(
                          onPressed:
                              _isSearching ? null : _searchLocation,
                          style: ElevatedButton.styleFrom(
                            padding: EdgeInsets.zero,
                            backgroundColor: green,
                            foregroundColor: Colors.white,
                          ),
                          child: _isSearching
                              ? const SizedBox(
                                  height: 20,
                                  width: 20,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                    color: Colors.white,
                                  ),
                                )
                              : const Icon(Icons.search),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),

            // MAP
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 14),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(18),
                  child: Stack(
                    children: [
                      FlutterMap(
                        mapController: _mapController,
                        options: MapOptions(
                          initialCenter: _currentCenter,
                          initialZoom: _currentZoom,
                          minZoom: 3,
                          maxZoom: 19,
                          onMapReady: () {
                            if (mounted) {
                              setState(() {
                                _mapReady = true;
                              });
                            }
                          },
                          onTap: (tapPosition, point) {
                            _addBoundaryPoint(point);
                          },
                        ),
                        children: [
                          // STANDARD OR SATELLITE TILES
                          TileLayer(
                            key: ValueKey(_isSatellite),
                            urlTemplate: _isSatellite
                                ? 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
                                : 'https://tile.openstreetmap.de/{z}/{x}/{y}.png',
                            userAgentPackageName: 'com.landgen3d.app',
                            maxNativeZoom: 19,
                          ),

                          // POLYGON
                          if (_boundaryPoints.length >= 3)
                            IgnorePointer(
                              child: PolygonLayer(
                                polygons: [
                                  Polygon(
                                    points: _boundaryPoints,
                                    color: const Color(0x5520B486),
                                    borderColor: green,
                                    borderStrokeWidth: 3,
                                  ),
                                ],
                              ),
                            ),

                          // BOUNDARY LINES
                          if (_boundaryPoints.length >= 2)
                            IgnorePointer(
                              child: PolylineLayer(
                                polylines: [
                                  Polyline(
                                    points: _boundaryPoints,
                                    color: green,
                                    strokeWidth: 3,
                                  ),
                                ],
                              ),
                            ),

                          // DRAGGABLE MARKERS
                          // Keep this layer LAST so it receives drag gestures.
                          DragMarkers(
                            markers: _buildBoundaryMarkers(),
                            alignment: Alignment.center,
                          ),
                        ],
                      ),

                      // MAP STYLE SELECTOR
                      Positioned(
                        top: 12,
                        left: 12,
                        child: _mapStyleSelector(),
                      ),

                      // MAP CONTROLS
                      Positioned(
                        top: 12,
                        right: 12,
                        child: Column(
                          children: [
                            _mapButton(
                              icon: Icons.add,
                              onPressed: _zoomIn,
                            ),
                            _mapButton(
                              icon: Icons.remove,
                              onPressed: _zoomOut,
                            ),
                            _mapButton(
                              icon: Icons.my_location,
                              onPressed: _resetMap,
                            ),
                          ],
                        ),
                      ),

                      // POINT COUNTER
                      Positioned(
                        left: 12,
                        bottom: 12,
                        child: Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 13,
                            vertical: 10,
                          ),
                          decoration: BoxDecoration(
                            color: surface,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            'Boundary Points: ${_boundaryPoints.length}',
                            style: const TextStyle(
                              color: Colors.white,
                              fontWeight: FontWeight.bold,
                              fontSize: 12,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),

            // BOUNDARY DETAILS
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Expanded(
                        child: Text(
                          'Boundary Details',
                          style: TextStyle(
                            color: AppTheme.textColor,
                            fontSize: 17,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ),
                      Text(
                        '${_boundaryPoints.length} points',
                        style: const TextStyle(
                          color: AppTheme.secondaryColor,
                          fontSize: 11,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 7),
                  Text(
                    _boundaryPoints.length < 3
                        ? 'Tap the map to add corners. Drag any numbered point to adjust its position.'
                        : 'Boundary created. Drag numbered points to adjust your land boundary.',
                    style: const TextStyle(
                      color: AppTheme.secondaryColor,
                      fontSize: 12,
                      height: 1.4,
                    ),
                  ),

                  if (_boundaryPoints.length >= 3) ...[
                    const SizedBox(height: 11),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(13),
                      decoration: BoxDecoration(
                        color: surface,
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Column(
                        children: [
                          _infoRow(
                            'Approximate Area',
                            '${area.toStringAsFixed(2)} m²',
                          ),
                          const SizedBox(height: 9),
                          _infoRow(
                            'Approximate Perimeter',
                            '${perimeter.toStringAsFixed(2)} m',
                          ),
                        ],
                      ),
                    ),
                  ],

                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: _boundaryPoints.isEmpty
                              ? null
                              : _undoPoint,
                          icon: const Icon(Icons.undo),
                          label: const Text('Undo'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: _boundaryPoints.isEmpty
                              ? null
                              : _clearBoundary,
                          icon: const Icon(Icons.delete_outline),
                          label: const Text('Clear'),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 9),
                  SizedBox(
                    width: double.infinity,
                    height: 50,
                    child: ElevatedButton.icon(
                      onPressed: _confirmSelection,
                      icon: const Icon(Icons.check_circle_outline),
                      label: const Text(
                        'Confirm Land Selection',
                        style: TextStyle(fontWeight: FontWeight.bold),
                      ),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: green,
                        foregroundColor: Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 4),
                  Center(
                    child: Text(
                      _isSatellite
                          ? 'Imagery: Esri, Maxar and contributors'
                          : '© OpenStreetMap contributors',
                      style: const TextStyle(
                        color: AppTheme.secondaryColor,
                        fontSize: 10,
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
}
