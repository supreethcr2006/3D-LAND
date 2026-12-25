import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../core/constants/app_constants.dart';
import '../../core/network/land_api_service.dart';
import '../land_input/land_input_screen.dart';
import '../csv_upload/csv_upload_screen.dart';
import '../map_selection/map_selection_screen.dart';
import '../results/land_results_screen.dart';

typedef ProjectFileSaver = Future<String?> Function(
  String fileName,
  Uint8List bytes,
);

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({
    super.key,
    this.service,
    this.saveFile,
    this.modelViewerBuilder,
  });

  final LandApiService? service;
  final ProjectFileSaver? saveFile;
  final WidgetBuilder? modelViewerBuilder;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  late final LandApiService _service =
      widget.service ?? LandApiService.instance;
  late Future<List<LandProject>> _projectsFuture;
  String? _busyKey;

  @override
  void initState() {
    super.initState();
    _projectsFuture = _service.listProjects();
  }

  void _refreshProjects() {
    setState(() {
      _projectsFuture = _service.listProjects();
    });
  }

  void _openLandInput(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const LandInputScreen()),
    );
  }

  Future<Map<String, dynamic>> _loadLatestLayout(LandProject project) async {
    final details = await _service.getProject(project.id);
    return _latestLayout(details);
  }

  Map<String, dynamic> _latestLayout(Map<String, dynamic> details) {
    final latest = _mapValue(details['latest_layout'], 'latest layout');
    if (latest['status'] != 'completed') {
      throw const LandApiException(
        'This project does not have a completed saved layout yet.',
      );
    }
    if (latest['id'] is! String || (latest['id'] as String).isEmpty) {
      throw const FormatException('Saved project layout has no identifier.');
    }
    return latest;
  }

  Future<void> _openProject(LandProject project) async {
    final key = '${project.id}:open';
    setState(() => _busyKey = key);
    try {
      final details = await _service.getProject(project.id);
      final boundary = _mapValue(details['boundary'], 'land boundary');
      final coordinates = _coordinates(boundary['original_coordinates']);
      final latest = _latestLayout(details);
      final result = await _service.getProjectLayout(
        project.id,
        latest['id'] as String,
      );
      final preferencesValue = details['planning_preferences'];
      final preferences = preferencesValue is Map
          ? Map<String, dynamic>.from(preferencesValue)
          : <String, dynamic>{};
      final savedDimensions = result.layout ?? const <String, dynamic>{};
      final requirements = LandPlanningRequirements(
        plotWidth:
            _optionalNumber(preferences, 'plot_width') ??
            _optionalNumber(savedDimensions, 'plot_width'),
        plotLength:
            _optionalNumber(preferences, 'plot_length') ??
            _optionalNumber(savedDimensions, 'plot_length'),
        roadWidth: _numberOr(preferences, 'road_width', 4),
        setbackDistance: _numberOr(preferences, 'setback_distance', 1),
        openSpacePercentage: _numberOr(
          preferences,
          'open_space_percentage',
          10,
        ),
        preferredOrientation: _stringOr(
          preferences,
          'preferred_orientation',
          'auto',
        ),
        planningMode: _stringOr(preferences, 'planning_mode', 'automatic'),
        landType: _optionalString(preferences, 'land_type'),
        governmentRuleSet: _optionalString(preferences, 'planning_rule_set'),
        planningArea: _stringOr(preferences, 'planning_area', 'unknown'),
        planningConstraints: preferences['planning_constraints'] is Map
            ? Map<String, Object?>.from(
                preferences['planning_constraints'] as Map,
              )
            : null,
      );
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => LandResultsScreen(
            result: result,
            coordinates: coordinates,
            requirements: requirements,
            service: _service,
            modelViewerBuilder: widget.modelViewerBuilder,
          ),
        ),
      );
    } on LandApiException catch (error) {
      _showMessage(error.message);
    } on FormatException catch (error) {
      _showMessage('Could not restore saved project: ${error.message}');
    } catch (error) {
      _showMessage('Could not open saved project: $error');
    } finally {
      if (mounted) setState(() => _busyKey = null);
    }
  }

  Future<void> _downloadProjectFile(
    LandProject project, {
    required bool asJson,
  }) async {
    final key = '${project.id}:${asJson ? 'json' : 'glb'}';
    setState(() => _busyKey = key);
    try {
      final latest = await _loadLatestLayout(project);
      final layoutId = latest['id'] as String;
      late final Uint8List bytes;
      late final String fileName;
      if (asJson) {
        bytes = await _service.downloadProjectLayoutJson(project.id, layoutId);
        final safeName = _safeFileName(project.name);
        fileName = '$safeName-v${latest['version'] ?? 'latest'}.json';
      } else {
        final assets = await _service.listProjectAssets(project.id);
        final matchingAssets = assets.where(
          (asset) =>
              asset.fileType.toLowerCase() == 'glb' &&
              asset.layoutId == layoutId,
        );
        if (matchingAssets.isEmpty) {
          throw const LandApiException(
            'No saved GLB is available for the latest layout.',
          );
        }
        final asset = matchingAssets.first;
        bytes = await _service.downloadProjectAsset(project.id, asset.id);
        fileName = asset.fileName;
      }

      final savedPath = await (widget.saveFile ?? _saveFileWithPicker)(
        fileName,
        bytes,
      );
      if (!mounted) return;
      _showMessage(
        savedPath == null ? 'Download cancelled.' : 'Saved $fileName.',
      );
    } on LandApiException catch (error) {
      _showMessage(error.message);
    } catch (error) {
      _showMessage('Could not download project file: $error');
    } finally {
      if (mounted) setState(() => _busyKey = null);
    }
  }

  Future<String?> _saveFileWithPicker(String fileName, Uint8List bytes) async =>
      (await FilePicker.saveFile(fileName: fileName, bytes: bytes))?.toString();

  Map<String, dynamic> _mapValue(Object? value, String field) {
    if (value is Map) return Map<String, dynamic>.from(value);
    throw FormatException('Saved project is missing $field.');
  }

  List<List<double>> _coordinates(Object? value) {
    if (value is! List || value.length < 4) {
      throw const FormatException(
        'Saved project does not contain a valid land boundary.',
      );
    }
    return value.map((point) {
      if (point is! List ||
          point.length != 2 ||
          point.any(
            (coordinate) => coordinate is! num || !coordinate.isFinite,
          )) {
        throw const FormatException(
          'Saved project boundary contains invalid coordinates.',
        );
      }
      return point.map((coordinate) => (coordinate as num).toDouble()).toList();
    }).toList();
  }

  double? _optionalNumber(Map<String, dynamic> values, String key) {
    final value = values[key];
    if (value == null) return null;
    if (value is num && value.isFinite) return value.toDouble();
    throw FormatException('Saved project has an invalid "$key" preference.');
  }

  double _numberOr(Map<String, dynamic> values, String key, double fallback) =>
      _optionalNumber(values, key) ?? fallback;

  String _stringOr(Map<String, dynamic> values, String key, String fallback) {
    final value = values[key];
    return value is String && value.isNotEmpty ? value : fallback;
  }

  String? _optionalString(Map<String, dynamic> values, String key) {
    final value = values[key];
    if (value == null) return null;
    if (value is String) return value;
    throw FormatException('Saved project has an invalid "$key" preference.');
  }

  String _safeFileName(String name) {
    final safeName = name
        .trim()
        .replaceAll(RegExp(r'[^A-Za-z0-9._-]+'), '_')
        .replaceAll(RegExp(r'^_+|_+$'), '');
    return safeName.isEmpty ? 'land-project' : safeName;
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Widget _workspaceContent(Color accent) {
    return FutureBuilder<List<LandProject>>(
      future: _projectsFuture,
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return _workspacePanel(
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                SizedBox.square(
                  dimension: 20,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                SizedBox(width: 12),
                Text(
                  'Loading saved projects...',
                  style: TextStyle(color: Color(0xFF91A1A9)),
                ),
              ],
            ),
          );
        }
        if (snapshot.hasError) {
          return _workspacePanel(
            child: Column(
              children: [
                Icon(Icons.cloud_off_outlined, color: accent, size: 30),
                const SizedBox(height: 10),
                const Text(
                  'Could not load saved projects.',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  '${snapshot.error}',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: Color(0xFF91A1A9),
                    fontSize: 12,
                  ),
                ),
                TextButton.icon(
                  onPressed: _refreshProjects,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Retry'),
                ),
              ],
            ),
          );
        }
        final projects = snapshot.data ?? const <LandProject>[];
        if (projects.isEmpty) {
          return _workspacePanel(
            child: Column(
              children: [
                Container(
                  padding: const EdgeInsets.all(15),
                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: 0.09),
                    shape: BoxShape.circle,
                  ),
                  child: Icon(
                    Icons.folder_open_rounded,
                    size: 32,
                    color: accent,
                  ),
                ),
                const SizedBox(height: 13),
                const Text(
                  'No projects yet',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'Your saved land projects will appear here.',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: Color(0xFF91A1A9),
                    fontSize: 12,
                    height: 1.5,
                  ),
                ),
              ],
            ),
          );
        }
        return Column(
          children: projects
              .map((project) => _projectCard(project, accent))
              .toList(growable: false),
        );
      },
    );
  }

  Widget _workspacePanel({required Widget child}) => Container(
    width: double.infinity,
    padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 27),
    decoration: BoxDecoration(
      color: const Color(0xFF141E24),
      borderRadius: BorderRadius.circular(19),
      border: Border.all(color: Colors.white.withValues(alpha: 0.07)),
    ),
    child: child,
  );

  Widget _projectCard(LandProject project, Color accent) {
    final details = [
      if (project.intendedLandUse != null &&
          project.intendedLandUse!.trim().isNotEmpty)
        project.intendedLandUse!,
      if (project.location != null && project.location!.trim().isNotEmpty)
        project.location!,
    ];
    final isOpening = _busyKey == '${project.id}:open';
    final isDownloadingGlb = _busyKey == '${project.id}:glb';
    final isDownloadingJson = _busyKey == '${project.id}:json';
    final isBusy = _busyKey != null;
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: const Color(0xFF141E24),
        borderRadius: BorderRadius.circular(17),
        border: Border.all(color: Colors.white.withValues(alpha: 0.07)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.folder_copy_outlined, color: accent),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  project.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  project.status,
                  style: TextStyle(color: accent, fontSize: 11),
                ),
              ),
            ],
          ),
          if (details.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              details.join(' • '),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Color(0xFF91A1A9), fontSize: 12),
            ),
          ],
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              OutlinedButton.icon(
                onPressed: isBusy ? null : () => _openProject(project),
                icon: isOpening
                    ? const SizedBox.square(
                        dimension: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.open_in_new),
                label: Text(isOpening ? 'Opening...' : 'Open'),
              ),
              TextButton.icon(
                onPressed: isBusy
                    ? null
                    : () => _downloadProjectFile(project, asJson: false),
                icon: isDownloadingGlb
                    ? const SizedBox.square(
                        dimension: 15,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.download_outlined),
                label: const Text('GLB'),
              ),
              TextButton.icon(
                onPressed: isBusy
                    ? null
                    : () => _downloadProjectFile(project, asJson: true),
                icon: isDownloadingJson
                    ? const SizedBox.square(
                        dimension: 15,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.data_object),
                label: const Text('JSON'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  void _openCsvUpload(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const CsvUploadScreen()),
    );
  }

  void _openMapSelection(BuildContext context) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const MapSelectionScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    const accent = Color(0xFF38D6B0);
    const background = Color(0xFF0B1115);

    return Scaffold(
      backgroundColor: background,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 18, 20, 30),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 720),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // BRAND HEADER
                  Row(
                    children: [
                      Container(
                        height: 46,
                        width: 46,
                        decoration: BoxDecoration(
                          gradient: const LinearGradient(
                            colors: [Color(0xFF168F78), Color(0xFF38D6B0)],
                          ),
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: const Icon(
                          Icons.architecture_rounded,
                          color: Colors.white,
                          size: 27,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              AppConstants.appName,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 21,
                                fontWeight: FontWeight.w800,
                                letterSpacing: 2,
                              ),
                            ),
                            const Text(
                              'BEYOND THE BLUEPRINT',
                              style: TextStyle(
                                color: accent,
                                fontSize: 9,
                                letterSpacing: 2,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.all(11),
                        decoration: BoxDecoration(
                          color: const Color(0xFF172229),
                          borderRadius: BorderRadius.circular(13),
                          border: Border.all(
                            color: Colors.white.withValues(alpha: 0.07),
                          ),
                        ),
                        child: const Icon(
                          Icons.grid_view_rounded,
                          color: Colors.white70,
                          size: 21,
                        ),
                      ),
                    ],
                  ),

                  const SizedBox(height: 35),

                  // WELCOME
                  const Text(
                    'YOUR LAND.',
                    style: TextStyle(
                      color: Colors.white70,
                      fontSize: 13,
                      letterSpacing: 3,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 7),
                  const Text(
                    'Designed with intelligence.',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 27,
                      fontWeight: FontWeight.w800,
                      height: 1.2,
                    ),
                  ),
                  const SizedBox(height: 10),
                  const Text(
                    'Transform land boundaries into smarter '
                    'development layouts.',
                    style: TextStyle(
                      color: Color(0xFF91A1A9),
                      fontSize: 14,
                      height: 1.6,
                    ),
                  ),

                  const SizedBox(height: 27),

                  // MAIN PROJECT CARD
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [
                          Color(0xFF125B50),
                          Color(0xFF137E6B),
                          Color(0xFF164A48),
                        ],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(23),
                      border: Border.all(color: accent.withValues(alpha: 0.25)),
                      boxShadow: [
                        BoxShadow(
                          color: accent.withValues(alpha: 0.08),
                          blurRadius: 25,
                          offset: const Offset(0, 10),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: Colors.white.withValues(alpha: 0.13),
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: const Icon(
                                Icons.add_location_alt_rounded,
                                color: Colors.white,
                                size: 28,
                              ),
                            ),
                            const Text(
                              'SMART LAND PLANNING',
                              style: TextStyle(
                                color: Colors.white70,
                                fontSize: 9,
                                letterSpacing: 1.5,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 22),
                        const Text(
                          'Start a New\nLand Project',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 25,
                            fontWeight: FontWeight.w800,
                            height: 1.2,
                          ),
                        ),
                        const SizedBox(height: 9),
                        const Text(
                          'Define your land. Set your requirements. '
                          'Generate an intelligent subdivision.',
                          style: TextStyle(
                            color: Colors.white70,
                            fontSize: 13,
                            height: 1.5,
                          ),
                        ),
                        const SizedBox(height: 22),
                        SizedBox(
                          width: double.infinity,
                          height: 49,
                          child: ElevatedButton(
                            onPressed: () => _openLandInput(context),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Colors.white,
                              foregroundColor: const Color(0xFF116455),
                              elevation: 0,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(13),
                              ),
                            ),
                            child: const Row(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Text(
                                  'Create New Project',
                                  style: TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 14,
                                  ),
                                ),
                                SizedBox(width: 9),
                                Icon(Icons.arrow_forward_rounded, size: 19),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),

                  const SizedBox(height: 32),

                  // PLANNING TOOLS
                  _sectionHeader('Planning Tools', 'Choose how to begin'),
                  const SizedBox(height: 16),

                  _buildToolCard(
                    icon: Icons.edit_location_alt_rounded,
                    title: AppConstants.manualInput,
                    description: 'Define land boundary coordinates manually',
                    tag: 'MANUAL',
                    onTap: () => _openLandInput(context),
                  ),
                  _buildToolCard(
                    icon: Icons.upload_file_rounded,
                    title: AppConstants.csvUpload,
                    description: 'Import survey coordinates from a CSV file',
                    tag: 'UPLOAD',
                    onTap: () => _openCsvUpload(context),
                  ),
                  _buildToolCard(
                    icon: Icons.map_outlined,
                    title: AppConstants.mapSelection,
                    description: 'Select and define your land on a map',
                    tag: 'MAP',
                    onTap: () => _openMapSelection(context),
                  ),

                  const SizedBox(height: 23),

                  // WORKSPACE
                  Row(
                    children: [
                      Expanded(
                        child: _sectionHeader(
                          'Your Workspace',
                          'Your saved projects',
                        ),
                      ),
                      IconButton(
                        tooltip: 'Refresh saved projects',
                        onPressed: _refreshProjects,
                        icon: const Icon(
                          Icons.refresh_rounded,
                          color: Color(0xFF38D6B0),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 15),
                  _workspaceContent(accent),

                  const SizedBox(height: 24),

                  const Center(
                    child: Text(
                      'VINYASA  •  BEYOND THE BLUEPRINT',
                      style: TextStyle(
                        color: Color(0xFF60717A),
                        fontSize: 10,
                        letterSpacing: 1.4,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _sectionHeader(String title, String subtitle) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 20,
            fontWeight: FontWeight.w800,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          subtitle,
          style: const TextStyle(color: Color(0xFF81929A), fontSize: 12),
        ),
      ],
    );
  }

  Widget _buildToolCard({
    required IconData icon,
    required String title,
    required String description,
    required String tag,
    required VoidCallback onTap,
  }) {
    const accent = Color(0xFF38D6B0);

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: const Color(0xFF141E24),
        borderRadius: BorderRadius.circular(17),
        border: Border.all(color: Colors.white.withValues(alpha: 0.07)),
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(17),
          child: Padding(
            padding: const EdgeInsets.all(15),
            child: Row(
              children: [
                Container(
                  height: 49,
                  width: 49,
                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: 0.10),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(icon, color: accent, size: 25),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 5),
                      Text(
                        description,
                        style: const TextStyle(
                          color: Color(0xFF91A1A9),
                          fontSize: 11,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                const Icon(
                  Icons.arrow_forward_ios_rounded,
                  color: accent,
                  size: 15,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
