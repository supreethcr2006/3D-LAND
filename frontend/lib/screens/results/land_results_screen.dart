import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import 'model_viewer.dart';

enum _ViewportMode { masterplan, model }

class AnalysisCanvasGeometry {
  const AnalysisCanvasGeometry({
    required this.metricPoints,
    required this.screenPoints,
    required this.pixelsPerMeter,
  });

  final List<Offset> metricPoints;
  final List<Offset> screenPoints;
  final double pixelsPerMeter;

  static AnalysisCanvasGeometry fit(
    List<List<double>> vertices,
    Size size, {
    double padding = 32,
    bool geographicCoordinates = false,
  }) {
    final points = <Offset>[];
    for (final vertex in vertices) {
      if (vertex.length < 2 || !vertex[0].isFinite || !vertex[1].isFinite) {
        continue;
      }
      final point = Offset(vertex[0], vertex[1]);
      if (points.isEmpty || (points.last - point).distance > 1e-8) {
        points.add(point);
      }
    }
    if (points.length > 1 && (points.first - points.last).distance <= 1e-8) {
      points.removeLast();
    }
    if (geographicCoordinates && points.isNotEmpty) {
      final latitude =
          points.map((point) => point.dy).reduce((a, b) => a + b) /
          points.length;
      final longitude =
          points.map((point) => point.dx).reduce((a, b) => a + b) /
          points.length;
      final longitudeScale = 111320 * math.cos(latitude * math.pi / 180);
      for (var index = 0; index < points.length; index++) {
        final point = points[index];
        points[index] = Offset(
          (point.dx - longitude) * longitudeScale,
          (point.dy - latitude) * 111320,
        );
      }
    }
    if (points.isEmpty || size.isEmpty) {
      return AnalysisCanvasGeometry(
        metricPoints: List.unmodifiable(points),
        screenPoints: List.unmodifiable(points.map((_) => Offset.zero)),
        pixelsPerMeter: 0,
      );
    }

    final minX = points.map((point) => point.dx).reduce(math.min);
    final maxX = points.map((point) => point.dx).reduce(math.max);
    final minY = points.map((point) => point.dy).reduce(math.min);
    final maxY = points.map((point) => point.dy).reduce(math.max);
    final rangeX = maxX - minX;
    final rangeY = maxY - minY;
    final availableWidth = math.max(1.0, size.width - padding * 2);
    final availableHeight = math.max(1.0, size.height - padding * 2);
    final scale = math.min(
      availableWidth / math.max(rangeX, 1e-8),
      availableHeight / math.max(rangeY, 1e-8),
    );
    final offsetX = (size.width - rangeX * scale) / 2;
    final offsetY = (size.height - rangeY * scale) / 2;
    final screenPoints = points
        .map(
          (point) => Offset(
            offsetX + (point.dx - minX) * scale,
            offsetY + (maxY - point.dy) * scale,
          ),
        )
        .toList(growable: false);
    return AnalysisCanvasGeometry(
      metricPoints: List.unmodifiable(points),
      screenPoints: List.unmodifiable(screenPoints),
      pixelsPerMeter: scale,
    );
  }
}

class _AnalysisBoundaryPainter extends CustomPainter {
  const _AnalysisBoundaryPainter({
    required this.vertices,
    required this.palette,
  });

