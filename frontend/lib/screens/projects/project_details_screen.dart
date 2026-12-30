import 'dart:math' as math;

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../results/land_results_screen.dart';

class ProjectDetailsScreen extends StatefulWidget {
  const ProjectDetailsScreen({
    required this.project,
    required this.apiService,
    super.key,
  });

  final LandProject project;
  final LandApiService apiService;

  @override
  State<ProjectDetailsScreen> createState() => _ProjectDetailsScreenState();
}

class _ProjectDetailsScreenState extends State<ProjectDetailsScreen> {
  late LandProject _project = widget.project;
  late Future<_ProjectDetailsData> _details;
  late Future<List<LandProjectAsset>> _assets;
  bool _isExporting = false;
  bool _isOpeningLayout = false;
  bool _isDeleting = false;

  @override
  void initState() {
    super.initState();
    _details = _loadDetails();
    _assets = widget.apiService.listProjectAssets(_project.id);
  }

  Future<_ProjectDetailsData> _loadDetails() async {
    final response = await widget.apiService.getProject(_project.id);
    final summary = response['project'];
    if (summary is Map) {
      try {
        _project = LandProject.fromJson(Map<String, dynamic>.from(summary));
      } on FormatException {
        // Keep the summary passed by the projects list if the response omits it.
      }
    }

    final projectBoundary = _coordinatesFrom(response['boundary']);
    final preferences = response['planning_preferences'] is Map
        ? Map<String, dynamic>.from(response['planning_preferences'] as Map)
        : const <String, dynamic>{};
    final analysis = response['analysis'] is Map
        ? Map<String, dynamic>.from(response['analysis'] as Map)
        : const <String, dynamic>{};
    final projectRecord = response['project'];
    final selectedLayoutId = projectRecord is Map
        ? projectRecord['selected_layout_id']?.toString()
        : _project.selectedLayoutId;
    final latestLayout = response['latest_layout'];
    final latestLayoutId = latestLayout is Map
        ? latestLayout['id']?.toString()
        : null;
    final layoutId = latestLayoutId?.isNotEmpty == true
        ? latestLayoutId
        : selectedLayoutId;

    LandGenerationResult? result;
    if (layoutId != null && layoutId.isNotEmpty) {
      result = await widget.apiService.getProjectLayout(_project.id, layoutId);
    }
    return _ProjectDetailsData(
      result: result,
      boundary: result?.boundary.isNotEmpty == true
          ? result!.boundary
          : projectBoundary,
      preferences: preferences,
      analysis: analysis,
    );
  }

