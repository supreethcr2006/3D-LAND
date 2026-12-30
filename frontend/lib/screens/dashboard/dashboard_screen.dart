import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/network/auth_startup_controller.dart';
import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../create_project/create_project_screen.dart';
import '../projects/project_details_screen.dart';
import '../projects/projects_screen.dart';
import '../settings/settings_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key, this.authController, this.apiService});

  final AuthStartupController? authController;
  final LandApiService? apiService;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  late Future<List<LandProject>> _projects;
  final Map<String, Future<_DashboardProjectPreview?>> _previews = {};

  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  @override
  void initState() {
    super.initState();
    _projects = _service.listProjects();
  }

  void _reloadProjects() => setState(() {
    _previews.clear();
    _projects = _service.listProjects();
  });

  Future<_DashboardProjectPreview?> _loadPreview(LandProject project) async {
    final detail = await _service.getProject(project.id);
    final projectData = detail['project'];
    final selectedLayoutId = projectData is Map
        ? projectData['selected_layout_id']?.toString()
        : project.selectedLayoutId;
    final latestLayout = detail['latest_layout'];
    final latestLayoutId = latestLayout is Map
        ? latestLayout['id']?.toString()
        : null;
    final layoutId = latestLayoutId?.isNotEmpty == true
        ? latestLayoutId
        : selectedLayoutId;
    if (layoutId == null || layoutId.isEmpty) {
      return _DashboardProjectPreview(
        boundary: _coordinateList(detail['boundary']),
      );
    }

    final result = await _service.getProjectLayout(project.id, layoutId);
    final road = _firstGeometryRing(result.road?['geometry']);
    return _DashboardProjectPreview(
      boundary: result.boundary,
      plots: result.plots
          .map((plot) => _coordinateList(plot['boundary']))
          .where((boundary) => boundary.length >= 3)
          .toList(growable: false),
      roads: road.length >= 3 ? [road] : const [],
      openSpaces: result.commonAreas
          .map((area) => _firstGeometryRing(area['geometry']))
          .where((boundary) => boundary.length >= 3)
          .toList(growable: false),
      area: result.area,
      plotCount: result.totalPlots,
    );
  }

  Future<_DashboardProjectPreview?> _previewFor(LandProject project) =>
      _previews.putIfAbsent(project.id, () => _loadPreview(project));

  void _open(Widget page) =>
      Navigator.push(context, MaterialPageRoute(builder: (_) => page));

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      key: const ValueKey('vinyasa-dashboard'),
      backgroundColor: palette.background,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1240),
            child: RefreshIndicator(
              onRefresh: () async {
                final future = _service.listProjects();
                setState(() => _projects = future);
                await future;
              },
              child: FutureBuilder<List<LandProject>>(
                future: _projects,
                builder: (context, snapshot) {
                  final projects = snapshot.data ?? const <LandProject>[];
                  return CustomScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    slivers: [
                      SliverPadding(
                        padding: const EdgeInsets.fromLTRB(22, 0, 22, 30),
                        sliver: SliverList.list(
                          children: [
                            _TopBar(
                              onProjects: () =>
                                  _open(ProjectsScreen(apiService: _service)),
                              onSettings: () => _open(const SettingsScreen()),
                            ),
                            if (widget.authController != null)
                              AnimatedBuilder(
                                animation: widget.authController!,
                                builder: (context, _) {
                                  final controller = widget.authController!;
                                  if (controller.status ==
                                          AuthStartupStatus.initializing ||
                                      controller.status ==
                                          AuthStartupStatus.retrying) {
                                    return const Padding(
                                      padding: EdgeInsets.only(top: 18),
                                      child: LinearProgressIndicator(),
                                    );
                                  }
                                  if (controller.status ==
                                      AuthStartupStatus.unavailable) {
                                    return Padding(
                                      padding: const EdgeInsets.only(top: 14),
                                      child: _Notice(
                                        message:
                                            controller.message ??
                                            'Local guest session unavailable.',
                                        action: controller.retry,
                                      ),
                                    );
                                  }
                                  return const SizedBox.shrink();
                                },
                              ),
                            const SizedBox(height: 18),
                            const _HeroPanel(),
                            const SizedBox(height: 16),
                            LayoutBuilder(
                              builder: (context, constraints) {
                                final wide = constraints.maxWidth > 640;
                                final cards = [
                                  _MethodCard(
                                    icon: Icons.map_outlined,
                                    title: 'Map',
                                    detail: 'Draw a parcel boundary',
                                    artwork: 'assets/images/dashboard_map_selection.png',
                                    onTap: () => _open(
                                      const CreateProjectScreen(
                                        initialMethod: CreateMethod.map,
                                      ),
                                    ),
                                  ),
                                  _MethodCard(
                                    icon: Icons.pin_drop_outlined,
                                    title: 'Coordinate',
                                    detail: 'Enter survey points',
                                    artwork: 'assets/images/dashboard_coordinates.png',
                                    onTap: () => _open(
                                      const CreateProjectScreen(
                                        initialMethod: CreateMethod.coordinates,
                                      ),
                                    ),
                                  ),
                                  _MethodCard(
                                    icon: Icons.table_view_outlined,
                                    title: 'Survey',
                                    detail: 'Import a CSV survey',
                                    artwork:
                                        'assets/images/dashboard_survey.png',
                                    onTap: () => _open(
                                      const CreateProjectScreen(
                                        initialMethod: CreateMethod.survey,
                                      ),
                                    ),
                                  ),
                                ];
                                return Flex(
                                  direction: wide
                                      ? Axis.horizontal
                                      : Axis.vertical,
                                  children: [
                                    for (
                                      var index = 0;
                                      index < cards.length;
                                      index++
                                    ) ...[
                                      if (index > 0)
                                        SizedBox(
                                          width: wide ? 10 : 9,
                                          height: wide ? 0 : 9,
                                        ),
                                      if (wide)
                                        Expanded(child: cards[index])
                                      else
                                        cards[index],
                                    ],
                                  ],
                                );
                              },
                            ),
                            const SizedBox(height: 26),
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    'Recent projects',
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleLarge
                                        ?.copyWith(
                                          fontFamily: 'Georgia',
                                          fontSize: 25,
                                          fontWeight: FontWeight.w500,
                                        ),
                                  ),
                                ),
                                TextButton(
                                  onPressed: () => _open(
                                    ProjectsScreen(apiService: _service),
                                  ),
                                  child: const Text('View all'),
                                ),
                              ],
                            ),
                            const SizedBox(height: 8),
                            if (snapshot.connectionState ==
                                    ConnectionState.done &&
                                !snapshot.hasError &&
                                projects.isEmpty)
                              _EmptyProjects(
                                onCreate: () =>
                                    _open(const CreateProjectScreen()),
                              )
                            else if (projects.isNotEmpty)
                              LayoutBuilder(
                                builder: (context, constraints) {
                                  final wide = constraints.maxWidth > 760;
                                  final visible = projects.take(wide ? 2 : 1);
                                  final tiles = visible
                                      .map(
                                        (project) => _ProjectTile(
                                          project: project,
                                          preview: _previewFor(project),
                                          palette: palette,
                                          onTap: () => _open(
                                            ProjectDetailsScreen(
                                              project: project,
                                              apiService: _service,
                                            ),
                                          ),
                                        ),
                                      )
                                      .toList();
                                  if (wide) {
                                    return Row(
                                      children: [
                                        for (
                                          var index = 0;
                                          index < tiles.length;
                                          index++
                                        ) ...[
                                          if (index > 0)
                                            const SizedBox(width: 12),
                                          Expanded(child: tiles[index]),
                                        ],
                                      ],
                                    );
                                  }
                                  return Column(children: tiles);
                                },
                              ),
                          ],
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  const _TopBar({required this.onProjects, required this.onSettings});

  final VoidCallback onProjects;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return SizedBox(
      height: 50,
      child: Container(
        decoration: BoxDecoration(
          color: palette.surface,
          border: Border(
            bottom: BorderSide(color: palette.outline.withValues(alpha: .28)),
          ),
        ),
        child: Row(
          children: [
            const Expanded(
              child: Padding(
                padding: EdgeInsets.symmetric(horizontal: 18),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(
                    'VINYASA',
                    maxLines: 1,
                    softWrap: false,
                    style: TextStyle(
                      letterSpacing: 3.2,
                      fontSize: 19,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ),
            ),
            IconButton(
              onPressed: onProjects,
              tooltip: 'Projects',
              icon: const Icon(Icons.folder_open_outlined),
            ),
            IconButton(
              onPressed: onSettings,
              tooltip: 'Settings',
              icon: const Icon(Icons.settings_outlined),
            ),
          ],
        ),
      ),
    );
  }
}

class _HeroPanel extends StatelessWidget {
  const _HeroPanel();

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final width = MediaQuery.sizeOf(context).width;
    final mobile = width < 900;
    return Container(
      height: mobile ? 390 : 300,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: palette.background,
        border: Border(
          bottom: BorderSide(color: palette.outline.withValues(alpha: .28)),
        ),
      ),
      child: Stack(
        children: [
          Positioned(
            right: 0,
            top: mobile ? 210 : 0,
            bottom: 0,
            width: mobile ? 390 : 610,
            child: Image.asset(
              'assets/images/dashboard_hero_illustration.png',
              fit: mobile ? BoxFit.cover : BoxFit.cover,
              alignment: mobile ? Alignment.centerRight : Alignment.center,
            ),
          ),
          if (mobile)
            Positioned(
              right: 0,
              top: 210,
              left: 0,
              height: 180,
              child: Container(
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Color(0xFF0F1318), Color(0x000F1318)],
                  ),
                ),
              ),
            ),
          Positioned(
            left: mobile ? 20 : 28,
            right: mobile ? 20 : null,
            top: mobile ? 34 : 30,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (mobile)
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      'Design the land.\nSee the possibilities.',
                      maxLines: 2,
                      softWrap: false,
                      style: Theme.of(context).textTheme.headlineMedium
                          ?.copyWith(
                            fontFamily: 'Georgia',
                            fontSize: width < 380 ? 32 : 36,
                            height: 1.08,
                            letterSpacing: -0.8,
                            fontWeight: FontWeight.w500,
                          ),
                    ),
                  )
                else
                  Text(
                    'Design the land.\nSee the possibilities.',
                    style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                      fontFamily: 'Georgia',
                      fontSize: 46,
                      height: 1.08,
                      letterSpacing: -0.8,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                const SizedBox(height: 24),
                FilledButton(
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => const CreateProjectScreen(),
                    ),
                  ),
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(176, 44),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                  child: const FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text('Create project', maxLines: 1, softWrap: false),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TerrainPainter extends CustomPainter {
  const _TerrainPainter({required this.line, required this.fill});

  final Color line;
  final Color fill;

  @override
  void paint(Canvas canvas, Size size) {
    final origin = Offset(size.width * .60, size.height * .78);
    final ex = Offset(size.width * .30, size.height * .14);
    final ey = Offset(-size.width * .18, size.height * .10);

    final site = Path()
      ..moveTo(origin.dx, origin.dy)
      ..lineTo(origin.dx + ex.dx, origin.dy + ex.dy)
      ..lineTo(origin.dx + ex.dx + ey.dx, origin.dy + ex.dy + ey.dy)
      ..lineTo(origin.dx + ey.dx, origin.dy + ey.dy)
      ..close();
    canvas.drawShadow(site, const Color(0x55000000), 18, false);
    canvas.drawPath(site, Paint()..color = const Color(0xFF303A44));
    canvas.drawPath(
      site,
      Paint()
        ..color = line.withValues(alpha: .48)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1,
    );

    Offset projectPoint(double x, double y) => Offset(
      origin.dx + ex.dx * x + ey.dx * y,
      origin.dy + ex.dy * x + ey.dy * y,
    );

    void drawRoad(Offset a, Offset b) {
      canvas.drawLine(
        a,
        b,
        Paint()
          ..color = const Color(0xFF505B64)
          ..strokeWidth = 18
          ..strokeCap = StrokeCap.butt,
      );
      canvas.drawLine(
        a,
        b,
        Paint()
          ..color = const Color(0xFFC0C7CC).withValues(alpha: .75)
          ..strokeWidth = 1,
      );
    }

    drawRoad(projectPoint(.28, .05), projectPoint(.28, .95));
    drawRoad(projectPoint(.05, .53), projectPoint(.95, .53));

    void drawBuilding(double x, double y, double w, double d, double h) {
      final p = projectPoint(x, y);
      final widthVec = ex * w;
      final depthVec = ey * d;
      final top = Offset(p.dx, p.dy - h);
      final topRight = Offset(top.dx + widthVec.dx, top.dy + widthVec.dy);
      final topDepth = Offset(top.dx + depthVec.dx, top.dy + depthVec.dy);
      final topFar = Offset(
        top.dx + widthVec.dx + depthVec.dx,
        top.dy + widthVec.dy + depthVec.dy,
      );
      final front = Path()
        ..moveTo(top.dx, top.dy)
        ..lineTo(topRight.dx, topRight.dy)
        ..lineTo(p.dx + widthVec.dx, p.dy + widthVec.dy)
        ..lineTo(p.dx, p.dy)
        ..close();
      final side = Path()
        ..moveTo(topRight.dx, topRight.dy)
        ..lineTo(topFar.dx, topFar.dy)
        ..lineTo(
          p.dx + widthVec.dx + depthVec.dx,
          p.dy + widthVec.dy + depthVec.dy,
        )
        ..lineTo(p.dx + widthVec.dx, p.dy + widthVec.dy)
        ..close();
      final roof = Path()
        ..moveTo(top.dx, top.dy)
        ..lineTo(topRight.dx, topRight.dy)
        ..lineTo(topFar.dx, topFar.dy)
        ..lineTo(topDepth.dx, topDepth.dy)
        ..close();
      canvas.drawPath(front, Paint()..color = const Color(0xFFD7DCE1));
      canvas.drawPath(side, Paint()..color = const Color(0xFF9DA8B2));
      canvas.drawPath(
        roof,
        Paint()
          ..color = const Color(0xFFE8EBEE)
          ..style = PaintingStyle.fill,
      );
      canvas.drawPath(
        roof,
        Paint()
          ..color = const Color(0xFF67899F).withValues(alpha: .75)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1,
      );
    }

    drawBuilding(.38, .12, .18, .22, 58);
    drawBuilding(.62, .16, .22, .20, 78);
    drawBuilding(.70, .62, .18, .22, 54);
    drawBuilding(.10, .70, .14, .18, 42);

    void drawTree(double x, double y) {
      final p = projectPoint(x, y);
      canvas.drawCircle(p, 7, Paint()..color = const Color(0xFF6F8A75));
      canvas.drawCircle(
        p.translate(-2, -2),
        4,
        Paint()..color = const Color(0xFF91A38F),
      );
    }

    for (final point in [
      (.08, .18),
      (.12, .24),
      (.18, .82),
      (.38, .78),
      (.82, .74),
      (.86, .68),
      (.92, .30),
    ]) {
      drawTree(point.$1, point.$2);
    }

    final grid = Paint()
      ..color = line.withValues(alpha: .15)
      ..strokeWidth = .6;
    for (var i = 1; i < 8; i++) {
      final a = projectPoint(i / 8, 0);
      final b = projectPoint(i / 8, 1);
      canvas.drawLine(a, b, grid);
      final c = projectPoint(0, i / 8);
      final d = projectPoint(1, i / 8);
      canvas.drawLine(c, d, grid);
    }
  }

  @override
  bool shouldRepaint(covariant _TerrainPainter oldDelegate) =>
      oldDelegate.line != line || oldDelegate.fill != fill;
}

class _StatCard extends StatelessWidget {
  const _StatCard({
    required this.value,
    required this.label,
    required this.icon,
  });

  final String value;
  final String label;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: palette.outline.withValues(alpha: .35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 19, color: palette.technicalHighlight),
          const SizedBox(height: 10),
          Text(value, style: Theme.of(context).textTheme.titleLarge),
          Text(label, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    );
  }
}

