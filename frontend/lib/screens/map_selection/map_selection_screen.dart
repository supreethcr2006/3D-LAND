import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_map_dragmarker/flutter_map_dragmarker.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../../widgets/planning_rule_set_picker.dart';
import '../results/land_results_screen.dart';

class MapSelectionScreen extends StatefulWidget {
  const MapSelectionScreen({super.key, this.initialProjectName});

  final String? initialProjectName;

  @override
  State<MapSelectionScreen> createState() => _MapSelectionScreenState();
}

class _MapSelectionScreenState extends State<MapSelectionScreen> {
  final MapController _mapController = MapController();
  final TextEditingController _searchController = TextEditingController();

  final List<LatLng> _boundaryPoints = [];
  final List<List<LatLng>> _undoStack = [];
  final List<List<LatLng>> _redoStack = [];

  LatLng _currentCenter = const LatLng(12.9716, 77.5946);
  double _currentZoom = 15;

  bool _isSearching = false;
  bool _isGenerating = false;
  bool _mapReady = false;
  bool _isSatellite = true;
  bool _isBoundaryClosed = true;
  bool _isFullScreen = false;
  double _mapSplit = .62;

  static const Color green = VinyasaColors.glacialSteel;
  Color get surface => context.vinyasaPalette.surface;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  // ADD A NEW BOUNDARY POINT
  void _addBoundaryPoint(LatLng point) {
    _rememberBoundary();
    setState(() {
      _boundaryPoints.add(point);
    });

    debugPrint('TOTAL POINTS: ${_boundaryPoints.length}');
  }

  // UPDATE A DRAGGED BOUNDARY POINT
  void _moveBoundaryPoint(int index, LatLng newPoint) {
    if (index < 0 || index >= _boundaryPoints.length) return;

    _rememberBoundary();
    setState(() {
      _boundaryPoints[index] = newPoint;
    });

    debugPrint('POINT ${index + 1} MOVED TO: $newPoint');
  }

  void _rememberBoundary() {
    _undoStack.add(List<LatLng>.from(_boundaryPoints));
    _redoStack.clear();
  }

  void _undoPoint() {
    if (_undoStack.isEmpty) return;
    _redoStack.add(List<LatLng>.from(_boundaryPoints));
    setState(() {
      _boundaryPoints
        ..clear()
        ..addAll(_undoStack.removeLast());
    });
  }

  void _redoPoint() {
    if (_redoStack.isEmpty) return;
    _undoStack.add(List<LatLng>.from(_boundaryPoints));
    setState(() {
      _boundaryPoints
        ..clear()
        ..addAll(_redoStack.removeLast());
    });
  }

  void _clearBoundary() {
    if (_boundaryPoints.isEmpty) return;
    _rememberBoundary();
    setState(() {
      _boundaryPoints.clear();
    });
  }

  void _deleteLastPoint() {
    if (_boundaryPoints.isEmpty) return;
    _rememberBoundary();
    setState(() => _boundaryPoints.removeLast());
  }

