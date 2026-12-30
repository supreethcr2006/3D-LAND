import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../create_project/create_project_screen.dart';
import '../projects/project_details_screen.dart';
import '../projects/projects_screen.dart';

class ExploreScreen extends StatefulWidget {
  const ExploreScreen({super.key, this.apiService});

  final LandApiService? apiService;

  @override
  State<ExploreScreen> createState() => _ExploreScreenState();
}

class _ExploreScreenState extends State<ExploreScreen> {
  late Future<List<LandProject>> _projects;

  LandApiService get _service => widget.apiService ?? LandApiService.instance;

  @override
  void initState() {
    super.initState();
    _projects = _service.listProjects();
  }

  void _openProjects() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ProjectsScreen(apiService: _service)),
    );
  }

  void _openProject(LandProject project) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            ProjectDetailsScreen(project: project, apiService: _service),
      ),
    );
  }

  void _startProject() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const CreateProjectScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      appBar: AppBar(
        title: const Text(
          'Explore',
          style: TextStyle(fontFamily: 'Georgia', fontSize: 28),
        ),
      ),
      body: SafeArea(
        top: false,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1180),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              children: [
                Text(
                  'Explore the studio',
                  style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    fontFamily: 'Georgia',
                    fontWeight: FontWeight.w500,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  'Continue with your own site geometry and saved layouts. All previews and planning results come from your project data.',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: 20),
                LayoutBuilder(
                  builder: (context, constraints) {
                    final columns = constraints.maxWidth >= 820
                        ? 3
                        : constraints.maxWidth >= 540
                        ? 2
                        : 1;
                    final gap = 12.0;
                    final cardWidth =
                        (constraints.maxWidth - gap * (columns - 1)) / columns;
                    final actions = [
                      _ExploreAction(
                        icon: Icons.add_location_alt_outlined,
                        title: 'Explore land planning',
                        detail: 'Define a site from a map, coordinates, or a survey.',
                        action: 'Start a project',
                        onTap: _startProject,
                      ),
                      _ExploreAction(
                        icon: Icons.auto_awesome_outlined,
                        title: 'Automatic planning',
                        detail: 'Open a saved site and generate an optimized layout.',
                        action: 'Choose a project',
                        onTap: _openProjects,
                      ),
                      _ExploreAction(
                        icon: Icons.tune_rounded,
                        title: 'Professional planning',
                        detail: 'Adjust plot requirements and regenerate against the actual boundary.',
                        action: 'Choose a project',
                        onTap: _openProjects,
                      ),
                      _ExploreAction(
                        icon: Icons.compare_arrows_rounded,
                        title: 'Layout comparison',
                        detail: 'Review and select alternatives generated for your project.',
                        action: 'Choose a project',
                        onTap: _openProjects,
                      ),
                      _ExploreAction(
                        icon: Icons.grid_on_outlined,
                        title: '2D masterplan',
                        detail: 'Inspect saved plots, roads, open spaces, and site dimensions.',
                        action: 'Open a project',
                        onTap: _openProjects,
                      ),
                      _ExploreAction(
                        icon: Icons.view_in_ar_outlined,
                        title: 'Advanced 3D Studio',
                        detail: 'Open an available generated model from a saved project.',
                        action: 'Open a project',
                        onTap: _openProjects,
                      ),
                    ];
                    return Wrap(
                      spacing: gap,
                      runSpacing: gap,
                      children: [
                        for (final action in actions)
                          SizedBox(
                            width: cardWidth,
                            height: 184,
                            child: _ExploreActionCard(action: action),
                          ),
                      ],
                    );
                  },
                ),
                const SizedBox(height: 28),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Your projects',
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                          fontFamily: 'Georgia',
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                    TextButton.icon(
                      onPressed: _openProjects,
                      icon: const Icon(Icons.arrow_forward_rounded, size: 18),
                      label: const Text('All projects'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                FutureBuilder<List<LandProject>>(
                  future: _projects,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState != ConnectionState.done) {
                      return const Padding(
                        padding: EdgeInsets.all(24),
                        child: Center(child: CircularProgressIndicator()),
                      );
                    }
                    if (snapshot.hasError) {
                      return VinyasaPanel(
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Could not load your projects: ${snapshot.error}',
                                style: Theme.of(context).textTheme.bodyMedium
                                    ?.copyWith(color: palette.error),
                              ),
                            ),
                            IconButton(
                              tooltip: 'Retry loading projects',
                              onPressed: () => setState(
                                () => _projects = _service.listProjects(),
                              ),
                              icon: const Icon(Icons.refresh_rounded),
                            ),
                          ],
                        ),
                      );
                    }
                    final projects = snapshot.data ?? const <LandProject>[];
                    if (projects.isEmpty) {
                      return VinyasaPanel(
                        child: Row(
                          children: [
                            const Icon(Icons.folder_open_outlined),
                            const SizedBox(width: 14),
                            Expanded(
                              child: Text(
                                'No saved projects yet. Start a project to create real site geometry and planning results.',
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ),
                            const SizedBox(width: 10),
                            FilledButton(
                              onPressed: _startProject,
                              child: const Text('Create project'),
                            ),
                          ],
                        ),
                      );
                    }
                    return Column(
                      children: [
                        for (final project in projects.take(4))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: VinyasaPanel(
                              padding: EdgeInsets.zero,
                              child: ListTile(
                                leading: Icon(
                                  Icons.architecture_outlined,
                                  color: palette.technicalHighlight,
                                ),
                                title: Text(
                                  project.name,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                subtitle: Text(
                                  [
                                    if ((project.location ?? '')
                                        .trim()
                                        .isNotEmpty)
                                      project.location!.trim(),
                                    project.status,
                                  ].join(' · '),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                trailing: const Icon(
                                  Icons.arrow_forward_ios_rounded,
                                  size: 16,
                                ),
                                onTap: () => _openProject(project),
                              ),
                            ),
                          ),
                      ],
                    );
                  },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ExploreAction {
  const _ExploreAction({
    required this.icon,
    required this.title,
    required this.detail,
    required this.action,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String detail;
  final String action;
  final VoidCallback onTap;
}

class _ExploreActionCard extends StatelessWidget {
  const _ExploreActionCard({required this.action});

  final _ExploreAction action;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: InkWell(
        onTap: action.onTap,
        borderRadius: BorderRadius.circular(VinyasaRadii.lg),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(action.icon, color: palette.technicalHighlight, size: 24),
              const SizedBox(height: 10),
              Text(
                action.title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 5),
              Expanded(
                child: Text(
                  action.detail,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      action.action,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.labelLarge
                          ?.copyWith(color: palette.technicalHighlight),
                    ),
                  ),
                  const Icon(Icons.arrow_forward_rounded, size: 17),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
