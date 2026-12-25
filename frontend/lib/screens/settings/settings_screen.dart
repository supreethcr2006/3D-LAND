import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    final appearance = AppearanceScope.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 30),
          children: [
            VinyasaSectionHeader(title: 'Appearance'),
            const SizedBox(height: 12),
            VinyasaPanel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Color mode',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 12),
                  SegmentedButton<VinyasaAppearanceMode>(
                    segments: const [
                      ButtonSegment(
                        value: VinyasaAppearanceMode.light,
                        label: Text('Light'),
                        icon: Icon(Icons.light_mode_outlined),
                      ),
                      ButtonSegment(
                        value: VinyasaAppearanceMode.dark,
                        label: Text('Dark'),
                        icon: Icon(Icons.dark_mode_outlined),
                      ),
                      ButtonSegment(
                        value: VinyasaAppearanceMode.system,
                        label: Text('System'),
                        icon: Icon(Icons.settings_brightness_outlined),
                      ),
                    ],
                    selected: <VinyasaAppearanceMode>{appearance.mode},
                    onSelectionChanged: (selection) {
                      appearance.setMode(selection.first);
                    },
                  ),
                ],
              ),
            ),
            const SizedBox(height: 24),
            VinyasaSectionHeader(title: 'Session'),
            const SizedBox(height: 12),
            VinyasaPanel(
              child: Row(
                children: [
                  Icon(Icons.verified_user_outlined, color: palette.success),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Guest session',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 3),
                        Text(
                          'Project access uses the active secure session.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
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