  Future<void> _openSavedLayout(_ProjectDetailsData data) async {
    final result = data.result;
    if (result == null) return;
    setState(() => _isOpeningLayout = true);
    try {
      final preferenceMap = data.preferences;
      final buildingPreferences = preferenceMap['building_preferences'];
      final buildingMap = buildingPreferences is Map
          ? Map<String, dynamic>.from(buildingPreferences)
          : const <String, dynamic>{};
      final planningConstraints = preferenceMap['planning_constraints'];
      final requirements = LandPlanningRequirements(
        plotWidth: _preferenceDouble(preferenceMap['plot_width']),
        plotLength: _preferenceDouble(preferenceMap['plot_length']),
        roadWidth: _preferenceDouble(preferenceMap['road_width']) ?? 4,
        setbackDistance:
            _preferenceDouble(preferenceMap['setback_distance']) ?? 1,
        openSpacePercentage:
            _preferenceDouble(preferenceMap['open_space_percentage']) ?? 10,
        roadNetworkPreference:
            preferenceMap['road_network_preference']?.toString() ?? 'auto',
        preferredOrientation:
            preferenceMap['preferred_orientation']?.toString() ?? 'auto',
        planningMode: preferenceMap['planning_mode']?.toString() ?? 'automatic',
        optimizationObjective:
            preferenceMap['optimization_objective']?.toString() ??
            (planningConstraints is Map
                ? planningConstraints['optimization_objective']?.toString()
                : null) ??
            'balanced_development',
        extrusionHeight:
            _preferenceDouble(buildingMap['extrusion_height']) ?? 0.5,
        buildingHeight:
            _preferenceDouble(buildingMap['building_height']) ??
            conceptualBuildingHeightMeters,
        landType: preferenceMap['land_type']?.toString(),
        governmentRuleSet:
            (preferenceMap['planning_rule_set'] ??
                    preferenceMap['government_rule_set'])
                ?.toString(),
        planningArea: preferenceMap['planning_area']?.toString() ?? 'unknown',
        requestedPlotCount: _preferenceInt(
          preferenceMap['requested_plot_count'],
        ),
        minimumPlotCount: _preferenceInt(preferenceMap['minimum_plot_count']),
        maximumPlotCount: _preferenceInt(preferenceMap['maximum_plot_count']),
        minPlotArea: _preferenceDouble(preferenceMap['min_plot_area']),
        maxPlotArea: _preferenceDouble(preferenceMap['max_plot_area']),
        planningConstraints: planningConstraints is Map
            ? Map<String, Object?>.from(planningConstraints)
            : null,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => LandResultsScreen(
            result: result,
            coordinates: data.boundary.isNotEmpty
                ? data.boundary
                : result.boundary,
            requirements: requirements,
            apiService: widget.apiService,
          ),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      final message = error is LandApiException
          ? error.message
          : 'Could not open the saved layout: $error';
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(message)));
    } finally {
      if (mounted) setState(() => _isOpeningLayout = false);
    }
  }

  Future<void> _editProject() async {
    final nameController = TextEditingController(text: _project.name);
    final locationController = TextEditingController(
      text: _project.location ?? '',
    );
    final descriptionController = TextEditingController(
      text: _project.description ?? '',
    );
    final formKey = GlobalKey<FormState>();
    final update = await showDialog<LandProject>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Edit project'),
        content: Form(
          key: formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextFormField(
                  controller: nameController,
                  autofocus: true,
                  maxLength: 200,
                  decoration: const InputDecoration(labelText: 'Project name'),
                  validator: (value) => value == null || value.trim().isEmpty
                      ? 'Enter a project name'
                      : null,
                ),
                TextFormField(
                  controller: locationController,
                  maxLength: 300,
                  decoration: const InputDecoration(labelText: 'Location'),
                ),
                TextFormField(
                  controller: descriptionController,
                  maxLines: 3,
                  maxLength: 4000,
                  decoration: const InputDecoration(labelText: 'Description'),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Cancel'),
          ),
          FilledButton(
            key: const ValueKey('save-project-edits'),
            onPressed: () async {
              if (!formKey.currentState!.validate()) return;
              try {
                final edited = await widget.apiService.updateProject(
                  projectId: _project.id,
                  name: nameController.text.trim(),
                  location: locationController.text.trim(),
                  description: descriptionController.text.trim(),
                );
                if (dialogContext.mounted) Navigator.pop(dialogContext, edited);
              } catch (error) {
                if (dialogContext.mounted) {
                  ScaffoldMessenger.of(dialogContext).showSnackBar(
                    SnackBar(content: Text('Could not update project: $error')),
                  );
                }
              }
            },
            child: const Text('Save changes'),
          ),
        ],
      ),
    );
    nameController.dispose();
    locationController.dispose();
    descriptionController.dispose();
    if (update != null && mounted) {
      setState(() {
        _project = update;
        _details = _loadDetails();
      });
    }
  }

  Future<void> _deleteProject() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Delete project?'),
        content: Text(
          '“${_project.name}” and its saved layouts and exports will be deleted. This cannot be undone.',
        ),
        actions: [
          TextButton(
            key: const ValueKey('cancel-project-delete'),
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            key: const ValueKey('confirm-project-delete'),
            style: FilledButton.styleFrom(
              backgroundColor: Theme.of(context).colorScheme.error,
            ),
            onPressed: () => Navigator.pop(dialogContext, true),
            child: const Text('Delete project'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _isDeleting = true);
    try {
      await widget.apiService.deleteProject(_project.id);
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not delete project: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _isDeleting = false);
    }
  }

  Future<void> _export(LandProjectAsset asset) async {
    setState(() => _isExporting = true);
    try {
      final bytes = await widget.apiService.downloadProjectAsset(
        _project.id,
        asset.id,
      );
      if (!mounted) return;
      final savedPath = await FilePicker.saveFile(
        fileName: asset.fileName,
        bytes: bytes,
      );
      if (!mounted || savedPath == null) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Export saved to $savedPath')));
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Export failed: $error')));
      }
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  double? _preferenceDouble(dynamic value) {
    if (value is num) return value.toDouble();
    if (value is String) return double.tryParse(value);
    return null;
  }

  int? _preferenceInt(dynamic value) {
    if (value is num) return value.toInt();
    if (value is String) return int.tryParse(value);
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final scaffold = Scaffold(
      appBar: AppBar(
        toolbarHeight: 68,
        title: Text(
          'Project details',
          style: const TextStyle(fontFamily: 'Georgia', fontSize: 26),
        ),
        actions: [
          IconButton(
            key: const ValueKey('edit-project-button'),
            tooltip: 'Edit project',
            onPressed: _editProject,
            icon: const Icon(Icons.edit_outlined),
          ),
          IconButton(
            key: const ValueKey('delete-project-button'),
            tooltip: 'Delete project',
            onPressed: _isDeleting ? null : _deleteProject,
            icon: const Icon(Icons.delete_outline_rounded),
          ),
        ],
      ),
      body: FutureBuilder<_ProjectDetailsData>(
        future: _details,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: VinyasaErrorState(
                  title: 'Unable to load project details',
                  message: snapshot.error.toString(),
                  onRetry: () => setState(() => _details = _loadDetails()),
                ),
              ),
            );
          }
          final data = snapshot.data!;
          return LayoutBuilder(
            builder: (context, constraints) {
              final wide = constraints.maxWidth >= 980;
              final overview = _ProjectOverview(
                project: _project,
                data: data,
                assets: _assets,
                onOpenLayout: data.result == null || _isOpeningLayout
                    ? null
                    : () => _openSavedLayout(data),
                isOpeningLayout: _isOpeningLayout,
                onExport: _export,
                isExporting: _isExporting,
                onReloadAssets: () => setState(
                  () => _assets = widget.apiService.listProjectAssets(
                    _project.id,
                  ),
                ),
              );
              return SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 1240),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          _project.name,
                          style: Theme.of(context).textTheme.headlineMedium,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Project information, saved geometry and available exports.',
                          style: Theme.of(context).textTheme.bodyMedium
                              ?.copyWith(color: palette.secondaryText),
                        ),
                        const SizedBox(height: 18),
                        if (wide)
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                flex: 3,
                                child: _ProjectGeometryPanel(data: data),
                              ),
                              const SizedBox(width: 18),
                              Expanded(child: overview),
                            ],
                          )
                        else ...[
                          _ProjectGeometryPanel(data: data),
                          const SizedBox(height: 14),
                          overview,
                        ],
                        const SizedBox(height: 18),
                        if (wide)
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                flex: 3,
                                child: _ProjectBlueprint(data: data),
                              ),
                              const SizedBox(width: 18),
                              Expanded(
                                child: _ProjectInformation(
                                  project: _project,
                                  data: data,
                                ),
                              ),
                            ],
                          )
                        else ...[
                          _ProjectBlueprint(data: data),
                          const SizedBox(height: 14),
                          _ProjectInformation(project: _project, data: data),
                        ],
                      ],
                    ),
                  ),
                ),
              );
            },
          );
        },
      ),
    );
    return VinyasaDesktopShell(activeLabel: 'Projects', child: scaffold);
  }
}

