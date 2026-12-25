import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:three_js/three_js.dart' as three;

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';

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

      _threeJs.camera = camera;
      _threeJs.scene = scene;
      _sceneReady = true;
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
    setState(() {
      _controls = null;
      _retryNumber++;
      _createViewer();
    });
  }

  @override
  void dispose() {
    _controls?.dispose();
    _highlightGeometry?.dispose();
    _highlightMaterial?.dispose();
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
              right: 8,
              top: 8,
              child: IconButton.filledTonal(
                tooltip: 'Reset model view',
                onPressed: () {
                  _controls?.reset();
                  _controls?.update();
                },
                icon: const Icon(Icons.center_focus_strong),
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