  final List<List<double>> vertices;
  final VinyasaPalette palette;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = palette.surface);
    if (size.isEmpty) return;

    final grid = Paint()
      ..color = palette.outline.withValues(alpha: .16)
      ..strokeWidth = .7;
    for (var i = 0; i <= 12; i++) {
      final x = size.width * i / 12;
      final y = size.height * i / 12;
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), grid);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }
    if (vertices.isEmpty) return;
    final geometry = AnalysisCanvasGeometry.fit(vertices, size, padding: 38);
    final points = geometry.screenPoints;
    if (points.length < 3) return;
    final path = Path()..moveTo(points.first.dx, points.first.dy);
    for (final point in points.skip(1)) {
      path.lineTo(point.dx, point.dy);
    }
    path.close();
    canvas.drawPath(
      path,
      Paint()
        ..color = palette.technicalHighlight.withValues(alpha: .14)
        ..style = PaintingStyle.fill,
    );
    canvas.drawPath(
      path,
      Paint()
        ..color = palette.technicalHighlight
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.2,
    );

    final center = points.reduce((a, b) => a + b) / points.length.toDouble();
    final occupiedLabels = <Rect>[];
    for (var i = 0; i < points.length; i++) {
      final point = points[i];
      final nextIndex = (i + 1) % points.length;
      final next = points[nextIndex];
      final edge = next - point;
      final edgeLengthMeters =
          (geometry.metricPoints[nextIndex] - geometry.metricPoints[i])
              .distance;
      final midpoint = (point + next) / 2;
      final outward = Offset(-edge.dy, edge.dx) / math.max(edge.distance, 1e-8);
      final candidateA = midpoint + outward * 1.0;
      final candidateB = midpoint - outward * 1.0;
      final labelDirection =
          (candidateA - center).distance >= (candidateB - center).distance
          ? outward
          : -outward;
      final dimension = TextPainter(
        text: TextSpan(
          text: '${edgeLengthMeters.toStringAsFixed(1)} m',
          style: TextStyle(
            color: palette.foreground,
            fontSize: 9,
            fontFamily: 'IBM Plex Mono',
            fontWeight: FontWeight.w600,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      Rect? dimensionRect;
      for (final distance in [18.0, -18.0, 30.0, -30.0]) {
        final offset = midpoint + outward * distance;
        final candidate = Rect.fromCenter(
          center: offset,
          width: dimension.width + 10,
          height: dimension.height + 6,
        );
        final inside =
            candidate.left >= 2 &&
            candidate.top >= 2 &&
            candidate.right <= size.width - 2 &&
            candidate.bottom <= size.height - 2;
        final avoidsVertices = points.every(
          (vertex) => !candidate.inflate(2).contains(vertex),
        );
        final avoidsLabels = occupiedLabels.every(
          (label) => !label.overlaps(candidate),
        );
        if (inside && avoidsVertices && avoidsLabels) {
          dimensionRect = candidate;
          break;
        }
      }
      if (dimensionRect != null) {
        canvas.drawRRect(
          RRect.fromRectAndRadius(dimensionRect, const Radius.circular(3)),
          Paint()..color = palette.surface,
        );
        dimension.paint(
          canvas,
          Offset(
            dimensionRect.center.dx - dimension.width / 2,
            dimensionRect.center.dy - dimension.height / 2,
          ),
        );
        occupiedLabels.add(dimensionRect);
      }

      canvas.drawCircle(point, 12, Paint()..color = palette.technicalHighlight);
      final tp = TextPainter(
        text: TextSpan(
          text: '${i + 1}',
          style: const TextStyle(
            color: Colors.white,
            fontSize: 11,
            fontWeight: FontWeight.w700,
            fontFamily: 'IBM Plex Mono',
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, point - Offset(tp.width / 2, tp.height / 2));
    }
    _drawScale(canvas, size, geometry);
  }

  void _drawScale(Canvas canvas, Size size, AnalysisCanvasGeometry geometry) {
    final scale = geometry.pixelsPerMeter;
    if (scale <= 0 || !scale.isFinite) return;
    final targetMeters = size.width * .24 / scale;
    if (targetMeters <= 0 || !targetMeters.isFinite) return;
    final exponent = math
        .pow(10, (math.log(targetMeters) / math.ln10).floor())
        .toDouble();
    final fraction = targetMeters / exponent;
    final distanceMeters =
        (fraction >= 5
            ? 5
            : fraction >= 2
            ? 2
            : 1) *
        exponent;
    final barWidth = distanceMeters * scale;
    final origin = Offset(18, size.height - 22);
    final paint = Paint()
      ..color = palette.foreground
      ..strokeWidth = 2;
    canvas.drawLine(origin, origin + Offset(barWidth, 0), paint);
    canvas.drawLine(
      origin - const Offset(0, 4),
      origin + const Offset(0, 4),
      paint,
    );
    canvas.drawLine(
      origin + Offset(barWidth, -4),
      origin + Offset(barWidth, 4),
      paint,
    );
    final label = TextPainter(
      text: TextSpan(
        text: '${_formatScaleDistance(distanceMeters)} m',
        style: TextStyle(
          color: palette.foreground,
          fontSize: 9,
          fontFamily: 'IBM Plex Mono',
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    label.paint(canvas, origin - Offset(0, label.height + 6));
  }

  String _formatScaleDistance(double distance) {
    if (distance >= 100) return distance.toStringAsFixed(0);
    if (distance >= 10) return distance.toStringAsFixed(0);
    return distance.toStringAsFixed(1).replaceFirst(RegExp(r'\.0$'), '');
  }

  @override
  bool shouldRepaint(covariant _AnalysisBoundaryPainter oldDelegate) =>
      oldDelegate.vertices != vertices || oldDelegate.palette != palette;
}

class _ResultTab extends StatelessWidget {
  const _ResultTab({required this.label, this.selected = false, this.onTap});

  final String label;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return InkWell(
      onTap: onTap,
      child: Container(
        height: 38,
        padding: const EdgeInsets.symmetric(horizontal: 14),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          border: Border(
            bottom: BorderSide(
              color: selected
                  ? Theme.of(context).colorScheme.primary
                  : Colors.transparent,
              width: 2,
            ),
          ),
        ),
        child: Text(
          label,
          style: Theme.of(context).textTheme.labelMedium?.copyWith(
            color: selected ? palette.foreground : palette.secondaryText,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
          ),
        ),
      ),
    );
  }
}

class LandResultsScreen extends StatefulWidget {
  const LandResultsScreen({
    required this.result,
    required this.coordinates,
    required this.requirements,
    this.apiService,
    super.key,
  });

  final LandGenerationResult result;
  final List<List<double>> coordinates;
  final LandPlanningRequirements requirements;
  final LandApiService? apiService;

  @override
  State<LandResultsScreen> createState() => _LandResultsScreenState();
}

class _LandResultsScreenState extends State<LandResultsScreen> {
  late LandGenerationResult _result = widget.result;
  late LandPlanningRequirements _requirements = widget.requirements;
  late Map<String, dynamic> _classification = widget.result.classification;
  final _plotWidthController = TextEditingController();
  final _plotLengthController = TextEditingController();
  final _roadWidthController = TextEditingController();
  final _setbackController = TextEditingController();
  final _openSpaceController = TextEditingController();
  final _requestedPlotCountController = TextEditingController();
  final _minimumPlotCountController = TextEditingController();
  final _maximumPlotCountController = TextEditingController();
  final _minimumPlotAreaController = TextEditingController();
  final _maximumPlotAreaController = TextEditingController();
  String _roadNetworkPreference = 'auto';
  String _orientation = 'auto';
  String _planningMode = 'automatic';
  String _optimizationObjective = 'balanced_development';
  bool _isRegenerating = false;
  bool _isApplyingAlternative = false;
  bool _isCheckingBackend = false;
  String? _error;
  String? _checksError;
  String? _selectedPlotId;
  bool _showLayoutEditor = false;
  Map<String, dynamic>? _planningValidation;
  Map<String, dynamic>? _comparison;
  Map<String, dynamic>? _recommendationPreview;
  List<Map<String, dynamic>> _backendAlternatives = const [];
  List<String> _topologyFailures = const [];
  String? _selectedAlternativeId;
  _ViewportMode _viewportMode = _ViewportMode.masterplan;
  String _activeResultSection = 'Analysis';

  LandApiService get _apiService =>
      widget.apiService ?? LandApiService.instance;

  @override
  void initState() {
    super.initState();
    _syncRequirementFields();
  }

  @override
  void dispose() {
    _plotWidthController.dispose();
    _plotLengthController.dispose();
    _roadWidthController.dispose();
    _setbackController.dispose();
    _openSpaceController.dispose();
    _requestedPlotCountController.dispose();
    _minimumPlotCountController.dispose();
    _maximumPlotCountController.dispose();
    _minimumPlotAreaController.dispose();
    _maximumPlotAreaController.dispose();
    super.dispose();
  }

  void _syncRequirementFields() {
    _plotWidthController.text = _formatRequirementNumber(
      _requirements.plotWidth,
    );
    _plotLengthController.text = _formatRequirementNumber(
      _requirements.plotLength,
    );
    _roadWidthController.text = _formatRequirementNumber(
      _requirements.roadWidth,
    );
    _setbackController.text = _formatRequirementNumber(
      _requirements.setbackDistance,
    );
    _openSpaceController.text = _formatRequirementNumber(
      _requirements.openSpacePercentage,
    );
    _requestedPlotCountController.text =
        _requirements.requestedPlotCount?.toString() ?? '';
    _minimumPlotCountController.text =
        _requirements.minimumPlotCount?.toString() ?? '';
    _maximumPlotCountController.text =
        _requirements.maximumPlotCount?.toString() ?? '';
    _minimumPlotAreaController.text = _formatOptionalRequirementNumber(
      _requirements.minPlotArea,
    );
    _maximumPlotAreaController.text = _formatOptionalRequirementNumber(
      _requirements.maxPlotArea,
    );
    _roadNetworkPreference = _requirements.roadNetworkPreference;
    _orientation = _requirements.preferredOrientation;
    _planningMode = _requirements.planningMode;
    _optimizationObjective = _requirements.optimizationObjective;
  }

  Future<void> _regenerate() async {
    final values = [
      _plotWidthController,
      _plotLengthController,
      _roadWidthController,
      _setbackController,
      _openSpaceController,
    ].map((controller) => double.tryParse(controller.text.trim())).toList();
    if (values.any((value) => value == null || !value.isFinite)) {
      setState(() => _error = 'Enter valid numeric planning requirements.');
      return;
    }
    if (values[0]! <= 0 ||
        values[1]! <= 0 ||
        values[2]! <= 0 ||
        values[3]! < 0 ||
        values[4]! < 0 ||
        values[4]! > 100) {
      setState(() {
        _error = 'Plot and road dimensions must be positive; setback must be non-negative and open space between 0 and 100%.';
      });
      return;
    }
    final requestedPlotCount = _parseOptionalInt(_requestedPlotCountController);
    final minimumPlotCount = _parseOptionalInt(_minimumPlotCountController);
    final maximumPlotCount = _parseOptionalInt(_maximumPlotCountController);
    final minPlotArea = _parseOptionalDouble(_minimumPlotAreaController);
    final maxPlotArea = _parseOptionalDouble(_maximumPlotAreaController);
    final countOrAreaHasInvalidText = [
      (_requestedPlotCountController, requestedPlotCount),
      (_minimumPlotCountController, minimumPlotCount),
      (_maximumPlotCountController, maximumPlotCount),
      (_minimumPlotAreaController, minPlotArea),
      (_maximumPlotAreaController, maxPlotArea),
    ].any((entry) => entry.$1.text.trim().isNotEmpty && entry.$2 == null);
    if (countOrAreaHasInvalidText ||
        [
          requestedPlotCount,
          minimumPlotCount,
          maximumPlotCount,
        ].any((value) => value != null && value < 1) ||
        (minPlotArea != null && minPlotArea < 0) ||
        (maxPlotArea != null && maxPlotArea < 0) ||
        (minimumPlotCount != null &&
            maximumPlotCount != null &&
            minimumPlotCount > maximumPlotCount) ||
        (minPlotArea != null &&
            maxPlotArea != null &&
            minPlotArea > maxPlotArea)) {
      setState(() {
        _error = 'Plot counts must be positive and minimum ranges must not exceed maximum ranges.';
      });
      return;
    }
    final planningConstraints = _requirements.planningConstraints == null
        ? <String, Object?>{'optimization_objective': _optimizationObjective}
        : (Map<String, Object?>.from(_requirements.planningConstraints!)
            ..['optimization_objective'] = _optimizationObjective);
    final requirements = LandPlanningRequirements(
      plotWidth: values[0]!,
      plotLength: values[1]!,
      roadWidth: values[2]!,
      setbackDistance: values[3]!,
      openSpacePercentage: values[4]!,
      roadNetworkPreference: _roadNetworkPreference,
      preferredOrientation: _orientation,
      planningMode: _planningMode,
      optimizationObjective: _optimizationObjective,
      extrusionHeight: _requirements.extrusionHeight,
      buildingHeight: _requirements.buildingHeight,
      requestedPlotCount: requestedPlotCount,
      landType: _requirements.landType,
      governmentRuleSet: _requirements.governmentRuleSet,
      planningArea: _requirements.planningArea,
      minimumPlotCount: minimumPlotCount,
      maximumPlotCount: maximumPlotCount,
      minPlotArea: minPlotArea,
      maxPlotArea: maxPlotArea,
      planningConstraints: planningConstraints,
    );
    setState(() {
      _isRegenerating = true;
      _error = null;
    });
    try {
      final updated = await _apiService.createLand(
        coordinates: widget.coordinates,
        name: _result.name,
        requirements: requirements,
        projectId: _result.projectId,
      );
      if (!mounted) return;
      setState(() {
        _result = updated;
        _requirements = requirements;
        _classification = updated.classification;
        _selectedPlotId = null;
        _planningValidation = null;
        _comparison = null;
        _recommendationPreview = null;
        _backendAlternatives = const [];
        _topologyFailures = const [];
        _selectedAlternativeId = null;
        _checksError = null;
      });
    } on LandApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (error) {
      if (mounted)
        setState(() => _error = 'Could not regenerate layout: $error');
    } finally {
      if (mounted) setState(() => _isRegenerating = false);
    }
  }

  Future<void> _customizeSelectedPlot() async {
    final plotId = _selectedPlotId;
    if (plotId == null) return;
    final plot = _result.plots.firstWhere(
      (item) => item['plot_id'] == plotId,
      orElse: () => const {},
    );
    if (plot.isEmpty) return;
    final widthController = TextEditingController(
      text: _formatNumber(plot['width']),
    );
    final lengthController = TextEditingController(
      text: _formatNumber(plot['length']),
    );
    var locked = false;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: Text('Customize $plotId'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: widthController,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Width (m)',
                  prefixIcon: Icon(Icons.straighten_rounded),
                ),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: lengthController,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Length (m)',
                  prefixIcon: Icon(Icons.straighten_rounded),
                ),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: locked,
                onChanged: (value) =>
                    setDialogState(() => locked = value ?? false),
                title: const Text('Lock customized geometry'),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Apply'),
            ),
          ],
        ),
      ),
    );
    final width = double.tryParse(widthController.text.trim());
    final length = double.tryParse(lengthController.text.trim());
    widthController.dispose();
    lengthController.dispose();
    if (confirmed != true || width == null || length == null) return;
    setState(() {
      _isRegenerating = true;
      _error = null;
    });
    try {
      final updated = await _apiService.customizeLayout(
        landBoundary: _result.boundary,
        layout: Map<String, dynamic>.from(_result.layout!),
        plotId: plotId,
        width: width,
        length: length,
        locked: locked,
        projectId: _result.projectId,
      );
      if (!mounted) return;
      setState(() {
        _result = updated;
        _requirements = _requirements;
        _classification = updated.classification;
      });
    } on LandApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (error) {
      if (mounted) setState(() => _error = 'Could not customize plot: $error');
    } finally {
      if (mounted) setState(() => _isRegenerating = false);
    }
  }

  Future<void> _generateMixedLayout() async {
    final smallWidth = TextEditingController(text: _plotWidthController.text);
    final smallLength = TextEditingController(text: _plotLengthController.text);
    final smallQuantity = TextEditingController(text: '2');
    final largeWidth = TextEditingController(
      text:
          (_requirements.plotWidth == null
                  ? 15
                  : (_requirements.plotWidth! * 1.25))
              .toStringAsFixed(1),
    );
    final largeLength = TextEditingController(text: _plotLengthController.text);
    final largeQuantity = TextEditingController(text: '2');
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Mixed plot categories'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text('Small plots'),
              const SizedBox(height: 8),
              TextField(
                controller: smallWidth,
                decoration: const InputDecoration(labelText: 'Width (m)'),
              ),
              TextField(
                controller: smallLength,
                decoration: const InputDecoration(labelText: 'Length (m)'),
              ),
              TextField(
                controller: smallQuantity,
                decoration: const InputDecoration(labelText: 'Quantity'),
              ),
              const SizedBox(height: 12),
              const Text('Large plots'),
              const SizedBox(height: 8),
              TextField(
                controller: largeWidth,
                decoration: const InputDecoration(labelText: 'Width (m)'),
              ),
              TextField(
                controller: largeLength,
                decoration: const InputDecoration(labelText: 'Length (m)'),
              ),
              TextField(
                controller: largeQuantity,
                decoration: const InputDecoration(labelText: 'Quantity'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Generate'),
          ),
        ],
      ),
    );
    final small = [
      double.tryParse(smallWidth.text.trim()),
      double.tryParse(smallLength.text.trim()),
      int.tryParse(smallQuantity.text.trim()),
    ];
    final large = [
      double.tryParse(largeWidth.text.trim()),
      double.tryParse(largeLength.text.trim()),
      int.tryParse(largeQuantity.text.trim()),
    ];
    for (final controller in [
      smallWidth,
      smallLength,
      smallQuantity,
      largeWidth,
      largeLength,
      largeQuantity,
    ]) {
      controller.dispose();
    }
    if (confirmed != true ||
        small.any((value) => value == null) ||
        large.any((value) => value == null))
      return;
    setState(() {
      _isRegenerating = true;
      _error = null;
    });
    try {
      final updated = await _apiService.generateMixedLayout(
        coordinates: widget.coordinates,
        categories: [
          MixedPlotCategory(
            name: 'Small',
            width: small[0]!.toDouble(),
            length: small[1]!.toDouble(),
            quantity: small[2]!.toInt(),
          ),
          MixedPlotCategory(
            name: 'Large',
            width: large[0]!.toDouble(),
            length: large[1]!.toDouble(),
            quantity: large[2]!.toInt(),
          ),
        ],
        roadWidth: double.tryParse(_roadWidthController.text.trim()) ?? 4,
        setbackDistance: double.tryParse(_setbackController.text.trim()) ?? 1,
        openSpacePercentage:
            double.tryParse(_openSpaceController.text.trim()) ?? 10,
        roadNetworkPreference: _roadNetworkPreference,
        preferredOrientation: _orientation,
        projectId: _result.projectId,
      );
      if (!mounted) return;
      setState(() {
        _result = updated;
        _selectedPlotId = null;
        _classification = updated.classification;
      });
    } on LandApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (error) {
      if (mounted)
        setState(() => _error = 'Could not generate mixed-size layout: $error');
    } finally {
      if (mounted) setState(() => _isRegenerating = false);
    }
  }

  Future<void> _runBackendChecks() async {
    final layout = _result.layout;
    if (layout == null) {
      setState(
        () => _checksError = 'The backend did not return a layout to validate.',
      );
      return;
    }

    final orientation =
        (layout['selected_orientation'] ??
                (layout['optimization_metrics']
                    as Map?)?['selected_orientation'])
            ?.toString();
    if (orientation != 'normal' && orientation != 'rotated') {
      setState(
        () => _checksError =
            'The backend layout is missing a supported selected orientation.',
      );
      return;
    }

    final alternateOrientation = orientation == 'normal' ? 'rotated' : 'normal';
    setState(() {
      _isCheckingBackend = true;
      _checksError = null;
    });

    try {
      final checks = await Future.wait<Map<String, dynamic>>([
        _apiService.classifyLand(coordinates: widget.coordinates),
        _apiService.validateLayout(
          landBoundary: _result.boundary,
          layout: Map<String, dynamic>.from(layout),
          planningConstraints: _requirements.planningConstraints,
        ),
        _apiService.recommendLayout(
          coordinates: widget.coordinates,
          name: _result.name,
          requirements: _requirements.copyWith(
            preferredOrientation: 'auto',
            roadNetworkPreference: 'auto',
          ),
          landId: 'preview-automatic',
        ),
        _apiService.recommendLayout(
          coordinates: widget.coordinates,
          name: _result.name,
          requirements: _requirements.copyWith(
            preferredOrientation: alternateOrientation,
          ),
          landId: 'preview-$alternateOrientation',
        ),
      ]);

      final automaticLayout = checks[2]['layout'];
      final alternateLayout = checks[3]['layout'];
      if (automaticLayout is! Map || alternateLayout is! Map) {
        throw const FormatException(
          'The backend recommendation response did not contain layout geometry.',
        );
      }

      final topologyFailures = <String>[];
      final topologyLayouts = <Map<String, dynamic>>[];
      final automaticCandidates = checks[2]['candidate_alternatives'];
      final hasAutomaticNetworkLayouts =
          automaticCandidates is List &&
          automaticCandidates.any(
            (candidate) => candidate is Map && candidate['layout'] is Map,
          );
      if (_requirements.planningMode == 'professional' ||
          (!hasAutomaticNetworkLayouts &&
              _roadNetworkConfiguration(layout) != null)) {
        const preferences = ['adaptive', 'spine', 'grid', 'branching', 'loop'];
        final topologyResponses = await Future.wait(
          preferences.map((preference) async {
            try {
              return await _apiService.recommendLayout(
                coordinates: widget.coordinates,
                name: _result.name,
                requirements: _requirements.copyWith(
                  preferredOrientation: 'auto',
                  roadNetworkPreference: preference,
                ),
                landId: 'preview-network-$preference',
              );
            } on LandApiException catch (error) {
              topologyFailures.add(
                '${preference.replaceAll('_', ' ')}: ${error.message}',
              );
              return null;
            }
          }),
        );
        for (var index = 0; index < topologyResponses.length; index++) {
          final response = topologyResponses[index];
          final candidate = response?['layout'];
          if (candidate is Map) {
            topologyLayouts.add(Map<String, dynamic>.from(candidate));
          } else if (response != null) {
            topologyFailures.add(
              '${preferences[index]}: backend response contained no layout geometry.',
            );
          }
        }
      }

      final currentId = _result.layoutId ?? 'generated-${_result.landId}';
      final currentLayout = Map<String, dynamic>.from(layout)
        ..['layout_id'] = currentId;
      final comparisonLayouts = <Map<String, dynamic>>[];
      final seenConfigurations = <String>{};
      void addComparisonLayout(Map<String, dynamic> candidate, String id) {
        final option = Map<String, dynamic>.from(candidate)..['layout_id'] = id;
        final configuration = _roadNetworkConfiguration(option);
        if (configuration != null && !seenConfigurations.add(configuration)) {
          return;
        }
        comparisonLayouts.add(option);
      }

      addComparisonLayout(currentLayout, currentId);
      addComparisonLayout(
        Map<String, dynamic>.from(automaticLayout),
        'alternative-auto',
      );
      if (automaticCandidates is List) {
        for (var index = 0; index < automaticCandidates.length; index++) {
          final candidate = automaticCandidates[index];
          final candidateLayout = candidate is Map ? candidate['layout'] : null;
          if (candidateLayout is Map) {
            final configuration = _roadNetworkConfiguration(
              Map<String, dynamic>.from(candidateLayout),
            );
            addComparisonLayout(
              Map<String, dynamic>.from(candidateLayout),
              'network-${configuration ?? index}-${index + 1}',
            );
          }
        }
      }
      for (var index = 0; index < topologyLayouts.length; index++) {
        final candidate = topologyLayouts[index];
        final configuration = _roadNetworkConfiguration(candidate);
        addComparisonLayout(
          candidate,
          'network-${configuration ?? index}-${index + 1}',
        );
      }
      addComparisonLayout(
        Map<String, dynamic>.from(alternateLayout),
        'alternative-$alternateOrientation',
      );

      final comparison = await _apiService.compareLayouts(
        landBoundary: _result.boundary,
        layouts: comparisonLayouts,
        planningConstraints: _requirements.planningConstraints,
      );
      if (!mounted) return;
      setState(() {
        _classification = checks[0];
        _planningValidation = checks[1];
        _comparison = comparison;
        _backendAlternatives = comparisonLayouts;
        _topologyFailures = topologyFailures;
        _selectedAlternativeId = comparison['recommended_layout_id'] is String
            ? comparison['recommended_layout_id'] as String
            : currentId;
        final automaticRecommendation = automaticLayout['ml_recommendation'];
        _recommendationPreview = automaticRecommendation is Map
            ? Map<String, dynamic>.from(automaticRecommendation)
            : null;
      });
    } on LandApiException catch (error) {
      if (mounted) setState(() => _checksError = error.message);
    } catch (error) {
      if (mounted)
        setState(() => _checksError = 'Backend checks failed: $error');
    } finally {
      if (mounted) setState(() => _isCheckingBackend = false);
    }
  }

  String? _alternativeOrientation(Map<String, dynamic> layout) {
    final metrics = layout['optimization_metrics'];
    final value =
        layout['selected_orientation'] ??
        (metrics is Map ? metrics['selected_orientation'] : null) ??
        layout['orientation'];
    return switch (value?.toString()) {
      'auto' => 'auto',
      'normal' => 'normal',
      'rotated' => 'rotated',
      _ => null,
    };
  }

  String? _alternativeRoadNetworkPreference(Map<String, dynamic> layout) {
    const supported = {'adaptive', 'spine', 'grid', 'branching', 'loop'};
    final network = layout['road_network'];
    if (network is! Map) return null;
    final preference = network['preference']?.toString();
    if (preference != null && supported.contains(preference)) {
      return preference;
    }
    final configuration = network['configuration']?.toString();
    return configuration != null && supported.contains(configuration)
        ? configuration
        : null;
  }

  Future<void> _applySelectedAlternative(String selectedId) async {
    if (_isApplyingAlternative || _isRegenerating) return;
    Map<String, dynamic>? selectedLayout;
    for (final alternative in _backendAlternatives) {
      if (alternative['layout_id']?.toString() == selectedId) {
        selectedLayout = alternative;
        break;
      }
    }
    if (selectedLayout == null) {
      setState(
        () => _checksError = 'The selected layout is no longer available.',
      );
      return;
    }

    setState(() {
      _isApplyingAlternative = true;
      _checksError = null;
    });
    try {
      final currentLayoutId = _result.layoutId ?? 'generated-${_result.landId}';
      if (selectedId == currentLayoutId &&
          _result.projectId != null &&
          _result.layoutId != null) {
        await _apiService.selectProjectLayout(
          projectId: _result.projectId!,
          layoutId: _result.layoutId!,
        );
        if (!mounted) return;
        setState(() {
          _selectedAlternativeId = selectedId;
          _activeResultSection = '2D Masterplan';
          _viewportMode = _ViewportMode.masterplan;
        });
      } else {
        final orientation = _alternativeOrientation(selectedLayout);
        if (orientation == null) {
          throw const FormatException(
            'The selected layout has no supported orientation.',
          );
        }
        final requirements = _requirements.copyWith(
          preferredOrientation: orientation,
          roadNetworkPreference:
              _alternativeRoadNetworkPreference(selectedLayout) ??
              _requirements.roadNetworkPreference,
        );
        final updated = await _apiService.createLand(
          coordinates: widget.coordinates,
          name: _result.name,
          requirements: requirements,
          projectId: _result.projectId,
        );
        if (!mounted) return;
        setState(() {
          _result = updated;
          _requirements = requirements;
          _classification = updated.classification;
          _selectedPlotId = null;
          _planningValidation = null;
          _comparison = null;
          _recommendationPreview = null;
          _backendAlternatives = const [];
          _topologyFailures = const [];
          _selectedAlternativeId = updated.layoutId;
          _checksError = null;
          _activeResultSection = '2D Masterplan';
          _viewportMode = _ViewportMode.masterplan;
          _syncRequirementFields();
        });
      }
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Selected layout saved and 2D/3D views refreshed.'),
        ),
      );
    } on LandApiException catch (error) {
      if (mounted) setState(() => _checksError = error.message);
    } catch (error) {
      if (mounted) {
        setState(
          () => _checksError = 'Could not apply the selected layout: $error',
        );
      }
    } finally {
      if (mounted) setState(() => _isApplyingAlternative = false);
    }
  }

  List<List<double>> get _analysisVertices {
    final vertices = <List<double>>[];
    for (final point in _result.boundary) {
      if (point.length < 2) continue;
      if (vertices.isNotEmpty &&
          (vertices.last[0] - point[0]).abs() < 1e-9 &&
          (vertices.last[1] - point[1]).abs() < 1e-9) {
        continue;
      }
      vertices.add([point[0], point[1]]);
    }
    if (vertices.length > 1 &&
        (vertices.first[0] - vertices.last[0]).abs() < 1e-9 &&
        (vertices.first[1] - vertices.last[1]).abs() < 1e-9) {
      vertices.removeLast();
    }
    return vertices;
  }

  Widget _analysisMetric(
    VinyasaPalette palette,
    String label,
    String value, {
    IconData? icon,
  }) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: palette.outline.withValues(alpha: .5)),
        ),
      ),
      child: Row(
        children: [
          if (icon != null) ...[
            Icon(icon, size: 17, color: palette.technicalHighlight),
            const SizedBox(width: 10),
          ],
          Expanded(
            child: Text(
              label,
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
          ),
          Flexible(
            child: Text(
              value,
              textAlign: TextAlign.right,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontWeight: FontWeight.w700,
                fontFamily: 'IBM Plex Mono',
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildAnalysisView(VinyasaPalette palette) {
    final vertices = _analysisVertices;
    final edgeLengths = <double>[];
    for (var i = 0; i < vertices.length; i++) {
      final next = vertices[(i + 1) % vertices.length];
      final dx = next[0] - vertices[i][0];
      final dy = next[1] - vertices[i][1];
      edgeLengths.add(
        dx * dx + dy * dy < 0 ? 0 : (math.sqrt(dx * dx + dy * dy)),
      );
    }
    final average = edgeLengths.isEmpty
        ? null
        : edgeLengths.reduce((a, b) => a + b) / edgeLengths.length;
    final longest = edgeLengths.isEmpty ? null : edgeLengths.reduce(math.max);
    final shortest = edgeLengths.isEmpty ? null : edgeLengths.reduce(math.min);
    final classificationText =
        _classification['shape']?.toString() ??
        _classification['classification']?.toString() ??
        'Not provided';

    return LayoutBuilder(
      builder: (context, constraints) {
        final desktop = constraints.maxWidth >= 900;
        final canvas = Container(
          key: const ValueKey('analysis-boundary-canvas'),
          height: desktop ? 520 : 360,
          decoration: BoxDecoration(
            color: const Color(0xFF171D23),
            border: Border.all(color: palette.outline),
          ),
          child: CustomPaint(
            painter: _AnalysisBoundaryPainter(
              vertices: vertices,
              palette: palette,
            ),
          ),
        );
        final metrics = Container(
          width: desktop ? 300 : double.infinity,
          decoration: BoxDecoration(
            color: palette.surface,
            border: Border.all(color: palette.outline),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(14, 14, 14, 10),
                child: Text(
                  'Measurements',
                  style: TextStyle(
                    color: palette.foreground,
                    fontSize: 16,
                    fontFamily: 'Georgia',
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              _analysisMetric(
                palette,
                'Land area',
                '${_formatNumber(_result.area)} m²',
                icon: Icons.square_foot,
              ),
              _analysisMetric(
                palette,
                'Perimeter',
                '${_formatNumber(_result.perimeter)} m',
                icon: Icons.straighten,
              ),
              _analysisMetric(
                palette,
                'Shape',
                classificationText,
                icon: Icons.category_outlined,
              ),
              _analysisMetric(
                palette,
                'Geometry',
                _planningValidation == null
                    ? 'Not validated'
                    : (_planningValidation!['valid'] == true
                          ? 'Validated'
                          : 'Invalid boundary'),
                icon: Icons.check_circle_outline,
              ),
              _analysisMetric(
                palette,
                'Boundary points',
                '${vertices.length}',
                icon: Icons.place_outlined,
              ),
            ],
          ),
        );
        return SingleChildScrollView(
          padding: EdgeInsets.all(desktop ? 24 : 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Site analysis',
                style: TextStyle(
                  color: palette.foreground,
                  fontFamily: 'Georgia',
                  fontSize: desktop ? 34 : 28,
                  height: 1,
                ),
              ),
              const SizedBox(height: 18),
              if (desktop)
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: canvas),
                    const SizedBox(width: 14),
                    metrics,
                  ],
                )
              else ...[
                canvas,
                const SizedBox(height: 12),
                metrics,
              ],
              const SizedBox(height: 14),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: palette.surface,
                  border: Border.all(color: palette.outline),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Geometry summary',
                      style: TextStyle(
                        color: palette.foreground,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 28,
                      runSpacing: 10,
                      children: [
                        _summaryValue(
                          palette,
                          'Vertices',
                          '${vertices.length}',
                        ),
                        _summaryValue(
                          palette,
                          'Edges',
                          '${edgeLengths.length}',
                        ),
                        if (average != null)
                          _summaryValue(
                            palette,
                            'Average edge',
                            '${average.toStringAsFixed(2)} m',
                          ),
                        if (longest != null)
                          _summaryValue(
                            palette,
                            'Longest',
                            '${longest.toStringAsFixed(2)} m',
                          ),
                        if (shortest != null)
                          _summaryValue(
                            palette,
                            'Shortest',
                            '${shortest.toStringAsFixed(2)} m',
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              if (_showLayoutEditor) ...[
                _layoutEditor(palette),
                const SizedBox(height: 14),
              ],
              ExpansionTile(
                key: const ValueKey('technical-details'),
                initiallyExpanded: false,
                title: const Text('Technical details'),
                subtitle: const Text(
                  'Measurements, validation, plots and infrastructure',
                ),
                children: [
                  _sectionTitle('Technical summary'),
                  const SizedBox(height: 8),
                  _measurementCard(
                    'Land area',
                    '${_result.area.toStringAsFixed(2)} m²',
                  ),
                  _measurementCard(
                    'Land perimeter',
                    '${_result.perimeter.toStringAsFixed(2)} m',
                  ),
                  _measurementCard('Generated plots', '${_result.totalPlots}'),
                  const SizedBox(height: 10),
                  ..._result.plots.map(_plotCard),
                ],
              ),
              const SizedBox(height: 14),
              Align(
                alignment: Alignment.centerRight,
                child: ElevatedButton.icon(
                  onPressed: () =>
                      setState(() => _activeResultSection = 'Planning'),
                  icon: const Icon(Icons.arrow_forward),
                  label: const Text('Continue to recommendations'),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _summaryValue(VinyasaPalette palette, String label, String value) {
    return SizedBox(
      width: 150,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(color: palette.secondaryText, fontSize: 10),
          ),
          const SizedBox(height: 3),
          Text(
            value,
            style: TextStyle(
              color: palette.foreground,
              fontFamily: 'IBM Plex Mono',
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }

  String _formatRequirementNumber(num? value) {
    if (value == null) return '';
    return value == value.roundToDouble()
        ? value.toStringAsFixed(0)
        : value.toStringAsFixed(2);
  }

  String _formatOptionalRequirementNumber(num? value) =>
      value == null ? '' : _formatRequirementNumber(value);

  int? _parseOptionalInt(TextEditingController controller) {
    final text = controller.text.trim();
    return text.isEmpty ? null : int.tryParse(text);
  }

  double? _parseOptionalDouble(TextEditingController controller) {
    final text = controller.text.trim();
    return text.isEmpty ? null : double.tryParse(text);
  }

  Widget _buildIntelligenceView(
    VinyasaPalette palette, {
    bool comparisonOnly = false,
  }) {
    final recommendedId = _comparison?['recommended_layout_id']?.toString();
    final alternatives = _backendAlternatives;
    final recommendedLayoutId =
        alternatives.any(
          (item) => item['layout_id']?.toString() == recommendedId,
        )
        ? recommendedId
        : null;
    final selectedIdCandidate = _selectedAlternativeId;
    final selectedId =
        alternatives.any(
          (item) => item['layout_id']?.toString() == selectedIdCandidate,
        )
        ? selectedIdCandidate
        : (recommendedLayoutId ??
              (alternatives.isNotEmpty
                  ? alternatives.first['layout_id']?.toString()
                  : null));
    final recommendedDescription = _alternativeDescription(
      alternatives,
      recommendedLayoutId,
    );
    final selectedDescription = _alternativeDescription(
      alternatives,
      selectedId,
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final desktop = constraints.maxWidth >= 980;
        final comparisonCardWidth = desktop
            ? ((constraints.maxWidth - 300 - 14 - 72) / 3)
                  .clamp(180.0, 240.0)
                  .toDouble()
            : 220.0;
        final cards = _viewportMode == _ViewportMode.model
            ? Container(
                key: const ValueKey('intelligence-3d-preview'),
                height: desktop ? 410 : 300,
                decoration: BoxDecoration(
                  color: palette.elevatedSurface,
                  border: Border.all(color: palette.outline),
                ),
                child: _result.modelDownloadUrl.trim().isEmpty
                    ? Center(
                        child: Text(
                          'No 3D model is available for this result.',
                          style: TextStyle(color: palette.secondaryText),
                        ),
                      )
                    : Stack(
                        fit: StackFit.expand,
                        children: [
                          LandModelViewer(
                            key: ValueKey(
                              '${_result.projectId}|${_result.layoutId}|${_result.layoutVersion}|${_result.modelDownloadUrl}',
                            ),
                            modelDownloadUrl: _result.modelDownloadUrl,
                            boundary: _result.boundary,
                            selectedPlotBoundary: _selectedPlotBoundary,
                            highlightHeight:
                                ((_result.layout?['extrusion_height'] as num?)
                                        ?.toDouble() ??
                                    0.5) +
                                0.01,
                          ),
                          Positioned(
                            left: 12,
                            top: 12,
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 10,
                                vertical: 6,
                              ),
                              color: const Color(0xCC0F1318),
                              child: const Text(
                                'Current generated model',
                                style: TextStyle(fontSize: 11),
                              ),
                            ),
                          ),
                        ],
                      ),
              )
            : alternatives.isEmpty
            ? Container(
                key: const ValueKey('intelligence-2d-preview'),
                constraints: const BoxConstraints(minHeight: 360),
                padding: const EdgeInsets.all(24),
                decoration: BoxDecoration(
                  color: palette.elevatedSurface,
                  border: Border.all(color: palette.outline),
                ),
                child: Column(
                  key: const ValueKey('intelligence-ready-state'),
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      Icons.compare_arrows_rounded,
                      size: 34,
                      color: palette.secondaryText,
                    ),
                    const SizedBox(height: 14),
                    const Text(
                      'Backend alternatives are ready to compare',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontFamily: 'Georgia',
                        fontSize: 20,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Fetch classification, validation and layout recommendations from the existing backend.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: palette.secondaryText,
                        fontSize: 13,
                      ),
                    ),
                    const SizedBox(height: 16),
                    ElevatedButton.icon(
                      key: const ValueKey('fetch-intelligence-button'),
                      onPressed: _isCheckingBackend ? null : _runBackendChecks,
                      icon: _isCheckingBackend
                          ? const SizedBox.square(
                              dimension: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.cloud_download_outlined),
                      label: Text(
                        _isCheckingBackend
                            ? 'Checking backend'
                            : 'Fetch alternatives',
                      ),
                    ),
                  ],
                ),
              )
            : SizedBox(
                key: const ValueKey('intelligence-2d-preview'),
                height: desktop ? 410 : 300,
                child: RadioGroup<String>(
                  groupValue: selectedId,
                  onChanged: (value) {
                    if (value != null) {
                      setState(() => _selectedAlternativeId = value);
                    }
                  },
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: alternatives.length,
                    separatorBuilder: (_, __) => const SizedBox(width: 12),
                    itemBuilder: (context, index) {
                      final layout = alternatives[index];
                      final id =
                          layout['layout_id']?.toString() ??
                          'Layout ${index + 1}';
                      final isRecommended = id == recommendedLayoutId;
                      final isSelected = id == selectedId;
                      final alternativeResult = LandGenerationResult(
                        area: _result.area,
                        perimeter: _result.perimeter,
                        boundary: _result.boundary,
                        landId: _result.landId,
                        name: _result.name,
                        modelDownloadUrl: _result.modelDownloadUrl,
                        classification: _classification,
                        layout: layout,
                        projectId: _result.projectId,
                        layoutId: id,
                        layoutVersion: _result.layoutVersion,
                      );
                      return InkWell(
                        onTap: () =>
                            setState(() => _selectedAlternativeId = id),
                        child: Container(
                          key: ValueKey('intelligence-layout-$index'),
                          width: comparisonCardWidth,
                          decoration: BoxDecoration(
                            color: palette.elevatedSurface,
                            border: Border.all(
                              color: isSelected
                                  ? Theme.of(context).colorScheme.primary
                                  : palette.outline,
                              width: isSelected ? 2 : 1,
                            ),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Padding(
                                padding: const EdgeInsets.only(
                                  left: 12,
                                  right: 4,
                                ),
                                child: Row(
                                  mainAxisAlignment:
                                      MainAxisAlignment.spaceBetween,
                                  children: [
                                    if (isRecommended)
                                      const Text(
                                        'Recommended',
                                        style: TextStyle(
                                          fontFamily: 'IBM Plex Mono',
                                          fontSize: 11,
                                          fontWeight: FontWeight.w700,
                                        ),
                                      )
                                    else
                                      const SizedBox.shrink(),
                                    Radio<String>(
                                      key: ValueKey('select-layout-$index'),
                                      value: id,
                                      materialTapTargetSize:
                                          MaterialTapTargetSize.shrinkWrap,
                                      visualDensity: VisualDensity.compact,
                                    ),
                                  ],
                                ),
                              ),
                              Expanded(
                                child: _LayoutBlueprint(
                                  result: alternativeResult,
                                  selectedPlotId: null,
                                  onPlotSelected: (_) {},
                                ),
                              ),
                              Padding(
                                padding: const EdgeInsets.all(12),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Plan ${String.fromCharCode(65 + index)}',
                                      style: const TextStyle(
                                        fontFamily: 'Georgia',
                                        fontSize: 17,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                    const SizedBox(height: 3),
                                    Text(
                                      _layoutOrientation(layout, index),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        color: palette.secondaryText,
                                        fontSize: 12,
                                      ),
                                    ),
                                    const SizedBox(height: 3),
                                    Text(
                                      _roadNetworkDescription(layout),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        color: palette.secondaryText,
                                        fontSize: 11,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ),
              );

        final rightPanel = Container(
          width: desktop ? 300 : double.infinity,
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            color: palette.elevatedSurface,
            border: Border.all(color: palette.outline),
          ),
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  comparisonOnly
                      ? 'Selected comparison plan'
                      : 'Layout recommendation',
                  style: TextStyle(
                    fontFamily: 'Georgia',
                    fontSize: 20,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 12),
                Text(
                  'Recommended: $recommendedDescription',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 6),
                Text(
                  'Selected: $selectedDescription',
                  style: TextStyle(color: palette.secondaryText, fontSize: 12),
                ),
                for (final failure in _topologyFailures)
                  _validationMessage(
                    'Topology alternative unavailable: $failure',
                  ),
                if (alternatives.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(
                    'Applying a plan saves a project revision and refreshes its geometry and GLB.',
                    style: TextStyle(
                      color: palette.secondaryText,
                      fontSize: 11,
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton.icon(
                      key: const ValueKey('apply-selected-layout-button'),
                      onPressed:
                          _isApplyingAlternative ||
                              _isRegenerating ||
                              selectedId == null
                          ? null
                          : () => _applySelectedAlternative(selectedId),
                      icon: _isApplyingAlternative
                          ? const SizedBox.square(
                              dimension: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.check_circle_outline),
                      label: Text(
                        _isApplyingAlternative
                            ? 'Saving selected plan'
                            : 'Apply selected layout',
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 18),
                Text(
                  'Planning constraints',
                  style: TextStyle(
                    color: palette.foreground,
                    fontFamily: 'Georgia',
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 8),
                _intelligenceConstraint(
                  palette,
                  Icons.square_foot,
                  'Plot width',
                  '${_formatRequirementNumber(_requirements.plotWidth)} m',
                ),
                _intelligenceConstraint(
                  palette,
                  Icons.straighten,
                  'Plot length',
                  '${_formatRequirementNumber(_requirements.plotLength)} m',
                ),
                _intelligenceConstraint(
                  palette,
                  Icons.route,
                  'Road width',
                  '${_formatRequirementNumber(_requirements.roadWidth)} m',
                ),
                _intelligenceConstraint(
                  palette,
                  Icons.crop_free,
                  'Setback',
                  '${_formatRequirementNumber(_requirements.setbackDistance)} m',
                ),
                _intelligenceConstraint(
                  palette,
                  Icons.park_outlined,
                  'Open space',
                  '${_formatRequirementNumber(_requirements.openSpacePercentage)}%',
                ),
                const SizedBox(height: 14),
                if (_checksError != null)
                  _errorCard(_checksError!, onRetry: _runBackendChecks),
                if (_checksError == null &&
                    _comparison?['recommendation_reasons'] is List) ...[
                  const Text(
                    'Why this recommendation?',
                    style: TextStyle(
                      fontFamily: 'Georgia',
                      fontSize: 17,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 6),
                  for (final reason
                      in (_comparison!['recommendation_reasons'] as List)
                          .whereType<String>())
                    Padding(
                      padding: const EdgeInsets.only(bottom: 5),
                      child: Text(
                        reason,
                        style: TextStyle(
                          color: palette.secondaryText,
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                    ),
                ],
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton(
                    onPressed: () =>
                        setState(() => _activeResultSection = 'Planning'),
                    child: const Text('Continue to planning'),
                  ),
                ),
              ],
            ),
          ),
        );

        return SingleChildScrollView(
          padding: EdgeInsets.all(desktop ? 24 : 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                comparisonOnly ? 'Layout Comparison' : 'VINYASA Intelligence',
                style: TextStyle(
                  color: palette.foreground,
                  fontFamily: 'Georgia',
                  fontSize: desktop ? 42 : 32,
                  height: 1,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                comparisonOnly
                    ? 'Compare independently validated plans and apply the chosen geometry to the saved project.'
                    : 'AI-guided layout alternatives with a recommendation based on site context and planning constraints.',
                style: TextStyle(
                  color: palette.secondaryText,
                  fontSize: desktop ? 14 : 12,
                ),
              ),
              const SizedBox(height: 18),
              Container(
                height: 44,
                decoration: BoxDecoration(
                  border: Border.all(color: palette.outline),
                ),
                child: Row(
                  children: [
                    const SizedBox(width: 12),
                    Text(
                      'View',
                      style: TextStyle(
                        color: palette.secondaryText,
                        fontSize: 12,
                      ),
                    ),
                    const SizedBox(width: 12),
                    _ResultTab(
                      label: '2D plans',
                      selected: _viewportMode == _ViewportMode.masterplan,
                      onTap: () => setState(
                        () => _viewportMode = _ViewportMode.masterplan,
                      ),
                    ),
                    _ResultTab(
                      label: '3D preview',
                      selected: _viewportMode == _ViewportMode.model,
                      onTap: () =>
                          setState(() => _viewportMode = _ViewportMode.model),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 14),
              if (desktop)
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: cards),
                    const SizedBox(width: 14),
                    SizedBox(height: 410, child: rightPanel),
                  ],
                )
              else ...[
                cards,
                const SizedBox(height: 14),
                rightPanel,
              ],
            ],
          ),
        );
      },
    );
  }

  String _alternativeDescription(
    List<Map<String, dynamic>> alternatives,
    String? id,
  ) {
    final index = alternatives.indexWhere(
      (item) => item['layout_id']?.toString() == id,
    );
    if (index < 0) return 'Not available';
    return 'Plan ${String.fromCharCode(65 + index)} · '
        '${_layoutOrientation(alternatives[index], index)}';
  }

  String _layoutOrientation(Map<String, dynamic> layout, int index) {
    final metrics = layout['optimization_metrics'];
    final value =
        layout['preferred_orientation'] ??
        layout['selected_orientation'] ??
        (metrics is Map ? metrics['selected_orientation'] : null) ??
        layout['orientation'];
    return switch (value?.toString()) {
      'auto' => 'Automatic orientation',
      'normal' => 'Normal orientation',
      'rotated' => 'Rotated orientation',
      final orientation? => orientation.replaceAll('_', ' '),
      null => index == 0 ? 'Current layout' : 'Backend alternative',
    };
  }

  String? _roadNetworkConfiguration(Map<String, dynamic> layout) {
    final network = layout['road_network'];
    if (network is! Map) return null;
    final configuration = network['configuration']?.toString();
    return configuration == null || configuration.isEmpty
        ? null
        : configuration;
  }

  String _roadNetworkDescription(Map<String, dynamic> layout) {
    final configuration = _roadNetworkConfiguration(layout);
    final network = layout['road_network'];
    if (configuration == null || network is! Map) {
      return 'Road network unavailable';
    }
    final segments = network['segments'];
    final segmentCount = segments is List ? segments.length : 0;
    return '${configuration.replaceAll('_', ' ')} network · '
        '$segmentCount connected road segments';
  }

  Widget _intelligenceConstraint(
    VinyasaPalette palette,
    IconData icon,
    String label,
    String value,
  ) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 9),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: palette.outline.withValues(alpha: .5)),
        ),
      ),
      child: Row(
        children: [
          Icon(icon, size: 16, color: palette.secondaryText),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              label,
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
          ),
          Text(value, style: const TextStyle(fontSize: 12)),
        ],
      ),
    );
  }

  Widget _buildPlanningView(VinyasaPalette palette) {
    double? liveValue(TextEditingController controller) =>
        double.tryParse(controller.text.trim());

    return LayoutBuilder(
      builder: (context, constraints) {
        final desktop = constraints.maxWidth >= 980;
        final fields = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              key: const ValueKey('planning-mode-selector'),
              decoration: BoxDecoration(
                border: Border.all(color: palette.outline),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: InkWell(
                      onTap: _isRegenerating
                          ? null
                          : () => setState(() => _planningMode = 'automatic'),
                      child: Container(
                        height: 44,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: _planningMode == 'automatic'
                              ? palette.surface
                              : Colors.transparent,
                        ),
                        child: const Text('Automatic'),
                      ),
                    ),
                  ),
                  Expanded(
                    child: InkWell(
                      onTap: _isRegenerating
                          ? null
                          : () =>
                                setState(() => _planningMode = 'professional'),
                      child: Container(
                        height: 44,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: _planningMode == 'professional'
                              ? palette.surface
                              : Colors.transparent,
                        ),
                        child: const Text('Professional'),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            Text(
              'Optimization objective',
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
            const SizedBox(height: 6),
            DropdownButtonFormField<String>(
              key: const ValueKey('planning-objective-field'),
              value: _optimizationObjective,
              isExpanded: true,
              decoration: const InputDecoration(
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: const [
                DropdownMenuItem(
                  value: 'balanced_development',
                  child: Text('Balanced development'),
                ),
                DropdownMenuItem(
                  value: 'maximum_utilization',
                  child: Text('Maximum utilization'),
                ),
                DropdownMenuItem(
                  value: 'green_development',
                  child: Text('Green development'),
                ),
                DropdownMenuItem(
                  value: 'premium_residential',
                  child: Text('Premium residential'),
                ),
              ],
              onChanged: _isRegenerating
                  ? null
                  : (value) {
                      if (value != null) {
                        setState(() => _optimizationObjective = value);
                      }
                    },
            ),
            const SizedBox(height: 12),
            _planningField('Plot width', _plotWidthController, 'm'),
            const SizedBox(height: 12),
            _planningField('Plot length', _plotLengthController, 'm'),
            const SizedBox(height: 12),
            _planningField(
              'Requested plot count',
              _requestedPlotCountController,
              'plots',
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _planningField(
                    'Minimum plot count',
                    _minimumPlotCountController,
                    'plots',
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _planningField(
                    'Maximum plot count',
                    _maximumPlotCountController,
                    'plots',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _planningField(
                    'Minimum plot area',
                    _minimumPlotAreaController,
                    'm²',
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _planningField(
                    'Maximum plot area',
                    _maximumPlotAreaController,
                    'm²',
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            _planningField('Road width', _roadWidthController, 'm'),
            const SizedBox(height: 12),
            Text(
              'Road network preference',
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
            const SizedBox(height: 6),
            DropdownButtonFormField<String>(
              key: const ValueKey('road-network-preference-field'),
              value: _roadNetworkPreference,
              isExpanded: true,
              decoration: const InputDecoration(
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: const [
                DropdownMenuItem(
                  value: 'auto',
                  child: Text('Automatic selection'),
                ),
                DropdownMenuItem(value: 'adaptive', child: Text('Adaptive')),
                DropdownMenuItem(value: 'spine', child: Text('Single spine')),
                DropdownMenuItem(value: 'grid', child: Text('Grid')),
                DropdownMenuItem(value: 'branching', child: Text('Branching')),
                DropdownMenuItem(value: 'loop', child: Text('Loop')),
              ],
              onChanged: _isRegenerating
                  ? null
                  : (value) {
                      if (value != null) {
                        setState(() => _roadNetworkPreference = value);
                      }
                    },
            ),
            const SizedBox(height: 12),
            _planningField('Setback', _setbackController, 'm'),
            const SizedBox(height: 12),
            _planningField('Open space', _openSpaceController, '%'),
            const SizedBox(height: 12),
            Text(
              'Orientation',
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
            const SizedBox(height: 6),
            DropdownButtonFormField<String>(
              key: const ValueKey('planning-orientation-field'),
              value: _orientation,
              decoration: const InputDecoration(
                isDense: true,
                contentPadding: EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
              ),
              items: const [
                DropdownMenuItem(value: 'auto', child: Text('Automatic')),
                DropdownMenuItem(value: 'normal', child: Text('Normal')),
                DropdownMenuItem(value: 'rotated', child: Text('Rotated')),
              ],
              onChanged: _isRegenerating
                  ? null
                  : (value) {
                      if (value != null) {
                        setState(() => _orientation = value);
                      }
                    },
            ),
          ],
        );

        final preview = Container(
          height: desktop ? 300 : 260,
          decoration: BoxDecoration(
            color: palette.elevatedSurface,
            border: Border.all(color: palette.outline),
          ),
          child: _LayoutBlueprint(
            key: const ValueKey('planning-layout-preview'),
            result: _result,
            selectedPlotId: _selectedPlotId,
            onPlotSelected: (plotId) =>
                setState(() => _selectedPlotId = plotId),
          ),
        );

        final summary = Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: palette.elevatedSurface,
            border: Border.all(color: palette.outline),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Requirements summary',
                style: TextStyle(
                  color: palette.foreground,
                  fontFamily: 'Georgia',
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(height: 10),
              _planningSummaryRow(
                palette,
                'Plot size',
                '${_formatNumber(liveValue(_plotWidthController))} m × '
                    '${_formatNumber(liveValue(_plotLengthController))} m',
              ),
              _planningSummaryRow(
                palette,
                'Road width',
                '${_formatNumber(liveValue(_roadWidthController))} m',
              ),
              _planningSummaryRow(
                palette,
                'Road network',
                _roadNetworkPreference.replaceAll('_', ' '),
              ),
              _planningSummaryRow(
                palette,
                'Setback',
                '${_formatNumber(liveValue(_setbackController))} m',
              ),
              _planningSummaryRow(
                palette,
                'Open space',
                '${_formatNumber(liveValue(_openSpaceController))}%',
              ),
              _planningSummaryRow(
                palette,
                'Objective',
                _optimizationObjectiveLabel(_optimizationObjective),
              ),
              _planningSummaryRow(
                palette,
                'Plot count',
                _planningCountSummary(),
              ),
              _planningSummaryRow(
                palette,
                'Plot area range',
                _planningAreaSummary(),
              ),
              _planningSummaryRow(
                palette,
                'Orientation',
                _orientation == 'auto'
                    ? 'Automatic'
                    : _orientation == 'normal'
                    ? 'Normal'
                    : 'Rotated',
              ),
              const SizedBox(height: 14),
              if (_error != null) ...[
                _errorCard(_error!, onRetry: _regenerate),
                const SizedBox(height: 10),
              ],
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  key: const ValueKey('regenerate-layout-button'),
                  onPressed: _isRegenerating ? null : _regenerate,
                  child: _isRegenerating
                      ? const SizedBox.square(
                          dimension: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Text('Generate layout'),
                ),
              ),
            ],
          ),
        );

        final right = Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [preview, const SizedBox(height: 14), summary],
        );

        return SingleChildScrollView(
          padding: EdgeInsets.all(desktop ? 24 : 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Configure your layout',
                style: TextStyle(
                  color: palette.foreground,
                  fontFamily: 'Georgia',
                  fontSize: desktop ? 42 : 32,
                  height: 1,
                ),
              ),
              const SizedBox(height: 18),
              if (desktop)
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(width: 330, child: fields),
                    const SizedBox(width: 32),
                    Expanded(child: right),
                  ],
                )
              else ...[
                fields,
                const SizedBox(height: 18),
                right,
              ],
            ],
          ),
        );
      },
    );
  }

  Widget _planningField(
    String label,
    TextEditingController controller,
    String suffix,
  ) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontFamily: 'Georgia', fontSize: 15),
        ),
        const SizedBox(height: 6),
        TextField(
          key: ValueKey('planning-${label.toLowerCase().replaceAll(' ', '-')}'),
          controller: controller,
          enabled: !_isRegenerating,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            isDense: true,
            suffixText: suffix,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 12,
              vertical: 12,
            ),
          ),
        ),
      ],
    );
  }

  Widget _planningSummaryRow(
    VinyasaPalette palette,
    String label,
    String value,
  ) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 8),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: palette.outline.withValues(alpha: .5)),
        ),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              label,
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
          ),
          Text(value, style: const TextStyle(fontSize: 12)),
        ],
      ),
    );
  }

  String _optimizationObjectiveLabel(String value) => switch (value) {
    'maximum_utilization' => 'Maximum utilization',
    'green_development' => 'Green development',
    'premium_residential' => 'Premium residential',
    _ => 'Balanced development',
  };

  String _planningCountSummary() {
    final requested = _requestedPlotCountController.text.trim();
    final minimum = _minimumPlotCountController.text.trim();
    final maximum = _maximumPlotCountController.text.trim();
    if (minimum.isNotEmpty || maximum.isNotEmpty) {
      return '${minimum.isEmpty ? 'min –' : 'min $minimum'} · '
          '${maximum.isEmpty ? 'max –' : 'max $maximum'}';
    }
    return requested.isEmpty ? 'No limit' : '$requested requested';
  }

  String _planningAreaSummary() {
    final minimum = _minimumPlotAreaController.text.trim();
    final maximum = _maximumPlotAreaController.text.trim();
    if (minimum.isEmpty && maximum.isEmpty) return 'No range';
    return '${minimum.isEmpty ? '–' : '$minimum m²'} to '
        '${maximum.isEmpty ? '–' : '$maximum m²'}';
  }

  Widget _buildBodyView(VinyasaPalette palette) {
    if (_activeResultSection == 'Analysis') {
      return _buildAnalysisView(palette);
    }
    if (_activeResultSection == 'Intelligence') {
      return _buildIntelligenceView(palette);
    }
    if (_activeResultSection == 'Compare') {
      return _buildIntelligenceView(palette, comparisonOnly: true);
    }
    if (_activeResultSection == 'Planning') {
      return _buildPlanningView(palette);
    }
    final recommendation = _result.layout?['ml_recommendation'];
    final ruleValidation = _result.layout?['government_rule_validation'];
    final layoutWarnings = _result.layout?['warnings'];
    final buildingHeight = _result.layout?['building_height'];
    return LayoutBuilder(
      builder: (context, constraints) {
        final desktop = constraints.maxWidth >= 900;
        return SingleChildScrollView(
          padding: EdgeInsets.all(desktop ? 24 : 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (_result.projectId == null) ...[
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: palette.surface,
                    border: Border.all(color: palette.outline),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.cloud_off_rounded,
                        color: palette.secondaryText,
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'Preview only. This layout is not linked to a saved project and will not appear in your workspace.',
                          style: TextStyle(color: palette.secondaryText),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
              ],
              _projectHeader(palette),
              const SizedBox(height: 14),
              SegmentedButton<_ViewportMode>(
                segments: const [
                  ButtonSegment(
                    value: _ViewportMode.masterplan,
                    label: Text('2D Masterplan'),
                    icon: Icon(Icons.grid_on_rounded),
                  ),
                  ButtonSegment(
                    value: _ViewportMode.model,
                    label: Text('3D Model'),
                    icon: Icon(Icons.view_in_ar_rounded),
                  ),
                ],
                selected: {_viewportMode},
                onSelectionChanged: (selection) =>
                    setState(() => _viewportMode = selection.first),
              ),
              const SizedBox(height: 10),
              SizedBox(
                height: desktop ? 520 : 360,
                child: _viewportMode == _ViewportMode.masterplan
                    ? _LayoutBlueprint(
                        result: _result,
                        selectedPlotId: _selectedPlotId,
                        onPlotSelected: (plotId) =>
                            setState(() => _selectedPlotId = plotId),
                      )
                    : LandModelViewer(
                        modelDownloadUrl: _result.modelDownloadUrl,
                        boundary: _result.boundary,
                        selectedPlotBoundary: _selectedPlotBoundary,
                        highlightHeight: 0.51,
                      ),
              ),
              const SizedBox(height: 12),
              _plotInspector(palette),
              const SizedBox(height: 12),
              _summaryStrip(palette, buildingHeight),
              const SizedBox(height: 10),
              if (_showLayoutEditor) _layoutEditor(palette),
              const SizedBox(height: 8),
              ExpansionTile(
                key: const ValueKey('technical-details'),
                initiallyExpanded: false,
                title: const Text('Technical details'),
                subtitle: const Text(
                  'Measurements, validation, plots and infrastructure',
                ),
                childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
                children: [
                  _sectionTitle('Technical summary'),
                  const SizedBox(height: 10),
                  _measurementCard(
                    'Land area',
                    '${_result.area.toStringAsFixed(2)} m²',
                  ),
                  _measurementCard(
                    'Land perimeter',
                    '${_result.perimeter.toStringAsFixed(2)} m',
                  ),
                  _measurementCard('Generated plots', '${_result.totalPlots}'),
                  _measurementCard('Land ID', _result.landId),
                  if (_result.layout?['requested_plot_count'] != null)
                    _measurementCard(
                      'Requested plot count',
                      '${_result.layout!['requested_plot_count']}',
                    ),
                  if (_result.layout?['land_type'] != null)
                    _measurementCard(
                      'Land type',
                      '${_result.layout!['land_type']}',
                    ),
                  if (_result.layout?['government_rule_set'] != null)
                    _measurementCard(
                      'Government rule set',
                      '${_result.layout!['government_rule_set']}',
                    ),
                  _classificationCard(_classification),
                  if (recommendation is Map)
                    _recommendationCard(
                      Map<String, dynamic>.from(recommendation),
                    ),
                  _layoutComparisonCard(),
                  if (ruleValidation is Map)
                    _governmentRuleCard(
                      Map<String, dynamic>.from(ruleValidation),
                    ),
                  if (layoutWarnings is List &&
                      layoutWarnings.whereType<String>().isNotEmpty)
                    _warningsCard(layoutWarnings.whereType<String>().toList()),
                  if (_recommendationPreview != null) ...[
                    const SizedBox(height: 12),
                    _sectionTitle('Automatic backend recommendation preview'),
                    const SizedBox(height: 8),
                    _recommendationCard(_recommendationPreview!),
                  ],
                  const SizedBox(height: 20),
                  _sectionTitle('Backend validation and comparison'),
                  const SizedBox(height: 6),
                  Text(
                    'Recheck classification and planning validity, then compare the generated layout with the alternative orientation using backend geometry.',
                    style: TextStyle(
                      color: palette.secondaryText,
                      fontSize: 13,
                    ),
                  ),
                  const SizedBox(height: 10),
                  ElevatedButton.icon(
                    onPressed: _isCheckingBackend ? null : _runBackendChecks,
                    icon: _isCheckingBackend
                        ? const SizedBox.square(
                            dimension: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.fact_check_outlined),
                    label: Text(
                      _isCheckingBackend
                          ? 'Checking backend...'
                          : 'Validate and compare layouts',
                    ),
                  ),
                  if (_checksError != null) ...[
                    const SizedBox(height: 8),
                    _errorCard(
                      _checksError!,
                      onRetry: _runBackendChecks,
                      busy: _isCheckingBackend,
                    ),
                  ],
                  if (_planningValidation case final validation?) ...[
                    const SizedBox(height: 8),
                    _backendValidationCard(validation),
                  ],
                  if (_comparison case final comparison?) ...[
                    const SizedBox(height: 8),
                    _backendComparisonCard(comparison),
                  ],
                  const SizedBox(height: 20),
                  _sectionTitle('Plots (${_result.plots.length})'),
                  const SizedBox(height: 8),
                  if (_result.plots.isEmpty)
                    const Text('The backend did not return plot geometry.')
                  else
                    ..._result.plots.map(_plotCard),
                  if (_result.road != null) ...[
                    const SizedBox(height: 16),
                    _sectionTitle('Roads'),
                    _componentCard(
                      'Internal road',
                      _result.road!,
                      extra:
                          'Width: ${_formatNumber(_result.road!['width'])} m',
                    ),
                  ],
                  if (_result.commonAreas.isNotEmpty) ...[
                    const SizedBox(height: 16),
                    _sectionTitle('Common / open spaces'),
                    ..._result.commonAreas.map(
                      (area) => _componentCard(
                        (area['common_area_id'] ??
                                area['type'] ??
                                'Common area')
                            .toString(),
                        area,
                        extra: 'Type: ${area['type'] ?? 'open space'}',
                      ),
                    ),
                  ],
                  if (_result.setbacks != null) ...[
                    const SizedBox(height: 16),
                    _sectionTitle('Setbacks'),
                    _componentCard(
                      'Setback zone',
                      _result.setbacks!,
                      extra:
                          'Distance: ${_formatNumber(_result.setbacks!['distance'])} m',
                    ),
                  ],
                  const SizedBox(height: 18),
                  Text(
                    'Selecting a plot adds an outline in the 3D view and highlights its details here. Original GLB materials remain unchanged.',
                    style: TextStyle(
                      color: palette.secondaryText,
                      fontSize: 12,
                    ),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final scaffold = Scaffold(
      key: const ValueKey('vinyasa-studio-results'),
      appBar: AppBar(
        toolbarHeight: 64,
        title: Text(switch (_activeResultSection) {
          'Intelligence' => 'Vinyasa Intelligence',
          'Compare' => 'Layout Comparison',
          'Planning' => 'Planning requirements',
          _ => _result.name,
        }, style: const TextStyle(fontFamily: 'Georgia', fontSize: 24)),
        actions:
            _activeResultSection == 'Intelligence' ||
                _activeResultSection == 'Compare' ||
                _activeResultSection == 'Planning'
            ? const []
            : [
                TextButton.icon(
                  key: const ValueKey('edit-layout-button'),
                  onPressed: () =>
                      setState(() => _showLayoutEditor = !_showLayoutEditor),
                  icon: Icon(
                    _showLayoutEditor ? Icons.close : Icons.edit_outlined,
                  ),
                  label: Text(_showLayoutEditor ? 'Close' : 'Edit Layout'),
                ),
                const SizedBox(width: 8),
              ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(38),
          child: Container(
            height: 38,
            alignment: Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            decoration: BoxDecoration(
              border: Border(
                bottom: BorderSide(
                  color: palette.outline.withValues(alpha: 0.42),
                ),
              ),
            ),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  _ResultTab(
                    label: 'VINYASA',
                    selected: _activeResultSection == 'VINYASA',
                    onTap: () =>
                        setState(() => _activeResultSection = 'VINYASA'),
                  ),
                  const SizedBox(width: 4),
                  for (final section in const [
                    'Analysis',
                    'Intelligence',
                    'Planning',
                    'Compare',
                    '2D Masterplan',
                    '3D Masterplan',
                    'Studio',
                  ]) ...[
                    _ResultTab(
                      label: section,
                      selected: _activeResultSection == section,
                      onTap: () => setState(() {
                        _activeResultSection = section;
                        if (section == '2D Masterplan') {
                          _viewportMode = _ViewportMode.masterplan;
                        } else if (section == '3D Masterplan' ||
                            section == 'Studio') {
                          _viewportMode = _ViewportMode.model;
                        }
                      }),
                    ),
                    const SizedBox(width: 4),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
      body: SafeArea(child: _buildBodyView(palette)),
    );
    return VinyasaDesktopShell(
      activeLabel: switch (_activeResultSection) {
        'Intelligence' => 'Intelligence',
        'Compare' => 'Compare',
        'Planning' => 'Planning',
        '2D Masterplan' => '2D Masterplan',
        '3D Masterplan' => '3D Masterplan',
        'Studio' => 'Studio',
        _ => 'Analysis',
      },
      customDestinations: const [
        ('07', 'Analysis'),
        ('08', 'Intelligence'),
        ('09', 'Planning'),
        ('10', 'Compare'),
        ('11', '2D Masterplan'),
        ('12', '3D Masterplan'),
        ('13', 'Studio'),
      ],
      destinationActions: {
        'Analysis': () => setState(() => _activeResultSection = 'Analysis'),
        'Intelligence': () =>
            setState(() => _activeResultSection = 'Intelligence'),
        'Planning': () => setState(() => _activeResultSection = 'Planning'),
        'Compare': () => setState(() => _activeResultSection = 'Compare'),
        '2D Masterplan': () => setState(() {
          _activeResultSection = '2D Masterplan';
          _viewportMode = _ViewportMode.masterplan;
        }),
        '3D Masterplan': () => setState(() {
          _activeResultSection = '3D Masterplan';
          _viewportMode = _ViewportMode.model;
        }),
        'Studio': () => setState(() {
          _activeResultSection = 'Studio';
          _viewportMode = _ViewportMode.model;
        }),
      },
      child: scaffold,
    );
  }

  Widget _projectHeader(VinyasaPalette palette) {
    final selected = _selectedPlotId;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: palette.surface,
        border: Border.all(color: palette.outline),
        borderRadius: BorderRadius.circular(VinyasaRadii.lg),
      ),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final compact = constraints.maxWidth < 520;
          final metrics = [
            _headerMetric('LAND AREA', '${_formatNumber(_result.area)} m²'),
            _headerMetric('PLOTS', '${_result.totalPlots}'),
            _headerMetric('SELECTED', selected ?? 'None'),
          ];
          return compact
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _result.name,
                      style: const TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w700,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 10),
                    Wrap(spacing: 18, runSpacing: 8, children: metrics),
                  ],
                )
              : Row(
                  children: [
                    Expanded(
                      child: Text(
                        _result.name,
                        style: const TextStyle(
                          fontSize: 20,
                          fontWeight: FontWeight.w700,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    ...metrics.map(
                      (metric) => Padding(
                        padding: const EdgeInsets.only(left: 22),
                        child: metric,
                      ),
                    ),
                  ],
                );
        },
      ),
    );
  }

  Widget _headerMetric(String label, String value) {
    final palette = context.vinyasaPalette;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: TextStyle(
            color: palette.secondaryText,
            fontSize: 9,
            fontFamily: 'IBM Plex Mono',
            letterSpacing: 1.1,
          ),
        ),
        const SizedBox(height: 3),
        Text(value, style: const TextStyle(fontWeight: FontWeight.w700)),
      ],
    );
  }

  Widget _plotInspector(VinyasaPalette palette) {
    if (_selectedPlotId == null) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: palette.surface,
          border: Border.all(color: palette.outline),
          borderRadius: BorderRadius.circular(VinyasaRadii.md),
        ),
        child: Row(
          children: [
            Icon(Icons.touch_app_outlined, color: palette.secondaryText),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                'Select a plot in the masterplan or plot list',
                style: TextStyle(color: palette.secondaryText),
              ),
            ),
          ],
        ),
      );
    }
    final plot = _result.plots.firstWhere(
      (item) => item['plot_id'] == _selectedPlotId,
      orElse: () => const {},
    );
    if (plot.isEmpty) return const SizedBox.shrink();
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: palette.surface,
        border: Border.all(color: palette.technicalHighlight),
        borderRadius: BorderRadius.circular(VinyasaRadii.md),
      ),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final actions = OutlinedButton.icon(
            onPressed: _isRegenerating ? null : _customizeSelectedPlot,
            icon: const Icon(Icons.tune_rounded),
            label: const Text('Customize / lock'),
          );
          final details = Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                _selectedPlotId!,
                style: const TextStyle(
                  fontWeight: FontWeight.w700,
                  fontFamily: 'IBM Plex Mono',
                ),
              ),
              const SizedBox(height: 5),
              Text(
                '${_formatNumber(plot['width'])} × ${_formatNumber(plot['length'])} m',
              ),
              Text('Area ${_formatNumber(plot['area'])} m²'),
            ],
          );
          return constraints.maxWidth < 420
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [details, const SizedBox(height: 10), actions],
                )
              : Row(
                  children: [
                    Expanded(child: details),
                    actions,
                  ],
                );
        },
      ),
    );
  }

  Widget _layoutEditor(VinyasaPalette palette) {
    final narrow = MediaQuery.sizeOf(context).width < 560;
    Widget fieldPair(Widget first, Widget second) => narrow
        ? Column(children: [first, const SizedBox(height: 10), second])
        : Row(
            children: [
              Expanded(child: first),
              const SizedBox(width: 10),
              Expanded(child: second),
            ],
          );

    return Card(
      key: const ValueKey('layout-editor'),
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _sectionTitle('Edit layout'),
            const SizedBox(height: 6),
            Text(
              'Generate a new layout revision for this project. The current result stays available if generation fails.',
              style: TextStyle(color: palette.secondaryText, fontSize: 13),
            ),
            const SizedBox(height: 12),
            fieldPair(
              _numberField('Plot width (m)', _plotWidthController),
              _numberField('Plot length (m)', _plotLengthController),
            ),
            const SizedBox(height: 10),
            fieldPair(
              _numberField('Road width (m)', _roadWidthController),
              _numberField('Setback (m)', _setbackController),
            ),
            const SizedBox(height: 10),
            fieldPair(
              _numberField('Open space (%)', _openSpaceController),
              DropdownButtonFormField<String>(
                value: _orientation,
                decoration: const InputDecoration(labelText: 'Orientation'),
                items: const [
                  DropdownMenuItem(value: 'auto', child: Text('Automatic')),
                  DropdownMenuItem(value: 'normal', child: Text('Normal')),
                  DropdownMenuItem(value: 'rotated', child: Text('Rotated')),
                ],
                onChanged: _isRegenerating
                    ? null
                    : (value) {
                        if (value != null) {
                          setState(() => _orientation = value);
                        }
                      },
              ),
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              key: const ValueKey('road-network-preference-editor-field'),
              value: _roadNetworkPreference,
              decoration: const InputDecoration(labelText: 'Road network'),
              items: const [
                DropdownMenuItem(
                  value: 'auto',
                  child: Text('Automatic selection'),
                ),
                DropdownMenuItem(value: 'adaptive', child: Text('Adaptive')),
                DropdownMenuItem(value: 'spine', child: Text('Single spine')),
                DropdownMenuItem(value: 'grid', child: Text('Grid')),
                DropdownMenuItem(value: 'branching', child: Text('Branching')),
                DropdownMenuItem(value: 'loop', child: Text('Loop')),
              ],
              onChanged: _isRegenerating
                  ? null
                  : (value) {
                      if (value != null) {
                        setState(() => _roadNetworkPreference = value);
                      }
                    },
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              _errorCard(_error!, onRetry: _regenerate),
            ],
            const SizedBox(height: 12),
            ElevatedButton.icon(
              key: const ValueKey('regenerate-layout-button'),
              onPressed: _isRegenerating ? null : _regenerate,
              icon: _isRegenerating
                  ? const SizedBox.square(
                      dimension: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.refresh),
              label: Text(
                _isRegenerating ? 'Generating...' : 'Regenerate layout',
              ),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: _isRegenerating ? null : _generateMixedLayout,
              icon: const Icon(Icons.dashboard_customize_outlined),
              label: const Text('Generate mixed plot sizes'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _summaryStrip(VinyasaPalette palette, Object? buildingHeight) {
    final road = _result.road;
    final commonCount = _result.commonAreas.length;
    final items = <Widget>[
      _summaryMetric(
        'ROAD',
        road == null ? 'Not generated' : '${_formatNumber(road['width'])} m',
      ),
      _summaryMetric(
        'OPEN SPACE',
        '$commonCount zone${commonCount == 1 ? '' : 's'}',
      ),
      _summaryMetric(
        'SETBACK',
        _result.setbacks == null
            ? 'None'
            : '${_formatNumber(_result.setbacks!['distance'])} m',
      ),
    ];
    if (buildingHeight is num) {
      items.add(
        _summaryMetric('CONCEPTUAL MASS', '${_formatNumber(buildingHeight)} m'),
      );
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: palette.elevatedSurface,
        border: Border(
          top: BorderSide(color: palette.outline),
          bottom: BorderSide(color: palette.outline),
        ),
      ),
      child: Wrap(spacing: 24, runSpacing: 10, children: items),
    );
  }

  Widget _summaryMetric(String label, String value) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    mainAxisSize: MainAxisSize.min,
    children: [
      Text(
        label,
        style: const TextStyle(
          fontSize: 9,
          fontFamily: 'IBM Plex Mono',
          letterSpacing: 1.0,
        ),
      ),
      const SizedBox(height: 3),
      Text(value, style: const TextStyle(fontSize: 12)),
    ],
  );

  Widget _plotCard(Map<String, dynamic> plot) {
    final palette = context.vinyasaPalette;
    final id = (plot['plot_id'] ?? 'Plot').toString();
    final selected = id == _selectedPlotId;
    return Card(
      color: selected
          ? Theme.of(context).colorScheme.primary.withValues(alpha: 0.22)
          : palette.surface,
      child: InkWell(
        onTap: () => setState(() => _selectedPlotId = selected ? null : id),
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(id, style: const TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 7),
              Text(
                'Dimensions: ${_formatNumber(plot['width'])} × ${_formatNumber(plot['length'])} m',
              ),
              Text('Area: ${_formatNumber(plot['area'])} m²'),
              Text('Perimeter: ${_formatNumber(plot['perimeter'])} m'),
              const SizedBox(height: 6),
              Text(
                'Local coordinates (m): ${_formatCoordinates(plot['boundary'])}',
              ),
              if (selected) ...[
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _isRegenerating ? null : _customizeSelectedPlot,
                  icon: const Icon(Icons.tune_rounded),
                  label: const Text('Customize and lock plot'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  List<List<double>>? get _selectedPlotBoundary {
    for (final plot in _result.plots) {
      if (plot['plot_id'] != _selectedPlotId) continue;
      final boundary = plot['boundary'];
      if (boundary is! List) return null;
      return boundary
          .map((point) {
            if (point is! List || point.length != 2) return <double>[];
            final x = point[0];
            final y = point[1];
            if (x is! num || y is! num) return <double>[];
            return [x.toDouble(), y.toDouble()];
          })
          .where((point) => point.length == 2)
          .toList();
    }
    return null;
  }

  Widget _componentCard(
    String title,
    Map<String, dynamic> component, {
    required String extra,
  }) {
    final palette = context.vinyasaPalette;
    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 5),
            Text(extra),
            Text('Area: ${_formatNumber(component['area'])} m²'),
            Text(
              'Local coordinates (m): ${_formatGeometry(component['geometry'])}',
            ),
          ],
        ),
      ),
    );
  }

  Widget _recommendationCard(Map<String, dynamic> recommendation) {
    final palette = context.vinyasaPalette;
    final candidates = recommendation['candidate_scores'];
    final candidateRows = <Widget>[];
    if (candidates is Map) {
      for (final entry in candidates.entries) {
        final candidate = entry.value;
        if (candidate is! Map) continue;
        final features = candidate['features'];
        candidateRows.add(
          ListTile(
            dense: true,
            contentPadding: EdgeInsets.zero,
            title: Text('${entry.key} candidate'),
            subtitle: features is Map
                ? Text(
                    features.entries
                        .map(
                          (feature) =>
                              '${feature.key.toString().replaceAll('_', ' ')}: '
                              '${_formatNumber(feature.value)}',
                        )
                        .join(' · '),
                  )
                : null,
            trailing: Text(_formatNumber(candidate['score'])),
          ),
        );
      }
    }

    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Layout recommendation',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              'Selected: ${recommendation['predicted_orientation'] ?? 'Unavailable'}'
              ' · utility ${_formatNumber(recommendation['selected_score'])}',
            ),
            Text(
              'Legacy baseline: ${recommendation['baseline_orientation'] ?? 'Unavailable'}'
              ' · utility ${_formatNumber(recommendation['baseline_score'])}',
            ),
            Text(
              'Ranking method: ${recommendation['method'] ?? 'Unavailable'}',
              style: TextStyle(color: palette.secondaryText, fontSize: 12),
            ),
            if (recommendation['training_status'] is String)
              Text(
                'Training status: ${recommendation['training_status']}',
                style: TextStyle(color: palette.secondaryText, fontSize: 12),
              ),
            if (recommendation['fallback_reason'] is String)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  recommendation['fallback_reason'] as String,
                  style: TextStyle(color: palette.secondaryText, fontSize: 12),
                ),
              ),
            if (candidateRows.isNotEmpty) ...[
              const Divider(),
              ...candidateRows,
            ],
            if (recommendation['training_limitations'] is String)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  recommendation['training_limitations'] as String,
                  style: TextStyle(color: palette.secondaryText, fontSize: 11),
                ),
              )
            else if (recommendation['score_explanation'] is String)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  recommendation['score_explanation'] as String,
                  style: TextStyle(color: palette.secondaryText, fontSize: 11),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _classificationCard(Map<String, dynamic> classification) {
    final palette = context.vinyasaPalette;
    final classifications = classification['classifications'];
    final explanations = classification['explanations'];
    final features = classification['features'];
    final tags = classifications is List
        ? classifications.whereType<String>().toList()
        : <String>[];
    final explanationRows = <Widget>[];
    if (explanations is Map) {
      for (final tag in tags) {
        final explanation = explanations[tag];
        if (explanation is String) {
          explanationRows.add(
            Padding(
              padding: const EdgeInsets.only(top: 5),
              child: Text(
                '${tag.replaceAll('_', ' ')}: $explanation',
                style: TextStyle(color: palette.secondaryText, fontSize: 12),
              ),
            ),
          );
        }
      }
    }

    final featureMap = features is Map
        ? Map<String, dynamic>.from(features)
        : <String, dynamic>{};
    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Land classification',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            if (tags.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: tags
                    .map(
                      (tag) => Chip(
                        label: Text(tag.replaceAll('_', ' ')),
                        visualDensity: VisualDensity.compact,
                      ),
                    )
                    .toList(),
              ),
            ],
            Text(
              'Aspect ratio: ${_formatNumber(featureMap['aspect_ratio'])}'
              ' · compactness: ${_formatNumber(featureMap['compactness'])}'
              ' · concavity: ${_formatNumber(featureMap['concavity_ratio'])}',
              style: const TextStyle(fontSize: 12),
            ),
            if (explanationRows.isNotEmpty) ...[
              const Divider(),
              ...explanationRows,
            ],
          ],
        ),
      ),
    );
  }

  Widget _backendValidationCard(Map<String, dynamic> validation) {
    final palette = context.vinyasaPalette;
    final errors = validation['errors'];
    final warnings = validation['warnings'];
    final suggestions = validation['suggestions'];
    final isValid = validation['is_valid'] == true;
    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Planning validation',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 5),
            Text(
              isValid ? 'Valid layout' : 'Invalid layout',
              style: TextStyle(
                color: isValid ? palette.success : palette.error,
                fontWeight: FontWeight.w600,
              ),
            ),
            if (validation['evaluation_score'] is num)
              Text(
                'Buildable-area utilization: '
                '${_formatNumber(validation['evaluation_score'])}%',
              ),
            if (errors is List)
              ...errors.whereType<String>().map(
                (message) => _validationMessage(message, isError: true),
              ),
            if (warnings is List)
              ...warnings.whereType<String>().map(
                (message) => _validationMessage(message),
              ),
            if (suggestions is List)
              ...suggestions.whereType<String>().map(
                (message) => _validationMessage(message),
              ),
          ],
        ),
      ),
    );
  }

  Widget _backendComparisonCard(Map<String, dynamic> comparison) {
    final palette = context.vinyasaPalette;
    final alternatives = comparison['alternatives'];
    final reasons = comparison['recommendation_reasons'];
    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Backend layout ranking',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 5),
            Text(
              comparison['recommended_layout_id'] is String
                  ? 'Recommended: ${comparison['recommended_layout_id']}'
                  : 'No valid layout could be recommended.',
            ),
            if (alternatives is List)
              ...alternatives.whereType<Map>().map((item) {
                final report = Map<String, dynamic>.from(item);
                final metricsValue = report['metrics'];
                final metrics = metricsValue is Map
                    ? Map<String, dynamic>.from(metricsValue)
                    : <String, dynamic>{};
                final valid = report['is_valid'] == true;
                return Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${report['layout_id'] ?? 'Layout'}'
                        ' · ${valid ? 'valid' : 'invalid'}'
                        '${report['layout_id'] == comparison['recommended_layout_id'] ? ' · recommended' : ''}',
                        style: TextStyle(
                          color: valid ? palette.success : palette.error,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      Text(
                        '${metrics['total_plots'] ?? 0} plots'
                        ' · ${_formatNumber(metrics['total_plot_area'])} m²'
                        ' · ${_formatNumber(metrics['buildable_area_utilization_percentage'])}% buildable utilization',
                        style: const TextStyle(fontSize: 12),
                      ),
                      if (metrics['road_network_configuration'] is String)
                        Text(
                          'Road network: '
                          '${metrics['road_network_configuration']}'
                          ' · ${metrics['road_accessible_plots'] ?? 0}/'
                          '${metrics['total_plots'] ?? 0} plots with frontage',
                          style: const TextStyle(fontSize: 12),
                        ),
                      if (report['errors'] is List)
                        ...(report['errors'] as List).whereType<String>().map(
                          (message) =>
                              _validationMessage(message, isError: true),
                        ),
                    ],
                  ),
                );
              }),
            if (reasons is List)
              ...reasons.whereType<String>().map(_validationMessage),
          ],
        ),
      ),
    );
  }

  Widget _validationMessage(String message, {bool isError = false}) {
    final palette = context.vinyasaPalette;
    return Padding(
      padding: const EdgeInsets.only(top: 4),
      child: Text(
        message,
        style: TextStyle(
          color: isError ? palette.error : palette.secondaryText,
          fontSize: 12,
        ),
      ),
    );
  }

  Widget _layoutComparisonCard() {
    final palette = context.vinyasaPalette;
    final optimization = _result.layout?['optimization_metrics'];
    if (optimization is! Map) return const SizedBox.shrink();
    final normal = optimization['normal_candidate_metrics'];
    final rotated = optimization['rotated_candidate_metrics'];
    if (normal is! Map && rotated is! Map) return const SizedBox.shrink();
    final selected =
        (_result.layout?['selected_orientation'] ??
                optimization['selected_orientation'])
            ?.toString();

    Widget candidate(String orientation, Object? value) {
      if (value is! Map) return const SizedBox.shrink();
      final isSelected = selected == orientation;
      final errors = value['errors'];
      return Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '$orientation${isSelected ? ' · selected for 3D' : ''}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            Text(
              '${value['total_plots'] ?? 0} plots'
              ' · ${_formatNumber(value['total_plot_area'])} m² plot area'
              ' · ${_formatNumber(value['buildable_utilization_percentage'])}% buildable utilization',
              style: const TextStyle(fontSize: 12),
            ),
            Text(
              'Road: ${_formatNumber(value['road_area'])} m²'
              ' · open space: ${_formatNumber(value['achieved_open_space_percentage'])}%',
              style: const TextStyle(fontSize: 12),
            ),
            Text(
              value['is_valid'] == true
                  ? 'Passed geometry and planning validation'
                  : 'Failed validation',
              style: TextStyle(
                color: value['is_valid'] == true
                    ? palette.success
                    : palette.error,
                fontSize: 12,
              ),
            ),
            if (errors is List)
              ...errors.whereType<String>().map(
                (error) => Text(
                  error,
                  style: TextStyle(color: palette.error, fontSize: 11),
                ),
              ),
          ],
        ),
      );
    }

    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Layout alternative comparison',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            candidate('normal', normal),
            candidate('rotated', rotated),
            const SizedBox(height: 6),
            Text(
              'Only independently validated alternatives are eligible for recommendation. The selected alternative is the geometry exported to the GLB.',
              style: TextStyle(color: palette.secondaryText, fontSize: 11),
            ),
          ],
        ),
      ),
    );
  }

  Widget _governmentRuleCard(Map<String, dynamic> validation) {
    final palette = context.vinyasaPalette;
    final warnings = validation['warnings'];
    return Card(
      color: palette.surface,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Planning-rule validation',
              style: TextStyle(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              'Compliance status: ${validation['compliance_status'] ?? 'unknown'}',
            ),
            Text(
              'Mandatory rules applied: ${validation['mandatory_rules_applied'] == true ? 'yes' : 'no'}',
            ),
            if (warnings is List)
              ...warnings.whereType<String>().map(
                (warning) => Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Text(
                    warning,
                    style: TextStyle(
                      color: palette.secondaryText,
                      fontSize: 12,
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _warningsCard(List<String> warnings) {
    final palette = context.vinyasaPalette;
    return Card(
      color: palette.error.withValues(alpha: 0.1),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Layout warnings',
              style: TextStyle(
                color: palette.error,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 6),
            ...warnings.map(
              (warning) => Padding(
                padding: const EdgeInsets.only(top: 3),
                child: Text(warning, style: TextStyle(color: palette.error)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _numberField(String label, TextEditingController controller) {
    return TextField(
      controller: controller,
      enabled: !_isRegenerating,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      decoration: InputDecoration(labelText: label),
    );
  }

  Widget _measurementCard(String label, String value) {
    final palette = context.vinyasaPalette;
    return Card(
      color: palette.surface,
      child: ListTile(
        title: Text(label),
        trailing: Text(
          value,
          style: TextStyle(
            color: Theme.of(context).colorScheme.primary,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
    );
  }

  Widget _sectionTitle(String title) => Text(
    title,
    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
  );

  Widget _errorCard(
    String error, {
    required VoidCallback onRetry,
    bool busy = false,
  }) {
    final palette = context.vinyasaPalette;
    return Card(
      color: palette.error.withValues(alpha: 0.12),
      child: ListTile(
        title: Text(error, style: TextStyle(color: palette.error)),
        trailing: IconButton(
          tooltip: 'Retry',
          onPressed: _isRegenerating || busy ? null : onRetry,
          icon: const Icon(Icons.refresh),
        ),
      ),
    );
  }
}

class _LayoutBlueprint extends StatelessWidget {
  const _LayoutBlueprint({
    super.key,
    required this.result,
    required this.selectedPlotId,
    required this.onPlotSelected,
  });

  final LandGenerationResult result;
  final String? selectedPlotId;
  final ValueChanged<String> onPlotSelected;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final painter = _BlueprintPainter(
      result: result,
      selectedPlotId: selectedPlotId,
      primary: const Color(0xFF52B9E5),
      plotFill: const Color(0xFF255570),
      parkFill: const Color(0xFF6E907B),
      roadFill: const Color(0xFF8196A6),
      boundary: palette.foreground,
    );
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: Container(
        key: const ValueKey('vinyasa-2d-blueprint'),
        decoration: BoxDecoration(
          color: const Color(0xFF0B1722),
          border: Border.all(
            color: const Color(0xFF255570).withValues(alpha: 0.72),
          ),
        ),
        child: LayoutBuilder(
          builder: (context, constraints) {
            return GestureDetector(
              onTapUp: (details) {
                final plotId = painter.hitTestPlot(details.localPosition);
                if (plotId != null) onPlotSelected(plotId);
              },
              child: CustomPaint(
                painter: painter,
                child: const SizedBox.expand(),
              ),
            );
          },
        ),
      ),
    );
  }
}

class _BlueprintPainter extends CustomPainter {
  _BlueprintPainter({
    required this.result,
    required this.selectedPlotId,
    required this.primary,
    required this.plotFill,
    required this.parkFill,
    required this.roadFill,
    required this.boundary,
  });

  final LandGenerationResult result;
  final String? selectedPlotId;
  final Color primary;
  final Color plotFill;
  final Color parkFill;
  final Color roadFill;
  final Color boundary;
  final Map<String, Rect> _plotRects = {};

  String? hitTestPlot(Offset point) {
    for (final entry in _plotRects.entries) {
      if (entry.value.contains(point)) return entry.key;
    }
    return null;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final layout = result.layout;
    final landPoints =
        _coordinateRing(layout?['land_boundary'] ?? layout?['boundary'])
            .isNotEmpty
        ? _coordinateRing(layout?['land_boundary'] ?? layout?['boundary'])
        : result.boundary;

    if (landPoints.isEmpty) return;

    final xs = landPoints.map((point) => point[0]).toList();
    final ys = landPoints.map((point) => point[1]).toList();
    final minX = xs.reduce((a, b) => a < b ? a : b);
    final maxX = xs.reduce((a, b) => a > b ? a : b);
    final minY = ys.reduce((a, b) => a < b ? a : b);
    final maxY = ys.reduce((a, b) => a > b ? a : b);
    final worldWidth = (maxX - minX).abs();
    final worldHeight = (maxY - minY).abs();
    if (worldWidth <= 0 || worldHeight <= 0) return;

    const padding = 34.0;
    final scale = ((size.width - padding * 2) / worldWidth)
        .clamp(0.0, (size.height - padding * 2) / worldHeight)
        .toDouble();
    final offsetX = (size.width - worldWidth * scale) / 2;
    final offsetY = (size.height - worldHeight * scale) / 2;
    Offset transform(List<double> point) => Offset(
      offsetX + (point[0] - minX) * scale,
      offsetY + (maxY - point[1]) * scale,
    );

    final gridPaint = Paint()
      ..color = const Color(0xFF255570).withValues(alpha: 0.38)
      ..strokeWidth = 0.65;
    const gridMeters = 5.0;
    for (double x = minX; x <= maxX + 0.001; x += gridMeters) {
      final a = transform([x, minY]);
      final b = transform([x, maxY]);
      canvas.drawLine(a, b, gridPaint);
    }
    for (double y = minY; y <= maxY + 0.001; y += gridMeters) {
      final a = transform([minX, y]);
      final b = transform([maxX, y]);
      canvas.drawLine(a, b, gridPaint);
    }

    _plotRects.clear();
    final occupiedLabels = <Rect>[];

    void drawGeometry(Object? geometry, Color fill, {bool dashed = false}) {
      final ring = _geometryRing(geometry);
      if (ring.length < 3) return;
      final path = Path()
        ..moveTo(transform(ring.first).dx, transform(ring.first).dy);
      for (final point in ring.skip(1)) {
        final translated = transform(point);
        path.lineTo(translated.dx, translated.dy);
      }
      path.close();
      canvas.drawPath(
        path,
        Paint()
          ..color = fill.withValues(alpha: 0.82)
          ..style = PaintingStyle.fill,
      );
      canvas.drawPath(
        path,
        Paint()
          ..color = dashed ? primary.withValues(alpha: 0.72) : boundary
          ..style = PaintingStyle.stroke
          ..strokeWidth = dashed ? 1.2 : 1.6,
      );
    }

    final road = layout?['road'];
    if (road is Map) drawGeometry(road['geometry'], roadFill);

    final setbacks = layout?['setbacks'];
    if (setbacks is Map) {
      drawGeometry(
        setbacks['geometry'],
        const Color(0xFF8196A6).withValues(alpha: 0.12),
        dashed: true,
      );
    }

    final commonAreas = layout?['common_areas'];
    if (commonAreas is List) {
      for (final area in commonAreas.whereType<Map>()) {
        drawGeometry(area['geometry'], parkFill);
      }
    }

    for (final plot in result.plots) {
      final ring = _coordinateRing(plot['boundary']);
      if (ring.length < 3) continue;
      final plotId = (plot['plot_id'] ?? '').toString();
      final path = Path()
        ..moveTo(transform(ring.first).dx, transform(ring.first).dy);
      for (final point in ring.skip(1)) {
        final translated = transform(point);
        path.lineTo(translated.dx, translated.dy);
      }
      path.close();
      final plottedPoints = ring.map(transform).toList();
      final xs = plottedPoints.map((point) => point.dx);
      final ys = plottedPoints.map((point) => point.dy);
      final plotRect = Rect.fromLTRB(
        xs.reduce((a, b) => a < b ? a : b),
        ys.reduce((a, b) => a < b ? a : b),
        xs.reduce((a, b) => a > b ? a : b),
        ys.reduce((a, b) => a > b ? a : b),
      );
      _plotRects[plotId] = plotRect;
      canvas.drawPath(
        path,
        Paint()
          ..color = plotId == selectedPlotId
              ? primary.withValues(alpha: 0.48)
              : plotFill.withValues(alpha: 0.74)
          ..style = PaintingStyle.fill,
      );
      canvas.drawPath(
        path,
        Paint()
          ..color = plotId == selectedPlotId ? const Color(0xFFE4EDF5) : primary
          ..style = PaintingStyle.stroke
          ..strokeWidth = plotId == selectedPlotId ? 2.4 : 1.5,
      );
      final center = transform(_polygonCenter(ring));
      if (plotRect.width >= 28 && plotRect.height >= 18) {
        final showSize = plotRect.width >= 56 && plotRect.height >= 34;
        final label = showSize ? '$plotId\n${_plotSize(plot)}' : plotId;
        final fontSize = showSize ? 8.0 : 7.5;
        final textPainter = TextPainter(
          text: TextSpan(
            text: label,
            style: TextStyle(
              color: const Color(0xFFE4EDF5),
              fontSize: fontSize,
              fontFamily: 'IBM Plex Mono',
              height: 1.12,
            ),
          ),
          textAlign: TextAlign.center,
          textDirection: TextDirection.ltr,
        )..layout(maxWidth: (plotRect.width - 8).clamp(16.0, 72.0));
        var labelLeft = center.dx - textPainter.width / 2;
        var labelTop = center.dy - textPainter.height / 2;
        labelLeft = labelLeft.clamp(
          plotRect.left + 4,
          plotRect.right - textPainter.width - 4,
        );
        labelTop = labelTop.clamp(
          plotRect.top + 3,
          plotRect.bottom - textPainter.height - 3,
        );
        final labelRect = Rect.fromLTWH(
          labelLeft,
          labelTop,
          textPainter.width,
          textPainter.height,
        );
        if (blueprintLabelFits(
          polygonBounds: plotRect,
          label: labelRect,
          occupied: occupiedLabels,
          polygon: plottedPoints,
        )) {
          textPainter.paint(canvas, Offset(labelLeft, labelTop));
          occupiedLabels.add(labelRect.inflate(2));
        }
      }
    }

    final landRing = _coordinateRing(landPoints);
    if (landRing.length >= 3) {
      final path = Path()
        ..moveTo(transform(landRing.first).dx, transform(landRing.first).dy);
      for (final point in landRing.skip(1)) {
        final translated = transform(point);
        path.lineTo(translated.dx, translated.dy);
      }
      path.close();
      canvas.drawPath(
        path,
        Paint()
          ..color = boundary
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.4,
      );
    }

    final scaleWidth = worldWidth * scale;
    final scaleLabel = '${worldWidth.toStringAsFixed(1)} m';
    final scaleText = TextPainter(
      text: TextSpan(
        text: scaleLabel,
        style: const TextStyle(
          color: Color(0xFFA9C1D2),
          fontSize: 10,
          fontFamily: 'IBM Plex Mono',
        ),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    canvas.drawLine(
      Offset(18, size.height - 18),
      Offset(18 + scaleWidth.clamp(40.0, 120.0), size.height - 18),
      Paint()
        ..color = primary
        ..strokeWidth = 2,
    );
    scaleText.paint(canvas, Offset(18, size.height - 34));
  }

  String _plotSize(Map<String, dynamic> plot) {
    final width = plot['width'];
    final length = plot['length'];
    if (width is num && length is num) {
      return '${width.toStringAsFixed(1)} x ${length.toStringAsFixed(1)} m';
    }
    final area = plot['area'];
    return area is num ? '${area.toStringAsFixed(1)} m2' : '';
  }

  List<List<double>> _coordinateRing(Object? value) {
    if (value is! List) return [];
    final ring = <List<double>>[];
    void collect(Object? item) {
      if (item is List &&
          item.length == 2 &&
          item[0] is num &&
          item[1] is num) {
        ring.add([(item[0] as num).toDouble(), (item[1] as num).toDouble()]);
        return;
      }
      if (item is List) {
        for (final nested in item) collect(nested);
      }
    }

    collect(value);
    return ring;
  }

  List<List<double>> _geometryRing(Object? geometry) {
    if (geometry is! Map) return [];
    return _coordinateRing(geometry['coordinates']);
  }

  List<double> _polygonCenter(List<List<double>> ring) {
    if (ring.isEmpty) return [0, 0];
    double sumX = 0;
    double sumY = 0;
    for (final point in ring) {
      sumX += point[0];
      sumY += point[1];
    }
    return [sumX / ring.length, sumY / ring.length];
  }

  @override
  bool shouldRepaint(covariant _BlueprintPainter oldDelegate) =>
      oldDelegate.result != result ||
      oldDelegate.selectedPlotId != selectedPlotId;
}

bool blueprintLabelFits({
  required Rect polygonBounds,
  required Rect label,
  required List<Rect> occupied,
  List<Offset>? polygon,
}) {
  if (!polygonBounds.overlaps(label) ||
      label.left < polygonBounds.left + 3 ||
      label.top < polygonBounds.top + 3 ||
      label.right > polygonBounds.right - 3 ||
      label.bottom > polygonBounds.bottom - 3) {
    return false;
  }
  if (polygon != null && !_labelContainedByPolygon(label, polygon)) {
    return false;
  }
  return occupied.every((rect) => !rect.overlaps(label));
}

bool _labelContainedByPolygon(Rect label, List<Offset> polygon) {
  if (polygon.length < 3) return false;
  final corners = [
    label.topLeft,
    label.topRight,
    label.bottomRight,
    label.bottomLeft,
  ];
  if (!corners.every((point) => _polygonContainsPoint(point, polygon))) {
    return false;
  }

  final labelEdges = List.generate(
    corners.length,
    (index) => (corners[index], corners[(index + 1) % corners.length]),
  );
  for (var index = 0; index < polygon.length; index++) {
    final start = polygon[index];
    final end = polygon[(index + 1) % polygon.length];
    if (label.contains(start) || label.contains(end)) return false;
    if (labelEdges.any(
      (edge) => _segmentsIntersect(start, end, edge.$1, edge.$2),
    )) {
      return false;
    }
  }
  return true;
}

bool _polygonContainsPoint(Offset point, List<Offset> polygon) {
  var inside = false;
  for (
    var index = 0, previous = polygon.length - 1;
    index < polygon.length;
    previous = index++
  ) {
    final currentPoint = polygon[index];
    final previousPoint = polygon[previous];
    final crossesHorizontalRay =
        (currentPoint.dy > point.dy) != (previousPoint.dy > point.dy);
    if (!crossesHorizontalRay) continue;
    final intersectionX =
        (previousPoint.dx - currentPoint.dx) *
            (point.dy - currentPoint.dy) /
            (previousPoint.dy - currentPoint.dy) +
        currentPoint.dx;
    if (point.dx < intersectionX) inside = !inside;
  }
  return inside;
}

bool _segmentsIntersect(Offset a, Offset b, Offset c, Offset d) {
  double cross(Offset first, Offset second, Offset point) =>
      (second.dx - first.dx) * (point.dy - first.dy) -
      (second.dy - first.dy) * (point.dx - first.dx);

  bool onSegment(Offset start, Offset end, Offset point) =>
      point.dx >= (start.dx < end.dx ? start.dx : end.dx) &&
      point.dx <= (start.dx > end.dx ? start.dx : end.dx) &&
      point.dy >= (start.dy < end.dy ? start.dy : end.dy) &&
      point.dy <= (start.dy > end.dy ? start.dy : end.dy);

  final abc = cross(a, b, c);
  final abd = cross(a, b, d);
  final cda = cross(c, d, a);
  final cdb = cross(c, d, b);
  if (abc == 0 && onSegment(a, b, c)) return true;
  if (abd == 0 && onSegment(a, b, d)) return true;
  if (cda == 0 && onSegment(c, d, a)) return true;
  if (cdb == 0 && onSegment(c, d, b)) return true;
  return (abc > 0) != (abd > 0) && (cda > 0) != (cdb > 0);
}

String _formatNumber(Object? value) {
  if (value is num && value.isFinite) return value.toStringAsFixed(2);
  return '—';
}

String _formatCoordinates(Object? value) {
  if (value is! List) return 'Unavailable';
  return value
      .map((point) {
        if (point is! List || point.length != 2) return '?';
        return '(${_formatNumber(point[0])}, ${_formatNumber(point[1])})';
      })
      .join(', ');
}

String _formatGeometry(Object? value) {
  if (value is! Map) return 'Unavailable';
  final coordinates = _geometryCoordinatePairs(value['coordinates'])
      .take(10)
      .map(
        (point) => '(${_formatNumber(point[0])}, ${_formatNumber(point[1])})',
      )
      .join(', ');
  return coordinates.isEmpty ? 'Unavailable' : coordinates;
}

Iterable<List<num>> _geometryCoordinatePairs(Object? value) sync* {
  if (value is! List) return;
  if (value.length == 2 && value[0] is num && value[1] is num) {
    yield [value[0] as num, value[1] as num];
    return;
  }
  for (final item in value) {
    yield* _geometryCoordinatePairs(item);
  }
}