class _ProjectDetailsData {
  const _ProjectDetailsData({
    required this.boundary,
    required this.preferences,
    required this.analysis,
    this.result,
  });

  final List<List<double>> boundary;
  final LandGenerationResult? result;
  final Map<String, dynamic> preferences;
  final Map<String, dynamic> analysis;

  double? get area => result?.area ?? _numeric(analysis['area']);
  double? get perimeter => result?.perimeter ?? _numeric(analysis['perimeter']);
  int? get plotCount {
    if (result != null) return result!.totalPlots;
    final count = analysis['plot_count'] ?? analysis['total_plots'];
    return count is num ? count.toInt() : int.tryParse(count?.toString() ?? '');
  }
}

class _ProjectOverview extends StatelessWidget {
  const _ProjectOverview({
    required this.project,
    required this.data,
    required this.assets,
    required this.onOpenLayout,
    required this.isOpeningLayout,
    required this.onExport,
    required this.isExporting,
    required this.onReloadAssets,
  });

  final LandProject project;
  final _ProjectDetailsData data;
  final Future<List<LandProjectAsset>> assets;
  final VoidCallback? onOpenLayout;
  final bool isOpeningLayout;
  final ValueChanged<LandProjectAsset> onExport;
  final bool isExporting;
  final VoidCallback onReloadAssets;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  project.name,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              VinyasaStatus(
                label: project.status,
                kind: VinyasaStatusKind.neutral,
              ),
            ],
          ),
          if ((project.intendedLandUse ?? '').trim().isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              project.intendedLandUse!,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
          if ((project.location ?? '').trim().isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              project.location!,
              style: Theme.of(context).textTheme.bodySmall
                  ?.copyWith(color: palette.secondaryText),
            ),
          ],
          const Divider(height: 24),
          Text(
            'Project measurements',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          if (data.area != null)
            _MetricRow(
              label: 'Site area',
              value: '${_formatNumber(data.area!)} m²',
            ),
          if (data.perimeter != null)
            _MetricRow(
              label: 'Perimeter',
              value: '${_formatNumber(data.perimeter!)} m',
            ),
          if (data.plotCount != null)
            _MetricRow(label: 'Plot count', value: '${data.plotCount}'),
          if (project.createdAt != null)
            _MetricRow(
              label: 'Recorded on',
              value: _formatDateTime(project.createdAt!),
            ),
          if (project.updatedAt != null)
            _MetricRow(
              label: 'Last saved',
              value: _formatDateTime(project.updatedAt!),
            ),
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const ValueKey('open-saved-layout-button'),
            onPressed: onOpenLayout,
            icon: isOpeningLayout
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.open_in_new_rounded),
            label: Text(
              isOpeningLayout ? 'Opening layout…' : 'Open saved layout',
            ),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: Text(
                  'Available exports',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
              IconButton(
                tooltip: 'Refresh available exports',
                onPressed: onReloadAssets,
                icon: const Icon(Icons.refresh_rounded, size: 20),
              ),
            ],
          ),
          FutureBuilder<List<LandProjectAsset>>(
            future: assets,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Padding(
                  padding: EdgeInsets.all(12),
                  child: Center(child: CircularProgressIndicator()),
                );
              }
              if (snapshot.hasError) {
                return Text(
                  'Could not load exports: ${snapshot.error}',
                  style: Theme.of(context).textTheme.bodySmall,
                );
              }
              final available = snapshot.data ?? const <LandProjectAsset>[];
              if (available.isEmpty) {
                return Text(
                  'No generated files are available for export yet.',
                  style: Theme.of(context).textTheme.bodySmall
                      ?.copyWith(color: palette.secondaryText),
                );
              }
              return Column(
                children: [
                  for (final asset in available)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      dense: true,
                      leading: Icon(
                        asset.fileType.toLowerCase().contains('glb')
                            ? Icons.view_in_ar_outlined
                            : Icons.insert_drive_file_outlined,
                      ),
                      title: Text(
                        asset.fileName,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      subtitle: Text(
                        '${asset.fileType.toUpperCase()} · ${_formatBytes(asset.fileSize)}',
                      ),
                      trailing: IconButton(
                        tooltip: 'Export ${asset.fileName}',
                        onPressed: isExporting ? null : () => onExport(asset),
                        icon: const Icon(Icons.download_outlined),
                      ),
                    ),
                ],
              );
            },
          ),
          if (isExporting) const LinearProgressIndicator(),
        ],
      ),
    );
  }
}

