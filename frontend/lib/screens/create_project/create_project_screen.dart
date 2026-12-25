import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../csv_upload/csv_upload_screen.dart';
import '../land_input/land_input_screen.dart';
import '../map_selection/map_selection_screen.dart';

enum CreateMethod { map, coordinates, survey }

class CreateProjectScreen extends StatefulWidget {
  const CreateProjectScreen({super.key, this.initialMethod});

  final CreateMethod? initialMethod;

  @override
  State<CreateProjectScreen> createState() => _CreateProjectScreenState();
}

class _CreateProjectScreenState extends State<CreateProjectScreen> {
  final _nameController = TextEditingController();
  CreateMethod? _method;

  @override
  void initState() {
    super.initState();
    _method = widget.initialMethod;
  }

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  void _continue() {
    final name = _nameController.text.trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Enter a project name to continue.')),
      );
      return;
    }
    if (_method == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Choose an input method to continue.')),
      );
      return;
    }
    final page = switch (_method!) {
      CreateMethod.map => MapSelectionScreen(initialProjectName: name),
      CreateMethod.coordinates => LandInputScreen(initialProjectName: name),
      CreateMethod.survey => CsvUploadScreen(initialProjectName: name),
    };
    Navigator.push(context, MaterialPageRoute(builder: (_) => page));
  }

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      key: const ValueKey('vinyasa-create-project'),
      appBar: AppBar(title: const Text('Create project')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            Text(
              'Define your next site',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
            const SizedBox(height: 7),
            Text(
              'Name the project and choose how to describe your land.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 22),
            const _WorkflowIndicator(),
            const SizedBox(height: 25),
            Text(
              'Project name',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 9),
            TextField(
              controller: _nameController,
              textCapitalization: TextCapitalization.words,
              decoration: const InputDecoration(
                hintText: 'e.g. North Ridge Residences',
                prefixIcon: Icon(Icons.edit_note_rounded),
              ),
            ),
            const SizedBox(height: 24),
            Text(
              'Choose an input',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 6),
            Text(
              'You can review and adjust your boundary before analysis.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            _InputChoice(
              icon: Icons.map_outlined,
              title: 'Select on map',
              subtitle: 'Search for a place and trace the site boundary.',
              selected: _method == CreateMethod.map,
              onTap: () => setState(() => _method = CreateMethod.map),
            ),
            const SizedBox(height: 9),
            _InputChoice(
              icon: Icons.pin_drop_outlined,
              title: 'Enter coordinates',
              subtitle: 'Provide surveyed longitude and latitude points.',
              selected: _method == CreateMethod.coordinates,
              onTap: () => setState(() => _method = CreateMethod.coordinates),
            ),
            const SizedBox(height: 9),
            _InputChoice(
              icon: Icons.table_view_outlined,
              title: 'Upload a survey',
              subtitle: 'Import boundary coordinates from a CSV file.',
              selected: _method == CreateMethod.survey,
              onTap: () => setState(() => _method = CreateMethod.survey),
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: _continue,
              icon: const Icon(Icons.arrow_forward_rounded),
              label: const Text('Continue to site definition'),
              style: FilledButton.styleFrom(
                minimumSize: const Size.fromHeight(52),
              ),
            ),
            const SizedBox(height: 10),
            Center(
              child: Text(
                'Project data is saved when you generate your first layout.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall
                    ?.copyWith(color: palette.secondaryText),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _WorkflowIndicator extends StatelessWidget {
  const _WorkflowIndicator();

  static const labels = [
    'Define',
    'Locate',
    'Analyze',
    'Optimize',
    'Visualize',
  ];

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Row(
      children: [
        for (var index = 0; index < labels.length; index++) ...[
          Expanded(
            child: Column(
              children: [
                Container(
                  height: 7,
                  decoration: BoxDecoration(
                    color: index == 0
                        ? Theme.of(context).colorScheme.primary
                        : palette.outline.withValues(alpha: .38),
                    borderRadius: BorderRadius.circular(9),
                  ),
                ),
                const SizedBox(height: 7),
                Text(
                  labels[index],
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.labelSmall?.copyWith(
                    color: index == 0
                        ? palette.technicalHighlight
                        : palette.secondaryText,
                    fontSize: 9,
                  ),
                ),
              ],
            ),
          ),
          if (index < labels.length - 1) const SizedBox(width: 5),
        ],
      ],
    );
  }
}

class _InputChoice extends StatelessWidget {
  const _InputChoice({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Material(
      color: palette.surface,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: selected
                  ? Theme.of(context).colorScheme.primary
                  : palette.outline.withValues(alpha: .4),
              width: selected ? 1.6 : 1,
            ),
          ),
          child: Row(
            children: [
              Icon(icon, color: palette.technicalHighlight, size: 23),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 3),
                    Text(
                      subtitle,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              Icon(
                selected
                    ? Icons.radio_button_checked_rounded
                    : Icons.radio_button_off_rounded,
                color: selected
                    ? Theme.of(context).colorScheme.primary
                    : palette.secondaryText,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
