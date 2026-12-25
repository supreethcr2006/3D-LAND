import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../core/network/land_api_service.dart';
import '../../core/theme/app_theme.dart';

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
  late Future<List<LandProjectAsset>> _assets;
  bool _isExporting = false;

  @override
  void initState() {
    super.initState();
    _assets = widget.apiService.listProjectAssets(widget.project.id);
  }

  Future<void> _export(LandProjectAsset asset) async {
    setState(() => _isExporting = true);
    try {
      final bytes = await widget.apiService.downloadProjectAsset(
        widget.project.id,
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

  @override
  Widget build(BuildContext context) {
    final project = widget.project;
    final palette = context.vinyasaPalette;
    return Scaffold(
      appBar: AppBar(title: const Text('Project details')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(project.name, style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 8),
          Row(
            children: [
              Chip(
                avatar: Icon(
                  Icons.circle,
                  size: 9,
                  color: palette.technicalHighlight,
                ),
                label: Text(project.status),
              ),
              if (project.location case final location?
                  when location.isNotEmpty) ...[
                const SizedBox(width: 8),
                Icon(
                  Icons.place_outlined,
                  size: 17,
                  color: palette.secondaryText,
                ),
                const SizedBox(width: 4),
                Expanded(child: Text(location)),
              ],
            ],
          ),
          if (project.description case final description?
              when description.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(description, style: Theme.of(context).textTheme.bodyMedium),
          ],
          const SizedBox(height: 26),
          Text(
            'Project exports',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 8),
          FutureBuilder<List<LandProjectAsset>>(
            future: _assets,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(
                  child: Padding(
                    padding: EdgeInsets.all(20),
                    child: CircularProgressIndicator(),
                  ),
                );
              }
              if (snapshot.hasError) {
                return Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Text('Could not load exports: ${snapshot.error}'),
                  ),
                );
              }
              final assets = snapshot.data ?? const <LandProjectAsset>[];
              if (assets.isEmpty) {
                return Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(
                      'No generated files yet. Exports appear here after a layout is generated.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ),
                );
              }
              return Column(
                children: assets
                    .map(
                      (asset) => Card(
                        child: ListTile(
                          leading: Icon(
                            Icons.insert_drive_file_outlined,
                            color: palette.technicalHighlight,
                          ),
                          title: Text(asset.fileName),
                          subtitle: Text(
                            '${asset.fileType.toUpperCase()} · ${_formatSize(asset.fileSize)}',
                          ),
                          trailing: IconButton(
                            tooltip: 'Export ${asset.fileName}',
                            onPressed: _isExporting
                                ? null
                                : () => _export(asset),
                            icon: const Icon(Icons.download_outlined),
                          ),
                        ),
                      ),
                    )
                    .toList(),
              );
            },
          ),
          if (_isExporting)
            const Padding(
              padding: EdgeInsets.only(top: 12),
              child: LinearProgressIndicator(),
            ),
        ],
      ),
    );
  }

  String _formatSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }
}