class _ProjectGeometryPanel extends StatelessWidget {
  const _ProjectGeometryPanel({required this.data});

  final _ProjectDetailsData data;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 10),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    'Saved site geometry',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
                Text(
                  'BOUNDARY + LAYOUT',
                  style: Theme.of(context).textTheme.labelSmall?.copyWith(
                    color: palette.secondaryText,
                    letterSpacing: 1,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            height: 310,
            child: data.boundary.isEmpty
                ? const _GeometryUnavailable()
                : CustomPaint(
                    painter: _GeometryPainter(
                      boundary: data.boundary,
                      plots:
                          data.result?.plots
                              .map((plot) => _coordinatesFrom(plot['boundary']))
                              .where((plot) => plot.isNotEmpty)
                              .toList(growable: false) ??
                          const [],
                      lineColor: palette.technicalHighlight,
                    ),
                    child: const SizedBox.expand(),
                  ),
          ),
        ],
      ),
    );
  }
}

class _ProjectBlueprint extends StatelessWidget {
  const _ProjectBlueprint({required this.data});

  final _ProjectDetailsData data;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 10),
            child: Text(
              '2D Blueprint',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          SizedBox(
            height: 320,
            child: data.boundary.isEmpty
                ? const _GeometryUnavailable()
                : CustomPaint(
                    painter: _GeometryPainter(
                      boundary: data.boundary,
                      plots:
                          data.result?.plots
                              .map((plot) => _coordinatesFrom(plot['boundary']))
                              .where((plot) => plot.isNotEmpty)
                              .toList(growable: false) ??
                          const [],
                      lineColor: palette.technicalHighlight,
                    ),
                    child: const SizedBox.expand(),
                  ),
          ),
        ],
      ),
    );
  }
}