  void _fitBoundary() {
    if (!_mapReady || _boundaryPoints.isEmpty) return;
    if (_boundaryPoints.length == 1) {
      _mapController.move(_boundaryPoints.single, 17);
      return;
    }
    _mapController.fitCamera(
      CameraFit.bounds(
        bounds: LatLngBounds.fromPoints(_boundaryPoints),
        padding: const EdgeInsets.all(56),
      ),
    );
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
      final uri = Uri.https('nominatim.openstreetmap.org', '/search', {
        'q': query,
        'format': 'jsonv2',
        'limit': '1',
      });

      final response = await http.get(
        uri,
        headers: {'User-Agent': 'LandGen3D/1.0'},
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
        if (_boundaryPoints.isNotEmpty) _rememberBoundary();
        _boundaryPoints.clear();
        _redoStack.clear();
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

    final zoom = (_mapController.camera.zoom + 1).clamp(3.0, 19.0);

    _mapController.move(_mapController.camera.center, zoom);
  }

  // ZOOM OUT
  void _zoomOut() {
    if (!_mapReady) return;

    final zoom = (_mapController.camera.zoom - 1).clamp(3.0, 19.0);

    _mapController.move(_mapController.camera.center, zoom);
  }

  // RESET MAP
  void _resetMap() {
    if (!_mapReady) return;

    _mapController.move(_currentCenter, _currentZoom);
  }

  // CALCULATE AREA
  double _calculateArea() {
    if (_boundaryPoints.length < 3) return 0;

    const earthRadius = 6371000.0;

    final latitude = _boundaryPoints.first.latitude * math.pi / 180;

    final projectedPoints = _boundaryPoints.map((point) {
      final x =
          earthRadius * point.longitude * math.pi / 180 * math.cos(latitude);

      final y = earthRadius * point.latitude * math.pi / 180;

      return Offset(x, y);
    }).toList();

    double area = 0;

    for (int i = 0; i < projectedPoints.length; i++) {
      final current = projectedPoints[i];
      final next = projectedPoints[(i + 1) % projectedPoints.length];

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
      final next = _boundaryPoints[(i + 1) % _boundaryPoints.length];

      perimeter += distance.as(LengthUnit.Meter, current, next);
    }

    return perimeter;
  }

  Future<void> _confirmSelection() async {
    if (_boundaryPoints.length < 3) {
      _showMessage('Please add at least 3 boundary points.');
      return;
    }

    final widthController = TextEditingController(text: '10');
    final lengthController = TextEditingController(text: '15');
    final roadController = TextEditingController(text: '4');
    final setbackController = TextEditingController(text: '1');
    final openSpaceController = TextEditingController(text: '10');
    final plotCountController = TextEditingController();
    final landTypeController = TextEditingController();
    var orientation = 'auto';
    var roadNetworkPreference = 'auto';
    var ruleSet = 'structural';
    var planningArea = 'unknown';
    var formError = '';
    final requirements = await showDialog<LandPlanningRequirements>(
      context: context,
      builder: (dialogContext) {
        final palette = dialogContext.vinyasaPalette;
        return StatefulBuilder(
          builder: (context, setDialogState) => AlertDialog(
            backgroundColor: palette.surface,
            title: Text(
              'Generate land subdivision',
              style: TextStyle(color: palette.foreground),
            ),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  _infoRow('Boundary points', '${_boundaryPoints.length}'),
                  const SizedBox(height: 12),
                  _infoRow(
                    'Approximate area',
                    '${_calculateArea().toStringAsFixed(2)} m²',
                  ),
                  const SizedBox(height: 14),
                  _planningField('Plot width (m)', widthController),
                  _planningField('Plot length (m)', lengthController),
                  _planningField('Road width (m)', roadController),
                  DropdownButtonFormField<String>(
                    value: roadNetworkPreference,
                    decoration: const InputDecoration(
                      labelText: 'Road network',
                    ),
                    items: const [
                      DropdownMenuItem(
                        value: 'auto',
                        child: Text('Automatic selection'),
                      ),
                      DropdownMenuItem(
                        value: 'adaptive',
                        child: Text('Adaptive'),
                      ),
                      DropdownMenuItem(
                        value: 'spine',
                        child: Text('Single spine'),
                      ),
                      DropdownMenuItem(value: 'grid', child: Text('Grid')),
                      DropdownMenuItem(
                        value: 'branching',
                        child: Text('Branching'),
                      ),
                      DropdownMenuItem(value: 'loop', child: Text('Loop')),
                    ],
                    onChanged: (value) {
                      if (value != null) {
                        setDialogState(() => roadNetworkPreference = value);
                      }
                    },
                  ),
                  _planningField('Setback distance (m)', setbackController),
                  _planningField('Open space (%)', openSpaceController),
                  _planningField(
                    'Requested plot count (optional)',
                    plotCountController,
                    keyboardType: TextInputType.number,
                  ),
                  _planningField('Land type (optional)', landTypeController),
                  PlanningRuleSetPicker(
                    value: ruleSet,
                    onChanged: (value) => setDialogState(() => ruleSet = value),
                  ),
                  DropdownButtonFormField<String>(
                    value: planningArea,
                    decoration: const InputDecoration(
                      labelText: 'Planning area',
                    ),
                    items: const [
                      DropdownMenuItem(
                        value: 'unknown',
                        child: Text('Unknown'),
                      ),
                      DropdownMenuItem(
                        value: 'karnataka_outside_lpa',
                        child: Text('Karnataka outside declared LPA'),
                      ),
                      DropdownMenuItem(
                        value: 'bengaluru_bda_declared_lpa',
                        child: Text('Bengaluru / BDA declared LPA'),
                      ),
                      DropdownMenuItem(
                        value: 'other_declared_lpa',
                        child: Text('Other declared LPA'),
                      ),
                      DropdownMenuItem(
                        value: 'india_central',
                        child: Text('India-wide central jurisdiction'),
                      ),
                    ],
                    onChanged: (value) {
                      if (value != null) {
                        setDialogState(() => planningArea = value);
                      }
                    },
                  ),
                  DropdownButtonFormField<String>(
                    value: orientation,
                    decoration: const InputDecoration(labelText: 'Orientation'),
                    items: const [
                      DropdownMenuItem(value: 'auto', child: Text('Automatic')),
                      DropdownMenuItem(value: 'normal', child: Text('Normal')),
                      DropdownMenuItem(
                        value: 'rotated',
                        child: Text('Rotated'),
                      ),
                    ],
                    onChanged: (value) {
                      if (value != null) {
                        setDialogState(() => orientation = value);
                      }
                    },
                  ),
                  if (formError.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        formError,
                        style: const TextStyle(color: Colors.redAccent),
                      ),
                    ),
                  const SizedBox(height: 12),
                  Text(
                    'Area and perimeter shown above are map estimates. Rule sets without verified source documents are not enforced as legal requirements.',
                    style: TextStyle(
                      color: palette.secondaryText,
                      fontSize: 11,
                    ),
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: const Text('Cancel'),
              ),
              ElevatedButton(
                onPressed: () {
                  final values =
                      [
                            widthController,
                            lengthController,
                            roadController,
                            setbackController,
                            openSpaceController,
                          ]
                          .map(
                            (controller) =>
                                double.tryParse(controller.text.trim()),
                          )
                          .toList();
                  if (values.any((value) => value == null || !value.isFinite) ||
                      values[0]! <= 0 ||
                      values[1]! <= 0 ||
                      values[2]! <= 0 ||
                      values[3]! < 0 ||
                      values[4]! < 0 ||
                      values[4]! > 100) {
                    setDialogState(() {
                      formError = 'Enter positive dimensions, non-negative setback and open space from 0 to 100%.';
                    });
                    return;
                  }
                  final requestedPlotCount = int.tryParse(
                    plotCountController.text.trim(),
                  );
                  if (plotCountController.text.trim().isNotEmpty &&
                      (requestedPlotCount == null || requestedPlotCount < 1)) {
                    setDialogState(() {
                      formError = 'Requested plot count must be a positive whole number.';
                    });
                    return;
                  }
                  Navigator.pop(
                    dialogContext,
                    LandPlanningRequirements(
                      plotWidth: values[0]!,
                      plotLength: values[1]!,
                      roadWidth: values[2]!,
                      roadNetworkPreference: roadNetworkPreference,
                      setbackDistance: values[3]!,
                      openSpacePercentage: values[4]!,
                      preferredOrientation: orientation,
                      requestedPlotCount: requestedPlotCount,
                      landType: landTypeController.text.trim(),
                      governmentRuleSet: ruleSet,
                      planningArea: planningArea,
                    ),
                  );
                },
                child: const Text('Generate'),
              ),
            ],
          ),
        );
      },
    );
    widthController.dispose();
    lengthController.dispose();
    roadController.dispose();
    setbackController.dispose();
    openSpaceController.dispose();
    plotCountController.dispose();
    landTypeController.dispose();
    if (requirements == null || !mounted) return;

