import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:three_js/three_js.dart' as three;

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';

enum _ModelRenderMode { clay, realistic, wireframe }

class LandModelViewer extends StatefulWidget {
  const LandModelViewer({
    required this.modelDownloadUrl,
    required this.boundary,
    required this.highlightHeight,
    this.selectedPlotBoundary,
    super.key,
  });

  final String modelDownloadUrl;
  final List<List<double>> boundary;
  final List<List<double>>? selectedPlotBoundary;
  final double highlightHeight;

  @override
  State<LandModelViewer> createState() => _LandModelViewerState();
}

class _LandModelViewerState extends State<LandModelViewer> {
  static const _layerDefinitions = <(String, String, IconData)>[
    ('boundary', 'Boundary', Icons.crop_square_rounded),
    ('plots', 'Plots', Icons.grid_on_rounded),
    ('roads', 'Roads', Icons.route_rounded),
    ('open-space', 'Open space', Icons.park_outlined),
    ('buildings', 'Buildings', Icons.home_work_outlined),
    ('landscaping', 'Landscaping', Icons.park_rounded),
  ];

  late three.ThreeJS _threeJs;
  three.OrbitControls? _controls;
  three.LineLoop? _plotHighlight;
  three.BufferGeometry? _highlightGeometry;
  three.LineBasicMaterial? _highlightMaterial;
  bool _isLoading = true;
  bool _rendererReady = false;
  bool _sceneReady = false;
  String? _error;
  int _retryNumber = 0;
  bool _layersVisible = true;
  three.PerspectiveCamera? _camera;
  three.Vector3? _cameraTarget;
  double _cameraDistance = 20;
  _ModelRenderMode _renderMode = _ModelRenderMode.realistic;
  final Map<three.Mesh, three.Material?> _originalMaterials = {};
  final Map<String, three.Material> _clayMaterials = {};
  final Map<String, bool> _layerVisibility = {
    'boundary': true,
    'plots': true,
    'roads': true,
    'open-space': true,
    'buildings': true,
    'landscaping': true,
  };

  @override
  void initState() {
    super.initState();
    _createViewer();
  }

