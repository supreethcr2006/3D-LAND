import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../core/theme/vinyasa_components.dart';

class ExploreScreen extends StatelessWidget {
  const ExploreScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final palette = context.vinyasaPalette;
    return Scaffold(
      appBar: AppBar(title: const Text('Explore')),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: VinyasaPanel(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 64,
                      height: 64,
                      decoration: BoxDecoration(
                        color: palette.technicalHighlight.withValues(
                          alpha: 0.12,
                        ),
                        shape: BoxShape.circle,
                      ),
                      child: Icon(
                        Icons.explore_outlined,
                        size: 34,
                        color: palette.technicalHighlight,
                      ),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      'Studio preview unavailable',
                      style: Theme.of(context).textTheme.titleLarge,
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'This backend does not provide an Explore or shared project catalog.',
                      style: Theme.of(context).textTheme.bodyMedium,
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 18),
                    const VinyasaStatus(
                      label: 'UNSUPPORTED',
                      kind: VinyasaStatusKind.warning,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
