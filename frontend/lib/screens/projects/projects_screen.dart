import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../create_project/create_project_screen.dart';
import 'project_details_screen.dart';

class ProjectsScreen extends StatefulWidget {
  const ProjectsScreen({
    super.key,
    this.apiService,
    this.showDesktopShell = true,
  });

  final LandApiService? apiService;
  final bool showDesktopShell;

  @override
  State<ProjectsScreen> createState() => _ProjectsScreenState();
}

class _ProjectsScreenState extends State<ProjectsScreen> {
  late Future<List<LandProject>> _future;
  final TextEditingController _searchController = TextEditingController();
  final Map<String, Future<_ProjectPreviewData?>> _previews = {};
  String _search = '';
  String _sort = 'Modified';
  bool? _gridView;

  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  @override
  void initState() {
    super.initState();
    _future = _service.listProjects();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  void _reload() {
    _previews.clear();
    setState(() => _future = _service.listProjects());
  }

  Future<void> _createProject() async {
    await Navigator.push<void>(
      context,
      MaterialPageRoute<void>(builder: (_) => const CreateProjectScreen()),
    );
    if (mounted) _reload();
  }

  Future<_ProjectPreviewData?> _loadPreview(LandProject project) async {
    try {
      final detail = await _service.getProject(project.id);
      final summary = detail['project'];
      final selectedLayoutId = summary is Map
          ? summary['selected_layout_id']?.toString()
          : project.selectedLayoutId;
      final latestLayout = detail['latest_layout'];
      final latestLayoutId = latestLayout is Map
          ? latestLayout['id']?.toString()
          : null;
      final layoutId = latestLayoutId?.isNotEmpty == true
          ? latestLayoutId
          : selectedLayoutId;
      if (layoutId == null || layoutId.isEmpty) {
        return _ProjectPreviewData(
          boundary: _coordinateList(detail['boundary']),
        );
      }

      final layout = await _service.getProjectLayout(project.id, layoutId);
      return _ProjectPreviewData(
        boundary: layout.boundary.isNotEmpty
            ? layout.boundary
            : _coordinateList(detail['boundary']),
        plots: layout.plots
            .map((plot) => _coordinateList(plot['boundary']))
            .where((boundary) => boundary.isNotEmpty)
            .toList(growable: false),
        area: layout.area,
        perimeter: layout.perimeter,
        plotCount: layout.totalPlots,
      );
    } catch (_) {
      return null;
    }
  }

  Future<_ProjectPreviewData?> _previewFor(LandProject project) =>
      _previews.putIfAbsent(project.id, () => _loadPreview(project));

  void _openProject(LandProject project) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            ProjectDetailsScreen(project: project, apiService: _service),
      ),
    ).then((_) {
      if (mounted) _reload();
    });
  }

  List<LandProject> _filteredProjects(List<LandProject> allProjects) {
    final query = _search.toLowerCase();
    final projects = allProjects.where((project) {
      if (query.isEmpty) return true;
      return project.name.toLowerCase().contains(query) ||
          project.status.toLowerCase().contains(query) ||
          (project.location ?? '').toLowerCase().contains(query);
    }).toList();
    int compareDate(DateTime? a, DateTime? b) {
      if (a == null) return b == null ? 0 : 1;
      if (b == null) return -1;
      return b.compareTo(a);
    }

    projects.sort((a, b) {
      switch (_sort) {
        case 'Name':
          return a.name.toLowerCase().compareTo(b.name.toLowerCase());
        case 'Created':
          return compareDate(a.createdAt, b.createdAt);
        case 'Status':
          return a.status.toLowerCase().compareTo(b.status.toLowerCase());
        case 'Location':
          return (a.location ?? '').toLowerCase().compareTo(
            (b.location ?? '').toLowerCase(),
          );
        default:
          return compareDate(a.updatedAt, b.updatedAt);
      }
    });
    return projects;
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final width = MediaQuery.sizeOf(context).width;
    final isGrid = _gridView ?? width >= 700;
    final scaffold = Scaffold(
      key: const ValueKey('vinyasa-projects'),
      appBar: AppBar(
        toolbarHeight: 72,
        title: const Text(
          'Your projects',
          style: TextStyle(fontFamily: 'Georgia', fontSize: 28),
        ),
        actions: [
          IconButton(
            key: const ValueKey('project-view-toggle'),
            tooltip: isGrid ? 'Switch to list view' : 'Switch to grid view',
            onPressed: () => setState(() => _gridView = !isGrid),
            icon: Icon(
              isGrid ? Icons.view_list_rounded : Icons.grid_view_rounded,
            ),
          ),
          IconButton(
            tooltip: 'Refresh projects',
            onPressed: _reload,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        key: const ValueKey('projects-create-project'),
        heroTag: 'projects-new-project',
        onPressed: _createProject,
        icon: const Icon(Icons.add_rounded),
        label: const Text('Create project'),
      ),
      body: FutureBuilder<List<LandProject>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: VinyasaErrorState(
                  title: 'Unable to load projects',
                  message: snapshot.error.toString(),
                  onRetry: _reload,
                ),
              ),
            );
          }

          final allProjects = snapshot.data ?? const <LandProject>[];
          final projects = _filteredProjects(allProjects);
          return Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1240),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 12, 20, 8),
                    child: Column(
                      children: [
                        TextField(
                          key: const ValueKey('vinyasa-project-search'),
                          controller: _searchController,
                          onChanged: (value) =>
                              setState(() => _search = value.trim()),
                          decoration: const InputDecoration(
                            hintText:
                                'Search projects by name, location or status',
                            prefixIcon: Icon(Icons.search_rounded),
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          alignment: WrapAlignment.spaceBetween,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          spacing: 8,
                          runSpacing: 4,
                          children: [
                            Text(
                              '${projects.length} ${projects.length == 1 ? 'project' : 'projects'}',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                            DropdownButtonHideUnderline(
                              child: DropdownButton<String>(
                                key: const ValueKey('project-sort'),
                                value: _sort,
                                items: const [
                                  DropdownMenuItem(
                                    value: 'Modified',
                                    child: Text('Last modified'),
                                  ),
                                  DropdownMenuItem(
                                    value: 'Created',
                                    child: Text('Date created'),
                                  ),
                                  DropdownMenuItem(
                                    value: 'Name',
                                    child: Text('Name'),
                                  ),
                                  DropdownMenuItem(
                                    value: 'Status',
                                    child: Text('Status'),
                                  ),
                                  DropdownMenuItem(
                                    value: 'Location',
                                    child: Text('Location'),
                                  ),
                                ],
                                onChanged: (value) {
                                  if (value != null) {
                                    setState(() => _sort = value);
                                  }
                                },
                              ),
                            ),
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  isGrid
                                      ? Icons.grid_view_rounded
                                      : Icons.view_list_rounded,
                                  size: 18,
                                  color: palette.secondaryText,
                                ),
                                const SizedBox(width: 4),
                                Text(
                                  isGrid ? 'Grid' : 'List',
                                  style: Theme.of(context)
                                      .textTheme
                                      .labelMedium,
                                ),
                              ],
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  Expanded(
                    child: allProjects.isEmpty
                        ? _EmptyProjects(palette: palette)
                        : projects.isEmpty
                        ? Center(
                            child: Text(
                              'No projects match “$_search”.',
                              textAlign: TextAlign.center,
                            ),
                          )
                        : isGrid
                        ? GridView.builder(
                            key: const ValueKey('saved-project-grid'),
                            padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
                            gridDelegate:
                                const SliverGridDelegateWithMaxCrossAxisExtent(
                                  maxCrossAxisExtent: 400,
                                  mainAxisSpacing: 16,
                                  crossAxisSpacing: 16,
                                  childAspectRatio: 1.15,
                                ),
                            itemCount: projects.length,
                            itemBuilder: (context, index) => _ProjectGridCard(
                              project: projects[index],
                              preview: _previewFor(projects[index]),
                              onOpen: () => _openProject(projects[index]),
                            ),
                          )
                        : ListView.separated(
                            key: const ValueKey('saved-project-list'),
                            padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
                            itemCount: projects.length,
                            separatorBuilder: (_, _) =>
                                const SizedBox(height: 10),
                            itemBuilder: (context, index) => _ProjectListCard(
                              project: projects[index],
                              preview: _previewFor(projects[index]),
                              onOpen: () => _openProject(projects[index]),
                            ),
                          ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
    return widget.showDesktopShell
        ? VinyasaDesktopShell(activeLabel: 'Projects', child: scaffold)
        : scaffold;
  }
}

class _ProjectPreviewData {
  const _ProjectPreviewData({
    this.boundary = const [],
    this.plots = const [],
    this.area,
    this.perimeter,
    this.plotCount,
  });

  final List<List<double>> boundary;
  final List<List<List<double>>> plots;
  final double? area;
  final double? perimeter;
  final int? plotCount;
}

List<List<double>> _coordinateList(dynamic source) {
  dynamic value = source;
  if (value is Map) {
    value =
        value['local_coordinates'] ?? value['coordinates'] ?? value['boundary'];
  }
  if (value is! List) return const [];
  final coordinates = <List<double>>[];
  for (final item in value) {
    if (item is! List ||
        item.length < 2 ||
        item[0] is! num ||
        item[1] is! num) {
      return const [];
    }
    coordinates.add([(item[0] as num).toDouble(), (item[1] as num).toDouble()]);
  }
  return coordinates.length >= 3 ? coordinates : const [];
}

class _ProjectGridCard extends StatelessWidget {
  const _ProjectGridCard({
    required this.project,
    required this.preview,
    required this.onOpen,
  });

  final LandProject project;
  final Future<_ProjectPreviewData?> preview;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: InkWell(
        onTap: onOpen,
        borderRadius: BorderRadius.circular(VinyasaRadii.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(
              child: ClipRRect(
                borderRadius: const BorderRadius.vertical(
                  top: Radius.circular(VinyasaRadii.lg),
                ),
                child: FutureBuilder<_ProjectPreviewData?>(
                  future: preview,
                  builder: (context, snapshot) {
                    final data = snapshot.data;
                    if (data == null || data.boundary.isEmpty) {
                      return _MissingPreview(
                        loading:
                            snapshot.connectionState != ConnectionState.done,
                      );
                    }
                    return CustomPaint(
                      painter: _ProjectGeometryPainter(
                        boundary: data.boundary,
                        plots: data.plots,
                        lineColor: palette.technicalHighlight,
                      ),
                      child: const SizedBox.expand(),
                    );
                  },
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(14, 11, 14, 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          project.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                      ),
                      const SizedBox(width: 8),
                      VinyasaStatus(
                        label: project.status,
                        kind: VinyasaStatusKind.neutral,
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Text(
                    [
                          if ((project.location ?? '').trim().isNotEmpty)
                            project.location!.trim(),
                          if (project.updatedAt != null)
                            'Updated ${_formatDate(project.updatedAt!)}',
                        ].join('  ·  ').isEmpty
                        ? 'No location or saved date'
                        : [
                            if ((project.location ?? '').trim().isNotEmpty)
                              project.location!.trim(),
                            if (project.updatedAt != null)
                              'Updated ${_formatDate(project.updatedAt!)}',
                          ].join('  ·  '),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  FutureBuilder<_ProjectPreviewData?>(
                    future: preview,
                    builder: (context, snapshot) {
                      final data = snapshot.data;
                      final metrics = <String>[
                        if (data?.area != null)
                          '${_formatArea(data!.area!)} m² site',
                        if (data?.plotCount != null) '${data!.plotCount} plots',
                      ];
                      if (metrics.isEmpty) return const SizedBox(height: 8);
                      return Padding(
                        padding: const EdgeInsets.only(top: 7),
                        child: Text(
                          metrics.join('  ·  '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: Theme.of(context).textTheme.labelSmall,
                        ),
                      );
                    },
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

class _ProjectListCard extends StatelessWidget {
  const _ProjectListCard({
    required this.project,
    required this.preview,
    required this.onOpen,
  });

  final LandProject project;
  final Future<_ProjectPreviewData?> preview;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: InkWell(
        onTap: onOpen,
        borderRadius: BorderRadius.circular(VinyasaRadii.lg),
        child: SizedBox(
          height: 118,
          child: Row(
            children: [
              SizedBox(
                width: 120,
                child: ClipRRect(
                  borderRadius: const BorderRadius.horizontal(
                    left: Radius.circular(VinyasaRadii.lg),
                  ),
                  child: FutureBuilder<_ProjectPreviewData?>(
                    future: preview,
                    builder: (context, snapshot) {
                      final data = snapshot.data;
                      if (data == null || data.boundary.isEmpty) {
                        return _MissingPreview(
                          loading:
                              snapshot.connectionState != ConnectionState.done,
                        );
                      }
                      return CustomPaint(
                        painter: _ProjectGeometryPainter(
                          boundary: data.boundary,
                          plots: data.plots,
                          lineColor: palette.technicalHighlight,
                        ),
                        child: const SizedBox.expand(),
                      );
                    },
                  ),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text(
                        project.name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 3),
                      Text(
                        [
                              if ((project.location ?? '').trim().isNotEmpty)
                                project.location!.trim(),
                              if (project.updatedAt != null)
                                'Updated ${_formatDate(project.updatedAt!)}',
                            ].join('  ·  ').isEmpty
                            ? 'No location or saved date'
                            : [
                                if ((project.location ?? '').trim().isNotEmpty)
                                  project.location!.trim(),
                                if (project.updatedAt != null)
                                  'Updated ${_formatDate(project.updatedAt!)}',
                              ].join('  ·  '),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                      const SizedBox(height: 6),
                      VinyasaStatus(
                        label: project.status,
                        kind: VinyasaStatusKind.neutral,
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Icon(Icons.chevron_right_rounded, color: palette.secondaryText),
              const SizedBox(width: 12),
            ],
          ),
        ),
      ),
    );
  }
}

class _MissingPreview extends StatelessWidget {
  const _MissingPreview({required this.loading});

  final bool loading;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return ColoredBox(
      color: palette.surface,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (loading)
                const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              else
                Icon(
                  Icons.image_not_supported_outlined,
                  color: palette.secondaryText,
                ),
              const SizedBox(height: 7),
              Text(
                loading ? 'Loading project preview' : 'Preview unavailable',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.labelSmall,
              ),
              if (!loading)
                Text(
                  'No saved boundary or layout geometry',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.labelSmall
                      ?.copyWith(color: palette.secondaryText),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ProjectGeometryPainter extends CustomPainter {
  const _ProjectGeometryPainter({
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

    final allPoints = <List<double>>[
      ...boundary,
      for (final plot in plots) ...plot,
    ];
    final minX = allPoints.map((point) => point[0]).reduce(math.min);
    final maxX = allPoints.map((point) => point[0]).reduce(math.max);
    final minY = allPoints.map((point) => point[1]).reduce(math.min);
    final maxY = allPoints.map((point) => point[1]).reduce(math.max);
    final rangeX = math.max(maxX - minX, 0.001);
    final rangeY = math.max(maxY - minY, 0.001);
    final inset = math.min(size.width, size.height) * .12;
    final scale = math.min(
      (size.width - inset * 2) / rangeX,
      (size.height - inset * 2) / rangeY,
    );
    final offset = Offset(
      (size.width - rangeX * scale) / 2,
      (size.height - rangeY * scale) / 2,
    );
    Offset project(List<double> point) => Offset(
      offset.dx + (point[0] - minX) * scale,
      size.height - offset.dy - (point[1] - minY) * scale,
    );
    Path polygonPath(List<List<double>> points) {
      final path = Path()
        ..moveTo(project(points.first).dx, project(points.first).dy);
      for (final point in points.skip(1)) {
        final next = project(point);
        path.lineTo(next.dx, next.dy);
      }
      return path..close();
    }

    final land = polygonPath(boundary);
    canvas.drawPath(land, Paint()..color = lineColor.withValues(alpha: .07));
    final boundaryPaint = Paint()
      ..color = lineColor.withValues(alpha: .88)
      ..strokeWidth = 1.5
      ..style = PaintingStyle.stroke;
    canvas.drawPath(land, boundaryPaint);

    final plotPaint = Paint()
      ..color = lineColor.withValues(alpha: .48)
      ..strokeWidth = 1
      ..style = PaintingStyle.stroke;
    for (final plot in plots.where((item) => item.length >= 3)) {
      canvas.drawPath(polygonPath(plot), plotPaint);
    }
  }

  @override
  bool shouldRepaint(covariant _ProjectGeometryPainter oldDelegate) =>
      oldDelegate.boundary != boundary ||
      oldDelegate.plots != plots ||
      oldDelegate.lineColor != lineColor;
}

class _EmptyProjects extends StatelessWidget {
  const _EmptyProjects({required this.palette});

  final VinyasaPalette palette;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: VinyasaPanel(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.folder_open_outlined,
              size: 40,
              color: palette.secondaryText,
            ),
            const SizedBox(height: 12),
            Text(
              'No saved projects',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 6),
            Text(
              'Projects saved to your account will appear here.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    ),
  );
}

String _formatDate(DateTime value) {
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
  return '${months[value.month - 1]} ${value.day}, ${value.year}';
}

String _formatArea(double value) => value == value.roundToDouble()
    ? value.toInt().toString()
    : value.toStringAsFixed(1);