  @override
  void didUpdateWidget(covariant LandModelViewer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.modelDownloadUrl != oldWidget.modelDownloadUrl ||
        widget.boundary != oldWidget.boundary) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _retry();
      });
    }
    if (widget.selectedPlotBoundary != oldWidget.selectedPlotBoundary) {
      _updatePlotHighlight();
    }
  }

  void _createViewer() {
    _isLoading = true;
    _rendererReady = false;
    _error = null;
    _threeJs = three.ThreeJS(
      onSetupComplete: () {
        if (mounted) setState(() => _rendererReady = true);
      },
      setup: _setupScene,
    );
  }

  Future<void> _setupScene() async {
    try {
      final Uint8List bytes = await LandApiService.instance.downloadModel(
        widget.modelDownloadUrl,
      );
      final gltf = await three.GLTFLoader().fromBytes(bytes);
      if (gltf == null) {
        throw const FormatException('The GLB model could not be decoded.');
      }

      final modelBounds = three.BoundingBox().setFromObject(gltf.scene, true);
      final modelCenter = modelBounds.getCenter(three.Vector3());
      final modelSize = modelBounds.max.x - modelBounds.min.x;
      final modelDepth = modelBounds.max.z - modelBounds.min.z;
      final modelHeight = modelBounds.max.y - modelBounds.min.y;
      final fallbackBounds = _boundaryBounds();
      final boundsAreEmpty = modelBounds.isEmpty();
      final longestDimension = [
        modelSize,
        modelDepth,
        modelHeight,
      ].reduce((a, b) => a > b ? a : b);
      final fallbackDimension = (fallbackBounds[2] - fallbackBounds[0])
          .abs()
          .clamp((fallbackBounds[3] - fallbackBounds[1]).abs(), double.infinity)
          .toDouble();
      final size = longestDimension.isFinite && longestDimension > 0
          ? longestDimension
          : fallbackDimension;
      final target = boundsAreEmpty
          ? localMetresToGltfCoordinates(
              (fallbackBounds[0] + fallbackBounds[2]) / 2,
              (fallbackBounds[1] + fallbackBounds[3]) / 2,
              0,
            )
          : [modelCenter.x, modelCenter.y, modelCenter.z];
      final aspectRatio = _threeJs.height > 0
          ? _threeJs.width / _threeJs.height
          : 1.0;
      final distance = modelCameraFitDistance(
        width: boundsAreEmpty
            ? fallbackBounds[2] - fallbackBounds[0]
            : modelSize,
        height: boundsAreEmpty ? 0 : modelHeight,
        depth: boundsAreEmpty
            ? fallbackBounds[3] - fallbackBounds[1]
            : modelDepth,
        aspectRatio: aspectRatio,
      );
      const cameraDirection = [
        0.5773502691896258,
        0.5773502691896258,
        -0.5773502691896258,
      ];
      final camera = three.PerspectiveCamera(
        45,
        aspectRatio,
        (distance * 0.001).clamp(0.01, 1.0).toDouble(),
        (distance * 100).clamp(distance * 10, 1000000.0).toDouble(),
      );
      camera.up.setValues(0, 1, 0);
      camera.position.setValues(
        target[0] + cameraDirection[0] * distance,
        target[1] + cameraDirection[1] * distance,
        target[2] + cameraDirection[2] * distance,
      );
      camera.lookAt(three.Vector3(target[0], target[1], target[2]));
      _camera = camera;
      _cameraTarget = three.Vector3(target[0], target[1], target[2]);
      _cameraDistance = distance;

      final scene = three.Scene();
      scene.add(three.AmbientLight(0xffffff, 0.7));
      final keyLight = three.DirectionalLight(0xffffff, 0.9);
      keyLight.position.setValues(
        target[0] + distance,
        target[1] + distance * 2,
        target[2] - distance,
      );
      scene.add(keyLight);
      scene.add(gltf.scene);
      gltf.scene.traverse((object) {
        if (object is three.Mesh) {
          _originalMaterials[object] = object.material;
        }
      });

      _threeJs.camera = camera;
      _threeJs.scene = scene;
      _sceneReady = true;
      _applyLayerVisibility();
      _updatePlotHighlight();
      _controls = three.OrbitControls(camera, _threeJs.globalKey)
        ..target.setValues(target[0], target[1], target[2])
        ..minDistance = (size * 0.15).clamp(0.1, 100.0).toDouble()
        ..maxDistance = (size * 12).clamp(10.0, 1000000.0).toDouble()
        ..minPolarAngle = 0.05
        ..maxPolarAngle = 3.10
        ..enableDamping = true
        ..enablePan = true
        ..enableRotate = true
        ..enableZoom = true;
      _controls!.update();
      _threeJs.addAnimationEvent((delta) => _controls?.update());
      if (mounted) setState(() => _isLoading = false);
    } catch (error) {
      if (mounted) {
        setState(() {
          _error = 'Could not load the generated GLB model: $error';
          _isLoading = false;
        });
      }
    }
  }

  String? _layerForMesh(String meshName) {
    final name = meshName.toUpperCase();
    if (name.contains('BOUNDARY')) return 'boundary';
    if (name.contains('PLOT')) return 'plots';
    if (name.contains('ROAD')) return 'roads';
    if (name.contains('PARK') ||
        name.contains('COMMON') ||
        name.contains('GRASS')) {
      return 'open-space';
    }
    if (name.contains('BUILDING') || name.contains('ROOF')) return 'buildings';
    if (name.contains('TREE')) return 'landscaping';
    return null;
  }

  void _applyLayerVisibility() {
    if (!_sceneReady) return;
    _threeJs.scene.traverse((object) {
      if (object is three.Mesh) {
        final layer = _layerForMesh(object.name);
        if (layer != null) object.visible = _layerVisibility[layer] ?? true;
      }
    });
  }

  void _setLayerVisibility(String layer, bool visible) {
    setState(() => _layerVisibility[layer] = visible);
    _applyLayerVisibility();
  }

  Widget _buildLayerRows({bool compact = false}) {
    final palette = context.vinyasaPalette;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (final (key, label, icon) in _layerDefinitions)
          InkWell(
            onTap: () =>
                _setLayerVisibility(key, !(_layerVisibility[key] ?? true)),
            child: Padding(
              padding: EdgeInsets.symmetric(
                horizontal: compact ? 16 : 8,
                vertical: compact ? 12 : 7,
              ),
              child: Row(
                children: [
                  Icon(icon, size: 17, color: palette.secondaryText),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      label,
                      style: Theme.of(context).textTheme.labelMedium,
                    ),
                  ),
                  Icon(
                    (_layerVisibility[key] ?? true)
                        ? Icons.visibility_rounded
                        : Icons.visibility_off_rounded,
                    size: 17,
                    color: (_layerVisibility[key] ?? true)
                        ? palette.technicalHighlight
                        : palette.secondaryText,
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Future<void> _openMobileLayers() async {
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: context.vinyasaPalette.elevatedSurface,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                child: Text(
                  'Layers',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              _buildLayerRows(compact: true),
            ],
          ),
        ),
      ),
    );
  }

  void _updatePlotHighlight() {
    if (!_sceneReady) return;
    final scene = _threeJs.scene;
    final existing = _plotHighlight;
    if (existing != null) {
      scene.remove(existing);
      _highlightGeometry?.dispose();
      _highlightMaterial?.dispose();
      _plotHighlight = null;
      _highlightGeometry = null;
      _highlightMaterial = null;
    }

    final boundary = widget.selectedPlotBoundary;
    if (boundary == null || boundary.length < 3) return;
    final geometry = three.BufferGeometry()
      ..setFromPoints(
        boundary.map((point) {
          final coordinates = localMetresToGltfCoordinates(
            point[0],
            point[1],
            widget.highlightHeight,
          );
          return three.Vector3(coordinates[0], coordinates[1], coordinates[2]);
        }).toList(),
      );
    final material = three.LineBasicMaterial.fromMap({
      'color': VinyasaColors.glacialSteel.toARGB32(),
      'linewidth': 3,
    });
    final outline = three.LineLoop(geometry, material)
      ..name = 'Selected plot outline';
    scene.add(outline);
    _plotHighlight = outline;
    _highlightGeometry = geometry;
    _highlightMaterial = material;
  }

  List<double> _boundaryBounds() {
    if (widget.boundary.isEmpty) return [0, 0, 20, 20];
    final xs = widget.boundary.map((point) => point[0]);
    final ys = widget.boundary.map((point) => point[1]);
    return [
      xs.reduce((a, b) => a < b ? a : b),
      ys.reduce((a, b) => a < b ? a : b),
      xs.reduce((a, b) => a > b ? a : b),
      ys.reduce((a, b) => a > b ? a : b),
    ];
  }

  void _retry() {
    _controls?.dispose();
    _threeJs.dispose();
    for (final material in _clayMaterials.values) {
      material.dispose();
    }
    setState(() {
      _controls = null;
      _retryNumber++;
      _originalMaterials.clear();
      _clayMaterials.clear();
      _createViewer();
    });
  }

  three.Material _clayMaterialFor(String meshName) {
    final name = meshName.toUpperCase();
    final role = name.contains('ROAD_MARK')
        ? 'road-marking'
        : name.contains('ROAD')
        ? 'road'
        : name.contains('ROOF')
        ? 'roof'
        : name.contains('BUILDING')
        ? 'building'
        : name.contains('TREE')
        ? 'tree'
        : name.contains('PARK') ||
              name.contains('COMMON') ||
              name.contains('GRASS')
        ? 'landscape'
        : name.contains('BOUNDARY')
        ? 'boundary'
        : 'site';
    return _clayMaterials.putIfAbsent(role, () {
      final (color, roughness) = switch (role) {
        'road-marking' => (0xece5d8, 0.72),
        'road' => (0x666762, 0.92),
        'roof' => (0xf3ebdd, 0.78),
        'building' => (0xe5dac7, 0.84),
        'tree' => (0x87927c, 0.94),
        'landscape' => (0xa5a58e, 0.96),
        'boundary' => (0xb4a995, 0.88),
        _ => (0xd4cbbb, 0.9),
      };
      return three.MeshStandardMaterial.fromMap({
        'color': color,
        'roughness': roughness,
        'metalness': 0.0,
      });
    });
  }

  void _applyRenderMode(_ModelRenderMode mode) {
    setState(() => _renderMode = mode);
    for (final entry in _originalMaterials.entries) {
      final mesh = entry.key;
      final original = entry.value;
      if (mode == _ModelRenderMode.realistic) {
        mesh.material = original;
        original?.wireframe = false;
      } else if (mode == _ModelRenderMode.clay) {
        mesh.material = _clayMaterialFor(mesh.name);
      } else {
        mesh.material = original;
        original?.wireframe = true;
      }
    }
  }

  void _zoom(double factor) {
    final camera = _camera;
    final target = _cameraTarget;
    if (camera == null || target == null) return;
    final offset = camera.position.clone()..sub(target);
    final distance = offset.length;
    if (distance <= 0) return;
    final next = (distance * factor).clamp(
      _controls?.minDistance ?? 0.1,
      _controls?.maxDistance ?? 1000000,
    );
    camera.position.setValues(
      target.x + offset.x / distance * next,
      target.y + offset.y / distance * next,
      target.z + offset.z / distance * next,
    );
    camera.lookAt(target);
    _controls?.update();
  }

  void _fitView() => _resetView();

  void _resetView() {
    final camera = _camera;
    final target = _cameraTarget;
    if (camera == null || target == null) return;
    camera.position.setValues(
      target.x + _cameraDistance * 0.577350269,
      target.y + _cameraDistance * 0.577350269,
      target.z - _cameraDistance * 0.577350269,
    );
    camera.lookAt(target);
    _controls?.target.setValues(target.x, target.y, target.z);
    _controls?.update();
  }

  void _setAerialView() {
    final camera = _camera;
    final target = _cameraTarget;
    if (camera == null || target == null) return;
    camera.position.setValues(
      target.x,
      target.y + _cameraDistance * 1.25,
      target.z + 0.001,
    );
    camera.lookAt(target);
    _controls?.target.setValues(target.x, target.y, target.z);
    _controls?.update();
  }

  void _setPerspectiveView() {
    final camera = _camera;
    final target = _cameraTarget;
    if (camera == null || target == null) return;
    camera.position.setValues(
      target.x - _cameraDistance * 0.72,
      target.y + _cameraDistance * 0.48,
      target.z + _cameraDistance * 0.72,
    );
    camera.lookAt(target);
    _controls?.target.setValues(target.x, target.y, target.z);
    _controls?.update();
  }

  Future<void> _openFullscreen() async {
    await showGeneralDialog<void>(
      context: context,
      barrierDismissible: true,
      barrierLabel: 'Close 3D Studio',
      pageBuilder: (dialogContext, _, _) => Scaffold(
        backgroundColor: context.vinyasaPalette.background,
        appBar: AppBar(
          title: const Text('3D Studio'),
          actions: [
            IconButton(
              tooltip: 'Close fullscreen',
              onPressed: () => Navigator.of(dialogContext).pop(),
              icon: const Icon(Icons.close_fullscreen_rounded),
            ),
          ],
        ),
        body: SafeArea(
          minimum: const EdgeInsets.all(12),
          child: LandModelViewer(
            modelDownloadUrl: widget.modelDownloadUrl,
            boundary: widget.boundary,
            selectedPlotBoundary: widget.selectedPlotBoundary,
            highlightHeight: widget.highlightHeight,
          ),
        ),
      ),
      transitionBuilder: (context, animation, _, child) => FadeTransition(
        opacity: CurvedAnimation(parent: animation, curve: VinyasaMotion.curve),
        child: child,
      ),
    );
  }

  @override
  void dispose() {
    _controls?.dispose();
    _highlightGeometry?.dispose();
    _highlightMaterial?.dispose();
    for (final material in _clayMaterials.values) {
      material.dispose();
    }
    _threeJs.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: Stack(
        fit: StackFit.expand,
        children: [
          Container(
            color: palette.surface,
            key: ValueKey(_retryNumber),
            child: _threeJs.build(),
          ),
          if (_isLoading && _error == null)
            ColoredBox(
              color: palette.background.withValues(alpha: 0.9),
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    CircularProgressIndicator(),
                    SizedBox(height: 12),
                    Text(
                      'Downloading and rendering model...',
                      style: TextStyle(color: palette.foreground),
                    ),
                  ],
                ),
              ),
            ),
          if (_error != null)
            ColoredBox(
              color: palette.background.withValues(alpha: 0.94),
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.all(18),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        _error!,
                        textAlign: TextAlign.center,
                        style: TextStyle(color: palette.error),
                      ),
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed: _retry,
                        icon: const Icon(Icons.refresh),
                        label: const Text('Retry model download'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          if (_rendererReady && _error == null)
            Positioned(
              left: 8,
              top: 8,
              child: MediaQuery.sizeOf(context).width >= 760
                  ? Container(
                      padding: const EdgeInsets.all(3),
                      decoration: BoxDecoration(
                        color: palette.surface.withValues(alpha: 0.96),
                        borderRadius: BorderRadius.circular(VinyasaRadii.sm),
                        border: Border.all(
                          color: palette.outline.withValues(alpha: 0.55),
                        ),
                      ),
                      child: SegmentedButton<_ModelRenderMode>(
                        segments: const [
                          ButtonSegment(
                            value: _ModelRenderMode.clay,
                            label: Text('Architectural Clay'),
                          ),
                          ButtonSegment(
                            value: _ModelRenderMode.realistic,
                            label: Text('Realistic'),
                          ),
                          ButtonSegment(
                            value: _ModelRenderMode.wireframe,
                            label: Text('Wireframe'),
                          ),
                        ],
                        selected: {_renderMode},
                        showSelectedIcon: false,
                        onSelectionChanged: (selection) =>
                            _applyRenderMode(selection.first),
                      ),
                    )
                  : PopupMenuButton<_ModelRenderMode>(
                      tooltip: 'Rendering mode',
                      onSelected: _applyRenderMode,
                      itemBuilder: (context) => const [
                        PopupMenuItem(
                          value: _ModelRenderMode.realistic,
                          child: Text('Realistic'),
                        ),
                        PopupMenuItem(
                          value: _ModelRenderMode.clay,
                          child: Text('Architectural clay'),
                        ),
                        PopupMenuItem(
                          value: _ModelRenderMode.wireframe,
                          child: Text('Technical wireframe'),
                        ),
                      ],
                      child: IconButton.filledTonal(
                        tooltip: 'Rendering mode',
                        onPressed: null,
                        icon: const Icon(Icons.palette_outlined),
                      ),
                    ),
            ),
          if (_rendererReady &&
              _error == null &&
              MediaQuery.sizeOf(context).width >= 760)
            Positioned(
              left: 8,
              top: 62,
              bottom: 48,
              width: 164,
              child: Container(
                padding: const EdgeInsets.symmetric(vertical: 8),
                decoration: BoxDecoration(
                  color: palette.surface.withValues(alpha: 0.94),
                  borderRadius: BorderRadius.circular(VinyasaRadii.sm),
                  border: Border.all(
                    color: palette.outline.withValues(alpha: 0.55),
                  ),
                ),
                child: Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 10),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              'Layers',
                              style: Theme.of(context).textTheme.titleSmall,
                            ),
                          ),
                          IconButton(
                            tooltip: _layersVisible
                                ? 'Hide layer controls'
                                : 'Show layer controls',
                            visualDensity: VisualDensity.compact,
                            onPressed: () => setState(
                              () => _layersVisible = !_layersVisible,
                            ),
                            icon: Icon(
                              _layersVisible
                                  ? Icons.visibility_rounded
                                  : Icons.visibility_off_rounded,
                              size: 18,
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (_layersVisible)
                      Expanded(
                        child: SingleChildScrollView(child: _buildLayerRows()),
                      ),
                  ],
                ),
              ),
            ),
          if (_rendererReady &&
              _error == null &&
              MediaQuery.sizeOf(context).width < 760)
            Positioned(
              left: 8,
              top: 58,
              child: IconButton.filledTonal(
                tooltip: 'Show model layers',
                onPressed: _openMobileLayers,
                icon: const Icon(Icons.layers_outlined),
              ),
            ),
          if (_rendererReady && _error == null)
            Positioned(
              right: 8,
              top: 8,
              child: Container(
                padding: const EdgeInsets.all(4),
                decoration: BoxDecoration(
                  color: palette.surface.withValues(alpha: 0.96),
                  borderRadius: BorderRadius.circular(VinyasaRadii.sm),
                  border: Border.all(
                    color: palette.outline.withValues(alpha: 0.55),
                  ),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    IconButton(
                      tooltip: 'Zoom in',
                      onPressed: () => _zoom(.82),
                      icon: const Icon(Icons.add),
                    ),
                    IconButton(
                      tooltip: 'Zoom out',
                      onPressed: () => _zoom(1.22),
                      icon: const Icon(Icons.remove),
                    ),
                    IconButton(
                      tooltip: 'Aerial view',
                      onPressed: _setAerialView,
                      icon: const Icon(Icons.flight_outlined),
                    ),
                    IconButton(
                      tooltip: 'Perspective view',
                      onPressed: _setPerspectiveView,
                      icon: const Icon(Icons.view_in_ar_outlined),
                    ),
                    IconButton(
                      tooltip: 'Reset model view',
                      onPressed: _resetView,
                      icon: const Icon(Icons.center_focus_strong),
                    ),
                    IconButton(
                      tooltip: 'Fit model',
                      onPressed: _fitView,
                      icon: const Icon(Icons.fit_screen_rounded),
                    ),
                    IconButton(
                      tooltip: 'Fullscreen',
                      onPressed: _openFullscreen,
                      icon: const Icon(Icons.fullscreen_rounded),
                    ),
                  ],
                ),
              ),
            ),
          if (_rendererReady && _error == null)
            Positioned(
              left: 8,
              right: 8,
              bottom: 8,
              child: Container(
                height: 34,
                padding: const EdgeInsets.symmetric(horizontal: 10),
                decoration: BoxDecoration(
                  color: palette.surface.withValues(alpha: 0.94),
                  borderRadius: BorderRadius.circular(VinyasaRadii.sm),
                  border: Border.all(
                    color: palette.outline.withValues(alpha: 0.45),
                  ),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.check_circle_outline, size: 16),
                    const SizedBox(width: 7),
                    const Expanded(
                      child: Text(
                        'Model ready',
                        style: TextStyle(fontSize: 12),
                      ),
                    ),
                    Text(
                      'Orbit  •  Pan  •  Zoom',
                      style: TextStyle(
                        fontFamily: 'IBM Plex Mono',
                        fontSize: 10,
                        color: palette.secondaryText,
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

List<double> localMetresToGltfCoordinates(double x, double y, double height) =>
    [x, height, -y];

double modelCameraFitDistance({
  required double width,
  required double height,
  required double depth,
  required double aspectRatio,
}) {
  final halfWidth = (width.isFinite ? width.abs() : 0) / 2;
  final halfHeight = (height.isFinite ? height.abs() : 0) / 2;
  final halfDepth = (depth.isFinite ? depth.abs() : 0) / 2;
  final safeAspectRatio = aspectRatio.isFinite && aspectRatio > 0
      ? aspectRatio
      : 1.0;

  final depthExtent = (halfWidth + halfHeight + halfDepth) / math.sqrt(3);
  final horizontalExtent = (halfWidth + halfDepth) / math.sqrt(2);
  final verticalExtent =
      (halfWidth + 2 * halfHeight + halfDepth) / math.sqrt(6);
  final verticalHalfFov = 45 * math.pi / 360;
  final verticalTangent = math.tan(verticalHalfFov);
  final horizontalTangent = verticalTangent * safeAspectRatio;
  final fittedDistance =
      depthExtent +
      math.max(
        horizontalExtent / horizontalTangent,
        verticalExtent / verticalTangent,
      );
  return fittedDistance.isFinite && fittedDistance > 0
      ? fittedDistance * 1.12
      : 1.0;
}