class _GeometryUnavailable extends StatelessWidget {
  const _GeometryUnavailable();

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return ColoredBox(
      color: palette.surface,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                Icons.architecture_outlined,
                size: 34,
                color: palette.secondaryText,
              ),
              const SizedBox(height: 10),
              Text(
                'Preview unavailable',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 4),
              Text(
                'This project has no saved boundary or layout geometry.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ProjectInformation extends StatelessWidget {
  const _ProjectInformation({required this.project, required this.data});

  final LandProject project;
  final _ProjectDetailsData data;

  @override
  Widget build(BuildContext context) {
    return VinyasaPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Project information',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const Divider(height: 20),
          if ((project.location ?? '').trim().isNotEmpty)
            _MetricRow(label: 'Location', value: project.location!.trim()),
          if ((project.intendedLandUse ?? '').trim().isNotEmpty)
            _MetricRow(label: 'Project type', value: project.intendedLandUse!),
          if ((project.inputMethod ?? '').trim().isNotEmpty)
            _MetricRow(label: 'Created from', value: project.inputMethod!),
          if ((project.description ?? '').trim().isNotEmpty) ...[
            const Divider(height: 20),
            Text('Description', style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 8),
            Text(project.description!),
          ],
          if (data.result == null && data.boundary.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(
              'A boundary is saved, but no generated layout is available to reopen.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _MetricRow extends StatelessWidget {
  const _MetricRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 5),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: Text(label)),
        const SizedBox(width: 12),
        Flexible(
          child: Text(
            value,
            textAlign: TextAlign.end,
            style: Theme.of(context).textTheme.bodyMedium,
          ),
        ),
      ],
    ),
  );
}

