import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';
import '../csv_upload/csv_upload_screen.dart';
import '../land_input/land_input_screen.dart';
import '../map_selection/map_selection_screen.dart';
import '../projects/projects_screen.dart';
import '../explore/explore_screen.dart';
import '../settings/settings_screen.dart';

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
    final scaffold = Scaffold(
      key: const ValueKey('vinyasa-create-project'),
      appBar: PreferredSize(
        preferredSize: const Size.fromHeight(64),
        child: SafeArea(
          bottom: false,
          child: LayoutBuilder(
            builder: (context, constraints) {
              final mobile = constraints.maxWidth < 900;
              return Container(
                height: 64,
                padding: EdgeInsets.symmetric(horizontal: mobile ? 12 : 24),
                decoration: BoxDecoration(
                  border: Border(
                    bottom: BorderSide(
                      color: palette.outline.withValues(alpha: .28),
                    ),
                  ),
                ),
                child: Row(
                  children: [
                    if (mobile)
                      IconButton(
                        tooltip: 'Back',
                        onPressed: () => Navigator.maybePop(context),
                        icon: const Icon(Icons.arrow_back_rounded),
                      ),
                    if (!mobile)
                      const Text(
                        'VINYASA',
                        style: TextStyle(
                          letterSpacing: 3,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    const Spacer(),
                    const Icon(Icons.person_outline_rounded),
                  ],
                ),
              );
            },
          ),
        ),
      ),
      body: SafeArea(
        top: false,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final mobile = constraints.maxWidth < 760;
            final horizontal = mobile ? 18.0 : 28.0;
            return CustomScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              slivers: [
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(
                    horizontal,
                    mobile ? 18 : 24,
                    horizontal,
                    24,
                  ),
                  sliver: SliverList.list(
                    children: [
                      Text(
                        'Create a project',
                        style: Theme.of(context).textTheme.headlineMedium
                            ?.copyWith(
                              fontFamily: 'Georgia',
                              fontSize: mobile ? 34 : 42,
                              fontWeight: FontWeight.w500,
                            ),
                      ),
                      const SizedBox(height: 18),
                      const _WorkflowIndicator(),
                      const SizedBox(height: 26),
                      const Text(
                        'PROJECT NAME',
                        style: TextStyle(
                          fontSize: 11,
                          letterSpacing: 1.8,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 8),
                      TextField(
                        key: const Key('project-name-field'),
                        controller: _nameController,
                        textCapitalization: TextCapitalization.words,
                        decoration: const InputDecoration(
                          hintText: 'Enter a project name',
                        ),
                      ),
                      const SizedBox(height: 24),
                      const Text(
                        'SELECT INPUT METHOD',
                        style: TextStyle(
                          fontSize: 11,
                          letterSpacing: 1.8,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 5),
                      Text(
                        'Choose how to define your project site.',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 14),
                      if (mobile)
                        Column(
                          children: [
                            _InputChoice(
                              method: CreateMethod.map,
                              title: 'Map selection',
                              subtitle: 'Select and draw your site boundary on the map.',
                              selected: _method == CreateMethod.map,
                              artwork: 'assets/images/create_map_selection_clean.png',
                              onTap: () =>
                                  setState(() => _method = CreateMethod.map),
                            ),
                            const SizedBox(height: 12),
                            _InputChoice(
                              method: CreateMethod.coordinates,
                              title: 'Enter coordinates',
                              subtitle: 'Define the site using coordinate points (e.g. latitude or UTM).',
                              selected: _method == CreateMethod.coordinates,
                              artwork:
                                  'assets/images/create_coordinates_clean.png',
                              onTap: () => setState(
                                () => _method = CreateMethod.coordinates,
                              ),
                            ),
                            const SizedBox(height: 12),
                            _InputChoice(
                              method: CreateMethod.survey,
                              title: 'Upload a survey',
                              subtitle: 'Import a survey file, such as CSV.',
                              selected: _method == CreateMethod.survey,
                              artwork: 'assets/images/create_survey_clean.png',
                              onTap: () =>
                                  setState(() => _method = CreateMethod.survey),
                            ),
                          ],
                        )
                      else
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(
                              child: _InputChoice(
                                method: CreateMethod.map,
                                title: 'Map selection',
                                subtitle: 'Select and draw your site boundary on the map.',
                                selected: _method == CreateMethod.map,
                                artwork: 'assets/images/create_map_selection_clean.png',
                                onTap: () =>
                                    setState(() => _method = CreateMethod.map),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: _InputChoice(
                                method: CreateMethod.coordinates,
                                title: 'Enter coordinates',
                                subtitle: 'Define the site using coordinate points (e.g. latitude or UTM).',
                                selected: _method == CreateMethod.coordinates,
                                artwork: 'assets/images/create_coordinates_clean.png',
                                onTap: () => setState(
                                  () => _method = CreateMethod.coordinates,
                                ),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: _InputChoice(
                                method: CreateMethod.survey,
                                title: 'Upload a survey',
                                subtitle: 'Import a survey file, such as CSV.',
                                selected: _method == CreateMethod.survey,
                                artwork:
                                    'assets/images/create_survey_clean.png',
                                onTap: () => setState(
                                  () => _method = CreateMethod.survey,
                                ),
                              ),
                            ),
                          ],
                        ),
                      SizedBox(height: mobile ? 20 : 28),
                      Align(
                        alignment: Alignment.centerRight,
                        child: SizedBox(
                          width: mobile ? double.infinity : 164,
                          height: 52,
                          child: FilledButton(
                            onPressed: _continue,
                            child: const Text('Continue'),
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
    );
    return VinyasaDesktopShell(
      activeLabel: 'Create project',
      customDestinations: const [
        ('', 'Create project'),
        ('', 'Home'),
        ('', 'Projects'),
        ('', 'Explore'),
        ('', 'Settings'),
      ],
      destinationActions: {
        'Create project': () => Navigator.maybePop(context),
        'Home': () => Navigator.popUntil(context, (route) => route.isFirst),
        'Projects': () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const ProjectsScreen()),
        ),
        'Explore': () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const ExploreScreen()),
        ),
        'Settings': () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const SettingsScreen()),
        ),
      },
      child: scaffold,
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
    final isMobile = MediaQuery.sizeOf(context).width < 760;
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
                        ? palette.foreground
                        : palette.secondaryText,
                    fontSize: isMobile ? 9 : 11,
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
    required this.method,
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
    required this.artwork,
  });

  final CreateMethod method;
  final String title;
  final String subtitle;
  final bool selected;
  final VoidCallback onTap;
  final String artwork;

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final mobile = MediaQuery.sizeOf(context).width < 760;
    return Material(
      color: selected
          ? Theme.of(context).colorScheme.primary.withValues(alpha: .08)
          : palette.surface,
      borderRadius: BorderRadius.circular(10),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Container(
          height: mobile ? 220 : 250,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(10),
            border: Border.all(
              color: selected
                  ? Theme.of(context).colorScheme.primary
                  : palette.outline.withValues(alpha: .38),
              width: selected ? 1.6 : 1,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 14, 14, 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            title,
                            style: Theme.of(context).textTheme.titleMedium
                                ?.copyWith(
                                  fontFamily: 'Georgia',
                                  fontSize: 19,
                                  fontWeight: FontWeight.w700,
                                ),
                          ),
                          const SizedBox(height: 5),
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
                      size: 19,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 4),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(10, 0, 10, 10),
                  child: Container(
                    decoration: BoxDecoration(
                      color: const Color(0xFF111A22),
                      borderRadius: BorderRadius.circular(5),
                      border: Border.all(
                        color: palette.outline.withValues(alpha: .22),
                      ),
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(5),
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          Image.asset(artwork, fit: BoxFit.cover),
                          if (selected)
                            Container(
                              decoration: BoxDecoration(
                                border: Border.all(
                                  color: Theme.of(context).colorScheme.primary
                                      .withValues(alpha: .72),
                                  width: 1,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _InputIllustrationPainter extends CustomPainter {
  const _InputIllustrationPainter({required this.method, required this.line});

  final CreateMethod method;
  final Color line;

  @override
  void paint(Canvas canvas, Size size) {
    final grid = Paint()
      ..color = line.withValues(alpha: .12)
      ..strokeWidth = .6;
    for (var x = 0.0; x < size.width; x += 24) {
      canvas.drawLine(Offset(x, 0), Offset(x, size.height), grid);
    }
    for (var y = 0.0; y < size.height; y += 24) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }

    final boundary = Paint()
      ..color = Colors.white
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4;
    final fill = Paint()..color = line.withValues(alpha: .32);
    final points = switch (method) {
      CreateMethod.map => [
        Offset(size.width * .20, size.height * .78),
        Offset(size.width * .38, size.height * .48),
        Offset(size.width * .72, size.height * .32),
        Offset(size.width * .82, size.height * .68),
      ],
      CreateMethod.coordinates => [
        Offset(size.width * .18, size.height * .66),
        Offset(size.width * .32, size.height * .28),
        Offset(size.width * .72, size.height * .18),
        Offset(size.width * .84, size.height * .60),
        Offset(size.width * .58, size.height * .82),
      ],
      CreateMethod.survey => [
        Offset(size.width * .12, size.height * .82),
        Offset(size.width * .22, size.height * .48),
        Offset(size.width * .45, size.height * .34),
        Offset(size.width * .74, size.height * .18),
        Offset(size.width * .86, size.height * .62),
      ],
    };
    final path = Path()..moveTo(points.first.dx, points.first.dy);
    for (final point in points.skip(1)) {
      path.lineTo(point.dx, point.dy);
    }
    path.close();
    canvas.drawPath(path, fill);
    canvas.drawPath(path, boundary);
    for (final point in points) {
      canvas.drawCircle(
        point,
        3.2,
        Paint()
          ..color = method == CreateMethod.coordinates ? Colors.white : line,
      );
    }

    if (method == CreateMethod.survey) {
      for (var i = 0; i < 5; i++) {
        final y = size.height * (.22 + i * .13);
        canvas.drawLine(
          Offset(size.width * .05, y),
          Offset(size.width * (.95 - i * .04), y + i * 4),
          grid,
        );
      }
    }
  }

  @override
  bool shouldRepaint(covariant _InputIllustrationPainter oldDelegate) =>
      oldDelegate.method != method || oldDelegate.line != line;
}
