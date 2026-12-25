import 'package:flutter/material.dart';

import '../../core/network/auth_startup_controller.dart';
import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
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

  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  @override
  void initState() {
    super.initState();
    _projects = _service.listProjects();
  }

  void _reloadProjects() => setState(() => _projects = _service.listProjects());

  void _open(Widget page) =>
      Navigator.push(context, MaterialPageRoute(builder: (_) => page));

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      key: const ValueKey('vinyasa-dashboard'),
      backgroundColor: palette.background,
      body: SafeArea(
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
              final activeCount = projects
                  .where((project) => project.status.toLowerCase() == 'active')
                  .length;
              return CustomScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                slivers: [
                  SliverPadding(
                    padding: const EdgeInsets.fromLTRB(22, 18, 22, 30),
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
                        const SizedBox(height: 26),
                        const _HeroPanel(),
                        const SizedBox(height: 20),
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Workspace overview',
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                            ),
                            if (snapshot.connectionState ==
                                ConnectionState.done)
                              TextButton.icon(
                                onPressed: _reloadProjects,
                                icon: const Icon(
                                  Icons.refresh_rounded,
                                  size: 17,
                                ),
                                label: const Text('Refresh'),
                              ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        if (snapshot.connectionState != ConnectionState.done)
                          const LinearProgressIndicator()
                        else if (snapshot.hasError)
                          _Notice(
                            message:
                                'Could not load projects: ${snapshot.error}',
                            action: _reloadProjects,
                          )
                        else
                          Row(
                            children: [
                              Expanded(
                                child: _StatCard(
                                  value: '${projects.length}',
                                  label: 'Projects',
                                  icon: Icons.folder_open_rounded,
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: _StatCard(
                                  value: '$activeCount',
                                  label: 'Active',
                                  icon: Icons.layers_rounded,
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: _StatCard(
                                  value: '${projects.length - activeCount}',
                                  label: 'Other',
                                  icon: Icons.history_rounded,
                                ),
                              ),
                            ],
                          ),
                        const SizedBox(height: 26),
                        Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Start with a method',
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                            ),
                            Text(
                              '3 INPUTS',
                              style: Theme.of(context).textTheme.labelSmall
                                  ?.copyWith(
                                    color: palette.technicalHighlight,
                                    letterSpacing: 1.2,
                                  ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        LayoutBuilder(
                          builder: (context, constraints) {
                            final wide = constraints.maxWidth > 640;
                            final cards = [
                              _MethodCard(
                                icon: Icons.map_outlined,
                                title: 'Map',
                                detail: 'Draw a parcel boundary',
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
                                onTap: () => _open(
                                  const CreateProjectScreen(
                                    initialMethod: CreateMethod.survey,
                                  ),
                                ),
                              ),
                            ];
                            return Flex(
                              direction: wide ? Axis.horizontal : Axis.vertical,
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
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                            ),
                            TextButton(
                              onPressed: () =>
                                  _open(ProjectsScreen(apiService: _service)),
                              child: const Text('View all'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        if (snapshot.connectionState == ConnectionState.done &&
                            !snapshot.hasError &&
                            projects.isEmpty)
                          _EmptyProjects(
                            onCreate: () => _open(const CreateProjectScreen()),
                          )
                        else if (projects.isNotEmpty)
                          ...projects
                              .take(3)
                              .map(
                                (project) => Padding(
                                  padding: const EdgeInsets.only(bottom: 9),
                                  child: _ProjectTile(
                                    project: project,
                                    onTap: () => _open(
                                      ProjectDetailsScreen(
                                        project: project,
                                        apiService: _service,
                                      ),
                                    ),
                                  ),
                                ),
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
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _open(const CreateProjectScreen()),
        icon: const Icon(Icons.add_rounded),
        label: const Text('Create'),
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
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'VINYASA',
                style: Theme.of(context).textTheme.titleLarge
                    ?.copyWith(letterSpacing: 2.4, fontWeight: FontWeight.w800),
              ),
              Text(
                'LAND DESIGN STUDIO',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: palette.technicalHighlight,
                  letterSpacing: 1.5,
                ),
              ),
            ],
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
          icon: const Icon(Icons.tune_rounded),
        ),
      ],
    );
  }
}

class _HeroPanel extends StatelessWidget {
  const _HeroPanel();

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Container(
      height: 236,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: palette.outline.withValues(alpha: .42)),
      ),
      child: Stack(
        children: [
          Positioned.fill(
            child: CustomPaint(
              painter: _TerrainPainter(
                line: palette.technicalHighlight,
                fill: palette.technicalHighlight.withValues(alpha: .09),
              ),
            ),
          ),
          Positioned(
            left: 22,
            top: 21,
            child: Text(
              'LAND, REIMAGINED',
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                color: palette.technicalHighlight,
                letterSpacing: 1.8,
              ),
            ),
          ),
          Positioned(
            left: 22,
            right: 20,
            top: 55,
            child: Text(
              'Shape the land.\nDefine the future.',
              style: Theme.of(context).textTheme.headlineMedium
                  ?.copyWith(fontSize: 27, height: 1.12),
            ),
          ),
          Positioned(
            left: 22,
            bottom: 20,
            child: FilledButton.icon(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const CreateProjectScreen()),
              ),
              icon: const Icon(Icons.add_rounded, size: 18),
              label: const Text('Create project'),
              style: FilledButton.styleFrom(
                minimumSize: const Size(0, 40),
                padding: const EdgeInsets.symmetric(horizontal: 15),
              ),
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
    final path = Path()
      ..moveTo(size.width * .55, size.height * .95)
      ..lineTo(size.width * .67, size.height * .54)
      ..lineTo(size.width * .78, size.height * .60)
      ..lineTo(size.width * .91, size.height * .12)
      ..lineTo(size.width * 1.18, size.height * .38)
      ..lineTo(size.width * 1.18, size.height * 1.1)
      ..close();
    canvas.drawPath(path, Paint()..color = fill);

    final stroke = Paint()
      ..color = line.withValues(alpha: .62)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;
    for (var index = 0; index < 7; index++) {
      final inset = index * 11.0;
      final contour = Path()
        ..moveTo(size.width * .53 + inset, size.height * .98)
        ..cubicTo(
          size.width * .64 + inset,
          size.height * .70,
          size.width * .72 + inset,
          size.height * .79,
          size.width * .83 + inset,
          size.height * .42,
        )
        ..cubicTo(
          size.width * .91 + inset,
          size.height * .18,
          size.width * .99 + inset,
          size.height * .24,
          size.width * 1.13 + inset,
          size.height * .04,
        );
      canvas.drawPath(contour, stroke);
    }

    final grid = Paint()
      ..color = line.withValues(alpha: .14)
      ..strokeWidth = .7;
    for (var x = size.width * .58; x < size.width; x += 22) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), grid);
    }
    for (var y = 0.0; y < size.height; y += 22) {
      canvas.drawLine(Offset(size.width * .52, y), Offset(size.width, y), grid);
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
  });

  final IconData icon;
  final String title;
  final String detail;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Material(
      color: palette.surface,
      borderRadius: BorderRadius.circular(15),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(15),
        child: Container(
          padding: const EdgeInsets.all(15),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(15),
            border: Border.all(color: palette.outline.withValues(alpha: .35)),
          ),
          child: Row(
            children: [
              Icon(icon, color: palette.technicalHighlight, size: 22),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 2),
                    Text(detail, style: Theme.of(context).textTheme.bodySmall),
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
        ),
      ),
    );
  }
}

class _ProjectTile extends StatelessWidget {
  const _ProjectTile({required this.project, required this.onTap});

  final LandProject project;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return ListTile(
      onTap: onTap,
      tileColor: palette.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(13)),
      leading: Icon(Icons.folder_outlined, color: palette.technicalHighlight),
      title: Text(project.name),
      subtitle: Text(project.location ?? project.status),
      trailing: const Icon(Icons.chevron_right_rounded),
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
      padding: const EdgeInsets.symmetric(vertical: 22, horizontal: 18),
      decoration: BoxDecoration(
        color: palette.surface,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: palette.outline.withValues(alpha: .35)),
      ),
      child: Column(
        children: [
          Icon(
            Icons.landscape_outlined,
            size: 30,
            color: palette.technicalHighlight,
          ),
          const SizedBox(height: 8),
          Text(
            'Your workspace is ready',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 4),
          Text(
            'Create a project to start shaping your first parcel.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: onCreate,
            icon: const Icon(Icons.add_rounded),
            label: const Text('Start a project'),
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