class _GeometryPainter extends CustomPainter {
  const _GeometryPainter({
    required this.boundary,
    required this.plots,
    required this.lineColor,
  });

  final List<List<double>> boundary;
  final List<List<List<double>>> plots;
  final Color lineColor;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(
      Offset.zero & size,
      Paint()..color = const Color(0xFF1B2229),
    );
    if (boundary.length < 3 || size.isEmpty) return;
    final points = <List<double>>[
      ...boundary,
      for (final plot in plots) ...plot,
    ];
    final minX = points.map((point) => point[0]).reduce(math.min);
    final maxX = points.map((point) => point[0]).reduce(math.max);
    final minY = points.map((point) => point[1]).reduce(math.min);
    final maxY = points.map((point) => point[1]).reduce(math.max);
    final rangeX = math.max(maxX - minX, .001);
    final rangeY = math.max(maxY - minY, .001);
    final inset = math.min(size.width, size.height) * .1;
    final scale = math.min(
      (size.width - 2 * inset) / rangeX,
      (size.height - 2 * inset) / rangeY,
    );
    final offset = Offset(
      (size.width - rangeX * scale) / 2,
      (size.height - rangeY * scale) / 2,
    );
    Offset mapPoint(List<double> point) => Offset(
      offset.dx + (point[0] - minX) * scale,
      size.height - offset.dy - (point[1] - minY) * scale,
    );
    Path pathFor(List<List<double>> polygon) {
      final first = mapPoint(polygon.first);
      final path = Path()..moveTo(first.dx, first.dy);
      for (final point in polygon.skip(1)) {
        final mapped = mapPoint(point);
        path.lineTo(mapped.dx, mapped.dy);
      }
      return path..close();
    }

    final boundaryPath = pathFor(boundary);
    canvas.drawPath(
      boundaryPath,
      Paint()..color = lineColor.withValues(alpha: .06),
    );
    canvas.drawPath(
      boundaryPath,
      Paint()
        ..color = lineColor.withValues(alpha: .9)
        ..strokeWidth = 2
        ..style = PaintingStyle.stroke,
    );
    final plotPaint = Paint()
      ..color = lineColor.withValues(alpha: .55)
      ..strokeWidth = 1
      ..style = PaintingStyle.stroke;
    for (final plot in plots.where((item) => item.length >= 3)) {
      canvas.drawPath(pathFor(plot), plotPaint);
    }
  }

  @override
  bool shouldRepaint(covariant _GeometryPainter oldDelegate) =>
      oldDelegate.boundary != boundary ||
      oldDelegate.plots != plots ||
      oldDelegate.lineColor != lineColor;
}

List<List<double>> _coordinatesFrom(dynamic source) {
  dynamic value = source;
  if (value is Map) {
    value =
        value['local_coordinates'] ?? value['coordinates'] ?? value['boundary'];
  }
  if (value is! List) return const [];
  final coordinates = <List<double>>[];
  for (final point in value) {
    if (point is! List ||
        point.length < 2 ||
        point[0] is! num ||
        point[1] is! num) {
      return const [];
    }
    coordinates.add([
      (point[0] as num).toDouble(),
      (point[1] as num).toDouble(),
    ]);
  }
  return coordinates.length >= 3 ? coordinates : const [];
}

double? _numeric(dynamic value) =>
    value is num && value.isFinite ? value.toDouble() : null;

String _formatNumber(double value) => value == value.roundToDouble()
    ? value.toInt().toString()
    : value.toStringAsFixed(1);

String _formatDateTime(DateTime value) {
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];
  final local = value.toLocal();
  final hour = local.hour % 12 == 0 ? 12 : local.hour % 12;
  final minute = local.minute.toString().padLeft(2, '0');
  final meridiem = local.hour >= 12 ? 'PM' : 'AM';
  return '${local.day} ${months[local.month - 1]} ${local.year}, $hour:$minute $meridiem';
}

String _formatBytes(int bytes) {
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(0)} KB';
  return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
}
