import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import 'model_viewer.dart';

class LandResultsScreen extends StatefulWidget {
  const LandResultsScreen({
    required this.result,
    required this.coordinates,
    required this.requirements,
    this.service,
    this.modelViewerBuilder,
    super.key,
  });

  final LandGenerationResult result;
  final List<List<double>> coordinates;
  final LandPlanningRequirements requirements;
  final LandApiService? service;
  final WidgetBuilder? modelViewerBuilder;

  @override
  State<LandResultsScreen> createState() => _LandResultsScreenState();
}

class _LandResultsScreenState extends State<LandResultsScreen> {
  LandApiService get _service => widget.service ?? LandApiService.instance;
  late LandGenerationResult _result = widget.result;
  late LandPlanningRequirements _requirements = widget.requirements;
  late Map<String, dynamic> _classification = widget.result.classification;
  final _plotWidthController = TextEditingController();
  final _plotLengthController = TextEditingController();
  final _roadWidthController = TextEditingController();
  final _setbackController = TextEditingController();
  final _openSpaceController = TextEditingController();
  String _orientation = 'auto';
  bool _isRegenerating = false;
  bool _isCheckingBackend = false;
  String? _error;
  String? _checksError;
  String? _selectedPlotId;
  Map<String, dynamic>? _planningValidation;
  Map<String, dynamic>? _comparison;
  Map<String, dynamic>? _recommendationPreview;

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
    super.dispose();
  }

  void _syncRequirementFields() {
    _plotWidthController.text = _requirements.plotWidth.toString();
    _plotLengthController.text = _requirements.plotLength.toString();
    _roadWidthController.text = _requirements.roadWidth.toString();
    _setbackController.text = _requirements.setbackDistance.toString();
    _openSpaceController.text = _requirements.openSpacePercentage.toString();
    _orientation = _requirements.preferredOrientation;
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
    final requirements = LandPlanningRequirements(
      plotWidth: values[0]!,
      plotLength: values[1]!,
      roadWidth: values[2]!,
      setbackDistance: values[3]!,
      openSpacePercentage: values[4]!,
      preferredOrientation: _orientation,
      extrusionHeight: _requirements.extrusionHeight,
      buildingHeight: _requirements.buildingHeight,
      requestedPlotCount: _requirements.requestedPlotCount,
      landType: _requirements.landType,
      governmentRuleSet: _requirements.governmentRuleSet,
      planningArea: _requirements.planningArea,
      minimumPlotCount: _requirements.minimumPlotCount,
      maximumPlotCount: _requirements.maximumPlotCount,
      minPlotArea: _requirements.minPlotArea,
      maxPlotArea: _requirements.maxPlotArea,
      planningConstraints: _requirements.planningConstraints,
    );
    setState(() {
      _isRegenerating = true;
      _error = null;
    });
    try {
      final updated = await _service.createLand(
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
        _service.classifyLand(coordinates: widget.coordinates),
        _service.validateLayout(
          landBoundary: _result.boundary,
          layout: Map<String, dynamic>.from(layout),
          planningConstraints: _requirements.planningConstraints,
        ),
        _service.recommendLayout(
          coordinates: widget.coordinates,
          name: _result.name,
          requirements: _requirements.copyWith(preferredOrientation: 'auto'),
          landId: 'preview-automatic',
        ),
        _service.recommendLayout(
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

      final currentLayout = Map<String, dynamic>.from(layout)
        ..['layout_id'] = 'generated-${_result.landId}';
      final otherLayout = Map<String, dynamic>.from(alternateLayout)
        ..['layout_id'] = 'alternative-$alternateOrientation';
      final comparison = await _service.compareLayouts(
        landBoundary: _result.boundary,
        layouts: [currentLayout, otherLayout],
        planningConstraints: _requirements.planningConstraints,
      );
      if (!mounted) return;
      setState(() {
        _classification = checks[0];
        _planningValidation = checks[1];
        _comparison = comparison;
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

  @override
  Widget build(BuildContext context) {
    final recommendation = _result.layout?['ml_recommendation'];
    final ruleValidation = _result.layout?['government_rule_validation'];
    final layoutWarnings = _result.layout?['warnings'];
    return Scaffold(
      appBar: AppBar(title: Text(_result.name)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _sectionTitle('Generated 3D layout'),
            const SizedBox(height: 10),
            SizedBox(
              height: 320,
              child:
                  widget.modelViewerBuilder?.call(context) ??
                  LandModelViewer(
                    key: ValueKey(_result.modelDownloadUrl),
                    modelDownloadUrl: _result.modelDownloadUrl,
                    boundary: _result.boundary,
                    selectedPlotBoundary: _selectedPlotBoundary,
                    service: _service,
                    highlightHeight:
                        ((_result.layout?['extrusion_height'] as num?)
                                ?.toDouble() ??
                            0.5) +
                        0.01,
                  ),
            ),
            const SizedBox(height: 20),
            _sectionTitle('Backend measurements'),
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
              _measurementCard('Land type', '${_result.layout!['land_type']}'),
            if (_result.layout?['government_rule_set'] != null)
              _measurementCard(
                'Government rule set',
                '${_result.layout!['government_rule_set']}',
              ),
            _classificationCard(_classification),
            if (recommendation is Map)
              _recommendationCard(Map<String, dynamic>.from(recommendation)),
            _layoutComparisonCard(),
            if (ruleValidation is Map)
              _governmentRuleCard(Map<String, dynamic>.from(ruleValidation)),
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
            const Text(
              'Recheck classification and planning validity, then compare the generated layout with the alternative orientation using backend geometry.',
              style: TextStyle(color: AppTheme.secondaryColor, fontSize: 13),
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
            _sectionTitle('Regenerate layout'),
            const SizedBox(height: 6),
            const Text(
              'Change requirements and submit a new backend generation. The previous result remains visible if the request fails.',
              style: TextStyle(color: AppTheme.secondaryColor, fontSize: 13),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _numberField('Plot width (m)', _plotWidthController),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _numberField('Plot length (m)', _plotLengthController),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: _numberField('Road width (m)', _roadWidthController),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _numberField('Setback (m)', _setbackController),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: _numberField('Open space (%)', _openSpaceController),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: DropdownButtonFormField<String>(
                    value: _orientation,
                    decoration: const InputDecoration(labelText: 'Orientation'),
                    items: const [
                      DropdownMenuItem(value: 'auto', child: Text('Automatic')),
                      DropdownMenuItem(value: 'normal', child: Text('Normal')),
                      DropdownMenuItem(
                        value: 'rotated',
                        child: Text('Rotated'),
                      ),
                    ],
                    onChanged: _isRegenerating
                        ? null
                        : (value) {
                            if (value != null)
                              setState(() => _orientation = value);
                          },
                  ),
                ),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 10),
              _errorCard(_error!, onRetry: _regenerate),
            ],
            const SizedBox(height: 12),
            ElevatedButton.icon(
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
                extra: 'Width: ${_formatNumber(_result.road!['width'])} m',
              ),
            ],
            if (_result.commonAreas.isNotEmpty) ...[
              const SizedBox(height: 16),
              _sectionTitle('Common / open spaces'),
              ..._result.commonAreas.map(
                (area) => _componentCard(
                  (area['common_area_id'] ?? area['type'] ?? 'Common area')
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
            const Text(
              'Selecting a plot adds an outline in the 3D view and highlights its details here. Original GLB materials remain unchanged.',
              style: TextStyle(color: AppTheme.secondaryColor, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }

  Widget _plotCard(Map<String, dynamic> plot) {
    final id = (plot['plot_id'] ?? 'Plot').toString();
    final selected = id == _selectedPlotId;
    return Card(
      color: selected
          ? AppTheme.primaryColor.withValues(alpha: 0.22)
          : AppTheme.surfaceColor,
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
    return Card(
      color: AppTheme.surfaceColor,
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
      color: AppTheme.surfaceColor,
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
              style: const TextStyle(
                color: AppTheme.secondaryColor,
                fontSize: 12,
              ),
            ),
            if (recommendation['training_status'] is String)
              Text(
                'Training status: ${recommendation['training_status']}',
                style: const TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 12,
                ),
              ),
            if (recommendation['fallback_reason'] is String)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  recommendation['fallback_reason'] as String,
                  style: const TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 12,
                  ),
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
                  style: const TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 11,
                  ),
                ),
              )
            else if (recommendation['score_explanation'] is String)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  recommendation['score_explanation'] as String,
                  style: const TextStyle(
                    color: AppTheme.secondaryColor,
                    fontSize: 11,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _classificationCard(Map<String, dynamic> classification) {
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
                style: const TextStyle(
                  color: AppTheme.secondaryColor,
                  fontSize: 12,
                ),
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
      color: AppTheme.surfaceColor,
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
    final errors = validation['errors'];
    final warnings = validation['warnings'];
    final suggestions = validation['suggestions'];
    final isValid = validation['is_valid'] == true;
    return Card(
      color: AppTheme.surfaceColor,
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
                color: isValid ? AppTheme.primaryColor : AppTheme.errorColor,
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
    final alternatives = comparison['alternatives'];
    final reasons = comparison['recommendation_reasons'];
    return Card(
      color: AppTheme.surfaceColor,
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
                          color: valid
                              ? AppTheme.primaryColor
                              : AppTheme.errorColor,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      Text(
                        '${metrics['total_plots'] ?? 0} plots'
                        ' · ${_formatNumber(metrics['total_plot_area'])} m²'
                        ' · ${_formatNumber(metrics['buildable_area_utilization_percentage'])}% buildable utilization',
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

  Widget _validationMessage(String message, {bool isError = false}) => Padding(
    padding: const EdgeInsets.only(top: 4),
    child: Text(
      message,
      style: TextStyle(
        color: isError ? AppTheme.errorColor : AppTheme.secondaryColor,
        fontSize: 12,
      ),
    ),
  );

  Widget _layoutComparisonCard() {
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
                    ? AppTheme.primaryColor
                    : AppTheme.errorColor,
                fontSize: 12,
              ),
            ),
            if (errors is List)
              ...errors.whereType<String>().map(
                (error) => Text(
                  error,
                  style: TextStyle(color: AppTheme.errorColor, fontSize: 11),
                ),
              ),
          ],
        ),
      );
    }

    return Card(
      color: AppTheme.surfaceColor,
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
            const Text(
              'Only independently validated alternatives are eligible for recommendation. The selected alternative is the geometry exported to the GLB.',
              style: TextStyle(color: AppTheme.secondaryColor, fontSize: 11),
            ),
          ],
        ),
      ),
    );
  }

  Widget _governmentRuleCard(Map<String, dynamic> validation) {
    final warnings = validation['warnings'];
    return Card(
      color: AppTheme.surfaceColor,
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
                    style: const TextStyle(
                      color: AppTheme.secondaryColor,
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
    return Card(
      color: AppTheme.errorColor.withValues(alpha: 0.1),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Layout warnings',
              style: TextStyle(
                color: AppTheme.errorColor,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 6),
            ...warnings.map(
              (warning) => Padding(
                padding: const EdgeInsets.only(top: 3),
                child: Text(
                  warning,
                  style: const TextStyle(color: AppTheme.errorColor),
                ),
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
    return Card(
      color: AppTheme.surfaceColor,
      child: ListTile(
        title: Text(label),
        trailing: Text(
          value,
          style: const TextStyle(
            color: AppTheme.primaryColor,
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
    return Card(
      color: AppTheme.errorColor.withValues(alpha: 0.12),
      child: ListTile(
        title: Text(error, style: TextStyle(color: AppTheme.errorColor)),
        trailing: IconButton(
          tooltip: 'Retry',
          onPressed: _isRegenerating || busy ? null : onRetry,
          icon: const Icon(Icons.refresh),
        ),
      ),
    );
  }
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