class _MethodCard extends StatelessWidget {
  const _MethodCard({
    required this.icon,
    required this.title,
    required this.detail,
    required this.onTap,
    required this.artwork,
  });

  final IconData icon;
  final String title;
  final String detail;
  final VoidCallback onTap;
  final String artwork;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Material(
      color: palette.surface,
      borderRadius: BorderRadius.circular(15),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(15),
        child: Container(
          height: 130,
          padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(15),
            border: Border.all(color: palette.outline.withValues(alpha: .35)),
          ),
          child: Stack(
            children: [
              Positioned(
                right: -18,
                bottom: -18,
                width: 160,
                height: 112,
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.asset(artwork, fit: BoxFit.cover),
                ),
              ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, color: palette.technicalHighlight, size: 22),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: Theme.of(context).textTheme.titleMedium
                              ?.copyWith(
                                fontFamily: 'Georgia',
                                fontSize: 18,
                                fontWeight: FontWeight.w500,
                              ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          detail,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  Icon(
                    Icons.arrow_forward_rounded,
                    size: 17,
                    color: palette.secondaryText,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _MethodDiagramPainter extends CustomPainter {
  const _MethodDiagramPainter({required this.kind, required this.line});

  final String kind;
  final Color line;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = line.withValues(alpha: .52)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.1;
    final fill = Paint()..color = line.withValues(alpha: .08);
    if (kind == 'Map') {
      final path = Path()
        ..moveTo(size.width * .12, size.height * .78)
        ..quadraticBezierTo(
          size.width * .34,
          size.height * .18,
          size.width * .82,
          size.height * .32,
        )
        ..lineTo(size.width * .68, size.height * .76)
        ..close();
      canvas.drawPath(path, fill);
      canvas.drawPath(path, paint);
      for (final offset in [
        Offset(size.width * .12, size.height * .78),
        Offset(size.width * .34, size.height * .18),
        Offset(size.width * .82, size.height * .32),
        Offset(size.width * .68, size.height * .76),
      ]) {
        canvas.drawCircle(offset, 3.2, Paint()..color = line);
      }
    } else if (kind == 'Coordinate') {
      final rect = Rect.fromLTWH(
        size.width * .20,
        size.height * .24,
        size.width * .58,
        size.height * .46,
      );
      canvas.drawRect(rect, fill);
      canvas.drawRect(rect, paint);
      for (var i = 0; i < 4; i++) {
        final y = rect.top + rect.height * i / 3;
        canvas.drawLine(Offset(rect.left, y), Offset(rect.right, y), paint);
      }
    } else {
      for (var i = 0; i < 5; i++) {
        final y = size.height * (.25 + i * .12);
        canvas.drawLine(
          Offset(size.width * .12, y),
          Offset(size.width * .82, y),
          paint,
        );
      }
      canvas.drawLine(
        Offset(size.width * .38, size.height * .18),
        Offset(size.width * .38, size.height * .82),
        paint,
      );
      canvas.drawLine(
        Offset(size.width * .62, size.height * .18),
        Offset(size.width * .62, size.height * .82),
        paint,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _MethodDiagramPainter oldDelegate) =>
      oldDelegate.kind != kind || oldDelegate.line != line;
}

class _DashboardProjectPreview {
  const _DashboardProjectPreview({
    this.boundary = const [],
    this.plots = const [],
    this.roads = const [],
    this.openSpaces = const [],
    this.area,
    this.plotCount,
  });

  final List<List<double>> boundary;
  final List<List<List<double>>> plots;
  final List<List<List<double>>> roads;
  final List<List<List<double>>> openSpaces;
  final double? area;
  final int? plotCount;
}

List<List<double>> _coordinateList(dynamic source) {
  dynamic value = source;
  if (value is Map) {
    value =
        value['local_coordinates'] ?? value['coordinates'] ?? value['boundary'];
  }
  if (value is! List) return const [];
  final points = <List<double>>[];
  for (final item in value) {
    if (item is! List ||
        item.length < 2 ||
        item[0] is! num ||
        item[1] is! num) {
      return const [];
    }
    final x = (item[0] as num).toDouble();
    final y = (item[1] as num).toDouble();
    if (!x.isFinite || !y.isFinite) return const [];
    points.add([x, y]);
  }
  return points.length >= 3 ? points : const [];
}

List<List<double>> _firstGeometryRing(dynamic value) {
  if (value is! Map) return const [];
  dynamic coordinates = value['coordinates'];
  while (coordinates is List &&
      coordinates.isNotEmpty &&
      coordinates.first is List &&
      (coordinates.first as List).isNotEmpty &&
      (coordinates.first as List).first is List) {
    coordinates = coordinates.first;
  }
  return _coordinateList(coordinates);
}

String _formatArea(double area) => area >= 10000
    ? '${(area / 10000).toStringAsFixed(1)} ha'
    : '${area.toStringAsFixed(0)} m²';

class _ProjectPreviewPainter extends CustomPainter {
  const _ProjectPreviewPainter({required this.preview, required this.palette});

  final _DashboardProjectPreview preview;
  final VinyasaPalette palette;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = palette.surface);
    final boundary = preview.boundary;
    if (boundary.length < 3 || size.isEmpty) return;

    final allPoints = <List<double>>[
      ...boundary,
      for (final polygon in [
        ...preview.plots,
        ...preview.roads,
        ...preview.openSpaces,
      ])
        ...polygon,
    ];
    final projected = allPoints
        .map((point) {
          final x = (point[0] - point[1]) * .70710678118;
          final y = (point[0] + point[1]) * .40824829046;
          return Offset(x, y);
        })
        .toList(growable: false);
    final minX = projected.map((point) => point.dx).reduce(math.min);
    final maxX = projected.map((point) => point.dx).reduce(math.max);
    final minY = projected.map((point) => point.dy).reduce(math.min);
    final maxY = projected.map((point) => point.dy).reduce(math.max);
    final width = math.max(maxX - minX, .001);
    final height = math.max(maxY - minY, .001);
    final availableHeight = math.max(size.height - 44, 1.0);
    final scale = math
        .min((size.width - 34) / width, availableHeight / height)
        .toDouble();
    final offset = Offset(
      (size.width - width * scale) / 2,
      12 + (availableHeight - height * scale) / 2,
    );
    Offset transform(List<double> point) {
      final x = (point[0] - point[1]) * .70710678118;
      final y = (point[0] + point[1]) * .40824829046;
      return Offset(
        offset.dx + (x - minX) * scale,
        offset.dy + (maxY - y) * scale,
      );
    }

    final grid = Paint()
      ..color = palette.outline.withValues(alpha: .11)
      ..strokeWidth = .65;
    for (var index = 1; index < 12; index++) {
      final x = size.width * index / 12;
      final y = availableHeight * index / 12 + 12;
      canvas.drawLine(Offset(x, 0), Offset(x, availableHeight + 24), grid);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }

    Path polygonPath(List<List<double>> ring) {
      final points = ring.map(transform).toList(growable: false);
      final path = Path()..moveTo(points.first.dx, points.first.dy);
      for (final point in points.skip(1)) {
        path.lineTo(point.dx, point.dy);
      }
      return path..close();
    }

    final landPath = polygonPath(boundary);
    canvas.drawPath(
      landPath,
      Paint()
        ..color = palette.technicalHighlight.withValues(alpha: .12)
        ..style = PaintingStyle.fill,
    );
    for (final road in preview.roads) {
      if (road.length >= 3) {
        canvas.drawPath(
          polygonPath(road),
          Paint()
            ..color = palette.secondaryText.withValues(alpha: .42)
            ..style = PaintingStyle.fill,
        );
      }
    }
    for (final openSpace in preview.openSpaces) {
      if (openSpace.length >= 3) {
        canvas.drawPath(
          polygonPath(openSpace),
          Paint()
            ..color = palette.success.withValues(alpha: .34)
            ..style = PaintingStyle.fill,
        );
      }
    }
    for (var index = 0; index < preview.plots.length; index++) {
      final plot = preview.plots[index];
      if (plot.length < 3) continue;
      canvas.drawPath(
        polygonPath(plot),
        Paint()
          ..color = palette.technicalHighlight.withValues(
            alpha: index.isEven ? .17 : .1,
          )
          ..style = PaintingStyle.fill,
      );
      canvas.drawPath(
        polygonPath(plot),
        Paint()
          ..color = palette.technicalHighlight.withValues(alpha: .74)
          ..style = PaintingStyle.stroke
          ..strokeWidth = .9,
      );
    }
    canvas.drawPath(
      landPath,
      Paint()
        ..color = palette.foreground.withValues(alpha: .9)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8,
    );
  }

  @override
  bool shouldRepaint(covariant _ProjectPreviewPainter oldDelegate) =>
      oldDelegate.preview != preview || oldDelegate.palette != palette;
}

class _ProjectTile extends StatelessWidget {
  const _ProjectTile({
    required this.project,
    required this.preview,
    required this.palette,
    required this.onTap,
  });

  final LandProject project;
  final Future<_DashboardProjectPreview?> preview;
  final VinyasaPalette palette;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: palette.surface,
      borderRadius: BorderRadius.circular(12),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Container(
          height: 180,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: palette.outline.withValues(alpha: .28)),
          ),
          child: Stack(
            fit: StackFit.expand,
            children: [
              FutureBuilder<_DashboardProjectPreview?>(
                future: preview,
                builder: (context, snapshot) {
                  final data = snapshot.data;
                  if (data == null || data.boundary.length < 3) {
                    return ColoredBox(
                      color: palette.surface,
                      child: Center(
                        child: snapshot.hasError
                            ? Text(
                                'Project preview unavailable',
                                style: Theme.of(context).textTheme.bodySmall,
                              )
                            : snapshot.connectionState != ConnectionState.done
                            ? const CircularProgressIndicator()
                            : const Icon(Icons.architecture_outlined, size: 34),
                      ),
                    );
                  }
                  return CustomPaint(
                    key: const ValueKey('dashboard-project-preview'),
                    painter: _ProjectPreviewPainter(
                      preview: data,
                      palette: palette,
                    ),
                  );
                },
              ),
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    stops: [.28, 1],
                    colors: [Colors.transparent, Color(0xCC0F1318)],
                  ),
                ),
              ),
              Positioned(
                left: 16,
                right: 16,
                top: 12,
                child: Align(
                  alignment: Alignment.topRight,
                  child: FutureBuilder<_DashboardProjectPreview?>(
                    future: preview,
                    builder: (context, snapshot) {
                      final data = snapshot.data;
                      if (data == null ||
                          (data.plotCount == null && data.area == null)) {
                        return const SizedBox.shrink();
                      }
                      return Wrap(
                        spacing: 5,
                        runSpacing: 4,
                        alignment: WrapAlignment.end,
                        children: [
                          if (data.area != null)
                            VinyasaStatus(
                              label: _formatArea(data.area!),
                              kind: VinyasaStatusKind.neutral,
                            ),
                          if (data.plotCount != null)
                            VinyasaStatus(
                              label:
                                  '${data.plotCount} ${data.plotCount == 1 ? 'plot' : 'plots'}',
                              kind: VinyasaStatusKind.neutral,
                            ),
                        ],
                      );
                    },
                  ),
                ),
              ),
              Positioned(
                left: 16,
                right: 16,
                bottom: 12,
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            project.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.titleMedium
                                ?.copyWith(color: Colors.white),
                          ),
                          const SizedBox(height: 3),
                          Text(
                            [
                              if ((project.location ?? '').trim().isNotEmpty)
                                project.location!.trim(),
                              if (project.updatedAt != null)
                                'Modified ${project.updatedAt!.toLocal().toString().split(' ').first}',
                            ].join('  ·  '),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: Theme.of(context).textTheme.bodySmall
                                ?.copyWith(color: Colors.white70),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    const Icon(
                      Icons.arrow_forward_rounded,
                      size: 18,
                      color: Colors.white,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _EmptyProjects extends StatelessWidget {
  const _EmptyProjects({required this.onCreate});

  final VoidCallback onCreate;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Container(
      height: 180,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: palette.outline.withValues(alpha: .35)),
      ),
      child: Stack(
        children: [
          Positioned(
            right: 0,
            top: 0,
            bottom: 0,
            width: 320,
            child: Image.asset(
              'assets/images/dashboard_hero_illustration.png',
              fit: BoxFit.cover,
              alignment: Alignment.center,
            ),
          ),
          Container(
            alignment: Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(horizontal: 24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Illustrative project preview',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    fontFamily: 'Georgia',
                    fontWeight: FontWeight.w500,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  'Create a project to start shaping your first parcel.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  onPressed: onCreate,
                  icon: const Icon(Icons.add_rounded),
                  label: const Text('Start a project'),
                  style: OutlinedButton.styleFrom(
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({required this.message, required this.action});

  final String message;
  final VoidCallback action;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Row(
        children: [
          Expanded(child: Text(message)),
          TextButton(onPressed: action, child: const Text('Retry')),
        ],
      ),
    ),
  );
}
