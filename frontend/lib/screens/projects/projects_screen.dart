import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import 'project_details_screen.dart';

class ProjectsScreen extends StatefulWidget {
  const ProjectsScreen({super.key, this.apiService});

  final LandApiService? apiService;

  @override
  State<ProjectsScreen> createState() => _ProjectsScreenState();
}

class _ProjectsScreenState extends State<ProjectsScreen> {
  late Future<List<LandProject>> _future;
  final TextEditingController _searchController = TextEditingController();
  String _search = '';
  bool _gridView = false;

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
    setState(() => _future = _service.listProjects());
  }

  Future<void> _createProject() async {
    final nameController = TextEditingController();
    final locationController = TextEditingController();
    final formKey = GlobalKey<FormState>();
    final created = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.vinyasaPalette.elevatedSurface,
      showDragHandle: true,
      builder: (sheetContext) => Padding(
        padding: EdgeInsets.only(
          left: 20,
          right: 20,
          top: 8,
          bottom: MediaQuery.viewInsetsOf(sheetContext).bottom + 20,
        ),
        child: Form(
          key: formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'New project',
                style: Theme.of(sheetContext).textTheme.titleLarge,
              ),
              const SizedBox(height: 16),
              VinyasaInputField(
                label: 'Project name',
                controller: nameController,
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'Enter a project name'
                    : null,
              ),
              const SizedBox(height: 12),
              VinyasaInputField(
                label: 'Location (optional)',
                controller: locationController,
              ),
              const SizedBox(height: 16),
              VinyasaPrimaryButton(
                label: 'Create project',
                icon: Icons.add_rounded,
                onPressed: () async {
                  if (!formKey.currentState!.validate()) return;
                  try {
                    await _service.createProject(
                      name: nameController.text.trim(),
                      location: locationController.text.trim().isEmpty
                          ? null
                          : locationController.text.trim(),
                    );
                    if (sheetContext.mounted) {
                      Navigator.pop(sheetContext, true);
                    }
                  } catch (error) {
                    if (sheetContext.mounted) {
                      ScaffoldMessenger.of(
                        sheetContext,
                      ).showSnackBar(SnackBar(content: Text(error.toString())));
                    }
                  }
                },
              ),
            ],
          ),
        ),
      ),
    );
    nameController.dispose();
    locationController.dispose();
    if (created == true) _reload();
  }

  Widget _openProject(LandProject project) {
    final palette = context.vinyasaPalette;
    return VinyasaPanel(
      padding: EdgeInsets.zero,
      child: InkWell(
        borderRadius: BorderRadius.circular(VinyasaRadii.lg),
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) =>
                ProjectDetailsScreen(project: project, apiService: _service),
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: palette.technicalHighlight.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Icon(
                  Icons.folder_rounded,
                  color: palette.technicalHighlight,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      project.name,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    if (project.location != null &&
                        project.location!.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 3),
                        child: Text(
                          project.location!,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                  ],
                ),
              ),
              VinyasaStatus(
                label: project.status,
                kind: VinyasaStatusKind.neutral,
              ),
              Icon(Icons.chevron_right_rounded, color: palette.secondaryText),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      key: const ValueKey('vinyasa-projects'),
      appBar: AppBar(
        title: const Text('Projects'),
        actions: [
          IconButton(
            tooltip: _gridView ? 'List view' : 'Grid view',
            onPressed: () => setState(() => _gridView = !_gridView),
            icon: Icon(
              _gridView ? Icons.view_list_rounded : Icons.grid_view_rounded,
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
        onPressed: _createProject,
        icon: const Icon(Icons.add_rounded),
        label: const Text('New project'),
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
          final projects = allProjects
              .where((project) {
                if (_search.isEmpty) return true;
                final query = _search.toLowerCase();
                return project.name.toLowerCase().contains(query) ||
                    (project.location ?? '').toLowerCase().contains(query);
              })
              .toList(growable: false);

          return Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
                child: TextField(
                  key: const ValueKey('vinyasa-project-search'),
                  controller: _searchController,
                  onChanged: (value) => setState(() => _search = value.trim()),
                  decoration: const InputDecoration(
                    hintText: 'Search saved projects',
                    prefixIcon: Icon(Icons.search_rounded),
                  ),
                ),
              ),
              Expanded(
                child: allProjects.isEmpty
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(20),
                          child: VinyasaPanel(
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  Icons.folder_open_outlined,
                                  size: 38,
                                  color: palette.secondaryText,
                                ),
                                const SizedBox(height: 12),
                                Text(
                                  'No projects',
                                  style: Theme.of(context).textTheme.titleLarge,
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  'Projects created in your account will appear here.',
                                  textAlign: TextAlign.center,
                                  style: Theme.of(context).textTheme.bodyMedium,
                                ),
                              ],
                            ),
                          ),
                        ),
                      )
                    : projects.isEmpty
                    ? const Center(
                        child: Text('No projects match this search.'),
                      )
                    : _gridView
                    ? GridView.builder(
                        padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
                        gridDelegate:
                            const SliverGridDelegateWithMaxCrossAxisExtent(
                              maxCrossAxisExtent: 260,
                              mainAxisSpacing: 10,
                              crossAxisSpacing: 10,
                              childAspectRatio: 1.25,
                            ),
                        itemCount: projects.length,
                        itemBuilder: (context, index) {
                          final project = projects[index];
                          return VinyasaPanel(
                            padding: const EdgeInsets.all(14),
                            child: InkWell(
                              onTap: () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => ProjectDetailsScreen(
                                    project: project,
                                    apiService: _service,
                                  ),
                                ),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  Icon(
                                    Icons.folder_rounded,
                                    color: palette.technicalHighlight,
                                  ),
                                  Text(
                                    project.name,
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                  VinyasaStatus(
                                    label: project.status,
                                    kind: VinyasaStatusKind.neutral,
                                  ),
                                ],
                              ),
                            ),
                          );
                        },
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(20, 8, 20, 100),
                        itemCount: projects.length,
                        separatorBuilder: (_, _) => const SizedBox(height: 10),
                        itemBuilder: (context, index) =>
                            _openProject(projects[index]),
                      ),
              ),
            ],
          );
        },
      ),
    );
  }
}