    final coordinates = _boundaryPoints
        .map((point) => [point.longitude, point.latitude])
        .toList();
    if (coordinates.first[0] != coordinates.last[0] ||
        coordinates.first[1] != coordinates.last[1]) {
      coordinates.add(List<double>.from(coordinates.first));
    }
    setState(() => _isGenerating = true);
    try {
      final result = await LandApiService.instance.createLand(
        coordinates: coordinates,
        name: widget.initialProjectName ?? 'Map Selection Land',
        requirements: requirements,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => LandResultsScreen(
            result: result,
            coordinates: coordinates,
            requirements: requirements,
          ),
        ),
      );
    } on LandApiException catch (error) {
      _showMessage(error.message);
    } catch (error) {
      _showMessage('Could not generate the subdivision: $error');
    } finally {
      if (mounted) setState(() => _isGenerating = false);
    }
  }

  Widget _planningField(
    String label,
    TextEditingController controller, {
    TextInputType? keyboardType,
  }) {
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: TextField(
        controller: controller,
        keyboardType:
            keyboardType ??
            const TextInputType.numberWithOptions(decimal: true),
        decoration: InputDecoration(labelText: label, isDense: true),
      ),
    );
  }

  void _showMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(content: Text(message), behavior: SnackBarBehavior.floating),
      );
  }

  // MAP CONTROL BUTTON
  Widget _mapButton({
    required IconData icon,
    required VoidCallback onPressed,
    String? tooltip,
  }) {
    final palette = context.vinyasaPalette;
    return Padding(
      padding: const EdgeInsets.only(bottom: 9),
      child: Material(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        elevation: 3,
        child: IconButton(
          onPressed: onPressed,
          icon: Icon(icon, color: palette.foreground),
          tooltip: tooltip,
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
        boxShadow: const [BoxShadow(color: Colors.black26, blurRadius: 5)],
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
    final palette = context.vinyasaPalette;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(9),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 9),
        decoration: BoxDecoration(
          color: selected
              ? Theme.of(context).colorScheme.primary
              : Colors.transparent,
          borderRadius: BorderRadius.circular(9),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              size: 15,
              color: selected
                  ? Theme.of(context).colorScheme.onPrimary
                  : palette.foreground,
            ),
            const SizedBox(width: 5),
            Text(
              label,
              style: TextStyle(
                color: selected
                    ? Theme.of(context).colorScheme.onPrimary
                    : palette.foreground,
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
    final palette = context.vinyasaPalette;
    return Row(
      children: [
        Expanded(
          child: Text(label, style: TextStyle(color: palette.secondaryText)),
        ),
        Text(
          value,
          style: TextStyle(
            color: palette.foreground,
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
                  ? VinyasaColors.obsidian
                  : VinyasaColors.blackTitanium,
              shape: BoxShape.circle,
              border: Border.all(
                color: Colors.white,
                width: isDragging ? 4 : 2.5,
              ),
              boxShadow: const [
                BoxShadow(color: Colors.black38, blurRadius: 6),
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
    final palette = context.vinyasaPalette;
    final area = _calculateArea();
    final perimeter = _calculatePerimeter();
    if (MediaQuery.sizeOf(context).width >= 900 && _mapSplit < .74) {
      _mapSplit = .75;
    }

    final scaffold = Scaffold(
      key: const ValueKey('vinyasa-map-workspace'),
      appBar: _isFullScreen
          ? null
          : AppBar(
              title: const Text(
                'Map selection',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              actions: [
                IconButton(
                  tooltip: 'Full screen map',
                  onPressed: () => setState(() => _isFullScreen = true),
                  icon: const Icon(Icons.fullscreen_rounded),
                ),
              ],
            ),
      body: SafeArea(
        child: Column(
          children: [
            // SEARCH HEADER
            if (!_isFullScreen)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Select your land',
                      style: TextStyle(
                        color: palette.foreground,
                        fontSize: 23,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Search for your land and mark its boundary.',
                      style: TextStyle(
                        color: palette.secondaryText,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(height: 13),
                    Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: _searchController,
                            style: TextStyle(color: palette.foreground),
                            textInputAction: TextInputAction.search,
                            onSubmitted: (_) => _searchLocation(),
                            decoration: InputDecoration(
                              hintText: 'Search area or landmark...',
                              prefixIcon: const Icon(Icons.search),
                              filled: true,
                              fillColor: palette.surface,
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
                            onPressed: _isSearching ? null : _searchLocation,
                            style: ElevatedButton.styleFrom(
                              padding: EdgeInsets.zero,
                              backgroundColor: Theme.of(context)
                                  .colorScheme
                                  .primary,
                              foregroundColor: Theme.of(context)
                                  .colorScheme
                                  .onPrimary,
                            ),
                            child: _isSearching
                                ? SizedBox(
                                    height: 20,
                                    width: 20,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: Theme.of(context)
                                          .colorScheme
                                          .onPrimary,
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
              flex: _isFullScreen ? 100 : (_mapSplit * 100).round(),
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
                          if (_isBoundaryClosed && _boundaryPoints.length >= 3)
                            IgnorePointer(
                              child: PolygonLayer(
                                polygons: [
                                  Polygon(
                                    points: _isBoundaryClosed
                                        ? [
                                            ..._boundaryPoints,
                                            _boundaryPoints.first,
                                          ]
                                        : _boundaryPoints,
                                    color: const Color(0x558BB5C8),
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
                                    points: _isBoundaryClosed
                                        ? [
                                            ..._boundaryPoints,
                                            _boundaryPoints.first,
                                          ]
                                        : _boundaryPoints,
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
                      Positioned(top: 12, left: 12, child: _mapStyleSelector()),

                      // MAP CONTROLS
                      Positioned(
                        top: 12,
                        right: 12,
                        child: Column(
                          children: [
                            if (_isFullScreen)
                              _mapButton(
                                icon: Icons.fullscreen_exit_rounded,
                                tooltip: 'Exit full screen',
                                onPressed: () =>
                                    setState(() => _isFullScreen = false),
                              ),
                            _mapButton(icon: Icons.add, onPressed: _zoomIn),
                            _mapButton(icon: Icons.remove, onPressed: _zoomOut),
                            _mapButton(
                              icon: Icons.fit_screen_rounded,
                              tooltip: 'Fit boundary',
                              onPressed: _fitBoundary,
                            ),
                            _mapButton(
                              icon: Icons.my_location,
                              onPressed: _resetMap,
                            ),
                            _mapButton(
                              icon: _isBoundaryClosed
                                  ? Icons.polyline_rounded
                                  : Icons.timeline_rounded,
                              tooltip: _isBoundaryClosed
                                  ? 'Open boundary'
                                  : 'Close boundary',
                              onPressed: () => setState(
                                () => _isBoundaryClosed = !_isBoundaryClosed,
                              ),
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
                            style: TextStyle(
                              color: palette.foreground,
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

            if (!_isFullScreen) ...[
              GestureDetector(
                behavior: HitTestBehavior.opaque,
                onVerticalDragUpdate: (details) {
                  setState(() {
                    _mapSplit =
                        (_mapSplit -
                                details.delta.dy /
                                    MediaQuery.sizeOf(context).height)
                            .clamp(.34, .78);
                  });
                },
                child: SizedBox(
                  height: 12,
                  child: Center(
                    child: Container(
                      width: 42,
                      height: 4,
                      decoration: BoxDecoration(
                        color: palette.outline,
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ),
                  ),
                ),
              ),
              Expanded(
                flex: ((1 - _mapSplit) * 100).round(),
                child: SingleChildScrollView(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Boundary Details',
                                style: TextStyle(
                                  color: palette.foreground,
                                  fontSize: 17,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ),
                            Text(
                              '${_boundaryPoints.length} points',
                              style: TextStyle(
                                color: palette.secondaryText,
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
                          style: TextStyle(
                            color: palette.secondaryText,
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
                                onPressed: _undoStack.isEmpty
                                    ? null
                                    : _undoPoint,
                                icon: const Icon(Icons.undo),
                                label: const Text('Undo'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: _redoStack.isEmpty
                                    ? null
                                    : _redoPoint,
                                icon: const Icon(Icons.redo_rounded),
                                label: const Text('Redo'),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: _boundaryPoints.isEmpty
                                    ? null
                                    : _deleteLastPoint,
                                icon: const Icon(Icons.remove_circle_outline),
                                label: const Text('Delete point'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: _boundaryPoints.isEmpty
                                    ? null
                                    : _clearBoundary,
                                icon: const Icon(Icons.delete_outline),
                                label: const Text('Clear all'),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 9),
                        SizedBox(
                          width: double.infinity,
                          height: 50,
                          child: ElevatedButton.icon(
                            onPressed: _isGenerating ? null : _confirmSelection,
                            icon: _isGenerating
                                ? const SizedBox.square(
                                    dimension: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                    ),
                                  )
                                : const Icon(Icons.view_in_ar),
                            label: Text(
                              _isGenerating ? 'Analyzing...' : 'Analyze land',
                              style: TextStyle(fontWeight: FontWeight.bold),
                            ),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Theme.of(context)
                                  .colorScheme
                                  .primary,
                              foregroundColor: Theme.of(context)
                                  .colorScheme
                                  .onPrimary,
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
                            style: TextStyle(
                              color: palette.secondaryText,
                              fontSize: 10,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
    return VinyasaDesktopShell(
      activeLabel: 'Locate boundary',
      workflow: true,
      child: scaffold,
    );
  }
}
